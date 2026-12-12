"""Stage 1 regression: _doppler and hoa.read use 4-point Lagrange interpolation
(no CubicSpline), and MIX_CACHE_VERSION is 3 after the intentional math change.
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import binaural  # noqa: E402
from spatial_hrtf.binaural_jit import lagrange4  # noqa: E402
from spatial_engine import hoa  # noqa: E402
from mix_engine import chains  # noqa: E402

SR = 44100


def _ref_lagrange(x, pos):
    """Independent scalar reference of the 4-point Lagrange read at absolute positions."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    out = np.empty(len(pos))
    for k, p in enumerate(pos):
        p = float(np.clip(p, 0.0, n - 1.0))
        i0 = min(max(int(np.floor(p)), 1), n - 3)
        t = p - i0
        v0, v1, v2, v3 = x[i0 - 1], x[i0], x[i0 + 1], x[i0 + 2]
        out[k] = (-t * (t - 1.0) * (t - 2.0) / 6.0 * v0 + (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0 * v1
                  - (t + 1.0) * t * (t - 2.0) / 2.0 * v2 + (t + 1.0) * t * (t - 1.0) / 6.0 * v3)
    return out


class TestDopplerLagrange(unittest.TestCase):
    def test_cache_version_is_3(self):
        self.assertEqual(chains.MIX_CACHE_VERSION, 3)

    def test_doppler_matches_lagrange4_kernel(self):
        rng = np.random.default_rng(7)
        x = rng.standard_normal(4096)
        d = np.linspace(4.0, 1.0, 4096)
        got = binaural._doppler(x, d, SR)
        delay = (d - d.min()) / binaural.SPEED_OF_SOUND * SR
        want = np.empty(4096)
        lagrange4(np.ascontiguousarray(x), np.ascontiguousarray(delay), want)
        self.assertEqual(got.shape, (4096,))
        self.assertLess(float(np.max(np.abs(got - want))), 1e-12)

    def test_doppler_still_source_is_identity(self):
        x = np.sin(2 * np.pi * 440 * np.arange(8192) / SR)
        d = np.full(8192, 2.5)
        got = binaural._doppler(x, d, SR)
        self.assertLess(float(np.max(np.abs(got - x))), 1e-9)

    def test_doppler_receding_shifts_pitch_down(self):
        n, f0 = 44100, 440.0
        x = np.sin(2 * np.pi * f0 * np.arange(n) / SR)
        # non-linear receding path: the delay slope (and so the pitch drop) grows over the move. A *linear* ramp
        # gives a constant offset, not a sweep, which is why it cannot prove anything here.
        d = 1.0 + 24.0 * (np.arange(n) / n) ** 2
        y = binaural._doppler(x, d, SR)

        def est_freq(sig, a, b):
            seg = sig[a:b]
            crossings = int(np.sum(seg[:-1] * seg[1:] < 0))
            return crossings * SR / (2.0 * (b - a))

        self.assertLess(est_freq(y, n - 16384, n), est_freq(y, 0, 16384) - 5.0)

    def test_doppler_short_input_safe(self):
        x = np.array([0.1, 0.2])
        d = np.array([1.0, 2.0])
        self.assertTrue(np.allclose(binaural._doppler(x, d, SR), x))

    def test_hoa_read_matches_reference_and_edges_exact(self):
        rng = np.random.default_rng(3)
        x = rng.standard_normal(1000)
        pos = np.concatenate([[0.0, 1.0, 500.0, 998.0, 999.0], rng.uniform(0, 999, 200)])
        got = hoa.read(x, pos)
        want = _ref_lagrange(x, pos)
        self.assertLess(float(np.max(np.abs(got - want))), 1e-12)
        for p in (0.0, 1.0, 500.0, 998.0, 999.0):
            self.assertAlmostEqual(float(hoa.read(x, np.array([p]))[0]), float(x[int(p)]), places=12)

    def test_hoa_read_no_spline_import(self):
        import inspect
        self.assertNotIn('CubicSpline(', inspect.getsource(hoa.read))
        self.assertNotIn('CubicSpline(', inspect.getsource(binaural._doppler))


if __name__ == '__main__':
    unittest.main()
