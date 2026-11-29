# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""jit - compiled CPU kernels for the hot loops NumPy cannot vectorise (HOA encode, spherical harmonics, STFT
overlap-add, pseudo-intensity, octave smoothing, the gate's tonal-frame test).

Numba is the compiler (a pip package, `numba` in requirements.txt). Each kernel has a wrapper in `kernels.py` that
returns None when Numba is missing or `MUSICGEN_JIT=0`, and the caller then runs the NumPy code it always had, so a
render never depends on this package. `python -m jit info|bench|warm` (from scripts/).

Compiled code is cached on disk (`MUSICGEN_JIT_CACHE`, default `<repo>/.jit_cache`) so the compile cost is paid once
per machine, not once per process. No fast-math: a compiled kernel does the same IEEE arithmetic as the code it replaces.
"""
import os

ENV = 'MUSICGEN_JIT'


def _cache_dir():
    d = os.environ.get('MUSICGEN_JIT_CACHE') or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), '.jit_cache')
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except OSError:
        return None


_numba = None
if os.environ.get(ENV, '1').strip().lower() not in ('0', 'off', 'false', 'no'):
    _d = _cache_dir()
    if _d and 'NUMBA_CACHE_DIR' not in os.environ:
        os.environ['NUMBA_CACHE_DIR'] = _d
    try:
        import numba as _numba
    except Exception:
        _numba = None


def available():
    return _numba is not None


def njit(fn):
    """Compile `fn` with Numba (nopython, cached, GIL released so the engine's thread workers run kernels in parallel).
    Without Numba the function is returned untouched; the wrappers never call it then."""
    if _numba is None:
        return fn
    return _numba.njit(cache=True, nogil=True, fastmath=False, error_model='numpy')(fn)


def info():
    return dict(numba=getattr(_numba, '__version__', None), enabled=available(),
                cache=os.environ.get('NUMBA_CACHE_DIR'))
