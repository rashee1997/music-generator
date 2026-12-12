"""binaural_jit - the hot loops of binaural.py, as Rust kernels with a numba fallback.

Three backends, same algorithm and same accumulation order (no fastmath: the overlap-add sum must accumulate in
the same order every time, so a render and its A/B copy are bit-identical):

  1. `musicgen_dsp_rs` (Rust, `spatial_hrtf/_rust_ops.py`) when built and not disabled;
  2. numba, when present;
  3. plain Python.

`MUSICGEN_NO_RUST=1` forces 2/3, `MUSICGEN_NO_JIT=1` forces 3. Every path is bit-identical for `ola_add`/
`ola_wsum` and agrees to <1e-6 for `lagrange4` (4-point Lagrange weights, same clamp band `i0 in [1, n-3]`).

Kernels:
  ola_add(buf, rows, starts, width)  -- buf[starts[i] + j] += rows[i, j]
  ola_wsum(wsum, w, starts, block)   -- the analysis-window denominator
  lagrange4(x, delay, out)           -- 4-point Lagrange resampler (the _doppler / hoa.read interpolator)
"""
import os

from . import _rust_ops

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
def _ola_add_py(buf, rows, starts, width):
    """buf[starts[i] + j] += rows[i, j] for all i, j. rows shape (F, width)."""
    F = rows.shape[0]
    for i in range(F):
        base = starts[i]
        for j in range(width):
            buf[base + j] += rows[i, j]


@_njit
def _ola_wsum_py(wsum, w, starts, block):
    F = len(starts)
    for i in range(F):
        base = starts[i]
        for j in range(block):
            wsum[base + j] += w[j]


@_njit
def _lagrange4_py(x, delay, out):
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
        if i0 > n - 3:
            i0 = n - 3
        t = pos - float(i0)
        # four points: i0-1, i0, i0+1, i0+2; weights for points at -1,0,1,2 relative to i0
        v0 = x[i0 - 1]
        v1 = x[i0]
        v2 = x[i0 + 1]
        v3 = x[i0 + 2]
        w0 = -t * (t - 1.0) * (t - 2.0) / 6.0
        w1 = (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0
        w2 = -(t + 1.0) * t * (t - 2.0) / 2.0
        w3 = (t + 1.0) * t * (t - 1.0) / 6.0
        out[k] = w0 * v0 + w1 * v1 + w2 * v2 + w3 * v3


def ola_add(buf, rows, starts, width):
    """buf[starts[i] + j] += rows[i, j], in place (Rust, else numba, else Python)."""
    if _rust_ops.ola_add(buf, rows, starts, width):
        return
    _ola_add_py(buf, rows, starts, width)


def ola_wsum(wsum, w, starts, block):
    """wsum[starts[i] + j] += w[j], in place (Rust, else numba, else Python)."""
    if _rust_ops.ola_wsum(wsum, w, starts, block):
        return
    _ola_wsum_py(wsum, w, starts, block)


def lagrange4(x, delay, out):
    """out[k] = 4-point Lagrange read of x at k-delay[k], clamped.

    Numba first, then Rust, then plain Python. Measured on a 60 s stem: numba 23 ms, Rust 54 ms,
    Python ~2 s — numba writes into the caller's buffer while a PyO3 call has to allocate its result,
    and the kernel itself is only ~10 flops per sample. The plan's wall-clock gate keeps the faster
    path, so Rust serves a machine without numba, where it is still ~40x the pure-Python loop.
    """
    if _HAVE:
        _lagrange4_py(x, delay, out)
        return
    got = _rust_ops.lagrange4(x, delay)
    if got is not None:
        out[:] = got
        return
    _lagrange4_py(x, delay, out)


def backend():
    """Which backend the accumulation kernels resolve to: 'rust', 'numba' or 'python'."""
    if _rust_ops.have('ola_add'):
        return 'rust'
    return 'numba' if _HAVE else 'python'


def lagrange_backend():
    """Which backend `lagrange4` resolves to: numba when present, else 'rust', else 'python'."""
    if _HAVE:
        return 'numba'
    return 'rust' if _rust_ops.have('lagrange4') else 'python'


HAVE_NUMBA = _HAVE
"""True when numba compiled the fallback kernels above."""
HAVE_RUST = _rust_ops.have('ola_add')
"""True when the Rust kernels are in use."""
