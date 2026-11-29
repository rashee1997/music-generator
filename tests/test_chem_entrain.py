# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The four-stage additions to chem_model (docs/EMOTION-4-STAGE-AUDIT.md): the Weber onset edge, the beat-oscillator bank,
symbolic looming, the predictive-drive shapes, relief, the JND floor, and the surrogate-ceiling habituation flag.

Each is driven with a positive and a negative control, and the controls are the ones the audit named: a click train with a
tempo step and a stop, a flat drone under the JND, the same click at two levels, a time-reversed approach, set-up then release
against release then set-up and against a set-up with no release. A row that cannot fail is not a row.
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, HERE)

import chem_model  # noqa: E402
import chem_model.config as config  # noqa: E402
import chem_model.entrain as entrain  # noqa: E402
import chem_model.features as features  # noqa: E402
import chem_model.pools as pools  # noqa: E402
import chem_model.space as space  # noqa: E402
from ear_model import EarModel, Summariser  # noqa: E402
from test_chem_gate import BARS, BPM, SPB, HIT_S, score_for, sheet_for  # noqa: E402

SR = 22050
EDGE_RATE = 56.0


def _bursts(db, bpm=120.0, dur=20.0, sr=SR):
    x = np.zeros(int(sr * dur), np.float32)
    t = np.arange(int(0.08 * sr)) / sr
    b = (np.sin(2 * np.pi * 1000 * t) * np.exp(-t / 0.02)).astype(np.float32) * 10 ** (db / 20)
    for i in range(0, len(x) - len(b), int(sr * 60.0 / bpm)):
        x[i:i + len(b)] += b
    return x


def _clicks(segments, dur):
    """An edge-rate train: segments [(start_s, end_s, bpm)] of unit clicks, nothing elsewhere."""
    d = np.zeros(int(dur * EDGE_RATE))
    for a, b, bpm in segments:
        t = a
        while t < b:
            d[int(t * EDGE_RATE)] = 1.0
            t += 60.0 / bpm
    return d


class WeberEdge(unittest.TestCase):
    def test_the_same_click_is_the_same_size_at_any_level_the_ear_passes(self):
        peaks, counts, raw = [], [], []
        for db in (-45, -35, -25, -15):
            s = Summariser(EarModel(SR)).run(_bursts(db))
            peaks.append(float(s['onset_edge'].max()))
            counts.append(int((s['onset_edge'] > 0.2).sum()))
            raw.append(float(np.diff(s['drive']).max()))
        self.assertLess(max(peaks) / min(peaks), 1.10)                 # 0.956-0.991 measured
        self.assertEqual(len(set(counts)), 1)
        self.assertGreater(max(raw) / min(raw), 3.0)                   # the unnormalised difference moves with the level

    def test_a_slow_ripple_on_a_drone_is_not_an_onset(self):
        t = np.arange(int(SR * 30)) / SR
        for ripple_db in (0.4, 6.0):
            a = 10 ** ((-25 + ripple_db / 2 * np.sin(2 * np.pi * t / 7)) / 20)
            s = Summariser(EarModel(SR)).run((a * np.sin(2 * np.pi * 500 * t)).astype(np.float32))
            self.assertLess(float(s['onset_edge'][2 * 56:].max()), 0.02)

    def test_the_edge_is_a_reduction_of_the_one_stream(self):
        s = Summariser(EarModel(SR)).run(_bursts(-30, dur=6.0))
        self.assertEqual(float(s['edge_rate_hz']), EDGE_RATE)
        self.assertEqual(len(s['onset_edge']), len(s['drive']))


