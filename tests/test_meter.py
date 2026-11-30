"""Meter plans: changed time signatures are validated, mapped to bars, and reported against the sheet."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import meter  # noqa: E402


class Plan(unittest.TestCase):
    def test_a_plan_must_start_at_zero(self):
        with self.assertRaises(ValueError):
            meter.validate_plan([dict(at_beat=4, num=4, den=4)])

    def test_beats_must_increase(self):
        with self.assertRaises(ValueError):
            meter.validate_plan([dict(at_beat=0, num=4, den=4), dict(at_beat=8, num=3, den=4),
                                 dict(at_beat=8, num=4, den=4)])

    def test_only_playable_denominators(self):
        with self.assertRaises(ValueError):
            meter.validate_plan([dict(at_beat=0, num=3, den=3)])

    def test_seven_eight_is_three_and_a_half_beats(self):
        self.assertAlmostEqual(meter.beats_per_bar(7, 8), 3.5)
        self.assertAlmostEqual(meter.beats_per_bar(6, 8), 3.0)


class Bars(unittest.TestCase):
    SCORE = dict(ts=[4, 4], meter_plan=[dict(at_beat=0, num=4, den=4), dict(at_beat=8, num=7, den=8)])

    def test_the_map_changes_meter_at_the_beat(self):
        bars = meter.bar_map(self.SCORE, total_beats=12)
        self.assertEqual(len(bars), 4)
        self.assertEqual(bars[2]['start_beat'], 8)
        self.assertAlmostEqual(bars[2]['beats'], 3.5)
        self.assertAlmostEqual(bars[-1]['end_beat'], 12)

    def test_bar_at_finds_the_changed_bar(self):
        self.assertEqual(meter.bar_at(self.SCORE, 9, total_beats=12)['index'], 2)

    def test_a_score_without_a_plan_is_one_meter(self):
        bars = meter.bar_map(dict(ts=[3, 4], tracks=[]), total_beats=6)
        self.assertEqual(len(bars), 2)
        self.assertEqual(bars[0]['num'], 3)


class Arithmetic(unittest.TestCase):
    def test_metric_modulation(self):
        self.assertAlmostEqual(meter.metric_modulation(120, (3, 2)), 180.0)

    def test_tuplets(self):
        self.assertAlmostEqual(meter.tuplet(1.0, 3, 2), 2.0 / 3.0)


class Report(unittest.TestCase):
    def test_a_single_meter_is_stated_as_a_choice(self):
        r = meter.report(dict(ts=[4, 4], tracks=[]))
        self.assertTrue(any('one meter' in f for f in r['flags']))

    def test_a_section_off_the_bar_line_is_flagged(self):
        score = dict(ts=[4, 4], tracks=[], sections=[dict(name='A', bars=[1, 4])])
        sheet = dict(sections=[dict(name='A', start_s=0.0, end_s=8.0),
                               dict(name='B', start_s=9.0, end_s=12.0)])   # 9 s at 120 bpm = beat 18, not a bar
        r = meter.report(score, sheet)
        self.assertTrue(any('not a bar line' in f for f in r['flags']))


if __name__ == '__main__':
    unittest.main()
