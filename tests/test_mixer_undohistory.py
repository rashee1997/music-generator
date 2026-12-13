"""The mixer page's undo history kept with the project (mixer-ui/api/undohistory.py)."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'mixer-ui', 'api'))
import undohistory  # noqa: E402


class UndoHistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pdir = self.tmp.name
        self.patch = mock.patch.object(undohistory, 'project_dir', lambda pid: self.pdir)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def path(self):
        return os.path.join(self.pdir, '.ui_history', 'undo.json')

    def test_nothing_kept(self):
        self.assertEqual(undohistory.load('p'), {'found': False})

    def test_round_trip(self):
        body = dict(base='v1', score='a.json', current='{"e":{}}', past=['{"e":1}', '{"e":2}'], future=['{"e":3}'],
                    past_meta=[dict(label='one', at=1), dict(label='two', at=2)], future_meta=[dict(label='three', at=3)], dirty=True)
        r = undohistory.save('p', body)
        self.assertEqual((r['steps'], r['redo']), (2, 1))
        got = undohistory.load('p')
        self.assertTrue(got['found'])
        self.assertEqual(got['base'], 'v1')
        self.assertEqual(got['past'], body['past'])
        self.assertEqual([m['label'] for m in got['past_meta']], ['one', 'two'])
        self.assertEqual(got['future_meta'][0]['label'], 'three')

    def test_metas_padded_to_steps(self):
        undohistory.save('p', dict(base='v', past=['a', 'b', 'c'], past_meta=[dict(label='only')], dirty=False))
        got = undohistory.load('p')
        self.assertEqual([m['label'] for m in got['past_meta']], ['edit', 'edit', 'only'])

    def test_removed_when_empty(self):
        undohistory.save('p', dict(base='v', past=['a'], dirty=False))
        self.assertTrue(os.path.isfile(self.path()))
        r = undohistory.save('p', dict(base='v', past=[], future=[], dirty=False))
        self.assertTrue(r['removed'])
        self.assertFalse(os.path.exists(os.path.dirname(self.path())))

    def test_unsaved_edits_kept_without_steps(self):
        undohistory.save('p', dict(base='v', current='{"e":{"x":1}}', past=[], dirty=True))
        self.assertEqual(undohistory.load('p')['current'], '{"e":{"x":1}}')

    def test_oldest_steps_trimmed(self):
        big = 'x' * 1000
        with mock.patch.object(undohistory, 'MAX_BYTES', 5000):
            r = undohistory.save('p', dict(base='v', past=[big] * 10, past_meta=[dict(label=str(i)) for i in range(10)], dirty=True))
        got = undohistory.load('p')
        self.assertLess(len(got['past']), 10)
        self.assertEqual(len(got['past']), len(got['past_meta']))
        self.assertEqual(got['past_meta'][-1]['label'], '9')
        self.assertEqual(r['steps'], len(got['past']))

    def test_step_cap_and_checks(self):
        undohistory.save('p', dict(base='v', past=['s'] * 250, dirty=False))
        self.assertEqual(len(undohistory.load('p')['past']), undohistory.MAX_STEPS)
        with self.assertRaises(ValueError):
            undohistory.save('p', dict(past=[1, 2]))
        with self.assertRaises(ValueError):
            undohistory.save('p', dict(past=['a'], current={'e': 1}))

    def test_unreadable_file(self):
        os.makedirs(os.path.dirname(self.path()))
        with open(self.path(), 'w') as fh:
            fh.write('{not json')
        got = undohistory.load('p')
        self.assertFalse(got['found'])
        self.assertIn('problem', got)
        json.dumps(got)


if __name__ == '__main__':
    unittest.main()
