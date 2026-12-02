# SPDX-License-Identifier: AGPL-3.0-or-later
"""pool.py - load each sample file once, as float32 stereo at the engine's rate, shared by every thread."""
import threading

import numpy as np

_CACHE = {}
_LOCK = threading.Lock()


def load(path, sr):
    """(N, 2) float32 at `sr`. A mono file is doubled; a file at another rate is resampled once (polyphase)."""
    key = (path, int(sr))
    with _LOCK:
        hit = _CACHE.get(key)
    if hit is not None:
        return hit
    import soundfile as sf
    x, file_sr = sf.read(path, dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    elif x.shape[1] > 2:
        x = x[:, :2]
    if int(file_sr) != int(sr):
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), int(file_sr))
        x = resample_poly(x, int(sr) // g, int(file_sr) // g, axis=0).astype(np.float32)
    x = np.ascontiguousarray(x)
    with _LOCK:
        _CACHE[key] = x
    return x


def clear():
    with _LOCK:
        _CACHE.clear()
