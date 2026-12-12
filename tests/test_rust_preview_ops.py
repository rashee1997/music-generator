"""A/B parity tests (Rust vs SciPy/Python fallback) for Design/FX preview kernels:
stereo_convolve and phaser_allpass_f64."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class PreviewRustOpsParityTests(unittest.TestCase):
    def test_stereo_convolve_parity_with_scipy(self):
        from scipy.signal import fftconvolve
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('stereo_convolve'))

        rng = np.random.default_rng(101)
        x = rng.standard_normal((4096, 2)).astype(np.float32) * 0.25
        ir = rng.standard_normal((1500, 2)).astype(np.float32) * 0.1
        rs = _rust_ops.stereo_convolve(x, ir)
        self.assertIsNotNone(rs)
        py = np.stack([fftconvolve(x[:, c], ir[:, c]) for c in range(2)], axis=1).astype(np.float32)
        self.assertEqual(rs.shape, py.shape)
        self.assertLess(float(np.max(np.abs(rs - py))), 1e-4)

    def test_phaser_allpass_f64_parity_with_lfilter(self):
        from fx_engine import genericfx
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('phaser_allpass_f64'))

        rng = np.random.default_rng(202)
        x = rng.standard_normal((4096, 2)).astype(np.float32) * 0.2
        p = {'stages': 4, 'rate_hz': 0.8, 'start_s': 0.0, 'end_s': 1.0}
        rs = genericfx.phaser(x.copy(), 44100, p, rng)
        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py = genericfx.phaser(x.copy(), 44100, p, rng)
        finally:
            _rust_ops.HAVE_RUST = old_flag
        self.assertLess(float(np.max(np.abs(rs - py))), 1e-6)

    def test_biquad_sweep_f64_parity(self):
        from fx_engine import modfx
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('biquad_sweep_f64'))

        rng = np.random.default_rng(303)
        x = rng.standard_normal((8192, 2)).astype(np.float32) * 0.2
        p = {'kind': 'lowpass', 'f_start_hz': 400.0, 'f_end_hz': 4000.0, 'q': 1.2, 'curve': 'exp', 'start_s': 0.0, 'end_s': 0.15}
        rs = modfx.filter_sweep(x.copy(), 44100, p, rng)
        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py = modfx.filter_sweep(x.copy(), 44100, p, rng)
        finally:
            _rust_ops.HAVE_RUST = old_flag
        self.assertLess(float(np.max(np.abs(rs - py))), 1e-6)

    def test_telemetry_frames_parity(self):
        import stem_telemetry
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('telemetry_frames'))

        rng = np.random.default_rng(404)
        x = rng.standard_normal((22050, 2)).astype(np.float32) * 0.25
        rs_rms, rs_bands, rs_onsets = stem_telemetry.frame_features(x, 44100)
        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_rms, py_bands, py_onsets = stem_telemetry.frame_features(x, 44100)
        finally:
            _rust_ops.HAVE_RUST = old_flag
        self.assertEqual(rs_rms, py_rms)
        self.assertEqual(rs_bands, py_bands)
        self.assertEqual(rs_onsets, py_onsets)


if __name__ == '__main__':
    unittest.main()
