"""The development engine: each transform is exact, a plan places its steps, and the economy finds returns."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import motivic  # noqa: E402
import theory  # noqa: E402

MOTIF = [dict(t=0.0, d=1.0, p=60, v=0.7), dict(t=1.0, d=1.0, p=64, v=0.7), dict(t=2.0, d=2.0, p=67, v=0.7)]


class Transforms(unittest.TestCase):
    def test_retrograde_starts_with_the_last_note(self):
        r = motivic.retrograde(MOTIF)
        self.assertEqual([n['p'] for n in r], [67, 64, 60])
        self.assertAlmostEqual(motivic.bounds(r)[0], 0.0)

    def test_augment_and_diminish_change_the_span(self):
        self.assertAlmostEqual(motivic.bounds(motivic.augment(MOTIF, 2.0))[1], 8.0)
        self.assertAlmostEqual(motivic.bounds(motivic.diminish(MOTIF, 0.5))[1], 2.0)
        with self.assertRaises(ValueError):
            motivic.diminish(MOTIF, 1.5)

    def test_fragment_keeps_one_window(self):
        f = motivic.fragment(MOTIF, at=0.0, length=0.5)
        self.assertEqual([n['p'] for n in f], [60, 64])       # the span is 4 beats; half of it ends at beat 2

    def test_sequence_places_each_copy(self):
        s = motivic.sequence(MOTIF, copies=2, step_beats=4.0)
        self.assertEqual(len(s), 6)
        second = [n for n in s if n['t'] >= 4.0]
        self.assertEqual([n['p'] for n in second], [60, 64, 67])

    def test_invert_is_its_own_inverse(self):
        inv = motivic.invert(MOTIF)
        self.assertEqual([n['p'] for n in inv], [60, 56, 53])
        self.assertEqual([n['p'] for n in motivic.invert(inv)], [60, 64, 67])

    def test_transpose_by_degrees_stays_in_key(self):
        key = theory.Key('C', 'major')
        t = motivic.transpose(MOTIF, degrees=1, key=key)
        self.assertEqual([n['p'] for n in t], [62, 65, 69])

    def test_an_unknown_transform_is_an_error(self):
        with self.assertRaises(ValueError):
            motivic.transform(MOTIF, 'shuffle')


class Plans(unittest.TestCase):
    def test_a_plan_places_steps_after_each_other(self):
        notes, events = motivic.develop(MOTIF, steps=[dict(kind='statement'), dict(kind='augment', factor=2.0)])
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]['start_beat'], 4.0)
        self.assertAlmostEqual(motivic.bounds(notes)[1], 12.0)

    def test_a_shipped_plan_loads(self):
        steps = motivic.plan('classical_arc')
        self.assertGreaterEqual(len(steps), 4)
        self.assertIn('statement', [s['kind'] for s in steps])

    def test_transforms_are_documented(self):
        doc = motivic.load_transforms()['transforms']
        for name in ('retrograde', 'augment', 'fragment', 'sequence', 'expand', 'contract'):
            self.assertIn(name, doc)


class Economy(unittest.TestCase):
    def figure(self, bars):
        notes = []
        for i, bar in enumerate(bars):
            for j, p in enumerate(bar):
                notes.append(dict(t=i * 2.0 + j * 0.5, d=0.5, p=p, v=0.7))
        return notes

    def test_an_exact_repeat_is_flagged(self):
        notes = self.figure([[60, 62], [60, 62], [60, 62], [60, 62]])
        e = motivic.economy(notes, bar_beats=2.0, motif_bars=1.0)
        self.assertEqual(e['exact_share'], 1.0)
        self.assertTrue(any('exact copy' in f for f in e['flags']))

    def test_an_inversion_counts_as_transformed(self):
        notes = self.figure([[60, 62, 64], [60, 58, 56], [60, 62, 64], [60, 58, 56]])
        e = motivic.economy(notes, bar_beats=2.0, motif_bars=1.0)
        self.assertGreater(e['transformed_share'], 0.0)
        self.assertIn('inversion', [r['kind'] for r in e['returns']])

    def test_an_empty_figure_is_not_a_pass(self):
        e = motivic.economy([])
        self.assertTrue(e['flags'])


if __name__ == '__main__':
    unittest.main()
