"""Open-source VST3 / CLAP plugins (scripts/plugin_fetch.py, vst3_host.py, clap_host.py, docs/PLUGINS.md): the catalog
is complete, downloads are checksum-checked and unpacked safely, chain entries are validated, and the JSON job the
Rust CLAP host gets is what the score says."""
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import clap_host  # noqa: E402
import plugin_fetch  # noqa: E402
from fx_engine import spec  # noqa: E402


def _zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('Fake Synth.clap', b'not a real plugin')
        z.writestr('Fake Synth.vst3/Contents/x86_64-linux/Fake Synth.so', b'not a real plugin')
    return buf.getvalue()


class Catalog(unittest.TestCase):
    def test_catalog_is_complete(self):
        self.assertEqual(plugin_fetch.problems(), [])
        for pid, p in plugin_fetch.entries().items():
            self.assertTrue(p['licence'], pid)
            self.assertTrue(set(p['bundles']) <= {'vst3', 'clap'}, pid)

    def test_refs(self):
        self.assertEqual(plugin_fetch.split_ref('dragonfly-reverb/DragonflyPlateReverb'),
                         ('dragonfly-reverb', 'DragonflyPlateReverb'))
        self.assertEqual(plugin_fetch.split_ref('surge-xt'), ('surge-xt', None))
        self.assertTrue(plugin_fetch.is_catalog_ref('surge-xt'))
        self.assertFalse(plugin_fetch.is_catalog_ref('/opt/plugins/Thing.clap'))


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = _zip_bytes()
        self.entry = dict(name='Fake Synth', version='1.0', licence='MIT', kind='instrument',
                          bundles={'clap': ['Fake Synth'], 'vst3': ['Fake Synth']},
                          builds={'linux-x64': dict(url='https://github.com/x/y/releases/download/1.0/fake.zip',
                                                    archive='zip', size=len(self.data),
                                                    sha256=hashlib.sha256(self.data).hexdigest())})
        self.env = mock.patch.dict(os.environ, {'MUSICGEN_PLUGIN_CACHE': self.tmp.name,
                                                'MUSICGEN_CLAP_PATH': self.tmp.name + '/none',
                                                'MUSICGEN_VST3_PATH': self.tmp.name + '/none'})
        self.env.start()
        self.patches = [mock.patch.object(plugin_fetch, 'entries', return_value={'fake': self.entry}),
                        mock.patch.object(plugin_fetch, 'this_os', return_value='linux-x64'),
                        mock.patch.object(plugin_fetch, 'search_dirs', return_value=[])]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _serve(self, data):
        def fake(url, dest, size=None, log=print):
            with open(dest, 'wb') as f:
                f.write(data)
        return mock.patch.object(plugin_fetch, '_download', side_effect=fake)

    def test_fetch_checks_and_finds_bundles(self):
        with self._serve(self.data):
            path = plugin_fetch.bundle_path('fake', 'clap', log=lambda *a: None)
        self.assertTrue(path.endswith('Fake Synth.clap'))
        self.assertTrue(plugin_fetch.is_cached('fake'))
        self.assertTrue(plugin_fetch.bundle_path('fake', 'vst3', fetch_missing=False).endswith('Fake Synth.vst3'))
        self.assertEqual(plugin_fetch.describe('fake')['sha256'], self.entry['builds']['linux-x64']['sha256'])

    def test_checksum_mismatch_keeps_nothing(self):
        with self._serve(self.data + b'tampered'):
            with self.assertRaises(ValueError) as cm:
                plugin_fetch.fetch('fake', log=lambda *a: None)
        self.assertIn('SHA-256', str(cm.exception))
        self.assertFalse(plugin_fetch.is_cached('fake'))
        self.assertFalse(os.path.exists(plugin_fetch.installed_dir('fake')))

    def test_offline_and_foreign_hosts_are_refused(self):
        with mock.patch.dict(os.environ, {'MUSICGEN_PLUGIN_OFFLINE': '1'}):
            with self.assertRaises(ValueError):
                plugin_fetch._download('https://github.com/a/b', os.path.join(self.tmp.name, 'x'))
        with self.assertRaises(ValueError):
            plugin_fetch._download('https://example.com/a.zip', os.path.join(self.tmp.name, 'x'))

    def test_unsafe_archive_members(self):
        for bad in ('../evil.clap', '/etc/evil', 'C:/evil', 'a/../../evil'):
            with self.assertRaises(ValueError, msg=bad):
                plugin_fetch._safe_members([bad], self.tmp.name)
        plugin_fetch._safe_members(['ok/Fine.clap'], self.tmp.name)

    def test_state_file_is_written_once(self):
        rel = os.path.join(self.tmp.name, 'states', 'lead.bin')
        self.assertIsNone(plugin_fetch.load_state_bytes(rel))
        plugin_fetch.save_state_bytes(rel, b'one')
        plugin_fetch.save_state_bytes(rel, b'two')
        self.assertEqual(plugin_fetch.load_state_bytes(rel), b'one')


