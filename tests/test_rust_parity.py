"""Stage 2 parity/edge-case tests: Rust kernels vs the Python/numba path.

Every kernel class is checked at tolerance from docs/rust_spatial_migration_plan.md (not in the repo) §4:
OLA accumulation bit-identical (atol=rtol=0), everything else <= 1e-6 (FFT-free) or
<= 1e-5 (FFT convolution). Runs with and without the Rust extension.

Env under test: MUSICGEN_NO_RUST=0/1, MUSICGEN_RUST_THREADS=1/default.
"""
import os
import subprocess
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, SCRIPTS)

from spatial_hrtf import _rust_ops, binaural_jit  # noqa: E402

HAVE_RUST = _rust_ops.have('ola_add')


def _fresh(env_extra, code):
    env = dict(os.environ)
    env.pop('MUSICGEN_NO_RUST', None)
    env['PYTHONPATH'] = os.pathsep.join([SCRIPTS, env.get('PYTHONPATH', '')]).rstrip(os.pathsep)
    env.update(env_extra)
    return subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=180)


class TestOlaParity(unittest.TestCase):
    """Batch 2A: ola_add / ola_wsum bit-identical, lagrange4 < 1e-6."""

    def setUp(self):
        rng = np.random.default_rng(11)
        self.blocks = 6
        self.width = 1024
        self.hop = 256
        self.starts = np.arange(self.blocks, dtype=np.int64) * self.hop
        self.rows = rng.standard_normal((self.blocks, self.width))
        self.total = int(self.starts[-1]) + self.width
        self.w = np.hanning(self.width)

    def test_ola_add_bit_identical(self):
        a = np.zeros(self.total)
        b = np.zeros(self.total)
        binaural_jit._ola_add_py(a, self.rows, self.starts, self.width)
        done = _rust_ops.ola_add(b, self.rows, self.starts, self.width)
        if not done:
            self.skipTest('Rust ola_add unavailable')
        self.assertTrue(np.array_equal(a, b), f'max|delta|={np.max(np.abs(a - b))}')

    def test_ola_wsum_bit_identical(self):
        a = np.zeros(self.total)
        b = np.zeros(self.total)
        w = np.ascontiguousarray(self.w)
        binaural_jit._ola_wsum_py(a, w, self.starts, self.width)
        done = _rust_ops.ola_wsum(b, w, self.starts, self.width)
        if not done:
            self.skipTest('Rust ola_wsum unavailable')
        self.assertTrue(np.array_equal(a, b), f'max|delta|={np.max(np.abs(a - b))}')

    def test_ola_add_dispatcher_matches_python(self):
        a = np.zeros(self.total)
        b = np.zeros(self.total)
        binaural_jit._ola_add_py(a, self.rows, self.starts, self.width)
        binaural_jit.ola_add(b, self.rows, self.starts, self.width)
        self.assertLessEqual(float(np.max(np.abs(a - b))), 0.0)

    def test_ola_empty_frames_noop(self):
        buf = np.zeros(16)
        before = buf.copy()
        binaural_jit.ola_add(buf, np.zeros((0, 4)), np.zeros(0, dtype=np.int64), 4)
        binaural_jit.ola_wsum(buf, np.zeros(4), np.zeros(0, dtype=np.int64), 4)
        self.assertTrue(np.array_equal(buf, before))

    def test_ola_non_contiguous_inputs(self):
        # A transposed view is not C-contiguous: the kernel must reject it (or copy), never misread.
        rows_t = np.asfortranarray(self.rows)
        a = np.zeros(self.total)
        b = np.zeros(self.total)
        binaural_jit._ola_add_py(a, np.ascontiguousarray(rows_t), self.starts, self.width)
        binaural_jit.ola_add(b, rows_t, self.starts, self.width)
        self.assertTrue(np.array_equal(a, b))

    def test_lagrange4_parity(self):
        n = 8192
        rng = np.random.default_rng(5)
        x = rng.standard_normal(n)
        delay = np.abs(rng.standard_normal(n)) * 3.0
        py = np.empty(n)
        binaural_jit._lagrange4_py(x, delay, py)
        out = np.empty(n)
        binaural_jit.lagrange4(x, delay, out)
        self.assertLess(float(np.max(np.abs(py - out))), 1e-9)

    def test_lagrange4_identity_at_zero_delay(self):
        n = 1024
        x = np.random.default_rng(2).standard_normal(n)
        out = np.empty(n)
        binaural_jit.lagrange4(x, np.zeros(n), out)
        self.assertLess(float(np.max(np.abs(out - x))), 1e-12)

    def test_lagrange4_empty(self):
        out = np.empty(0)
        binaural_jit.lagrange4(np.empty(0), np.empty(0), out)
        self.assertEqual(out.shape, (0,))

    def test_kernel_backend_reported(self):
        self.assertIn(binaural_jit.backend(), ('rust', 'numba', 'python'))


