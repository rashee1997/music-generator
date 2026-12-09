"""numba_cache.py - numba compiles into the engine's own cache, never into a cache shipped with a package.

librosa compiles its helpers with `cache=True`, and an installed librosa can carry `.nbi`/`.nbc` files built on another
machine. Loaded here, those segfault: librosa.util.localmax crashed on a 1025 x 300 spectrogram every time, which killed
the gate suite (Stage 6) through estimate_tuning -> piptrack -> localmax, and two test files. The same call with a fresh
cache directory runs (measured 2026-12-09: numba 0.68.1, librosa 1.0.0, numpy 2.5.3, Python 3.13).

Import this before anything imports numba or librosa. It only sets NUMBA_CACHE_DIR when the user has not set it.
"""
import os

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.cache', 'numba')
if not os.environ.get('NUMBA_CACHE_DIR'):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        os.environ['NUMBA_CACHE_DIR'] = CACHE_DIR
    except OSError:                       # a read-only checkout: numba then uses its default, as before
        pass
