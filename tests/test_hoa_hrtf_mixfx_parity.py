"""A/B parity tests (Rust vs Python/Pedalboard) for full hoa_bus, hrtf, and in-house mix_fx kernels."""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class HoaHrtfMixFxParityTests(unittest.TestCase):
    def test_hoa_read_and_encode_moving_parity(self):
        from spatial_engine import hoa
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('lagrange4_pos_f64'))
        self.assertTrue(_rust_ops.have('encode_moving_block'))

        rng = np.random.default_rng(1)
        x = rng.standard_normal(4096)
        pos = np.linspace(0.5, 4094.5, 4096)
        rs_r = hoa.read(x, pos)
        old = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_r = hoa.read(x, pos)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertLess(float(np.max(np.abs(rs_r - py_r))), 1e-12)

        sig = rng.standard_normal(4096).astype(np.float32) * 0.2
        g = rng.standard_normal((128, 36)).astype(np.float32) * 0.1
        rs_e = np.zeros((4096, 36), dtype=np.float32)
        py_e = np.zeros((4096, 36), dtype=np.float32)
        hoa.encode(rs_e, sig, g)
        try:
            _rust_ops.HAVE_RUST = False
            hoa.encode(py_e, sig, g)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertLess(float(np.max(np.abs(rs_e - py_e))), 1e-6)

    def test_late_encode_chunk_parity(self):
        import compute
        from spatial_engine import hoa
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('late_encode_chunk'))

        rng = np.random.default_rng(2)
        n, t_cnt, ir_len, k = 4096, 4, 2048, 36
        send = rng.standard_normal(n).astype(np.float32) * 0.1
        irs = rng.standard_normal((t_cnt, ir_len)).astype(np.float32) * 0.05
        gains = rng.standard_normal((t_cnt, k)).astype(np.float32) * 0.2
        level = 0.25

        rs = _rust_ops.late_encode_chunk(send, irs, gains, level)
        self.assertIsNotNone(rs)
        tails = np.zeros((n, t_cnt), dtype=np.float32)
        for j in range(t_cnt):
            ir = irs[j].astype(float)
            tails[:, j] = compute.oaconv(send, ir)[:n] * (level / np.sqrt(np.sum(ir ** 2)))
        py = tails @ gains
        self.assertLess(float(np.max(np.abs(rs - py))), 1e-5)

    def test_binaural_stft_place_and_gain_parity(self):
        from spatial_hrtf import _rust_ops, binaural
        self.assertTrue(_rust_ops.have('stft_place_f64'))
        self.assertTrue(_rust_ops.have('stft_gain_f64'))

        rng = np.random.default_rng(3)
        x = rng.standard_normal(4096) * 0.2
        az = np.linspace(-40.0, 40.0, 4096)
        el = np.zeros(4096)
        rs_p = binaural._stft_place(x, az, el, order=3, sr=44100)
        old = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_p = binaural._stft_place(x, az, el, order=3, sr=44100)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertLess(float(np.max(np.abs(rs_p - py_p))), 1e-6)

        bins = binaural.DVF_BLOCK // 2 + 1
        gain_curve = np.linspace(0.5, 1.0, bins)
        rs_g = binaural.stft_gain(x, lambda _k: gain_curve)
        try:
            _rust_ops.HAVE_RUST = False
            py_g = binaural.stft_gain(x, lambda _k: gain_curve)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertLess(float(np.max(np.abs(rs_g - py_g))), 1e-6)

    def test_mix_fx_reverb_bus_and_stem_chain(self):
        from mix_engine import dsp_utils
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('reverb_bus_f32'))
        self.assertTrue(_rust_ops.have('stem_chain_f32'))

        rng = np.random.default_rng(4)
        x = rng.standard_normal((8192, 2)).astype(np.float32) * 0.15
        ir = dsp_utils.make_ir('hall', 44100, 3)
        rs_rev = _rust_ops.reverb_bus_f32(x.copy(), ir, 44100.0, 150.0, 7500.0, False, -32.0, 80.0)
        self.assertIsNotNone(rs_rev)
        self.assertEqual(rs_rev.shape, (len(x) + len(ir), 2))
        self.assertTrue(np.all(np.isfinite(rs_rev)))

        # Default dsp_utils.reverb_bus stays bit-identical to Pedalboard unless MUSICGEN_RUST_MIX=1
        def_rev = dsp_utils.reverb_bus(x.copy(), room='hall', sr=44100, gated=False)
        old = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py_rev = dsp_utils.reverb_bus(x.copy(), room='hall', sr=44100, gated=False)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertEqual(def_rev.shape, py_rev.shape)
        self.assertEqual(float(np.max(np.abs(def_rev - py_rev))), 0.0)

        # In-house stem_chain_f32 (RBJ EQ + Compressor)
        bands = [(1, 80.0, 0.0, 0.70710678), (0, 1000.0, -3.0, 1.0), (4, 8000.0, 2.0, 0.7)]
        y_eq = _rust_ops.stem_chain_f32(x, bands, 44100.0, (-20.0, 4.0, 5.0, 50.0))
        self.assertIsNotNone(y_eq)
        self.assertEqual(y_eq.shape, x.shape)
        self.assertTrue(np.all(np.isfinite(y_eq)))

    def test_non_sf2_track_cache_key_invariant_to_sfpath(self):
        import types
        import render_natural
        tm = types.SimpleNamespace(secs=np.array([0.0, 0.5, 1.0], dtype=np.float64),
                                   mood=None, key=None, chord_roots=None,
                                   asynchrony_sig=None, phase_curves=None)
        tr_sfz = {'name': 'strings', 'instrument': 'sfz:vsco2_ce:violin', 'notes': []}
        k1 = render_natural._track_cache_key(tr_sfz, 1, (4, 4), 0.5, tm, None, 44100, sfpath='a.sf2')
        k2 = render_natural._track_cache_key(tr_sfz, 1, (4, 4), 0.5, tm, None, 44100, sfpath='b.sf2')
        self.assertEqual(k1, k2)


if __name__ == '__main__':
    unittest.main()
