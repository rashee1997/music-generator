# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The spatial quality pass, measured: headphone bass management, the symmetric head, field rotation.

Every test here asserts a number that the audit (references/spatial/spatial-quality-audit.md) measured, so a
change that quietly moves one of them fails here instead of in a render.
"""
import sys
import unittest
from pathlib import Path

import numpy as np

SK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SK / 'scripts'))

import mix_schema
from spatial_engine import bass_head, rotate

SR = 44100


def _rms_db(x):
    x = np.asarray(x, dtype=np.float64)
    return float(20.0 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-20))


def _band_db(x, lo, hi, sr=SR):
    from scipy.signal import butter, sosfilt
    sos = butter(2, [lo, hi], btype='band', fs=sr, output='sos')
    return _rms_db(sosfilt(sos, np.asarray(x, dtype=np.float64)))


def _tone(hz, seconds=0.5, sr=SR):
    t = np.arange(int(seconds * sr)) / sr
    return np.sin(2.0 * np.pi * hz * t).astype(np.float32)


def _noise(seconds=0.5, sr=SR, seed=3):
    return np.random.default_rng(seed).standard_normal(int(seconds * sr)).astype(np.float32)


class HeadphoneBass(unittest.TestCase):
    """bass_head: the bottom octave is one band in both ears, and nothing about the level moves."""

    def test_a_mono_programme_keeps_its_level_and_shape(self):
        # the LR4 split recombines through an allpass, so the waveform can shift in time while the magnitude is
        # flat: the level and the shape (correlation) are what must survive, not sample identity
        x = _noise()
        pair = np.stack([x, x], axis=1)
        out = bass_head.apply(pair, SR, {'enabled': True, 'crossover_hz': 120.0})
        self.assertEqual(out.shape, pair.shape)
        self.assertLess(abs(_rms_db(out) - _rms_db(pair)), 0.05)
        for lo, hi in ((40.0, 80.0), (80.0, 160.0), (500.0, 1000.0), (4000.0, 8000.0)):
            self.assertLess(abs(_band_db(out[:, 0], lo, hi) - _band_db(pair[:, 0], lo, hi)), 0.2,
                            f'the {lo:g}-{hi:g} Hz band moved')
        self.assertLess(float(np.max(np.abs(out[:, 0] - out[:, 1]))), 1e-6)

    def test_a_directional_low_band_becomes_one_band(self):
        # 60 Hz on the right ear only: a head cannot do that, and the managed pair must not either
        x = _tone(60) * 0.5
        pair = np.stack([x * 0.05, x], axis=1)
        out = bass_head.apply(pair, SR, {'enabled': True, 'crossover_hz': 120.0})
        m = bass_head.measure(out, SR, {'crossover_hz': 120.0})
        self.assertGreater(m['coherence'], 0.99)
        # the band's power is kept: the mid of a one-sided band is -6 dB, both ears carry it
        before = np.mean(np.square(pair))
        self.assertLess(abs(_rms_db(out) - _rms_db(pair)), 6.5)
        self.assertGreater(float(np.mean(np.square(out))), 0.3 * float(before))

    def test_high_frequencies_are_left_alone(self):
        x = _tone(3000, 10 ** (-20 / 20.0))
        pair = np.stack([x, x * 0.1], axis=1)
        out = bass_head.apply(pair, SR, {'enabled': True, 'crossover_hz': 120.0})
        self.assertLess(abs(_rms_db(out[:, 0]) - _rms_db(pair[:, 0])), 0.15)
        self.assertLess(abs(_rms_db(out[:, 1]) - _rms_db(pair[:, 1])), 0.15)

    def test_a_second_pass_changes_nothing_audible(self):
        x = _noise()
        pair = np.stack([x, np.roll(x, 17)], axis=1)
        once = bass_head.apply(pair, SR, {'enabled': True, 'crossover_hz': 120.0})
        twice = bass_head.apply(once, SR, {'enabled': True, 'crossover_hz': 120.0})
        self.assertLess(abs(_rms_db(twice) - _rms_db(once)), 0.05)

    def test_off_is_a_no_op_and_mono_is_ignored(self):
        x = _noise()
        pair = np.stack([x, x * 0.2], axis=1)
        same = bass_head.apply(pair, SR, {'enabled': False})
        self.assertTrue(np.array_equal(same, pair))
        mono = bass_head.apply(x[:, None], SR, None)
        self.assertTrue(np.array_equal(np.asarray(mono), x[:, None]))

    def test_data_problems(self):
        self.assertEqual(bass_head.problems({'enabled': True, 'crossover_hz': 120.0, 'gain_db': 0.0}), [])
        self.assertTrue(bass_head.problems({'crossover_hz': 500.0}))
        self.assertTrue(bass_head.problems({'bogus': 1}))
        self.assertTrue(bass_head.problems({'gain_db': 40.0}))
        self.assertTrue(bass_head.problems('nope'))


class HeadSet(unittest.TestCase):
    """The measured head: symmetry, and the numbers the audit recorded for it."""

    @classmethod
    def setUpClass(cls):
        from spatial_hrtf import binaural
        if not binaural.available():
            raise unittest.SkipTest('measured head data is not installed (python -m spatial_hrtf.data)')
        cls.B = binaural
        cls.raw = binaural._load_hrirs(SR)
        cls.sym = binaural.symmetrise(cls.raw)

    def _balance(self, hrirs, az=0.0, tol=6.0):
        azi = np.degrees(np.asarray(hrirs.azi, float))
        zen = np.degrees(np.asarray(hrirs.zen, float))
        m = (np.abs(zen - 90.0) < 8.0) & (np.abs(((azi - az + 180.0) % 360.0) - 180.0) < tol)
        idx = np.flatnonzero(m)
        self.assertTrue(len(idx), f'no measurement near az {az}')
        return float(np.median([_rms_db(hrirs.left[i]) - _rms_db(hrirs.right[i]) for i in idx]))

    def test_the_dummy_head_is_asymmetric_and_symmetrise_fixes_it(self):
        raw = self._balance(self.raw, 0.0)
        sym = self._balance(self.sym, 0.0)
        self.assertGreater(abs(raw), 1.0)            # measured: +1.56 dB
        self.assertLess(abs(sym), 0.05)
        self.assertLess(abs(self._balance(self.sym, 180.0)), 0.05)

    def test_symmetrise_keeps_the_lateral_cues(self):
        raw60 = self._balance(self.raw, 60.0)
        sym60 = self._balance(self.sym, 60.0)
        self.assertGreater(sym60, 10.0)              # measured: raw 15.6 dB, symmetrised 16.0 dB
        self.assertLess(abs(sym60 - raw60), 3.0)

    def test_the_two_ears_are_mirror_images_after_symmetrise(self):
        azi = np.degrees(np.asarray(self.sym.azi, float))
        zen = np.degrees(np.asarray(self.sym.zen, float))
        i = int(np.flatnonzero((np.abs(zen - 90.0) < 8.0)
                               & (np.abs(((azi - 40.0 + 180.0) % 360.0) - 180.0) < 6.0))[0])
        j = int(np.flatnonzero((np.abs(zen - 90.0) < 8.0)
                               & (np.abs(((azi - 320.0 + 180.0) % 360.0) - 180.0) < 6.0))[0])
        self.assertLess(abs(_rms_db(self.sym.left[i]) - _rms_db(self.sym.right[j])), 0.2)


class Rotation(unittest.TestCase):
    """rotate: the convention is measured, and a round trip is exact."""

    def test_order_detection(self):
        for n in (1, 2, 3, 5):
            self.assertEqual(rotate.order_of(np.zeros((4, (n + 1) ** 2))), n)
        with self.assertRaises(ValueError):
            rotate.order_of(np.zeros((4, 7)))

    def test_identity_passes_the_same_array(self):
        f = np.random.default_rng(0).standard_normal((16, 16)).astype(np.float32)
        self.assertIs(rotate.rotate(f), f)

    def test_round_trip(self):
        f = np.random.default_rng(1).standard_normal((64, 25)).astype(np.float32)
        once = rotate.rotate(f, 37.0, 12.0, -8.0)
        back = rotate.rotate(once, 37.0, 12.0, -8.0, inverse=True)
        den = np.linalg.norm(f) * np.linalg.norm(back)
        self.assertGreater(float(np.sum(f * back) / den), 0.99999)
        self.assertLess(abs(_rms_db(once) - _rms_db(f)), 1e-3)
        # negating the three angles is not the inverse of a combined rotation: the suite records that, too
        naive = rotate.rotate(once, -37.0, -12.0, 8.0)
        self.assertLess(float(np.sum(f * naive) / (np.linalg.norm(f) * np.linalg.norm(naive))), 0.99)

    def test_yaw_moves_to_the_right_by_the_angle(self):
        before, after, corr = rotate.self_test(order=3)
        self.assertLess(abs(before[0] - 30.0), 1.0)
        self.assertLess(abs(after[0] - 60.0), 1.0)
        self.assertGreater(corr, 0.9999)

    def test_preset_block(self):
        f = np.zeros((8, 16), np.float32)
        self.assertIs(rotate.apply(f, {'enabled': False, 'yaw_deg': 40.0}), f)
        moved = rotate.apply(f, {'enabled': True, 'yaw_deg': 0.0})
        self.assertIs(moved, f)
        self.assertEqual(rotate.cfg({'yaw_deg': 20.0})['yaw_deg'], 20.0)
        self.assertFalse(rotate.cfg(None)['enabled'])


class Schema(unittest.TestCase):
    """mix_schema: the new blocks are validated like every other one."""

    def test_defaults_carry_the_new_blocks(self):
        imm = mix_schema.DEFAULTS['immersive']
        self.assertIn('bass_head', imm)
        self.assertIn('rotation', imm)
        self.assertIn('symmetrise', imm['hrtf'])
        self.assertIn('fallback', imm['hrtf'])
        self.assertTrue(imm['bass_head']['enabled'])
        self.assertEqual(imm['bass_head']['crossover_hz'], 120.0)

    def test_a_good_block_passes(self):
        self.assertEqual(mix_schema.validate({'immersive': {
            'bass_head': {'enabled': True, 'crossover_hz': 100.0, 'gain_db': 1.5},
            'hrtf': {'symmetrise': True, 'fallback': 'refuse'},
            'rotation': {'enabled': True, 'yaw_deg': 90.0, 'pitch_deg': 0.0, 'roll_deg': 0.0}}}), [])

    def test_bad_blocks_are_named(self):
        probs = mix_schema.validate({'immersive': {
            'bass_head': {'crossover_hz': 900.0, 'nope': 1},
            'hrtf': {'fallback': 'sometimes', 'symmetrise': 1},
            'rotation': {'yaw_deg': 400.0}}})
        text = ' '.join(probs)
        self.assertIn('bass_head.crossover_hz', text)
        self.assertIn('bass_head.nope', text)
        self.assertIn('hrtf.fallback', text)
        self.assertIn('hrtf.symmetrise', text)
        self.assertIn('rotation.yaw_deg', text)


class Route(unittest.TestCase):
    """One binaural route for the whole piece, decided once."""

    def setUp(self):
        from mix_engine import placement
        self.p = placement
        placement._ROUTE_CACHE.clear()

    def test_measured_data_means_the_measured_route(self):
        from spatial_hrtf import binaural
        want = 'hrtf' if binaural.available() else 'analytic'
        self.assertEqual(self.p._binaural_route('hrtf', {}), want)

    def test_an_explicit_analytic_track_stays_analytic(self):
        self.assertEqual(self.p._binaural_route('analytic', {}), 'analytic')

    def test_missing_data_warns_once_or_refuses(self):
        real = self.p._ROUTE_CACHE
        self.p._ROUTE_CACHE.clear()
        try:
            self.p._ROUTE_CACHE = real          # keep the same object the module reads
            import spatial_hrtf.binaural as hb
            had = hb.available
            hb.available = lambda: False
            try:
                self.p._ROUTE_CACHE.clear()
                self.assertEqual(self.p._binaural_route('hrtf', {'hrtf': {'fallback': 'refuse'}}), 'refuse')
                self.p._ROUTE_CACHE.clear()
                self.assertEqual(self.p._binaural_route('hrtf', {'hrtf': {'fallback': 'analytic'}}), 'analytic')
            finally:
                hb.available = had
        finally:
            self.p._ROUTE_CACHE.clear()


def _pair(seconds=2.0, hz=300.0, sr=SR):
    x = (0.2 * _tone(hz, seconds, sr)).astype(np.float32)
    return np.stack([x, x], 1)


class BinauralMaster(unittest.TestCase):
    """master.binaural: the stereo chain's tone, glue, limiter and loudness on an ear pair, and not its width."""

    def test_width_is_refused_and_the_pair_is_unchanged(self):
        import contextlib
        import io
        from spatial_engine import master
        x = _pair()
        plain = master.binaural(x, {'master': {}}, sr=SR, mix={})
        err = io.StringIO()
        with contextlib.redirect_stdout(err):
            wide = master.binaural(x, {'master': {'width': 2.0}}, sr=SR, mix={})
        self.assertIn('mastering.width', err.getvalue())
        np.testing.assert_array_equal(plain, wide)
        self.assertTrue(master.REPORT['width_ignored'])

    def test_the_theatrical_block_reaches_the_ear_pair(self):
        from spatial_engine import master
        x = _pair()
        plain = master.binaural(x, {'master': {}}, sr=SR, mix={})
        dry = master.binaural(x, {'master': {}}, sr=SR, mix={})
        th = master.binaural(x, {'master': {}}, sr=SR, mix={'theatrical': {'enabled': True}})
        np.testing.assert_array_equal(plain, dry)
        self.assertFalse(np.array_equal(plain, th), 'theatrical was asked for and changed nothing')
        self.assertTrue(master.REPORT['theatrical'])
        self.assertEqual(th.shape[1], 2)

    def test_the_loudness_target_is_the_stereo_one(self):
        import mixer
        from spatial_engine import master
        out = master.binaural(_pair(seconds=4.0), {'master': {}}, sr=SR, mix={})
        self.assertAlmostEqual(mixer.lufs(out, SR), -16.0, delta=1.5)
        self.assertEqual(master.REPORT['method'], 'binaural_pair')


