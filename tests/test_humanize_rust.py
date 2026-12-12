# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""The humanizer's two contracts with its callers, and the Rust kernels that must not change them.

1. A track's setting beats its instrument preset, and the preset beats the score's block. Every
   render call site that used `track.get('humanize', score_cfg)` skipped the preset entirely, so a
   hundred tuned presets played the score default; these tests keep that regression from returning.
2. The FFT shaping and the Gaussian smoothing of the humanizer run in Rust when it is built. The
   white draw stays in numpy, so the two must agree to floating-point noise or a seeded score stops
   being reproducible across machines.
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'scripts'))

from humanize_engine import config as hcfg  # noqa: E402
from humanize_engine import noise as hnoise  # noqa: E402


class ResolveTrack(unittest.TestCase):
    def test_track_beats_preset_beats_score(self):
        score = dict(timing_ms=1.0, vel_sigma=1.0, rubato=0.01)
        preset = dict(timing_ms=2.0, vel_sigma=2.0)
        track = dict(timing_ms=3.0, preset='loose')
        cfg, source = hcfg.resolve_track(track, preset, score)
        self.assertEqual(source, 'track')                # the track config wins outright
        resolved = hcfg.resolve(cfg)
        self.assertEqual(resolved['timing_ms'], 3.0)     # the track's own value
        self.assertEqual(resolved['vel_sigma'], hcfg.PRESETS['loose']['vel_sigma'])   # the base it named

    def test_no_track_or_preset_is_the_old_behaviour(self):
        score = dict(timing_ms=5.0)
        self.assertEqual(hcfg.resolve_track(None, None, score)[1], 'score')
        self.assertEqual(hcfg.resolve(hcfg.resolve_track(None, None, score)[0])['timing_ms'], 5.0)

    def test_a_plain_preset_dict_uses_the_score_as_its_base(self):
        preset = dict(vel_sigma=2.0)
        cfg, source = hcfg.resolve_track(None, preset, dict(timing_ms=5.0, rubato=0.03))
        self.assertEqual(source, 'preset+score')
        resolved = hcfg.resolve(cfg)
        self.assertEqual(resolved['timing_ms'], 5.0)     # the score's base is kept
        self.assertEqual(resolved['vel_sigma'], 2.0)     # the preset's key overrides it
        self.assertEqual(resolved['rubato'], 0.03)

    def test_a_preset_that_names_its_own_base_keeps_it(self):
        preset = dict(preset='loose', vel_sigma=2.0)
        cfg, source = hcfg.resolve_track(None, preset, dict(timing_ms=5.0))
        self.assertEqual(source, 'preset')
        self.assertEqual(hcfg.resolve(cfg)['drift_ms'], hcfg.PRESETS['loose']['drift_ms'])

    def test_resolve_track_does_not_mutate_its_inputs(self):
        score = dict(timing_ms=1.0)
        preset = dict(vel_sigma=2.0)
        track = dict(timing_ms=3.0)
        hcfg.resolve_track(track, preset, score)
        self.assertEqual(score, dict(timing_ms=1.0))
        self.assertEqual(preset, dict(vel_sigma=2.0))
        self.assertEqual(track, dict(timing_ms=3.0))


class RustParity(unittest.TestCase):
    """The Rust kernels against the numpy reference on the same white draw."""

    def setUp(self):
        if not hnoise.have_rust():
            self.skipTest('musicgen_dsp_rs is not built (MUSICGEN_NO_RUST or a missing extension)')

    def test_fractal_matches_the_python_reference(self):
        rng = np.random.default_rng(4242)
        white = rng.standard_normal(1024)
        for beta, fc, hp in ((0.85, 0.0, False), (0.85, 0.01, False), (0.5, 0.02, True)):
            got = hnoise._rust_fractal(white, beta, fc, hp)
            spec = np.fft.rfft(white)
            f = np.fft.rfftfreq(len(white))
            f = np.where(f <= 0.0, 1.0 / len(white), f)
            amp = f ** (-0.5 * float(beta))
            if fc and fc > 0.0:
                lp = 1.0 / (1.0 + (f / float(fc)) ** 4)
                amp = amp * ((1.0 - lp) if hp else lp)
            want = np.fft.irfft(spec * amp, len(white))
            want = want - want.mean()
            want = want / want.std()
            np.testing.assert_allclose(got, want, atol=1e-9, rtol=0,
                                       err_msg=f'beta={beta} fc={fc} hp={hp}')

    def test_smooth_matches_the_python_reference(self):
        rng = np.random.default_rng(99)
        n, corr = 500, 4
        white = rng.standard_normal(n + corr * 6)
        k = np.exp(-0.5 * (np.arange(-3 * corr - 1, 3 * corr + 2) / max(corr, 1)) ** 2)
        kn = k / k.sum()
        got = hnoise._rust_smooth(white, kn, n, corr * 3)
        want = np.convolve(white, kn, mode='same')[corr * 3:corr * 3 + n]
        want = (want - want.mean()) / want.std()
        np.testing.assert_allclose(got, want, atol=1e-9, rtol=0)

    def test_a_bad_argument_does_not_take_a_render_down(self):
        """The kernels are an optimisation: a shape they cannot serve returns None or a
        silent run, never an exception out of the humanizer."""
        flat = hnoise._rust_smooth(np.zeros(3), np.zeros(3), 999, 0)   # a zero kernel has no shape to normalise
        self.assertEqual(len(flat), 999)
        short = hnoise._rust_fractal(np.zeros(2), 0.85, 0.0, False)
        self.assertIsNotNone(short)
        self.assertEqual(len(short), 2)


class SeededNoise(unittest.TestCase):
    def test_shared_drift_is_scaled_not_unit(self):
        g, v = hnoise.shared_drift(7, 64.0, 'natural')
        self.assertEqual(len(g), len(v))
        self.assertAlmostEqual(float(v.mean()), 0.0, places=6)
        self.assertLess(float(np.abs(v).max()), 4.0)

    def test_shared_drift_is_reproducible(self):
        a = hnoise.shared_drift(11, 32.0, 'natural')[1]
        b = hnoise.shared_drift(11, 32.0, 'natural')[1]
        np.testing.assert_array_equal(a, b)


if __name__ == '__main__':
    unittest.main()