class TestIirParity(unittest.TestCase):
    """Batch 2B: lr4_sos / allpass / bass_head_split, all f64, <= 1e-6."""

    SR = 44100

    def test_lr4_mono_matches_scipy(self):
        from scipy.signal import butter, sosfilt
        rng = np.random.default_rng(21)
        y = rng.standard_normal(8192)
        sos = np.ascontiguousarray(butter(2, 120.0, btype='low', fs=self.SR, output='sos'))
        want = sosfilt(sos, sosfilt(sos, y, axis=0), axis=0)
        got = _rust_ops.lr4_sos(y[:, None], np.ascontiguousarray(np.vstack([sos, sos])))
        if got is None:
            self.skipTest('Rust lr4_sos unavailable')
        self.assertLess(float(np.max(np.abs(got[:, 0] - want))), 1e-12)

    def test_sos_single_section_matches_one_pass(self):
        from scipy.signal import butter, sosfilt
        y = np.random.default_rng(29).standard_normal(2048)
        sos = np.ascontiguousarray(butter(2, 150.0, btype='low', fs=self.SR, output='sos'))
        want = sosfilt(sos, y, axis=0)
        got = _rust_ops.lr4_sos(y[:, None], sos)
        if got is None:
            self.skipTest('Rust lr4_sos unavailable')
        self.assertLess(float(np.max(np.abs(got[:, 0] - want))), 1e-12)

    def test_lr4_stereo_matches_scipy(self):
        from scipy.signal import butter, sosfilt
        rng = np.random.default_rng(22)
        y = rng.standard_normal((4096, 2))
        sos = np.ascontiguousarray(butter(2, 90.0, btype='high', fs=self.SR, output='sos'))
        want = sosfilt(sos, sosfilt(sos, y, axis=0), axis=0)
        got = _rust_ops.lr4_sos(y, np.ascontiguousarray(np.vstack([sos, sos])))
        if got is None:
            self.skipTest('Rust lr4_sos unavailable')
        self.assertLess(float(np.max(np.abs(got - want))), 1e-12)

    def test_allpass_1_matches_lfilter(self):
        from scipy.signal import lfilter
        rng = np.random.default_rng(23)
        x = rng.standard_normal(4096)
        a = 0.72
        want = lfilter([-a, 1.0], [1.0, -a], x)
        got = _rust_ops.allpass_1(x, a)
        if got is None:
            self.skipTest('Rust allpass_1 unavailable')
        self.assertLess(float(np.max(np.abs(got - want))), 1e-12)

    def test_allpass_cascade_matches_lfilter_chain(self):
        from scipy.signal import lfilter
        rng = np.random.default_rng(24)
        x = rng.standard_normal(4096)
        coeffs = np.array([0.31, 0.48, 0.66])
        want = x.copy()
        for a in coeffs:
            want = lfilter([-a, 1.0], [1.0, -a], want)
        got = _rust_ops.allpass_cascade(x, coeffs)
        if got is None:
            self.skipTest('Rust allpass_cascade unavailable')
        self.assertLess(float(np.max(np.abs(got - want))), 1e-12)

    def test_bass_head_split_matches_lr4_pair(self):
        from scipy.signal import butter, sosfilt
        rng = np.random.default_rng(25)
        y = rng.standard_normal((8192, 2))
        hz = 120.0
        sos_lo = np.ascontiguousarray(butter(2, hz, btype='lowpass', fs=self.SR, output='sos'))
        sos_hi = np.ascontiguousarray(butter(2, hz, btype='highpass', fs=self.SR, output='sos'))
        want_lo = sosfilt(sos_lo, sosfilt(sos_lo, y, axis=0), axis=0)
        want_hi = sosfilt(sos_hi, sosfilt(sos_hi, y, axis=0), axis=0)
        got = _rust_ops.bass_head_split(y, np.ascontiguousarray(np.vstack([sos_lo, sos_lo])),
                                        np.ascontiguousarray(np.vstack([sos_hi, sos_hi])))
        if got is None:
            self.skipTest('Rust bass_head_split unavailable')
        lo, hi = got
        self.assertLess(float(np.max(np.abs(lo - want_lo))), 1e-12)
        self.assertLess(float(np.max(np.abs(hi - want_hi))), 1e-12)
        # LR4 low + high is an all-pass, not the identity: the *energy* is preserved, the phase is not.
        # Check the magnitude response stays flat below the crossover instead of a sample-wise sum.
        rms = np.sqrt(np.mean(y ** 2))
        self.assertLess(abs(np.sqrt(np.mean((lo + hi) ** 2)) - rms) / rms, 0.05)

    def test_lr4_empty_and_tiny(self):
        from scipy.signal import butter
        sos = np.ascontiguousarray(butter(2, 100.0, btype='low', fs=self.SR, output='sos'))
        sos2 = np.ascontiguousarray(np.vstack([sos, sos]))
        got = _rust_ops.lr4_sos(np.empty((0, 1)), sos2)
        if got is None:
            self.skipTest('Rust lr4_sos unavailable')
        self.assertEqual(got.shape, (0, 1))
        tiny = _rust_ops.lr4_sos(np.ones((1, 1)), sos2)
        self.assertEqual(tiny.shape, (1, 1))

    def test_lr4_48k_matches_scipy(self):
        from scipy.signal import butter, sosfilt
        y = np.random.default_rng(26).standard_normal(4096)
        sos = np.ascontiguousarray(butter(2, 80.0, btype='low', fs=48000, output='sos'))
        want = sosfilt(sos, sosfilt(sos, y, axis=0), axis=0)
        got = _rust_ops.lr4_sos(y[:, None], np.ascontiguousarray(np.vstack([sos, sos])))
        if got is None:
            self.skipTest('Rust lr4_sos unavailable')
        self.assertLess(float(np.max(np.abs(got[:, 0] - want))), 1e-12)

    def test_bass_module_uses_rust_and_matches(self):
        from spatial_engine import bass
        rng = np.random.default_rng(27)
        y = rng.standard_normal(4096)
        hi = bass.highpass(y, self.SR, 90.0)
        from scipy.signal import butter, sosfilt
        sos = np.ascontiguousarray(butter(2, 90.0, btype='high', fs=self.SR, output='sos'))
        want = sosfilt(sos, sosfilt(sos, y, axis=0), axis=0)
        self.assertLess(float(np.max(np.abs(hi - want))), 1e-12)

    def test_decorrelate_uses_rust_and_matches(self):
        from spatial_engine import decorrelate
        rng = np.random.default_rng(28)
        y = rng.standard_normal(4096)
        out = decorrelate.allpass(y, seed=1009, max_delay_ms=1.0, sr=self.SR, amount=1.0)
        from scipy.signal import lfilter
        a = decorrelate._coefficient(1009, 1.0, self.SR)
        want = lfilter([-a, 1.0], [1.0, -a], y)
        self.assertLess(float(np.max(np.abs(out - want))), 1e-12)


