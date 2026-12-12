"""binaural_jit - numba kernels for the hot loops in binaural.py.

Import-safe: without numba every function is the plain-Python fallback, so
`MUSICGEN_NO_JIT=1` gives bit-parity with the numba path (same algorithm, same order).

Kernels (no fastmath: the overlap-add sum must accumulate in the same order every time, so a render and its
A/B copy are bit-identical):
  ola_add(buf, rows, starts, width)  -- buf[starts[i] + j] += rows[i, j]
  ola_wsum(wsum, w, starts, block)   -- the analysis-window denominator
  lagrange4(x, delay, out)           -- 4-point Lagrange resampler (available; _doppler still uses CubicSpline)
"""
import os

try:
    if os.environ.get('MUSICGEN_NO_JIT'):
        raise ImportError('numba disabled by MUSICGEN_NO_JIT')
    from numba import njit as _numba_njit
    _HAVE = True
except Exception:
    _numba_njit = None
    _HAVE = False


def _njit(*a, **k):
    if _HAVE:
        k.setdefault('cache', True)
        return _numba_njit(*a, **k)
    if len(a) == 1 and callable(a[0]) and not k:
        return a[0]
    return lambda fn: fn


@_njit
def ola_add(buf, rows, starts, width):
    """buf[starts[i] + j] += rows[i, j] for all i, j. rows shape (F, width)."""
    F = rows.shape[0]
    for i in range(F):
        base = starts[i]
        for j in range(width):
            buf[base + j] += rows[i, j]


@_njit
def ola_wsum(wsum, w, starts, block):
    F = len(starts)
    for i in range(F):
        base = starts[i]
        for j in range(block):
            wsum[base + j] += w[j]


@_njit
def lagrange4(x, delay, out):
    """out[k] = cubic Lagrange (4-point) interpolation of x at k-delay[k], clamped."""
    n = len(x)
    for k in range(n):
        pos = float(k) - delay[k]
        if pos < 0.0:
            pos = 0.0
        if pos > n - 1:
            pos = float(n - 1)
        i0 = int(pos)
        if i0 < 1:
            i0 = 1
        if i0 > n - 2:
            i0 = n - 2
        t = pos - float(i0)
        # four points: i0-1, i0, i0+1, i0+2
        v0 = x[i0 - 1]; v1 = x[i0]; v2 = x[i0 + 1]; v3 = x[i0 + 2]
        # Lagrange weights for t in [-1, 0] shifted: use standard 4-point with offset t-1..t+2
        # weights for points at -1,0,1,2 relative to i0
        w0 = -t * (t - 1.0) * (t - 2.0) / 6.0
        w1 = (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0
        w2 = -(t + 1.0) * t * (t - 2.0) / 2.0
        w3 = (t + 1.0) * t * (t - 1.0) / 6.0
        out[k] = w0 * v0 + w1 * v1 + w2 * v2 + w3 * v3


HAVE_NUMBA = _HAVE
"""True when numba compiled the kernels above."""