class BeatBank(unittest.TestCase):
    cfg = config.model()

    def _run(self, segments, dur):
        return entrain.analyse(_clicks(segments, dur), EDGE_RATE, 0.25, int(dur / 0.25), self.cfg)

    def test_tempo_is_the_pulse_and_not_the_band_edge(self):
        res = self._run([(0, 40, 120)], 40)
        i = int(35 / 0.25)
        self.assertAlmostEqual(float(res['tempo_hz'][i]), 2.0, delta=0.12)          # a plain maximum picked 8 Hz here
        self.assertGreater(float(res['lock'][i]), 0.5)

    def test_a_tempo_step_is_followed_within_a_few_beats_and_a_stop_is_lost(self):
        res = self._run([(0, 40, 120), (40, 80, 150)], 100)
        at = lambda t: float(res['tempo_hz'][int(t / 0.25)])
        self.assertAlmostEqual(at(39), 2.0, delta=0.12)
        followed = next(t for t in np.arange(40, 80, 0.25) if abs(at(t) - 2.5) < 0.12)
        self.assertLess(followed - 40.0, 8.0)
        self.assertTrue(np.isnan(res['tempo_hz'][int(99 / 0.25)]))                  # the pulse stopped at 80 s: no tempo, no lock
        self.assertEqual(float(res['lock'][int(99 / 0.25)]), 0.0)
        lost = entrain.pulse_loss(res, self.cfg)
        self.assertTrue(lost and 80.0 <= lost[0][0] <= 90.0, lost)          # 87 s for clicks that stop at 80 s (alpha -0.2, amp_floor 0.04)

    def test_a_flat_pad_has_no_tempo_and_no_lock(self):
        res = entrain.analyse(np.zeros(int(60 * EDGE_RATE)), EDGE_RATE, 0.25, 240, self.cfg)
        self.assertTrue(np.all(np.isnan(res['tempo_hz'])))
        self.assertEqual(float(res['lock'].max()), 0.0)
        self.assertEqual(entrain.pulse_loss(res, self.cfg), [])

    def test_a_pulse_with_no_beat_is_less_locked_than_one_with_a_beat(self):
        rng = np.random.default_rng(3)
        d = np.zeros(int(60 * EDGE_RATE))
        d[rng.choice(len(d), size=120, replace=False)] = 1.0                        # the same number of clicks, no period
        free = entrain.analyse(d, EDGE_RATE, 0.25, 240, self.cfg)
        beat = self._run([(0, 60, 120)], 60)
        self.assertLess(float(np.median(free['lock'][80:])), float(np.median(beat['lock'][80:])))

    def test_the_bank_is_deterministic(self):
        a = self._run([(0, 30, 100)], 30)
        b = self._run([(0, 30, 100)], 30)
        self.assertTrue(np.array_equal(a['lock'], b['lock']))


def _traj_score(keys):
    return dict(title='t', bpm=120.0, ts=[4, 4], tracks=[dict(
        name='mover', role='lead', preset='lead', notes=[dict(t=0.0, d=4.0, p=60, v=0.8)],
        spatial=dict(azimuth=0.0, elevation=0.0, distance=keys[0]['distance'],
                     trajectory=dict(mode='keyframes', keyframes=keys)))])


class EarToBank(unittest.TestCase):
    """The whole chain: audio -> ear model -> Weber edge -> beat-oscillator bank, on material the ear model made the edge of."""
    cfg = config.model()

    def _tempo(self, x):
        s = Summariser(EarModel(SR)).run(x)
        n = int(len(s['onset_edge']) / 14)
        return entrain.analyse(s['onset_edge'].astype(float), s['edge_rate_hz'], 0.25, n, self.cfg)

    def test_the_tempo_of_tone_bursts_is_read_at_three_tempi(self):
        for bpm in (90, 120, 150):
            res = self._tempo(_bursts(-30, bpm=bpm, dur=24.0))
            self.assertAlmostEqual(float(np.nanmedian(res['tempo_hz'])), bpm / 60.0, delta=0.1, msg=bpm)
            self.assertGreater(float(np.median(res['lock'])), 0.6)

    def test_the_tempo_survives_white_noise_that_the_edge_alone_does_not(self):
        rng = np.random.default_rng(1)
        t = np.arange(SR * 24) / SR
        x = _bursts(-25, bpm=120, dur=24.0) + (0.05 * np.sin(2 * np.pi * 220 * t)).astype(np.float32) \
            + (0.02 * rng.standard_normal(len(t))).astype(np.float32)
        res = self._tempo(x)
        self.assertAlmostEqual(float(np.nanmedian(res['tempo_hz'])), 2.0, delta=0.1)

    def test_a_steady_tone_with_no_onsets_has_no_pulse(self):
        t = np.arange(SR * 24) / SR
        res = self._tempo((0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32))
        self.assertTrue(np.all(np.isnan(res['tempo_hz'][20:])))
        self.assertEqual(float(res['lock'].max()), 0.0)