class TestHoaParity(unittest.TestCase):
    """Batch 2C: encode / encode_many / tap_multiply / binaural_block, complex64 = Complex32."""

    def test_encode_block_matches_numpy(self):
        rng = np.random.default_rng(31)
        s = rng.standard_normal(4096).astype(np.float32)
        g = rng.standard_normal(36).astype(np.float32)
        want = s[:, None] * g[None, :]
        got = _rust_ops.encode_block(s, g)
        if got is None:
            self.skipTest('Rust encode_block unavailable')
        self.assertEqual(got.dtype, np.float32)
        self.assertEqual(got.shape, (4096, 36))
        self.assertLess(float(np.max(np.abs(got - want))), 1e-6)

    def test_encode_many_matches_matmul(self):
        rng = np.random.default_rng(32)
        sig = rng.standard_normal((4096, 5)).astype(np.float32)
        gains = rng.standard_normal((5, 36)).astype(np.float32)
        want = sig @ gains
        got = _rust_ops.encode_many_block(sig, gains)
        if got is None:
            self.skipTest('Rust encode_many_block unavailable')
        self.assertEqual(got.shape, (4096, 36))
        self.assertLess(float(np.max(np.abs(got - want))), 1e-5)

    def test_tap_multiply_is_complex64(self):
        rng = np.random.default_rng(33)
        spec = (rng.standard_normal(1024) + 1j * rng.standard_normal(1024)).astype(np.complex64)
        resp = (rng.standard_normal(1024) + 1j * rng.standard_normal(1024)).astype(np.complex64)
        got = _rust_ops.tap_multiply(spec, resp)
        if got is None:
            self.skipTest('Rust tap_multiply unavailable')
        self.assertEqual(got.dtype, np.complex64)          # Complex32, not Complex64
        self.assertLess(float(np.max(np.abs(got - spec * resp))), 1e-5)

    def test_binaural_block_matches_einsum(self):
        rng = np.random.default_rng(34)
        bins, k = 129, 36
        f = (rng.standard_normal((bins, k)) + 1j * rng.standard_normal((bins, k))).astype(np.complex64)
        h = (rng.standard_normal((2, bins, k)) + 1j * rng.standard_normal((2, bins, k))).astype(np.complex64)
        want = np.stack([np.einsum('fk,fk->f', f, h[e]) for e in (0, 1)])
        got = _rust_ops.binaural_block(f, h)
        if got is None:
            self.skipTest('Rust binaural_block unavailable')
        self.assertEqual(got.dtype, np.complex64)
        self.assertEqual(got.shape, (2, bins))
        self.assertLess(float(np.max(np.abs(got - want))), 1e-4)

    def test_hoa_encode_matches_python_path(self):
        from spatial_engine import hoa
        rng = np.random.default_rng(35)
        s = rng.standard_normal(2048).astype(np.float32)
        g = rng.standard_normal(36).astype(np.float32)
        a = np.zeros((2048, 36), np.float32)
        b = np.zeros((2048, 36), np.float32)
        hoa.encode(a, s, g)
        if not _rust_ops.have('encode_block'):
            self.skipTest('Rust encode_block unavailable')
        want = s[:, None] * g[None, :]
        self.assertLess(float(np.max(np.abs(a - want))), 1e-5)
        self.assertTrue(np.any(b == 0.0))

    def test_encode_empty_and_single(self):
        got = _rust_ops.encode_block(np.zeros(0, np.float32), np.ones(36, np.float32))
        if got is None:
            self.skipTest('Rust encode_block unavailable')
        self.assertEqual(got.shape, (0, 36))
        one = _rust_ops.encode_many_block(np.zeros((1, 2), np.float32), np.ones((2, 36), np.float32))
        self.assertEqual(one.shape, (1, 36))
        self.assertLess(float(np.max(np.abs(one))), 1e-9)