class HeadBassRow(unittest.TestCase):
    """imm.head_bass: it passes a shared low band and warns about a directional one."""

    def setUp(self):
        import mixer
        from spatial_engine import bass_head as bh
        self._saved = getattr(mixer, '_MIX', None)
        self.mixer = mixer
        self.bh = bh

    def tearDown(self):
        self.mixer.reset_context()

    def _row(self, audio, mix=None):
        import spatial_gate
        self.mixer._install(mix_schema.with_defaults(mix or {'immersive': {'enabled': True}}))
        out = []
        spatial_gate.head_bass_row({'piece_type': 'cinematic'}, audio, SR, 'binaural', out)
        self.assertEqual(len(out), 1)
        return out[0][0], out[0][2]

    def test_a_shared_bottom_octave_passes(self):
        low = self.bh._low_band(_tone(60.0, 2.0), SR, 120.0) if hasattr(self.bh, '_low_band') else None
        x = _pair(2.0, 60.0)
        level, msg = self._row(x)
        self.assertEqual(level, 'PASS')
        self.assertIn('correlate', msg)

    def test_an_inverted_low_band_warns(self):
        x = _pair(2.0, 60.0)
        x[:, 1] *= -1.0
        level, msg = self._row(x)
        self.assertEqual(level, 'WARN')
        self.assertIn('not shared', msg)

    def test_switching_bass_management_off_warns(self):
        level, msg = self._row(_pair(2.0, 60.0), {'immersive': {'enabled': True,
                                                               'bass_head': {'enabled': False}}})
        self.assertEqual(level, 'WARN')
        self.assertIn('switched off', msg)


