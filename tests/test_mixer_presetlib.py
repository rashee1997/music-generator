"""Mixer UI preset library: every kind listed, a shipped preset saved only as a project copy, gate presets read-only,
a shipped fx chain renamed before it is saved, the engine's check run on the unsaved preset, a preview rendered."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class PresetLib(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 's.json'), 'w') as fh:
            json.dump(dict(bpm=96, tracks=[]), fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_catalog_lists_every_kind(self):
        import presetlib
        import presets
        cat = presetlib.catalog(self.pid)
        self.assertEqual(set(cat['kinds']), set(presets.KINDS))
        grouped = {k for g in cat['groups'] for k in g['kinds']}
        self.assertEqual(grouped, set(presets.KINDS))

    def test_open_sends_the_engine_ranges_the_rack_draws(self):
        import presetlib
        import presets
        mix = next(iter(presets.load('mix')))
        d = presetlib.open_preset(self.pid, 'mix', mix)['docs']
        self.assertEqual(d['gain_staging.max_boost_db'], {'low': 0.0, 'high': 30.0})
        voc = next(iter(presets.load('vocals')))
        v = presetlib.open_preset(self.pid, 'vocals', voc)['docs']
        self.assertEqual((v['vibrato.rate_hz']['low'], v['vibrato.rate_hz']['high']), (2, 14))
        self.assertEqual(presetlib.open_preset(self.pid, 'sfx', 'boom')['docs'], {})

    def test_vocal_catalog_carries_schema_and_macro_limits(self):
        import designer
        voc = designer.catalog(self.pid)['vocal']
        self.assertIn('description', voc['schema']['technique']['properties']['singer_formant'])
        self.assertEqual(voc['limits'], {'macros': 8, 'macro_targets': 8})

    def test_shipped_preset_is_saved_as_a_project_copy(self):
        import presetlib
        o = presetlib.open_preset(self.pid, 'sfx', 'boom')
        self.assertEqual(o['origin'], 'shipped')
        before = open(os.path.join(ROOT, 'references', 'data', 'presets', 'sfx', 'boom.json')).read()
        r = presetlib.save(self.pid, dict(kind='sfx', name='boom', preset=o['preset'], **{'from': 'boom'}))
        self.assertEqual(r['file'], 'presets/sfx/boom.json')
        self.assertEqual(open(os.path.join(ROOT, 'references', 'data', 'presets', 'sfx', 'boom.json')).read(), before)
        self.assertEqual(presetlib.open_preset(self.pid, 'sfx', 'boom')['origin'], 'project')

    def test_read_only_and_renaming_rules(self):
        import presetlib
        gate = presetlib.catalog(self.pid)['kinds']['gate']['items'][0]['name']
        with self.assertRaises(ValueError):
            presetlib.save(self.pid, dict(kind='gate', name=gate, preset={'character': 'x'}))
        fx = next(i['name'] for i in presetlib.catalog(self.pid)['kinds']['fx']['items'] if i['name'] != 'effects')
        p = presetlib.open_preset(self.pid, 'fx', fx)['preset']
        with self.assertRaises(ValueError):
            presetlib.save(self.pid, dict(kind='fx', name=fx, preset=p, **{'from': fx}))
        with self.assertRaises(ValueError):
            presetlib.save(self.pid, dict(kind='sfx', name='../x', preset={'character': 'x'}))

    def test_check_sees_the_unsaved_preset(self):
        import presetlib
        probs = presetlib.check(self.pid, dict(kind='spaces', name='draft', preset={'room': {}}))['problems']
        self.assertTrue(any('distance' in p for p in probs))
        self.assertFalse(any(self.tmp in p for p in probs))

    def test_preview_renders(self):
        import presetlib
        o = presetlib.open_preset(self.pid, 'calls', 'owl_hoot')
        wav, _meta = presetlib.preview(self.pid, dict(kind='calls', name='owl_hoot', preset=o['preset'], seconds=2))
        self.assertEqual(wav[:4], b'RIFF')
        with self.assertRaises(ValueError):
            presetlib.preview(self.pid, dict(kind='mix', name='x', preset={}))
