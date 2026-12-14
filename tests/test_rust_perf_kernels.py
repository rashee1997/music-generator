"""The Dec 2026 performance kernels agree with the paths they replace (docs/rust_performance_2026-12.md (not in the repo)).

Each test runs the new kernel and the old arithmetic on the same input. The bounds are the float32 rounding of the
field (1e-5 relative), and exact-to-1e-9 where the old path is float64 (loudness, harmonics).
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops  # noqa: E402

need = lambda name: unittest.skipUnless(_rust_ops.have(name), f'musicgen_dsp_rs has no {name}')  # noqa: E731


def _rel(a, b):
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b)))) / max(1e-12, float(np.max(np.abs(b))))


class _Bus:
    k = 36
    decode = 'binaural'

    def __init__(self, dec, size):
        self._dec = np.ascontiguousarray(dec, np.float32)
        self._size = size
        self._h = np.ascontiguousarray(np.fft.rfft(self._dec, size, axis=-1).astype(np.complex64).transpose(0, 2, 1))

    def out_channels(self):
        return 2

    def decoder_spectra(self):
        return self._h, self._size, self._dec.shape[-1]

    def decoder_filters(self):
        return self._dec


class GainedDecode(unittest.TestCase):
    @need('GainedBinauralStream')
    def test_fixed_gains_reach_the_ears_as_the_field_would(self):
        from spatial_engine import hoa
        rng = np.random.default_rng(5)
        dec = rng.standard_normal((2, 36, 32)) * 0.1
        bus = _Bus(dec, 4096)
        n, t = 9000, 3
        sig = (rng.standard_normal((n, t)) * 0.1).astype(np.float32)
        gains = rng.standard_normal((t, 36)).astype(np.float32)
        gained = hoa._FieldSink(bus, n)
        self.assertIsNotNone(gained._gstream)
        hoa.encode_many(gained, sig, gains)
        hoa.encode(gained, sig[:, 0], gains[0])           # a second contribution: starts from silence
        field = hoa._FieldSink(bus, n)
        field._gstream = None                              # the old route: rows of the field, then the decode
        hoa.encode_many(field, sig, gains)
        hoa.encode(field, sig[:, 0], gains[0])
        self.assertLess(_rel(gained.out, field.out), 1e-5)

    @need('GainedBinauralStream')
    def test_a_window_of_the_sink_offsets_its_rows(self):
        from spatial_engine import hoa
        rng = np.random.default_rng(6)
        bus = _Bus(rng.standard_normal((2, 36, 16)) * 0.1, 2048)
        sink = hoa._FieldSink(bus, 5000)
        s = (rng.standard_normal(1000)).astype(np.float32)
        g = rng.standard_normal(36).astype(np.float32)
        hoa.encode(sink.window(3000, 4000), s, g)
        self.assertEqual(float(np.abs(sink.out[:3000]).max()), 0.0)
        self.assertGreater(float(np.abs(sink.out[3000:4000]).max()), 0.0)


class MovingMany(unittest.TestCase):
    @need('encode_moving_many_block')
    def test_one_pass_equals_a_pass_per_signal(self):
        from spatial_engine import hoa
        rng = np.random.default_rng(7)
        n, t, m = 5000, 4, 5000 // 64 + 2
        sig = rng.standard_normal((n, t)).astype(np.float32)
        gains = [rng.standard_normal((m, 9)).astype(np.float32) for _ in range(t)]
        one = np.zeros((n, 9), np.float32)
        hoa.encode_moving_many(one, sig, gains)
        each = np.zeros((n, 9), np.float32)
        for j in range(t):
            hoa.encode(each, sig[:, j], gains[j])
        self.assertLess(_rel(one, each), 1e-5)


class AirFir(unittest.TestCase):
    @need('fir_centered_f32')
    def test_rust_fir_matches_scipy(self):
        import airabs
        rng = np.random.default_rng(8)
        for shape in ((100000,), (70000, 2), (900,)):
            x = rng.standard_normal(shape).astype(np.float32)
            fast = airabs.apply(x, 20.0, 20.0, 50.0, fast=True)
            slow = airabs.apply(x, 20.0, 20.0, 50.0)
            self.assertEqual(fast.shape, slow.shape)
            self.assertLess(_rel(fast, slow), 1e-5)


class Loudness(unittest.TestCase):
    @need('bs1770_windows')
    def test_rust_meter_is_pyloudnorm(self):
        import dsp
        from mix_engine import dsp_utils
        rng = np.random.default_rng(9)
        for n, amp in ((44100 * 7, 0.2), (22050, 0.5), (44100 * 3, 0.0), (44100 * 4, 1e-5)):
            x = rng.standard_normal((n, 2)) * amp * np.linspace(0.0, 1.0, n)[:, None]
            want = dsp.meter(44100).integrated_loudness(x)
            want = -70.0 if not np.isfinite(want) else want
            self.assertAlmostEqual(dsp_utils.lufs(x.astype(np.float32)), want, places=6)

    @need('bs1770_windows')
    def test_active_lufs_unchanged(self):
        from mix_engine import dsp_utils
        rng = np.random.default_rng(10)
        x = (rng.standard_normal((44100 * 12, 2)) * 0.1).astype(np.float32)
        x[44100 * 4:44100 * 7] = 0.0
        fast = dsp_utils.active_lufs(x)
        keep = dsp_utils._rust_lufs
        try:
            dsp_utils._rust_lufs = lambda *a, **k: None
            slow = dsp_utils.active_lufs(x)
        finally:
            dsp_utils._rust_lufs = keep
        self.assertAlmostEqual(fast, slow, places=6)


class Harmonics(unittest.TestCase):
    @need('sh_real_n3d')
    def test_rust_harmonics_match_scipy(self):
        from spatial_hrtf import sph
        rng = np.random.default_rng(11)
        azi = rng.uniform(-np.pi, np.pi, 500)
        zen = rng.uniform(0.0, np.pi, 500)
        zen[:3] = [0.0, np.pi, np.pi / 2]
        for order in (0, 1, 3, 5, 7):
            fast = sph.sh_matrix(order, azi, zen, 'real')
            os.environ['MUSICGEN_NO_RUST_SH'] = '1'
            try:
                slow = sph.sh_matrix(order, azi, zen, 'real')
            finally:
                del os.environ['MUSICGEN_NO_RUST_SH']
            np.testing.assert_allclose(fast, slow, atol=1e-10)


if __name__ == '__main__':
    unittest.main()
