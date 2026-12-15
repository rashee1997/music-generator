"""Action lists (scripts/actions.py, docs/MIXER-UI.md "Actions"): a recorded list of the page's commands is checked,
saved, listed, loaded and deleted, and a malformed or self-running list is refused."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import actions  # noqa: E402


class Actions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.environ.get('MUSICGEN_ACTIONS_DIR')
        os.environ['MUSICGEN_ACTIONS_DIR'] = self.tmp

    def tearDown(self):
        if self.old is None:
            os.environ.pop('MUSICGEN_ACTIONS_DIR', None)
        else:
            os.environ['MUSICGEN_ACTIONS_DIR'] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_round_trip(self):
        doc = {'name': 'pad_wash', 'title': 'Wide wet pad',
               'steps': [{'name': 'track.set', 'args': {'name': 'Pad', 'send': 0.4}}, {'name': 'ui.click', 'args': {'key': '#save'}}]}
        self.assertEqual(actions.save(doc)['steps'], 2)
        self.assertEqual(actions.listing(), [{'name': 'pad_wash', 'title': 'Wide wet pad', 'steps': 2}])
        self.assertEqual(actions.load('pad_wash')['steps'][0]['args']['send'], 0.4)
        with self.assertRaises(ValueError):
            actions.save(doc)                                     # no silent overwrite
        actions.save(dict(doc, title='again'), overwrite=True)
        actions.delete('pad_wash')
        with self.assertRaises(KeyError):
            actions.load('pad_wash')

    def test_refused(self):
        self.assertTrue(actions.problems({'name': 'Bad Name', 'steps': [{'name': 'track.set'}]}))
        self.assertTrue(actions.problems({'name': 'ok_name', 'steps': []}))
        self.assertTrue(actions.problems({'name': 'ok_name', 'steps': [{'name': 'notacommand'}]}))
        self.assertTrue(actions.problems({'name': 'ok_name', 'steps': [{'name': 'track.set', 'args': [1]}]}))
        self.assertTrue(actions.problems({'name': 'loop', 'steps': [{'name': 'action.run', 'args': {'name': 'loop'}}]}))
        with self.assertRaises(ValueError):
            actions.load('../etc')


if __name__ == '__main__':
    unittest.main()
