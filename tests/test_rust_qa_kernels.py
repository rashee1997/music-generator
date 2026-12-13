"""The QA and mix kernels agree with the Python paths they replace, bit for bit.

Each test runs the Rust kernel and the Python arithmetic it replaces on the same input (the Python path by turning
the extension off with `_rust_ops.HAVE_RUST = False`, which is what `MUSICGEN_NO_RUST=1` does at import). All three
replaced paths are float64 recursions in a fixed order, so the bound is equality, not a tolerance:

  ear_cascade_f64 / ear_hair_cell_f64   ear_model.EarModel._chunk (cascade, hair cell, adaptation, decimation)
  band_mean_square_f64                  quality_gate.masking_rows band levels and quality_gate._band_frames
  follow_rows_f64                       dsp._follow_rows (compressor, envelope and ducking follower)
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops  # noqa: E402

need = lambda name: unittest.skipUnless(_rust_ops.have(name), f'musicgen_dsp_rs has no {name}')  # noqa: E731


class _PythonPath:
    """Run the block with the extension switched off, as MUSICGEN_NO_RUST=1 would."""

    def __enter__(self):
        self._was = _rust_ops.HAVE_RUST
        _rust_ops.HAVE_RUST = False

    def __exit__(self, *exc):
        _rust_ops.HAVE_RUST = self._was


def _signal(seconds, sr=44100, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    x = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.05 * rng.standard_normal(len(t))
    x[len(x) // 3:len(x) // 2] *= 4.0                    # a loud stretch drives the compression and adaptation
    return x.astype(np.float32)


class EarModelKernels(unittest.TestCase):
    @need('ear_hair_cell_f64')
    def test_chunked_stream_is_identical_to_the_python_path(self):
        from ear_model.model import EarModel
        x = _signal(5.0)
        rust = EarModel(44100)
        nap_r, dep_r = rust.run(x, chunk_s=1.5)
        with _PythonPath():
            py = EarModel(44100)
            nap_p, dep_p = py.run(x, chunk_s=1.5)
        self.assertTrue(np.array_equal(nap_r, nap_p))
        self.assertTrue(np.array_equal(dep_r, dep_p))
        # the carried state is the same too, so the next chunk would start from the same place
        for name in ('last_gain', 'z_fast', 'z_slow'):
            self.assertTrue(np.array_equal(getattr(rust, name), getattr(py, name)), name)
        for name in ('z_car', 'z_ihc', 'z_aa'):
            self.assertTrue(np.array_equal(np.array(getattr(rust, name)), np.array(getattr(py, name))), name)

    @need('ear_cascade_f64')
    def test_cascade_alone_matches_lfilter(self):
        from ear_model.model import EarModel
        m = EarModel(44100)
        y = np.random.default_rng(4).standard_normal(4410)
        tap_r = m._cascade(y.copy())
        z_r = np.array(m.z_car)
        m.reset()
        with _PythonPath():
            tap_p = m._cascade(y.copy())
        self.assertEqual(tap_r.dtype, np.float32)
        self.assertTrue(np.array_equal(tap_r, tap_p))
        self.assertTrue(np.array_equal(z_r, np.array(m.z_car)))


class BandLevels(unittest.TestCase):
    @need('band_mean_square_f64')
    def test_bank_matches_sosfilt_and_numpy_mean(self):
        from scipy.signal import butter, sosfilt
        sr, win = 44100, 22050
        x = _signal(12.3, sr, seed=2)                    # a part window at the end is dropped by both
        bank = [butter(2, [lo, hi], btype='band', fs=sr, output='sos')
                for lo, hi in ((250, 350), (700, 900), (3500, 4300))]
        got = _rust_ops.band_mean_square_f64(x, bank, win)
        for k, sos in enumerate(bank):
            y = sosfilt(sos, x)
            ref = np.mean(y.reshape(-1)[:len(y) // win * win].reshape(-1, win) ** 2, axis=1)
            self.assertTrue(np.array_equal(got[k], ref), k)

    @need('band_mean_square_f64')
    def test_band_frames_is_unchanged(self):
        import quality_gate
        x = np.stack([_signal(6.0, seed=3), _signal(6.0, seed=6)], axis=1)
        quality_gate._BAND_FRAME_CACHE.clear()
        rust = quality_gate._band_frames(x, 44100)
        quality_gate._BAND_FRAME_CACHE.clear()
        with _PythonPath():
            py = quality_gate._band_frames(x, 44100)
        quality_gate._BAND_FRAME_CACHE.clear()
        self.assertTrue(np.array_equal(rust, py))

    @need('band_mean_square_f64')
    def test_shorter_than_a_window_gives_no_rows(self):
        from scipy.signal import butter
        got = _rust_ops.band_mean_square_f64(np.ones(100), [butter(2, [300, 400], btype='band', fs=44100,
                                                                    output='sos')], 22050)
        self.assertEqual(got.shape, (1, 0))


class Follower(unittest.TestCase):
    @need('follow_rows_f64')
    def test_follower_matches_the_loop_with_a_nan(self):
        import dsp
        c = np.abs(np.random.default_rng(5).standard_normal((20000, 2))).astype(np.float32)
        c[100, 0] = np.nan
        rust = dsp._follow_rows(c, 1000.0, 5.0, 120.0)
        with _PythonPath():
            py = dsp._follow_rows(c, 1000.0, 5.0, 120.0)
        self.assertEqual(rust.dtype, py.dtype)
        self.assertTrue(np.array_equal(rust, py, equal_nan=True))

    @need('follow_rows_f64')
    def test_compressor_output_is_unchanged(self):
        import dsp
        x = np.stack([_signal(3.0, seed=7), _signal(3.0, seed=8)], axis=1)
        rust = dsp.compressor(x, 44100, threshold_db=-20.0, ratio=4.0, attack_ms=5.0, release_ms=80.0)
        with _PythonPath():
            py = dsp.compressor(x, 44100, threshold_db=-20.0, ratio=4.0, attack_ms=5.0, release_ms=80.0)
        self.assertTrue(np.array_equal(rust, py))


if __name__ == '__main__':
    unittest.main()
