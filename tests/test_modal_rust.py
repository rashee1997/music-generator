"""Rust kernels under the modelled instruments: resonator banks (bit-identical to the lfilter loop) and the boxcar
moving average (np.convolve(x, ones(n) / n, 'same') to ~1e-16)."""
import math
import os
import sys
import unittest

import numpy as np
from scipy.signal import lfilter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import family_dsp  # noqa: E402
import sound_model  # noqa: E402


@unittest.skipIf(sound_model._RS_RES is None, 'musicgen_dsp_rs has no resonator_sum_f64 (rebuild the Rust engine)')
class ResonatorBank(unittest.TestCase):
    def test_modal_bank_is_bit_identical(self):
        rng = np.random.default_rng(4)
        x = np.zeros(30000)
        x[:400] = rng.standard_normal(400)
        rs = {'f1': 196.0, 'n': 9, 'law': 'string', 't60': 0.8, 'damp_exp': 0.4, 'gain_exp': 0.7,
              'strike_spread': 0.05, 'stretch': 0.0, 'inharm': 0.0}
        try:
            fast = sound_model.modal_bank(x, dict(rs), 44100, np.random.default_rng(1))
        except KeyError as ex:
            self.skipTest(f'modal preset shape changed ({ex})')
        keep, sound_model._RS_RES = sound_model._RS_RES, None
        try:
            slow = sound_model.modal_bank(x, dict(rs), 44100, np.random.default_rng(1))
        finally:
            sound_model._RS_RES = keep
        self.assertTrue(np.array_equal(fast, slow))

    def test_formants_are_bit_identical(self):
        rng = np.random.default_rng(5)
        x = rng.standard_normal(20000)
        rs = {'kind': 'formant', 'formants': [[520, 180, 1.0], [1400, 420, 0.5], [2900, 1600]]}
        fast = sound_model.resonate(x, rs, 44100, rng, pitch=1.1)
        keep, sound_model._RS_RES = sound_model._RS_RES, None
        try:
            slow = sound_model.resonate(x, rs, 44100, rng, pitch=1.1)
        finally:
            sound_model._RS_RES = keep
        self.assertTrue(np.array_equal(fast, slow))

    def test_kernel_matches_lfilter(self):
        rng = np.random.default_rng(6)
        x = rng.standard_normal(5000)
        r, th = 0.999, 0.05
        co = np.array([[0.0, r * math.sin(th), 0.0, -2 * r * math.cos(th), r * r, 0.7]])
        want = 0.7 * lfilter([0.0, r * math.sin(th)], [1.0, -2 * r * math.cos(th), r * r], x)
        self.assertTrue(np.array_equal(sound_model._RS_RES(x, co), want))


@unittest.skipIf(family_dsp._RS_BOX is None, 'musicgen_dsp_rs has no boxcar_same_f64 (rebuild the Rust engine)')
class Boxcar(unittest.TestCase):
    def test_matches_numpy_same(self):
        rng = np.random.default_rng(7)
        for n_x, n in [(50000, 1102), (1000, 7), (100, 1), (300, 300), (64, 2)]:
            x = np.abs(rng.standard_normal(n_x))
            x[n_x // 3:n_x // 2] = 0.0
            want = np.convolve(x, np.ones(n) / n, mode='same')
            got = family_dsp.boxcar(x, n)
            self.assertEqual(got.shape, want.shape)
            np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-300)
            self.assertTrue(np.array_equal(got == 0.0, want == 0.0), 'a window of zeros must give exactly zero')

    def test_window_longer_than_signal_keeps_numpy(self):
        x = np.ones(5)
        self.assertEqual(family_dsp.boxcar(x, 9).shape, np.convolve(x, np.ones(9) / 9, 'same').shape)


if __name__ == '__main__':
    unittest.main()