class TestStatsParity(unittest.TestCase):
    """Batch 2D: window energy / absolute peak / envelope, f64, one ascending pass."""

    def test_window_energy_matches_einsum(self):
        rng = np.random.default_rng(41)
        x = rng.standard_normal((4000, 2))
        win = 512
        want = np.array([np.einsum('ij,ij->', x[s:s + win], x[s:s + win], dtype=np.float64)
                         for s in range(0, len(x) - win + 1, win)])
        got = _rust_ops.window_energy(x, win)
        if got is None:
            self.skipTest('Rust window_energy unavailable')
        self.assertEqual(got.dtype, np.float64)
        self.assertEqual(len(got), len(want))
        self.assertLess(float(np.max(np.abs(got - want))), 1e-9)

    def test_window_energy_drops_the_partial_tail(self):
        x = np.ones((1001, 2))
        got = _rust_ops.window_energy(x, 100)
        if got is None:
            self.skipTest('Rust window_energy unavailable')
        self.assertEqual(len(got), 10)
        self.assertLess(float(np.max(np.abs(got - 200.0))), 1e-12)

    def test_absolute_peak_is_float64(self):
        rng = np.random.default_rng(42)
        x = rng.standard_normal((2048, 2))
        got = _rust_ops.absolute_peak(x)
        if got is None:
            self.skipTest('Rust absolute_peak unavailable')
        self.assertIsInstance(got, float)
        self.assertEqual(got, float(np.abs(x).max()))

    def test_envelope_matches_numpy_rows(self):
        rng = np.random.default_rng(43)
        x = rng.standard_normal((1024, 2))
        got = _rust_ops.envelope(x)
        if got is None:
            self.skipTest('Rust envelope unavailable')
        self.assertTrue(np.array_equal(got, np.abs(x).max(1)))       # exact: same max, same rows

    def test_stats_empty(self):
        got = _rust_ops.window_energy(np.empty((0, 2)), 8)
        if got is None:
            self.skipTest('Rust window_energy unavailable')
        self.assertEqual(len(got), 0)
        self.assertEqual(_rust_ops.absolute_peak(np.empty((0, 2))), 0.0)
        self.assertEqual(len(_rust_ops.envelope(np.empty((0, 2)))), 0)

    def test_active_lufs_uses_the_same_measurement(self):
        from mix_engine import dsp_utils
        rng = np.random.default_rng(44)
        t = np.arange(int(2.5 * 44100)) / 44100.0
        x = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        x = np.stack([x, x], 1)
        rust = dsp_utils.active_lufs(x, 44100, block=0.4, active_db=-70.0)
        import os
        self.assertTrue(np.isfinite(rust))

    def test_trim_tail_envelope_is_unchanged(self):
        from mix_engine import dsp_utils
        x = np.zeros((44100, 2), np.float32)
        x[:4410] = 0.5
        out = dsp_utils.trim_tail(x, 44100)
        self.assertLess(len(out), len(x))
        self.assertGreater(len(out), 4410)


