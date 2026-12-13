# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""The shared spatial core (`scripts/rust_engine/spatial_core`) against the engine's own Python arithmetic.

The same crate runs in the browser preview, so these checks are what keep the preview and the render
agreeing: the SH rotation equals `sph.sh_rotation_matrix`, the partitioned convolution equals a direct one,
the field dynamics keep the field's shape, the power map finds an encoded source, and so on. Every test
skips when the extension is not built.
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops, sph  # noqa: E402

need = lambda name: unittest.skipUnless(_rust_ops.have(name), f'musicgen_dsp_rs has no {name}')  # noqa: E731
SR = 48000


def _ext():
    return _rust_ops._ext


def _noise(n, ch, seed=0):
    return np.random.default_rng(seed).standard_normal((n, ch)).astype(np.float32)


class Rotation(unittest.TestCase):
    @need('sh_rotation')
    def test_matches_the_engine_wigner_d(self):
        for order, (y, p, r) in [(1, (0.3, 0.0, 0.0)), (3, (0.7, -0.4, 1.2)), (5, (-2.1, 0.9, -0.3))]:
            got = _ext().sh_rotation(order, y, p, r)
            want = sph.sh_rotation_matrix(order, y, p, r, 'real')
            np.testing.assert_allclose(got, want, atol=1e-10)

    @need('max_re_weights')
    def test_max_re_starts_at_one_and_decreases(self):
        w = _ext().max_re_weights(5)
        self.assertEqual(w[0], 1.0)
        self.assertTrue(np.all(np.diff(w) < 0))


class Convolution(unittest.TestCase):
    @need('partitioned_convolve')
    def test_equals_direct_convolution(self):
        x = _noise(3000, 4, 1)
        h = np.random.default_rng(2).standard_normal((2, 4, 300)).astype(np.float32)
        got = _ext().partitioned_convolve(x, h, 128)
        for o in range(2):
            want = sum(np.convolve(x[:, i], h[o, i])[:3000] for i in range(4))
            np.testing.assert_allclose(got[:, o], want, atol=2e-4)


class Decorrelation(unittest.TestCase):
    @need('decorrelate')
    def test_lowers_correlation_keeps_level_and_is_seeded(self):
        x = np.repeat(_noise(SR, 1, 3), 2, axis=1)
        y = _ext().decorrelate(x, SR, 7, sections=12, duck_ratio=0.0)
        self.assertLess(abs(np.corrcoef(y[:, 0], y[:, 1])[0, 1]), 0.5)
        self.assertAlmostEqual(float(np.mean(y ** 2) / np.mean(x ** 2)), 1.0, delta=0.1)
        np.testing.assert_array_equal(y, _ext().decorrelate(x, SR, 7, sections=12, duck_ratio=0.0))
        self.assertFalse(np.array_equal(y, _ext().decorrelate(x, SR, 8, sections=12, duck_ratio=0.0)))


