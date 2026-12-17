"""fx_engine._fast against the numpy / Python code it stands in for: bit-identical, with and without the Rust kernels."""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from fx_engine import _fast  # noqa: E402

SR = 48000


def _sig(n=40000, ch=2, dtype=np.float32, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, ch)) * 0.3
    x[n // 2:] *= np.linspace(1, 0, n - n // 2)[:, None]
    return x.astype(dtype)


class FastMatchesNumpy(unittest.TestCase):
    def test_backend_is_reported(self):
        self.assertIn(_fast.backend(), ('rust', 'python'))

    def test_peak_rows(self):
        for x in (_sig(), _sig(ch=3), _sig(dtype=np.float64), _sig(ch=1)):
            self.assertTrue(np.array_equal(_fast.peak_rows(x), np.max(np.abs(x), axis=1)))

    def test_delay_taps(self):
        x = _sig()
        n, d = len(x), 997
        for swap in (False, True):
            gains = [0.4 ** k for k in range(12)]
            wet = np.zeros_like(x)
            for k in range(1, len(gains) + 1):
                tap = x[: n - k * d]
                if swap and k % 2 == 1:
                    tap = tap[:, ::-1]
                wet[k * d:] += gains[k - 1] * tap
            self.assertTrue(np.array_equal(_fast.delay_taps(x, d, gains, swap), wet))

    def test_peak_follow(self):
        for dtype in (np.float32, np.float64):
            pk = np.abs(_sig(n=5000, ch=1, dtype=dtype)[:, 0])
            ca, cr = 0.37, 0.995
            env = np.empty(len(pk))
            e = 0.0
            for i in range(len(pk)):
                v = pk[i]
                c = ca if v > e else cr
                e = v + c * (e - v)
                env[i] = e
            self.assertTrue(np.array_equal(_fast.peak_follow(pk, ca, cr), env), dtype)

    def test_ctrl_env(self):
        for dtype in (np.float32, np.float64):
            for n, hop in ((48000, 48), (48017, 48), (30, 48), (1000, 1)):
                x = np.abs(_sig(n=n, ch=1, dtype=dtype)[:, 0])
                ca, cr = 0.8, 0.996
                m = (n + hop - 1) // hop
                peaks = np.pad(x, (0, m * hop - n)).reshape(m, hop).max(axis=1)
                env = np.empty(m)
                e = 0.0
                for i in range(m):
                    v = peaks[i]
                    c = ca if v > e else cr
                    e = v + c * (e - v)
                    env[i] = e
                want = np.interp(np.arange(n), (np.arange(m) + 0.5) * hop, env)
                self.assertTrue(np.array_equal(_fast.ctrl_env(x, hop, ca, cr), want), (dtype, n, hop))

    def test_python_path_when_rust_is_off(self):
        import importlib
        old = os.environ.get('MUSICGEN_NO_RUST')
        os.environ['MUSICGEN_NO_RUST'] = '1'
        try:
            slow = importlib.reload(_fast)
            self.assertEqual(slow.backend(), 'python')
            self.test_delay_taps()          # the numpy loop against itself: the fallback is the code it stands in for
            self.test_peak_follow()
            self.test_ctrl_env()
        finally:
            if old is None:
                os.environ.pop('MUSICGEN_NO_RUST', None)
            else:
                os.environ['MUSICGEN_NO_RUST'] = old
            importlib.reload(_fast)


if __name__ == '__main__':
    unittest.main()