class Looming(unittest.TestCase):
    cfg = config.model()
    times = np.arange(0, 20.0, 0.25)

    def test_an_approach_scores_and_the_reverse_and_a_static_source_do_not(self):
        near = _traj_score([dict(t_s=0.0, distance=8.0), dict(t_s=20.0, distance=1.0)])
        far = _traj_score([dict(t_s=0.0, distance=1.0), dict(t_s=20.0, distance=8.0)])
        still = _traj_score([dict(t_s=0.0, distance=4.0), dict(t_s=20.0, distance=4.0)])
        a = space.looming(near, self.times, self.cfg)
        if a is None:
            self.skipTest('the mixer cannot read a spec for this track in this checkout')
        self.assertGreater(float(a.max()), 0.05)
        self.assertEqual(float(space.looming(far, self.times, self.cfg).max()), 0.0)
        self.assertEqual(float(space.looming(still, self.times, self.cfg).max()), 0.0)

    def test_a_piece_with_no_moving_source_is_unmeasured_not_zero(self):
        self.assertIsNone(space.looming(score_for('flat'), self.times, self.cfg))


class PredictiveDrive(unittest.TestCase):
    def _drive(self, S, U, shape):
        cfg = config.model()
        pd = cfg['elicitors']['predictive_drive']
        if shape == 'saddle':
            d = float(pd['gain']) * (S - float(pd['s0'])) * (float(pd['u0']) - U)
        else:
            d = 1.0 - ((S - float(pd['s_star'])) / float(pd['width'])) ** 2
        return float(np.clip(d, 0.0, 1.0))

    def test_the_saddle_is_high_on_the_two_off_diagonal_corners_and_low_on_the_diagonal(self):
        self.assertGreater(self._drive(1.0, 0.0, 'saddle'), 0.9)        # surprising in a predictable setting
        self.assertGreater(self._drive(0.0, 1.0, 'saddle'), 0.9)        # expected in an uncertain one
        self.assertEqual(self._drive(1.0, 1.0, 'saddle'), 0.0)
        self.assertEqual(self._drive(0.0, 0.0, 'saddle'), 0.0)

    def test_the_inverted_u_peaks_in_the_middle(self):
        self.assertGreater(self._drive(0.5, 0.5, 'inverted_u'), self._drive(0.0, 0.5, 'inverted_u'))
        self.assertGreater(self._drive(0.5, 0.5, 'inverted_u'), self._drive(1.0, 0.5, 'inverted_u'))

    def test_the_elicitor_is_measured_only_when_a_line_exists_and_is_not_a_linear_surprise_weight(self):
        cfg = config.model()
        self.assertEqual(cfg['weights']['DA_con']['surprise'], 0.0)
        feats = chem_model.features.build(score_for('flat'), None, sheet_for('flat'), None, cfg)
        self.assertFalse(feats['measured']['predictive_drive'])         # no melodic line: said, not zero
        self.assertEqual(float(feats['u']['predictive_drive'].max()), 0.0)


class Relief(unittest.TestCase):
    cfg = config.model()

    def test_release_after_a_set_up_beats_a_set_up_with_no_release_and_a_release_with_no_set_up(self):
        from unittest import mock
        at = HIT_S                                                  # the fixture's own hit: the arrival has a strength there
        shapes = {'release': lambda t: np.where(t < at, np.clip(t / at, 0, 1), 0.0),
                  'sustained': lambda t: np.clip(t / at, 0, 1),
                  'no_setup': lambda t: np.zeros(len(t))}
        got = {}
        for name, shape in shapes.items():
            with mock.patch.object(features, '_tension_series', lambda sc, t, spb, sh=shape: sh(np.asarray(t)) * 3.0):
                f = features.build(score_for('build'), None, sheet_for('build'), None, self.cfg, step_s=0.25)
            got[name] = float(f['u']['relief'].max())
        self.assertGreater(got['release'], got['sustained'] + 0.1)
        self.assertGreater(got['release'], got['no_setup'] + 0.1)


