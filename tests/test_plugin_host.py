"""The MGP plugin format (scripts/plugin_host.py, docs/PLUGINS.md): manifests checked, processors as chain effects,
analyzers as reports, the files the API may serve, and the WebAssembly build heard by the page exactly as the render's
Python twin hears it."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import fx_engine  # noqa: E402
import plugin_host  # noqa: E402
from fx_engine import spec  # noqa: E402

GAIN = {'format': 'mgp', 'format_version': 1, 'id': 'gain', 'name': 'Gain', 'version': '0.1.0', 'licence': 'MIT',
        'kind': 'processor', 'description': 'a test gain', 'python': 'plugin.py',
        'params': [{'id': 'gain_db', 'name': 'Gain', 'type': 'float', 'default': 0.0, 'min': -24.0, 'max': 24.0, 'unit': 'dB'},
                   {'id': 'invert', 'name': 'Invert', 'type': 'bool', 'default': False},
                   {'id': 'side', 'name': 'Side', 'type': 'choice', 'choices': ['both', 'left'], 'default': 'both'}]}
GAIN_PY = '''
import numpy as np
def process(x, sr, p):
    g = 10 ** (p['gain_db'] / 20) * (-1 if p['invert'] else 1)
    y = x.copy()
    if p['side'] == 'left':
        y[:, 0] *= g
    else:
        y *= g
    return y
'''


class PluginHost(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = os.environ.get('MUSICGEN_PLUGIN_PATH')
        self.state = os.environ.get('MUSICGEN_PLUGIN_STATE')
        os.environ['MUSICGEN_PLUGIN_PATH'] = self.tmp
        os.environ['MUSICGEN_PLUGIN_STATE'] = os.path.join(self.tmp, 'state.json')    # never the person's switches

    def tearDown(self):
        if self.env is None:
            os.environ.pop('MUSICGEN_PLUGIN_PATH', None)
        else:
            os.environ['MUSICGEN_PLUGIN_PATH'] = self.env
        if self.state is None:
            os.environ.pop('MUSICGEN_PLUGIN_STATE', None)
        else:
            os.environ['MUSICGEN_PLUGIN_STATE'] = self.state
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _plugin(self, manifest, files=None, folder=None):
        d = os.path.join(self.tmp, folder or manifest.get('id', 'x'))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'plugin.json'), 'w') as fh:
            json.dump(manifest, fh)
        for name, text in (files or {}).items():
            with open(os.path.join(d, name), 'w') as fh:
                fh.write(text)
        return d

    def test_the_shipped_examples_are_clean(self):
        found = plugin_host.discover()
        self.assertEqual(found['tilt'].problems(), [])
        self.assertEqual(found['meter'].problems(), [])
        self.assertEqual((found['tilt'].kind, found['meter'].kind), ('processor', 'analyzer'))

    def test_a_python_processor_is_a_chain_effect(self):
        self._plugin(GAIN, {'plugin.py': GAIN_PY})
        lib = spec.library()
        self.assertIn('plugin:gain', lib['effects'])
        self.assertEqual(lib['effects']['plugin:gain']['params']['invert']['choices'], [False, True])
        self.assertEqual(fx_engine.library_problems(), [])
        x = np.random.default_rng(0).standard_normal((4800, 2)).astype(np.float32) * 0.1
        y = fx_engine.apply(x, 48000, [{'type': 'plugin:gain', 'gain_db': 6.0, 'side': 'left', 'edge_ms': 0}])
        np.testing.assert_allclose(y[:, 0], x[:, 0] * 10 ** (6 / 20), rtol=1e-5)
        np.testing.assert_allclose(y[:, 1], x[:, 1], rtol=1e-6)
        half = fx_engine.apply(x, 48000, [{'type': 'plugin:gain', 'invert': True, 'mix': 0.5, 'edge_ms': 0}])
        np.testing.assert_allclose(half, 0 * x, atol=1e-7)            # half dry, half inverted: silence
        _, problems = spec.normalise([{'type': 'plugin:gain', 'gain_db': 40, 'side': 'right', 'what': 1}])
        self.assertEqual(len(problems), 3, problems)
        self.assertEqual(plugin_host.get('gain').numeric(dict(gain_db=3, invert=True, side='left')), [3.0, 1.0, 1.0])

    def test_bad_manifests_are_reported_and_not_loaded(self):
        bad = dict(GAIN, id='Bad Id', kind='synth', params=[{'id': 'mix', 'type': 'float', 'default': 9, 'min': 0, 'max': 1}])
        self._plugin(bad, {'plugin.py': GAIN_PY}, folder='bad')
        self._plugin(dict(GAIN, id='other'), folder='wrongdir')
        self._plugin(dict(GAIN, id='nocode', python=None), folder='nocode')
        found = plugin_host.discover()
        text = ' | '.join(found['bad'].problems())
        for needle in ('id:', 'kind:', 'reserved', 'outside'):
            self.assertIn(needle, text)
        self.assertIn('folder name', ' | '.join(found['wrongdir'].problems()))
        self.assertIn('"python", "wasm" or both', ' | '.join(found['nocode'].problems()))
        self.assertFalse([k for k in plugin_host.effect_entries() if k in ('plugin:bad', 'plugin:other', 'plugin:nocode')])

    def test_a_plugin_that_breaks_its_contract_is_refused(self):
        self._plugin(GAIN, {'plugin.py': 'def process(x, sr, p):\n    return x[:10]\n'})
        x = np.zeros((100, 2), np.float32)
        with self.assertRaisesRegex(ValueError, 'shape'):
            plugin_host.get('gain').process(x, 48000)
        with self.assertRaisesRegex(ValueError, 'not an analyzer'):
            plugin_host.get('gain').analyze(x, 48000)

    def test_a_wasm_only_plugin_says_what_it_needs(self):
        self._plugin(dict(GAIN, python=None, wasm='plugin.wasm'))
        plug = plugin_host.get('gain')
        self.assertIn('not built', ' | '.join(plug.problems()))
        with open(os.path.join(plug.dir, 'plugin.wasm'), 'wb') as fh:
            fh.write(b'\0asm\1\0\0\0')
        try:
            import wasmtime  # noqa: F401
        except ImportError:
            with self.assertRaisesRegex(ValueError, 'wasmtime'):
                plug.process(np.zeros((10, 2), np.float32), 48000)

    def test_the_meter_reports(self):
        sr = 48000
        t = np.arange(sr) / sr
        x = np.stack([0.5 * np.sin(2 * np.pi * 440 * t), 0.5 * np.sin(2 * np.pi * 440 * t)], axis=1).astype(np.float32)
        rep = plugin_host.get('meter').analyze(x, sr)
        self.assertAlmostEqual(rep['channels'][0]['peak_dbfs'], -6.02, places=1)
        self.assertAlmostEqual(rep['channels'][0]['rms_dbfs'], -9.03, places=1)
        self.assertAlmostEqual(rep['correlation_1_2'], 1.0, places=3)
        self.assertEqual(rep['silent_share'], 0.0)

    def test_only_a_plugins_own_files_are_served(self):
        self._plugin(GAIN, {'plugin.py': GAIN_PY, 'panel.html': '<p>x</p>'})
        self.assertTrue(plugin_host.file_path('gain', 'panel.html').endswith('panel.html'))
        for name in ('plugin.py', '../gain/plugin.json', '/etc/passwd', 'missing.html'):
            with self.assertRaises(ValueError):
                plugin_host.file_path('gain', name)
        with self.assertRaises(ValueError):
            plugin_host.get('nope')

    def test_cli_runs_a_processor(self):
        import soundfile as sf
        self._plugin(GAIN, {'plugin.py': GAIN_PY})
        src, dst = os.path.join(self.tmp, 'in.wav'), os.path.join(self.tmp, 'out.wav')
        sf.write(src, np.full((100, 2), 0.25, np.float32), 48000, subtype='FLOAT')
        env = dict(os.environ, MUSICGEN_PLUGIN_PATH=self.tmp)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'plugin_host.py'), 'run', 'gain', src, dst,
                            '--param', 'gain_db=-6.0206'], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertAlmostEqual(float(sf.read(dst)[0][0, 0]), 0.125, places=4)


@unittest.skipUnless(shutil.which('node') and shutil.which('cargo'), 'needs node and cargo')
class TiltWasmParity(unittest.TestCase):
    """The tilt example's WebAssembly, run by the page's own worklet, against its Python twin."""

    def test_page_and_render_hear_the_same_tilt(self):
        plug = plugin_host.discover()['tilt']
        if not os.path.isfile(plug.wasm_path()):
            res = plugin_host.build('tilt', log=lambda *_: None)
            if not res.get('tilt', '').startswith('built'):
                self.skipTest(f'tilt did not build: {res}')
        sr, n = 48000, 48000 * 2 // 3
        x = (np.random.default_rng(5).standard_normal((n, 2)) * 0.2).astype(np.float32)
        values = dict(tilt_db=-7.5, pivot_hz=1200.0)
        with tempfile.TemporaryDirectory() as d:
            src, dst = os.path.join(d, 'in.f32'), os.path.join(d, 'out.f32')
            x.tofile(src)
            r = subprocess.run(['node', os.path.join(ROOT, 'tests', 'js', 'run_plugin_worklet.mjs'), plug.wasm_path(), src, dst,
                                str(sr), str(n), json.dumps(plug.numeric(values))], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)['errors'], [])
            page = np.fromfile(dst, np.float32).reshape(n, 2)
        render = plug.process(x, sr, values)
        self.assertLess(float(np.max(np.abs(page - render))), 1e-4)
        self.assertGreater(float(np.max(np.abs(page - x))), 1e-2)          # it did something


if __name__ == '__main__':
    unittest.main()
