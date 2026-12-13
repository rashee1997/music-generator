"""Track automation in the score (scripts/automation.py) and how the mix plays it.
Run: python -m unittest tests.test_automation
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import automation             # noqa: E402
import humanize as hz         # noqa: E402
import mixer                  # noqa: E402
import preflight_lint         # noqa: E402

SR = 44100


def tone(db, secs=4.0, f=440.0):
    t = np.arange(int(SR * secs)) / SR
    x = (np.sin(2 * np.pi * f * t) * np.sqrt(2) * 10 ** (db / 20)).astype(np.float32)
    return np.stack([x, x], 1)


def rms_db(x):
    return 10 * np.log10(np.mean(np.asarray(x, np.float64) ** 2) + 1e-20)


def score(auto=None, **kw):
    s = {'bpm': 120, 'ts': [4, 4], 'humanize': 'tight', 'rubato': 0.0, 'room': 'none', 'mix_preset': 'default',
         'tracks': [{'name': 'pad', 'role': 'pad', 'instrument': 'strings', 'notes': [{'t': 0, 'd': 8, 'p': 60, 'v': 80}]}],
         'plan': {'sections': [{'name': 'A', 'start_bar': 1, 'end_bar': 1}, {'name': 'B', 'start_bar': 2, 'end_bar': 2}]}}
    if auto is not None:
        s['automation'] = auto
    s.update(kw)
    return s


class Shapes(unittest.TestCase):
    def test_every_shape_runs_from_0_to_1(self):
        for kind in automation.SHAPES:
            ends = automation.shape(np.array([0.0, 1.0]), kind)
            self.assertAlmostEqual(float(ends[0]), 0.0, places=6, msg=kind)
            self.assertAlmostEqual(float(ends[1]), 1.0, places=6, msg=kind)

    def test_exp_swells_late_and_log_arrives_early(self):
        self.assertLess(float(automation.shape(0.5, 'exp')), 0.5)
        self.assertGreater(float(automation.shape(0.5, 'log')), 0.5)
        self.assertAlmostEqual(float(automation.shape(0.5, 's')), 0.5, places=6)
        self.assertEqual(float(automation.shape(0.99, 'step')), 0.0)


class Points(unittest.TestCase):
    def test_a_point_can_be_placed_by_beat_bar_or_section(self):
        s = score()
        self.assertEqual(automation.point(s, [2, -3]), (2.0, -3.0, 'linear'))
        self.assertEqual(automation.point(s, [2, -3, 's']), (2.0, -3.0, 's'))
        self.assertEqual(automation.point(s, {'bar': 3, 'v': 1}), (8.0, 1.0, 'linear'))
        self.assertEqual(automation.point(s, {'bar': 2, 'beat': 1, 'v': 1})[0], 5.0)
        self.assertEqual(automation.point(s, {'section': 'B', 'v': 0})[0], 4.0)
        self.assertEqual(automation.point(s, {'section': 'B', 'edge': 'end', 'beats': -1, 'v': 0})[0], 7.0)

    def test_the_meter_plan_moves_bars(self):
        s = score(meter_plan=[{'at_beat': 0, 'num': 3, 'den': 4}])
        self.assertEqual(automation.point(s, {'bar': 3, 'v': 0})[0], 6.0)

    def test_problems_name_what_is_wrong(self):
        bad = automation.problems(score({
            'ghost': {'gain_db': [[0, 0]]},
            'pad': {'volume': [[0, 0]], 'gain_db': [[0, 30]], 'pan': [[0, 0, 'wobble']], 'send': [[1, 1], [1, 2]]}}))
        text = ' '.join(bad)
        for want in ('ghost', 'volume', 'outside', 'wobble', 'two points on one beat'):
            self.assertIn(want, text)
        self.assertEqual(automation.problems(score({'pad': {'gain_db': [[0, -6], {'section': 'B', 'v': 0}]}})), [])
        self.assertIn('no section', ' '.join(automation.problems(score({'pad': {'gain_db': [{'section': 'Z', 'v': 0}]}}))))

    def test_fx_lanes_are_checked_against_the_effect(self):
        chain = [{'type': 'chorus'}, {'type': 'reverb'}]
        ok = automation.problems(score({'pad': {'fx.0.rate_hz': [[0, 0.5], [8, 2]]}}), lambda _t: chain)
        self.assertEqual(ok, [])
        self.assertTrue(automation.problems(score({'pad': {'fx.3.rate_hz': [[0, 1]]}}), lambda _t: chain))
        self.assertTrue(automation.problems(score({'pad': {'fx.0.mix': [[0, 1]]}}), lambda _t: chain))


class Curves(unittest.TestCase):
    def test_a_lane_holds_before_and_after_its_points(self):
        pts = [[1.0, -6.0, 'linear'], [3.0, 0.0, 'linear']]
        v = automation.curve(pts, np.array([0.0, 1.0, 2.0, 3.0, 9.0]))
        np.testing.assert_allclose(v, [-6, -6, -3, 0, 0])

    def test_a_step_jumps_on_its_sample(self):
        g = automation.sample_curve([[0.0, 0.0, 'step'], [0.5, -20.0, 'linear']], SR, SR)
        j = int(0.5 * SR)
        self.assertEqual(float(g[j - 1]), 0.0)
        self.assertAlmostEqual(float(g[j + 1]), -20.0, places=3)

    def test_a_constant_pan_lane_matches_the_static_pan(self):
        from mix_engine.dsp_utils import _pan_inplace
        x = tone(-20, 0.2)
        want = _pan_inplace(x.copy(), 0.5)
        gl, gr = automation.pan_gains([[0.0, 0.5, 'linear']], len(x), SR)
        np.testing.assert_allclose(np.stack([x[:, 0] * gl, x[:, 1] * gr], 1), want, atol=1e-6)

    def test_fx_keyframes_cover_the_effect_span(self):
        kf = automation.fx_keyframes([[1.0, 0.0, 's'], [3.0, 1.0, 'linear']], 0.0, 4.0)
        self.assertEqual(kf[0], [0.0, 0.0])
        self.assertEqual(kf[-1], [1.0, 1.0])
        self.assertTrue(all(0.0 <= f <= 1.0 for f, _v in kf))
        mid = [v for f, v in kf if 0.25 < f < 0.75]
        self.assertTrue(mid and mid == sorted(mid))

    def test_clip_envelope_fades_both_ends(self):
        g = automation.clip_envelope(1000, 1000, 0.1, 0.2, 's')
        self.assertEqual(float(g[0]), 0.0)
        self.assertAlmostEqual(float(g[-1]), 0.0, places=6)
        self.assertEqual(float(g[500]), 1.0)

    def test_the_old_page_file_converts_to_beats(self):
        block = automation.from_sidecar({'pad': {'gain_db': [[1.0, -6]], 'pan': [[0, 90]], 'junk': [[0, 1]]}}, lambda s: s * 2)
        self.assertEqual(block, {'pad': {'gain_db': [[2.0, -6.0]], 'pan': [[0.0, 1.0]]}})


class Mix(unittest.TestCase):
    def tearDown(self):
        mixer.use_mix(None)

    def _halves(self, sc):
        y = mixer.mix_stems(sc, {'pad': tone(-20)}, SR)
        tm = hz.tempo_map_for(sc, seed=sc.get('seed', 7))
        k = int(float(tm.sec(4.0)) * SR)
        return rms_db(y[int(0.3 * SR):k - int(0.1 * SR)]), rms_db(y[k + int(0.1 * SR):int(3.7 * SR)])

    def test_a_gain_lane_rides_the_mixed_level(self):
        a0, b0 = self._halves(score())
        a1, b1 = self._halves(score({'pad': {'gain_db': [[0, 0, 'step'], [4, -12]]}}))
        self.assertAlmostEqual(a1 - a0, 0.0, delta=0.5)
        self.assertAlmostEqual(b1 - b0, -12.0, delta=1.0)

    def test_a_pan_lane_moves_the_part(self):
        y = mixer.mix_stems(score({'pad': {'pan': [[0, -1, 'step'], [4, 1]]}}), {'pad': tone(-20)}, SR)
        first, last = y[int(0.3 * SR):int(1.5 * SR)], y[int(2.5 * SR):int(3.7 * SR)]
        self.assertGreater(rms_db(first[:, 0]), rms_db(first[:, 1]) + 20)
        self.assertGreater(rms_db(last[:, 1]), rms_db(last[:, 0]) + 20)

    def test_a_bad_block_stops_the_mix_with_its_reason(self):
        with self.assertRaises(ValueError) as cm:
            mixer.mix_stems(score({'pad': {'gain_db': [[0, 99]]}}), {'pad': tone(-20)}, SR)
        self.assertIn('outside', str(cm.exception))


class Preflight(unittest.TestCase):
    def lookup(self, kind, name):
        return {'spatial': {'azimuth': 30}} if name == 'placed' else {}

    def test_rows(self):
        self.assertEqual(preflight_lint.automation_rows(score(), self.lookup), [])
        rows = preflight_lint.automation_rows(score({'pad': {'gain_db': [[0, 50]]}}), self.lookup)
        self.assertEqual(rows[0][:2], ('FAIL', 'preflight.automation'))
        sc = score({'pad': {'pan': [[0, 0]], 'gain_db': [[0, 9]]}})
        sc['tracks'][0]['instrument'] = 'placed'
        levels = [r[0] for r in preflight_lint.automation_rows(sc, self.lookup)]
        self.assertEqual(levels, ['WARN', 'WARN', 'PASS'])


if __name__ == '__main__':
    unittest.main()