class JndFloor(unittest.TestCase):
    def test_a_sub_jnd_ripple_is_not_stretched_to_a_full_swing(self):
        rng = np.random.default_rng(0)
        t = np.arange(480) * 0.25
        loud = -20 + 0.1 * np.sin(2 * np.pi * t / 37) + rng.normal(0, 0.05, len(t))
        z_std = (loud - loud.mean()) / loud.std()
        z_jnd = features._zj(loud, 1.0)
        self.assertAlmostEqual(float(z_std.std()), 1.0, places=6)           # what the old normalisation did to 0.4 dB
        self.assertLess(float(np.abs(z_jnd).max()), 0.5)

    def test_a_real_swing_is_unchanged_by_the_floor(self):
        t = np.arange(480) * 0.25
        loud = -20 + 6.0 * np.sin(2 * np.pi * t / 37)
        ripple = -20 + 0.1 * np.sin(2 * np.pi * t / 37)
        swing, small = np.abs(features._zj(loud, 1.0)).max(), np.abs(features._zj(ripple, 1.0)).max()
        self.assertGreater(float(swing), 1.0)
        self.assertGreater(float(swing), 5.0 * float(small))      # a 6 dB swing is about one robust spread; a 0.2 dB one is a tenth of a JND

    def test_a_flat_drone_has_no_build(self):
        # the proxy of a drone rippling by 0.4 dB: with the percentile scaling alone it read build mean 0.35
        rng = np.random.default_rng(0)
        t = np.arange(int(120 / 0.25)) * 0.25
        loud = -20 + 0.1 * np.sin(2 * np.pi * t / 37) + rng.normal(0, 0.05, len(t))
        proxy = features._zj(loud, 1.0)
        cfg = config.model()
        b = cfg['elicitors']['build']
        fast = features._smooth(proxy, int(b['window_s'][0] / 0.25))
        climb = fast - features._rolling_min(fast, int(b['window_s'][1] / 0.25))
        lo, hi = np.percentile(climb, b['low_pct']), np.percentile(climb, b['high_pct'])
        build = np.clip((climb - lo) / max(hi - lo, b['min_span']), 0.0, 1.0)
        self.assertLess(float(build.mean()), 0.10)                      # 0.35 before the floor (measured)
        self.assertLess(float(np.mean(build > 0.5)), 0.02)


class TimeReversal(unittest.TestCase):
    cfg = config.model()

    def test_the_pools_are_not_symmetric_in_time(self):
        n = 160
        ramp = np.zeros(n)
        ramp[40:120] = np.linspace(0, 1, 80)
        fwd = pools.simulate(dict(build=ramp, proximity=ramp, tension=ramp), 0.25, self.cfg)['P']
        rev = pools.simulate(dict(build=ramp[::-1], proximity=ramp[::-1], tension=ramp[::-1]), 0.25, self.cfg)['P']
        for pool in ('DA_ant', 'CORT'):
            self.assertGreater(float(np.max(np.abs(fwd[pool] - rev[pool][::-1]))), 0.2, pool)

    def test_the_new_elicitors_are_known_to_the_pools_and_a_missing_one_is_zero(self):
        for k in ('onset_edge', 'groove_lock', 'predictive_drive', 'looming', 'relief'):
            self.assertIn(k, config.ELICITORS)
        self.assertEqual(config.problems(), [])