class ChainEntries(unittest.TestCase):
    def test_vst3_and_clap_entries(self):
        _n, bad = spec.normalise([{'type': 'clap', 'plugin': 'dragonfly-reverb/DragonflyHallReverb', 'params': {'Size': 30}}])
        self.assertEqual(bad, [])
        _n, bad = spec.normalise([{'type': 'vst3', 'plugin': 'no-such-plugin'}])
        self.assertTrue(any('not in the plugin catalog' in b for b in bad), bad)
        _n, bad = spec.normalise([{'type': 'clap'}])
        self.assertTrue(any('give "plugin"' in b for b in bad), bad)
        _n, bad = spec.normalise([{'type': 'vst3', 'path': '/no/such/Thing.vst3'}])
        self.assertTrue(any('does not exist' in b for b in bad), bad)


class ClapJob(unittest.TestCase):
    def test_effect_lanes_are_fractions_instrument_lanes_seconds(self):
        p = {'params': {'Size': 30}, 'automate_params': {'#3': [[0, 1], [0.5, 2]]}, 'clap_id': None}
        job = clap_host._job('/x.clap', p, 48000, 96000, False)
        self.assertEqual(job['automation'][0]['points'], [[0.0, 1.0], [1.0, 2.0]])
        self.assertEqual(job['params'], [{'param': 'Size', 'value': 30.0}])
        p = {'automate': {'Cutoff': [[0, 1], [3, 2]], 'Res': {'from': 0, 'to': 1}}}
        job = clap_host._job('/x.clap', p, 48000, 96000, True)
        self.assertEqual(job['automation'][0]['points'], [[0.0, 1.0], [3.0, 2.0]])
        self.assertEqual(job['automation'][1]['points'], [[0.0, 0.0], [2.0, 1.0]])
        json.dumps(job)


@unittest.skipUnless(clap_host.available() and os.environ.get('MUSICGEN_TEST_CLAP'),
                     'set MUSICGEN_TEST_CLAP=<a .clap effect> with the Rust engine built to render a real plugin')
class RealClap(unittest.TestCase):
    def test_render_is_repeatable_with_state(self):
        import numpy as np
        x = np.zeros((24000, 2), np.float32)
        x[10] = 1.0
        with tempfile.TemporaryDirectory() as d:
            p = {'path': os.environ['MUSICGEN_TEST_CLAP'], 'state': os.path.join(d, 's.bin')}
            a = clap_host.fx(x, 48000, p)
            b = clap_host.fx(x, 48000, p)
            self.assertTrue(os.path.exists(p['state']))
        self.assertEqual(a.shape, (24000, 2))
        self.assertLess(float(np.abs(a - b).max()), 1e-6)


if __name__ == '__main__':
    unittest.main()
