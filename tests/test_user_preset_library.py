"""The user's preset library: read by every project between the shipped presets and a project's own, never taking a
shipped name, written by the UI with "to": "library", and copied into a project so a render needs only the project."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
for p in (API, os.path.join(ROOT, 'scripts')):
    if p not in sys.path:
        sys.path.insert(0, p)

CHAIN = dict(character='a gentle test chain for the library', chain=[dict(fx='gain', db=-1.0)])


class UserLibrary(unittest.TestCase):
    def setUp(self):
        import presets
        self.tmp = tempfile.mkdtemp()
        self.lib = os.path.join(self.tmp, 'lib')
        self.pdir = os.path.join(self.tmp, 'proj')
        self._env = os.environ.get('MUSICGEN_USER_PRESETS')
        os.environ['MUSICGEN_USER_PRESETS'] = self.lib
        os.makedirs(os.path.join(self.lib, 'sfx'))
        with open(os.path.join(self.lib, 'sfx', 'lib_thud.json'), 'w') as fh:
            json.dump(dict(character='a thud kept in the library', seconds=1.0), fh)
        presets.reset_projects()

    def tearDown(self):
        import presets
        presets.reset_projects()
        if self._env is None:
            os.environ.pop('MUSICGEN_USER_PRESETS', None)
        else:
            os.environ['MUSICGEN_USER_PRESETS'] = self._env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_order_shipped_library_project(self):
        import presets
        p = presets.load('sfx')['lib_thud']
        self.assertEqual(presets.origin(p['_source']), 'library')
        self.assertEqual(presets.origin(presets.load('sfx')['boom']['_source']), 'shipped')
        os.makedirs(os.path.join(self.pdir, 'presets', 'sfx'))
        with open(os.path.join(self.pdir, 'presets', 'sfx', 'lib_thud.json'), 'w') as fh:
            json.dump(dict(seconds=2.0), fh)
        presets.add_project(self.pdir)
        p = presets.load('sfx')['lib_thud']
        self.assertEqual(p['seconds'], 2.0)                     # the project wins
        self.assertEqual(p['character'], 'a thud kept in the library')   # merged over the library key by key
        self.assertEqual(presets.origin(p['_source'], self.pdir), 'project')

    def test_copy_both_ways_and_refuse_shipped(self):
        import presets
        dst, bak = presets.copy_preset('sfx', 'lib_thud', 'project', self.pdir)
        self.assertTrue(os.path.isfile(dst) and dst.startswith(self.pdir) and bak is None)
        with self.assertRaises(FileExistsError):
            presets.copy_preset('sfx', 'lib_thud', 'project', self.pdir)
        dst, bak = presets.copy_preset('sfx', 'lib_thud', 'project', self.pdir, force=True)
        self.assertTrue(bak and os.path.isfile(bak))
        os.rename(dst, os.path.join(os.path.dirname(dst), 'mine.json'))
        dst, _ = presets.copy_preset('sfx', 'mine', 'library', self.pdir)
        self.assertTrue(dst.startswith(self.lib))
        os.makedirs(os.path.join(self.pdir, 'presets', 'sfx'), exist_ok=True)
        shutil.copy(os.path.join(presets.SKILL_PRESETS, 'sfx', 'boom.json'), os.path.join(self.pdir, 'presets', 'sfx', 'boom.json'))
        with self.assertRaises(ValueError):
            presets.copy_preset('sfx', 'boom', 'library', self.pdir)

    def test_ui_save_to_library(self):
        import presetlib
        import projects
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 's.json'), 'w') as fh:
            json.dump(dict(bpm=96, tracks=[]), fh)
        pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')
        projects.REGISTRY[pid] = self.pdir
        with self.assertRaises(ValueError):                    # a shipped name is never taken by the library
            presetlib.save(pid, dict(kind='sfx', name='boom', preset={'character': 'x'}, to='library'))
        r = presetlib.save(pid, dict(kind='fx', name='lib_chain', preset=CHAIN, to='library', force=True))
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['origin'], 'library')
        self.assertTrue(os.path.isfile(os.path.join(self.lib, 'fx', 'lib_chain.json')))
        self.assertFalse(os.path.exists(os.path.join(self.pdir, 'presets', 'fx', 'lib_chain.json')))
        r = presetlib.save(pid, dict(kind='fx', name='lib_chain', preset=CHAIN, to='library', force=True))
        self.assertTrue(r.get('exists'))                       # asks before it replaces
        r = presetlib.save(pid, dict(kind='fx', name='lib_chain', preset=CHAIN, to='library', force=True, overwrite=True))
        self.assertTrue(r['ok'] and r['backup'])               # the replaced file is backed up
        items = {i['name']: i['origin'] for i in presetlib.catalog(pid)['kinds']['fx']['items']}
        self.assertEqual(items.get('lib_chain'), 'library')


if __name__ == '__main__':
    unittest.main()
