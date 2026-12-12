"""A meter plan reaches the performance layer: accents, bar lines and a track's own meter.

The engine used to accent `t % ts[0]`, so a 9/8 bar was accented at 2.0 (where a 4/4 bar's half is) and a
piece that changed meter was performed as if it had not. These tests hold the plan-aware lookup and the two
places a player leans on a bar line (anticipation, bar breath), plus the per-track meter that makes polymeter
a declared decision instead of a coincidence of note positions.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, os.path.join(HERE, '..', 'mixer-ui', 'api'))

import meter                                    # noqa: E402
from humanize_engine.form import _beat_accent   # noqa: E402

PLAN = meter.validate_plan([
    dict(at_beat=0, num=4, den=4),
    dict(at_beat=8, num=9, den=8),
    dict(at_beat=17, num=6, den=8),
])


class Position(unittest.TestCase):
    def test_a_nine_eight_bar_is_four_and_a_half_beats_grouped_three_by_three(self):
        p = meter.position(PLAN, 9.5)              # 1.5 beats into the first 9/8 bar (bar starts at beat 8)
        self.assertAlmostEqual(p['bar_len'], 4.5)
        self.assertAlmostEqual(p['pos'], 1.5)
        self.assertTrue(p['compound'])
        self.assertEqual(p['group'], 1)

    def test_the_plan_decides_where_the_bar_is(self):
        self.assertEqual(meter.position(PLAN, 7.9)['bar_start'], 4.0)     # still the 4/4 bar that began at 4
        self.assertEqual(meter.position(PLAN, 8.0)['bar_start'], 8.0)     # the 9/8 change

    def test_a_beat_past_the_last_change_uses_the_last_meter(self):
        p = meter.position(PLAN, 100.0)
        self.assertEqual((p['num'], p['den']), (6, 8))


class Accent(unittest.TestCase):
    def test_a_four_four_bar_keeps_its_old_weights(self):
        for beat, want in ((0, 1.0), (2, 0.65), (1, 0.4), (0.5, 0.15)):
            self.assertAlmostEqual(_beat_accent(beat, (4, 4)), want)

    def test_a_nine_eight_bar_accents_its_three_groups_not_a_half(self):
        self.assertAlmostEqual(_beat_accent(8.0, (4, 4), plan=PLAN), 1.0)
        self.assertAlmostEqual(_beat_accent(9.5, (4, 4), plan=PLAN), 0.7)     # group 2
        self.assertAlmostEqual(_beat_accent(11.0, (4, 4), plan=PLAN), 0.7)    # group 3
        self.assertAlmostEqual(_beat_accent(10.0, (4, 4), plan=PLAN), 0.15)   # an eighth inside a group, not a pulse
        self.assertAlmostEqual(_beat_accent(9.75, (4, 4), plan=PLAN), 0.0)    # off the eighth grid

    def test_a_six_eight_bar_is_two_groups(self):
        self.assertAlmostEqual(_beat_accent(17.0, (4, 4), plan=PLAN), 1.0)
        self.assertAlmostEqual(_beat_accent(18.5, (4, 4), plan=PLAN), 0.7)


class TrackMeter(unittest.TestCase):
    def setUp(self):
        import render_natural
        self.rn = render_natural
        self.rn._PIECE['score'] = dict(ts=[4, 4], meter_plan=[
            dict(at_beat=0, num=4, den=4), dict(at_beat=8, num=9, den=8)])

    def tearDown(self):
        self.rn._PIECE['score'] = None

    def test_a_track_with_its_own_meter_plays_its_cycle_and_no_plan(self):
        ts, plan = self.rn._meter_for_track(dict(name='violas', meter=[6, 8]), [4, 4])
        self.assertEqual(ts, (6, 8))
        self.assertIsNone(plan)                    # its own bar, not the piece's 9/8 bar

    def test_another_track_reads_the_piece_plan(self):
        ts, plan = self.rn._meter_for_track(dict(name='celli'), [4, 4])
        self.assertEqual(tuple(ts), (4, 4))
        self.assertEqual([s['num'] for s in plan], [4, 9])


class MixerGrid(unittest.TestCase):
    """The editor's ruler and bar map are the same plan the renderer performs (session._grid)."""

    def test_every_meter_change_reaches_the_ui_ruler(self):
        import session
        tm = type('TM', (), {'sec': lambda self, b: float(b) / 2.0})()      # 0.5 s per quarter beat
        sess = dict(bpm=120, tempo_points=[], markers=[], meter_plan=[
            dict(at_beat=0, num=4, den=4, beats_per_bar=4.0),
            dict(at_beat=8, num=9, den=8, beats_per_bar=4.5)])
        grid = session._grid(sess, tm, 12.0)
        self.assertEqual([(m['num'], m['den']) for m in grid['meters']], [(4, 4), (9, 8)])
        self.assertAlmostEqual(grid['meters'][1]['t'], 4.0)                 # beat 8 -> 4.0 s
        self.assertEqual((grid['bars'][2]['num'], grid['bars'][2]['den']), (9, 8))


if __name__ == '__main__':
    unittest.main()