class BinauralEndToEnd(unittest.TestCase):
    """One binaural render through render.binaural_mix: managed bass, one route, a finite pair."""

    def _score(self, **mix_extra):
        return {'bpm': 90, 'room': 'none', 'space': 'none', 'output_targets': ['binaural'], 'master': {},
                'tracks': [dict(name='lead', role='melody', instrument='flute', notes=[{'t': 0, 'd': 8, 'p': 60}]),
                           dict(name='low', role='bass', instrument='bass', notes=[{'t': 0, 'd': 8, 'p': 36}])],
                'mix': {'immersive': dict({'enabled': True}, **mix_extra)}}

    def _stems(self, seconds=2.0):
        return {'lead': (0.2 * _tone(440.0, seconds)).astype(np.float32),
                'low': (0.3 * _tone(60.0, seconds)).astype(np.float32)}

    def test_a_binaural_render_is_a_managed_pair(self):
        import contextlib
        import io
        import mixer
        from spatial_engine import master
        from spatial_engine import render as srender
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            out = srender.binaural_mix(self._score(), self._stems(), SR)
        self.assertEqual(out.shape[1], 2)
        self.assertEqual(out.dtype, np.float32)
        self.assertTrue(np.isfinite(out).all())
        self.assertEqual(master.REPORT['layout'], 'binaural')
        m = bass_head.measure(out, SR, {'crossover_hz': 120.0})
        self.assertGreaterEqual(m['coherence'], 0.98, 'a direction survived in the bottom octave')
        self.assertAlmostEqual(mixer.lufs(out, SR), -16.0, delta=2.0)

    def test_the_piece_can_switch_bass_management_off(self):
        """The piece's own preset decides: it is the one place that may overrule the shipped default."""
        import contextlib
        import io
        import mix_context
        from spatial_engine import render as srender
        score = self._score()

        def render(enabled):
            mix = mix_schema.with_defaults({'immersive': {'enabled': True,
                                                          'bass_head': {'enabled': enabled}}})
            ctx = mix_context.MixContext(mix, {}, name='test')
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return srender.binaural_mix(score, self._stems(), SR, ctx=ctx)

        on, off = render(True), render(False)
        self.assertFalse(np.array_equal(on, off), 'the switch did nothing')
        self.assertGreaterEqual(bass_head.measure(on, SR)['coherence'],
                                bass_head.measure(off, SR)['coherence'])

    def test_the_output_preset_does_not_pin_bass_management(self):
        """The format preset is the fallback, not a law: a duplicate there would override every piece."""
        import json
        preset = json.loads((SK / 'references' / 'data' / 'presets' / 'outputs' / 'binaural.json').read_text('utf-8'))
        self.assertNotIn('bass_head', preset)


if __name__ == '__main__':
    unittest.main()