class FieldDynamics(unittest.TestCase):
    @need('ambi_dynamics')
    def test_unity_bands_are_transparent_in_level(self):
        x = _noise(SR, 4, 4) * 0.1
        flat = np.array([[0.0, 1.0, 6.0, 0.01, 0.1, 0.0]] * 3)
        y, gr = _ext().ambi_dynamics(x, SR, np.array([300.0, 3000.0]), flat, 4800)
        self.assertEqual(gr.shape, (10, 3))
        self.assertTrue(np.all(np.abs(gr) < 1e-6))
        for c in range(4):
            self.assertAlmostEqual(float(np.std(y[:, c]) / np.std(x[:, c])), 1.0, delta=0.02)

    @need('ambi_dynamics')
    def test_a_loud_band_is_reduced_and_the_source_stays_put(self):
        t = np.arange(SR) / SR
        s = 0.8 * np.sin(2 * np.pi * 120 * t)
        y_sh = sph.sh_matrix(1, np.array([0.8]), np.array([1.1]), 'real')[0]
        x = (s[:, None] * y_sh[None, :]).astype(np.float32)
        bands = np.array([[-30.0, 4.0, 0.0, 0.005, 0.1, 0.0], [0.0, 1.0, 0.0, 0.005, 0.1, 0.0]])
        y, gr = _ext().ambi_dynamics(x, SR, np.array([1000.0]), bands, 4800)
        self.assertLess(gr[-1, 0], -6.0)
        tail = y[SR // 2:]
        coef = tail.T @ tail[:, 0] / float(tail[:, 0] @ tail[:, 0])     # every channel / W, as encoded
        np.testing.assert_allclose(coef, y_sh / y_sh[0], atol=1e-3)


class NearField(unittest.TestCase):
    @need('dvf_shelf')
    def test_shelf_grows_as_the_source_comes_close(self):
        far = _ext().dvf_shelf(5.0, 20.0)
        near = _ext().dvf_shelf(0.25, 20.0)
        nearer = _ext().dvf_shelf(0.15, 20.0)
        self.assertLess(abs(far[0]), 0.3)
        self.assertGreater(near[0], far[0] + 2.0)
        self.assertGreater(nearer[0], near[0])
        self.assertGreater(_ext().dvf_shelf(0.25, 20.0)[0], _ext().dvf_shelf(0.25, 160.0)[0])

    @need('dvf_filter')
    def test_far_track_passes_the_signal(self):
        x = _noise(4096, 1, 5)[:, 0]
        frames = 8
        y = _ext().dvf_filter(x, SR, np.full(frames, 10.0), np.full(frames, 90.0), np.full(frames, 90.0), 512)
        np.testing.assert_allclose(y[:, 0], x, atol=0.05 * float(np.max(np.abs(x))))


def _sphere_grid(n=200):
    """A Fibonacci grid with its convex hull, the way the engine would prepare an HRTF set."""
    from scipy.spatial import ConvexHull
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    az = np.pi * (1 + 5 ** 0.5) * i
    r = np.sqrt(1 - z ** 2)
    dirs = np.stack([r * np.cos(az), r * np.sin(az), z], axis=1)
    tri = ConvexHull(dirs).simplices.astype(np.int64)
    inv = np.linalg.inv(dirs[tri].transpose(0, 2, 1)).astype(np.float32)
    return dirs.astype(np.float32), tri, inv


class DirectHrtf(unittest.TestCase):
    @need('hrtf_render')
    def test_left_source_reaches_the_left_ear_first_and_louder(self):
        dirs, tri, inv = _sphere_grid()
        taps = 32
        q = len(dirs)
        hrir = np.zeros((q, 2, taps), np.float32)
        hrir[:, 0, 0] = 1.0 + 0.5 * dirs[:, 1]          # +y is left
        hrir[:, 1, 0] = 1.0 - 0.5 * dirs[:, 1]
        delays = np.stack([12.0 - 10.0 * dirs[:, 1], 12.0 + 10.0 * dirs[:, 1]], axis=1).astype(np.float32)
        x = np.zeros(1024, np.float32)
        x[100] = 1.0
        track = np.tile(np.array([[0.0, 1.0, 0.0]], np.float32), (1024 // 256, 1))
        y = _ext().hrtf_render(x, hrir, delays, dirs, tri, inv, track, 256)
        il, ir = int(np.argmax(np.abs(y[:, 0]))), int(np.argmax(np.abs(y[:, 1])))
        self.assertLess(il, ir)
        self.assertAlmostEqual(ir - il, 20, delta=1.5)
        self.assertGreater(np.max(np.abs(y[:, 0])), 2.5 * np.max(np.abs(y[:, 1])))


class PowerMap(unittest.TestCase):
    @need('field_power_map')
    def test_finds_an_encoded_source(self):
        order = 3
        azi, zen = 2.0, 1.0
        y = sph.sh_matrix(order, np.array([azi]), np.array([zen]), 'real')[0]
        s = _noise(SR // 2, 1, 6)[:, 0]
        field = (s[:, None] * y[None, :]).astype(np.float32)
        ga, gz = np.meshgrid(np.radians(np.arange(-180, 180, 5)), np.radians(np.arange(2.5, 180, 5)))
        grid = sph.sh_matrix(order, ga.ravel(), gz.ravel(), 'real')
        maps, doa = _ext().field_power_map(field, SR, grid, np.array([250.0, 2000.0, 8000.0]), 1024, 512)
        self.assertEqual(maps.shape[1:], (2, grid.shape[0]))
        best = np.argmax(maps.mean(axis=0), axis=1)
        for b in range(2):
            self.assertLess(abs(ga.ravel()[best[b]] - azi), 0.1)
            self.assertLess(abs(gz.ravel()[best[b]] - zen), 0.1)
        np.testing.assert_allclose(doa[:, :, 0], azi, atol=1e-3)
        np.testing.assert_allclose(doa[:, :, 1], np.pi / 2 - zen, atol=1e-3)
        self.assertLess(float(doa[:, :, 2].max()), 1e-3)


if __name__ == '__main__':
    unittest.main()