class RelativeDiagnostics(unittest.TestCase):
    """emotion_trace: the surrogate ceiling, channel coherence, the bank's lock and the arc shape (all inside the six flags)."""

    @staticmethod
    def _et():
        sys.path.insert(0, HERE)
        import emotion_trace as et
        import test_emotion_trace as T
        return et, T

    def test_a_loop_is_flagged_by_its_own_shuffled_self_and_a_through_composed_trace_is_not(self):
        et, T = self._et()
        t4 = np.arange(240) * 0.25
        loop = T.stub()
        loop['chem']['proxy'] = np.sin(2 * np.pi * t4 / 10.0).tolist()
        f = T.flag(et.analyse(loop), 'habituation')
        self.assertEqual(f['status'], 'FLAG', f['detail'])
        self.assertIn('own shuffled self', f['detail'])
        free = T.stub()
        free['chem']['proxy'] = np.cumsum(np.random.default_rng(5).standard_normal(240)).tolist()
        self.assertEqual(T.flag(et.analyse(free), 'habituation')['status'], 'ok')

    def test_the_ceiling_never_drops_below_the_floor_or_rises_above_the_cap(self):
        et, T = self._et()
        hb = et.config()['habituation']
        self.assertLess(hb['min_autocorr'], hb['max_autocorr'])
        tr = T.stub()
        f = T.flag(et.analyse(tr), 'habituation')
        import re
        c = float(re.search(r'ceiling ([0-9.]+)', f['detail']).group(1))
        self.assertGreaterEqual(c, hb['min_autocorr'] - 1e-9)
        self.assertLessEqual(c, hb['max_autocorr'] + 1e-9)

    def test_a_spike_in_one_channel_is_not_a_change_that_several_channels_see(self):
        et, T = self._et()
        lone = T.stub()
        lone['chem']['onset_edge'] = [0.0] * 240
        lone['chem']['groove_lock'] = [0.5] * 240
        lone['ear'] = dict(frame_s=1.0, roughness=[0.1] * 60)
        lone['loudness']['momentary_lufs'] = [-25.0] * 600
        res = et.analyse(lone)
        h = res['hits'][0]
        self.assertEqual(h['channels'], 5)
        self.assertEqual(h['rising'], ['proxy'])
        self.assertIn('single channel', T.flag(res, 'hit_response')['detail'])
        many = T.stub()
        many['chem']['onset_edge'] = np.where(np.arange(240) * 0.25 < 30, 0.0, 0.9).tolist()
        many['chem']['groove_lock'] = np.where(np.arange(240) * 0.25 < 30, 0.2, 0.9).tolist()
        res2 = et.analyse(many)
        self.assertGreaterEqual(len(res2['hits'][0]['rising']), 3)

    def test_the_bank_lock_names_the_section_that_loses_its_pulse(self):
        et, T = self._et()
        tr = T.stub()
        tr['source']['focus'] = 'groove'
        lock = np.where(np.arange(240) * 0.25 < 45, 0.9, 0.05)               # sections a-c locked, d not
        tr['chem']['groove_lock'] = lock.tolist()
        g = T.flag(et.analyse(tr), 'groove_lock')
        self.assertEqual(g['status'], 'FLAG')
        self.assertIn('d (', g['detail'])
        tr['chem']['groove_lock'] = [0.9] * 240
        self.assertEqual(T.flag(et.analyse(tr), 'groove_lock')['status'], 'ok')

    def test_shuffled_sections_follow_the_asked_arc_worse_than_the_ordered_piece(self):
        et, T = self._et()
        arc = T.arc_for('abcd', [0.5, 0.6, 0.7, 0.6], [-0.25, -0.1, 0.55, 0.75])
        ordered = et.analyse(T.stub(), arc=arc)
        self.assertIsNotNone(ordered['arc_shape'])
        self.assertGreater(ordered['arc_shape']['r'], ordered['arc_shape']['median_perm'])
        self.assertEqual(T.flag(ordered, 'section_emotion')['status'], 'ok')
        shuffled = T.arc_for('abcd', [0.5, 0.6, 0.7, 0.6], [0.75, -0.1, 0.55, -0.25])
        bad = et.analyse(T.stub(), arc=shuffled)
        self.assertLess(bad['arc_shape']['r'], ordered['arc_shape']['r'])
        self.assertIn('no better than the median', T.flag(bad, 'section_emotion')['detail'])

    def test_the_analysis_with_the_new_diagnostics_is_deterministic(self):
        et, T = self._et()
        arc = T.arc_for('abcd', [0.5, 0.6, 0.7, 0.6], [-0.25, -0.1, 0.55, 0.75])
        self.assertEqual(repr(et.analyse(T.stub(), arc=arc)), repr(et.analyse(T.stub(), arc=arc)))


if __name__ == '__main__':
    unittest.main()
