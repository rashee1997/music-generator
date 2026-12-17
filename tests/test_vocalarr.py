"""The vocal arranger (mixer-ui/api/vocalarr.py): words become syllables the engine sings, a harmony moves along the
key, and the check names every field it refuses."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (os.path.join(ROOT, 'mixer-ui', 'api'), os.path.join(ROOT, 'scripts')):
    if p not in sys.path:
        sys.path.insert(0, p)

import vocalarr as V  # noqa: E402


class Words(unittest.TestCase):
    def test_every_proposal_is_singable(self):
        for w in ('grace', 'light', 'my', 'shine', 'the', 'strong', 'queen', 'eye', 'how', 'river', 'x', "don't"):
            self.assertIsNone(V.syl_problem(V.sung_as(w)), w)
        self.assertEqual(V.sung_as('light'), 'lait')
        self.assertEqual(V.sung_as('grace'), 'geis')

    def test_split_and_fit(self):
        self.assertEqual(V.split_lyrics('a-maz-ing grace _ river'), ['a', 'maz', 'ing', 'grace', '_', 'ri', 'ver'])
        r = V.lyrics({'text': 'hap-py _', 'notes': [[0, 1, 60, 0.7], [1, 1, 62, 0.7], [2, 1, 64, 0.7], [3, 1, 65, 0.7]]})
        x = [n[4] if len(n) > 4 else None for n in r['notes']]
        self.assertEqual(x[1], {'lyric': 'py', 'syl': 'pi'})
        self.assertEqual(x[2]['lyric'], '_')
        self.assertIsNone(x[3])
        self.assertEqual(r['silent_notes'], 1)


class Harmony(unittest.TestCase):
    def test_third_below_in_a_minor_and_range(self):
        notes = [[0, 1, 69, 0.7], [1, 1, 71, 0.7], [2, 1, 72, 0.7]]
        out = V.harmonize({'notes': notes, 'interval': 'third_below', 'key': {'tonic': 'A', 'scale': 'minor'}})['notes']
        self.assertEqual([n[2] for n in out], [65, 67, 69])
        out = V.harmonize({'notes': notes, 'interval': 'octave_below', 'key': {'tonic': 'A', 'scale': 'minor'}, 'range': [60, 84]})['notes']
        self.assertTrue(all(60 <= n[2] <= 84 for n in out))


class Check(unittest.TestCase):
    def test_example_passes_and_bad_fields_are_named(self):
        self.assertEqual(V.problems(V.example()), [])
        bad = V.problems({'bpm': 999, 'singers': [{'name': 'singer2', 'voice': 'x', 'pan': 3, 'notes': [[0, 1, 60, 0.5, {'syl': 'qq', 'zz': 1}]]}]})
        for frag in ('bpm', 'singer2', 'pan', 'syl', '"zz"'):
            self.assertTrue(any(frag in p for p in bad), frag)


if __name__ == '__main__':
    unittest.main()
