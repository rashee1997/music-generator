"""jit_compat.py - `njit` that works with or without numba.

A sample-by-sample recursion (a feedback delay line, a waveguide) cannot be vectorised, so it is written once as a plain
Python function and compiled by numba when numba is installed. Without numba the same function runs as ordinary Python:
slower, bit-for-bit the same algorithm, and nothing fails on import.

    from jit_compat import njit, HAVE_NUMBA

    @njit(fastmath=True)
    def kernel(x, out): ...

`MUSICGEN_NO_JIT=1` forces the fallback (used by the tests to prove both paths agree).
"""
import os

try:
    if os.environ.get('MUSICGEN_NO_JIT'):
        raise ImportError('numba disabled by MUSICGEN_NO_JIT')
    from numba import njit as _numba_njit
    HAVE_NUMBA = True
except Exception:                                    # not installed, or an ABI mismatch: both mean "run as Python"
    _numba_njit = None
    HAVE_NUMBA = False


def njit(*args, **kwargs):
    """`numba.njit` when available (cached on disk, so a render pays the compile once), else the identity decorator."""
    if HAVE_NUMBA:
        kwargs.setdefault('cache', True)
        return _numba_njit(*args, **kwargs)
    if len(args) == 1 and callable(args[0]) and not kwargs:
        return args[0]                               # bare @njit
    return lambda fn: fn                             # @njit(fastmath=True, ...)
