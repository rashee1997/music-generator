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


class Decision(unittest.TestCase):
    """4/4 has to be a recorded choice; any other bar needs a reason too."""
    SCORE = dict(ts=[4, 4], tracks=[])

    def _sheet(self, plan='4/4', why='the pulse is the subject: a four-on-the-floor club cue', considered=None):
        blk = dict(plan=plan, why=why)
        if considered is not None:
            blk['considered'] = considered
        return dict(meter=blk)

    def test_the_template_placeholder_is_not_a_decision(self):
        self.assertTrue(meter.decision_problems(self._sheet(why='TODO: which bars')))
        self.assertTrue(meter.decision_problems({}))

    def test_a_flat_4_4_needs_two_bars_it_weighed_and_why_each_lost(self):
        lost = [dict(meter='7/8', rejected_because='a limp would fight the kick drum the brief asks for'),
                dict(meter='6/8', rejected_because='the compound swing softens the four-to-the-floor')]
        self.assertTrue(meter.decision_problems(self._sheet(considered=[])))
        self.assertTrue(meter.decision_problems(self._sheet(considered=[dict(meter='7/8', rejected_because='no')])))
        self.assertEqual(meter.decision_problems(self._sheet(considered=lost)), [])
        self.assertTrue(any('no recorded decision' in f for f in meter.report(self.SCORE, self._sheet(considered=[]))['flags']))
        self.assertEqual(meter.report(self.SCORE, self._sheet(considered=lost))['flags'], [])

    def test_another_bar_needs_only_a_reason(self):
        score = dict(ts=[7, 8], tracks=[])
        self.assertEqual(meter.report(score, self._sheet(plan='7/8', why='a 2+2+3 limp that never lets the chase settle'))['flags'], [])
        self.assertTrue(meter.report(score, self._sheet(plan='7/8', why='TODO'))['flags'])
        self.assertEqual(meter.report(score)['flags'], [])          # no sheet to judge: nothing to say about a chosen bar


class Suggest(unittest.TestCase):
    def test_a_chase_is_not_offered_4_4(self):
        r = meter.suggest('a tense chase through a hostile place, a limping pursuit')
        meters = {c['meter'] for c in r['candidates']}
        self.assertTrue({'7/8', '5/4'} <= meters)
        self.assertNotIn('4/4', meters)
        self.assertFalse(r['pulse_is_subject'])

    def test_a_club_track_may_keep_4_4_and_says_so(self):
        r = meter.suggest('four on the floor club track')
        self.assertTrue(r['pulse_is_subject'])
        self.assertIn('4/4', {c['meter'] for c in r['candidates']})

    def test_an_unknown_brief_still_gets_three_other_bars(self):
        r = meter.suggest('a quiet moment')
        self.assertGreaterEqual(len({c['meter'] for c in r['candidates']}), 3)
        self.assertNotIn('4/4', {c['meter'] for c in r['candidates']})

    def test_every_idiom_names_its_source_and_a_status(self):
        for i in meter.idioms()['idioms'] + meter.idioms()['ladder']:
            self.assertTrue(i.get('source'), i)
            self.assertIn(i.get('status'), ('cited', 'starting value'), i)


if __name__ == '__main__':
    unittest.main()
