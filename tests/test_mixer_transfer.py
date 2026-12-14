"""Mixer UI transfer: export a score as MIDI, inspect it, import it back as new parts; downloads stay in the project."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SRC = os.path.join(ROOT, 'projects', 'redline_apex')
if API not in sys.path:
    sys.path.insert(0, API)


@unittest.skipUnless(os.path.isdir(os.path.join(SRC, 'scores')), 'needs projects/redline_apex')
class Transfer(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('scores', 'presets', 'direction'):
            if os.path.isdir(os.path.join(SRC, d)):
                shutil.copytree(os.path.join(SRC, d), os.path.join(self.pdir, d))
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_round_trip(self):
        import projects
        import transfer
        data, name = transfer.midi_export(self.pid, 'written')
        self.assertTrue(name.endswith('.mid'))
        self.assertEqual(data[:4], b'MThd')
        info = transfer.midi_inspect(self.pid, data, name)
        self.assertTrue(info['tracks'])
        self.assertTrue(info['file'].startswith('midi/imported/'))
        row = info['tracks'][0]
        self.assertIn(row['role'], info['roles'])
        score_path, _ = projects.pick_score(self.pdir, None)
        before = len(transfer._load_json(score_path, {})['tracks'])
        res = transfer.midi_apply(self.pid, dict(file=info['file'], tracks=[dict(index=row['index'], name='imported')]))
        self.assertTrue(res['ok'], res)
        after = transfer._load_json(score_path, {})['tracks']
        self.assertEqual(len(after), before + 1)
        self.assertEqual(len(after[-1]['notes']), row['notes'])
        self.assertTrue(os.path.isdir(os.path.join(self.pdir, '.ui_backups')))

    def test_apply_only_reads_imported_files(self):
        import transfer
        with self.assertRaises(ValueError):
            transfer.midi_apply(self.pid, dict(file='../../etc/passwd', tracks=[dict(index=0)]))

    def test_download_stays_in_project(self):
        import transfer
        for rel in ('../x', 'scores/' + os.listdir(os.path.join(self.pdir, 'scores'))[0], '/etc/passwd'):
            with self.assertRaises(KeyError):
                transfer.download(self.pid, rel)

    def test_inspect_rejects_garbage(self):
        import transfer
        with self.assertRaises(ValueError):
            transfer.midi_inspect(self.pid, b'not midi', 'x.mid')


if __name__ == '__main__':
    unittest.main()
