"""A/B parity tests (Rust vs Python fallback) for newly ported musicgen_dsp_rs kernels:
layout_add_f64, micro_itd_f64, tap_convolve_chunk, and kl_waveguide."""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class NewRustKernelsParityTests(unittest.TestCase):
    def test_layout_add_f64_parity(self):
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('layout_add_f64'))
        rng = np.random.default_rng(11)
        sig = rng.standard_normal(4096)
        acc_rs = rng.standard_normal(5000)
        acc_py = acc_rs.copy()
        self.assertTrue(_rust_ops.layout_add_f64(acc_rs, sig, 0.375))
        acc_py[:len(sig)] += sig * 0.375
        self.assertLess(float(np.max(np.abs(acc_rs - acc_py))), 1e-12)

    def test_micro_itd_f64_parity(self):
        from mix_engine import placement
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('micro_itd_f64'))
        rng = np.random.default_rng(22)
        stereo = rng.standard_normal((4096, 2)).astype(np.float64)
        rs_out = placement.micro_itd(stereo.copy(), pan=0.6, itd_max_ms=0.24, crossover_hz=1500.0, sr=44100)

        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_out = placement.micro_itd(stereo.copy(), pan=0.6, itd_max_ms=0.24, crossover_hz=1500.0, sr=44100)
        finally:
            _rust_ops.HAVE_RUST = old_flag

        self.assertLess(float(np.max(np.abs(rs_out - py_out))), 1e-10)

    def test_tap_convolve_chunk_parity(self):
        from scipy.fft import next_fast_len
        from spatial_engine import hoa
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('tap_convolve_chunk'))

        rng = np.random.default_rng(33)
        sr = 44100
        raw = rng.standard_normal(4096).astype(np.float32) * 0.2
        taps = [
            {'delay_ms': 5.0, 'distance_m': 2.5, 'coeffs': [0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.35]},
            {'delay_ms': 12.0, 'distance_m': 5.0, 'coeffs': [0.2, 0.2, 0.22, 0.25, 0.3, 0.35, 0.4]},
            {'delay_ms': 0.0, 'distance_m': 1.0, 'coeffs': [0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.35]},
        ]
        rs_chunks = list(hoa.tap_signals(raw, taps, sr, 20.0, 50.0, physics=True))
        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_chunks = list(hoa.tap_signals(raw, taps, sr, 20.0, 50.0, physics=True))
        finally:
            _rust_ops.HAVE_RUST = old_flag

        self.assertEqual(len(rs_chunks), len(py_chunks))
        rs_sig, _ = rs_chunks[0]
        py_sig, _ = py_chunks[0]
        self.assertLess(float(np.max(np.abs(rs_sig - py_sig))), 1e-5)

    def test_kl_waveguide_parity(self):
        from spatial_hrtf import _rust_ops
        from vocal_engine import waveguide
        self.assertTrue(_rust_ops.have('kl_waveguide'))

        rng = np.random.default_rng(44)
        x = rng.standard_normal(2048)
        areas = np.linspace(1.2, 4.5, 16)
        rs_y = waveguide.kl(x, areas, r_glottis=0.85, r_lip=-0.9)
        old_flag = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_y = waveguide.kl(x, areas, r_glottis=0.85, r_lip=-0.9)
        finally:
            _rust_ops.HAVE_RUST = old_flag

        self.assertLess(float(np.max(np.abs(rs_y - py_y))), 1e-12)


if __name__ == '__main__':
    unittest.main()