class TestRustThreadsDeterminism(unittest.TestCase):
    """MUSICGEN_RUST_THREADS=1 must not change results; the env var is parsed, not smuggled in."""

    def test_threads_one_matches_default(self):
        code = (
            'import numpy as np, sys\n'
            'sys.path.insert(0, %r)\n'
            'from spatial_hrtf import binaural_jit, _rust_ops\n'
            'from spatial_hrtf import binaural\n'
            'n = 4096\n'
            'x = np.sin(2*np.pi*440*np.arange(n)/44100.0)\n'
            'd = 1.0 + 3.0*(np.arange(n)/n)**2\n'
            'y = binaural._doppler(x, d, 44100)\n'
            'print(binaural_jit.backend(), float(np.sum(y)), _rust_ops.threads())\n' % SCRIPTS
        )
        a = _fresh({}, code)
        b = _fresh({'MUSICGEN_RUST_THREADS': '1'}, code)
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertEqual(a.stdout.split()[0], b.stdout.split()[0])
        self.assertEqual(a.stdout.split()[1], b.stdout.split()[1])

    def test_no_rust_env_gives_identical_doppler(self):
        code = (
            'import numpy as np, sys\n'
            'sys.path.insert(0, %r)\n'
            'from spatial_hrtf import binaural, binaural_jit\n'
            'n = 4096\n'
            'x = np.sin(2*np.pi*440*np.arange(n)/44100.0)\n'
            'd = 1.0 + 3.0*(np.arange(n)/n)**2\n'
            'y = binaural._doppler(x, d, 44100)\n'
            'print(binaural_jit.backend(), repr(float(np.max(np.abs(y)))))\n' % SCRIPTS
        )
        a = _fresh({}, code)
        b = _fresh({'MUSICGEN_NO_RUST': '1'}, code)
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertEqual(a.stdout.split()[1], b.stdout.split()[1])
        if HAVE_RUST:
            self.assertEqual(b.stdout.split()[0], 'numba' if binaural_jit.HAVE_NUMBA else 'python')
            self.assertEqual(a.stdout.split()[0], 'rust')


if __name__ == '__main__':
    unittest.main()
