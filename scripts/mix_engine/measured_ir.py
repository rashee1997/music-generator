# SPDX-License-Identifier: AGPL-3.0-or-later
"""measured_ir.py - a recorded room impulse response as the shared reverb, instead of the synthetic noise tail.

A space preset opts in with a block inside `room`:

    "room": {"rt60": 2.1, ..., "ir": {"file": "ir/detmold_kh_seat163_symph.wav",      # relative to the project's
                                       "source": "Detmold SRIR v01, Konzerthaus ...",  # presets/spaces/ (or absolute)
                                       "licence": "CC BY 4.0",
                                       "direct_cut_ms": 2.5}}                           # optional

What happens to the file, in order:
  1. read as float, resampled to the engine rate (polyphase), more than two channels refused (convert an array
     recording first: scripts/helpers/ir_convert.py);
  2. the direct sound is removed: everything before the first arrival + `direct_cut_ms` is zeroed and the room fades
     in over 1 ms. The dry stem already carries the direct sound; a send that carried it again would double it and
     pull the part forward;
  3. the tail is truncated where its smoothed energy reaches 3 dB above the measured noise floor, with a 50 ms fade,
     so the convolution does not add the measurement's own noise for seconds;
  4. normalised to unit energy (the convention make_ir uses), so the send levels of a mix preset mean the same with a
     measured room as with the synthetic one.

`source` and `licence` are required: an IR is a recording, and a recording with no stated licence is not used.
"""
import os

import numpy as np

KEYS = {'file', 'source', 'licence', 'direct_cut_ms', 'fade_in_ms'}
_CACHE = {}


def clear():
    _CACHE.clear()


def _check(block):
    if not isinstance(block, dict):
        raise ValueError('room.ir must be an object')
    unknown = set(block) - KEYS
    if unknown:
        raise ValueError(f'room.ir: unknown key(s) {sorted(unknown)}; known: {sorted(KEYS)}')
    for k in ('file', 'source', 'licence'):
        if not str(block.get(k, '')).strip():
            raise ValueError(f'room.ir needs "{k}" (a measured IR is a recording: say where it is from and its licence)')


def resolve(path):
    """An absolute path, or the first of <project presets>/spaces/<path>, <project presets>/<path>, the shipped spaces."""
    if os.path.isabs(path):
        if os.path.exists(path):
            return path
        raise FileNotFoundError(path)
    import presets
    roots = list(reversed(presets.PROJECT_ROOTS))
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    roots.append(os.path.join(here, '..', 'references', 'data', 'presets'))
    for r in roots:
        for cand in (os.path.join(r, 'spaces', path), os.path.join(r, path)):
            if os.path.exists(cand):
                return os.path.normpath(cand)
    raise FileNotFoundError(f'room.ir file "{path}" not found under any project presets/spaces/ or the shipped spaces')


def onset(x):
    """Index of the first arrival: the first frame within 20 dB of the peak."""
    m = np.abs(x).max(axis=1)
    return int(np.argmax(m > 0.1 * m.max()))


def noise_floor_cut(x, sr):
    """Frame where the smoothed energy (10 ms) first falls to 3 dB above the floor measured on the last 10 %."""
    e = (x.astype(np.float64) ** 2).mean(axis=1)
    floor = float(e[-max(1, len(e) // 10):].mean())
    w = max(1, sr // 100)
    sm = np.convolve(e, np.ones(w) / w, 'same')
    start = onset(x)
    below = np.where(sm[start:] < 2.0 * floor)[0]
    return start + int(below[0]) if len(below) else len(x)


def t30(m, sr):
    """Reverberation time from the Schroeder integral (noise floor subtracted, -5 to -25 dB, extrapolated to 60 dB)."""
    m = np.asarray(m, dtype=np.float64)
    e = m ** 2
    n0 = float(e[-max(1, len(e) // 10):].mean())
    on = int(np.argmax(np.abs(m) > 0.1 * np.abs(m).max()))
    ee = np.maximum(e[on:] - n0, 0.0)
    E = np.cumsum(ee[::-1])[::-1]
    L = 10 * np.log10(E / (E[0] + 1e-30) + 1e-30)
    i5, i25 = int(np.argmax(L < -5)), int(np.argmax(L < -25))
    return 3.0 * (i25 - i5) / sr


def load(block, sr):
    """The processed stereo IR (float32, unit energy) for a `room.ir` block at rate `sr`."""
    _check(block)
    path = resolve(str(block['file']))
    key = (path, int(sr), float(block.get('direct_cut_ms', 2.5)), float(block.get('fade_in_ms', 1.0)))
    if key in _CACHE:
        return _CACHE[key]
    import soundfile as sf
    x, file_sr = sf.read(path, dtype='float64', always_2d=True)
    if x.shape[1] > 2:
        raise ValueError(f'{path}: {x.shape[1]} channels; convert the array to stereo first (scripts/helpers/ir_convert.py)')
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    if int(file_sr) != int(sr):
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), int(file_sr))
        x = resample_poly(x, int(sr) // g, int(file_sr) // g, axis=0)
    cut = noise_floor_cut(x, sr)
    x = x[:cut].copy()
    nf = min(len(x) // 4, int(0.05 * sr))
    if nf > 1:
        x[-nf:] *= np.linspace(1.0, 0.0, nf)[:, None]
    on = onset(x)
    k = on + int(float(block.get('direct_cut_ms', 2.5)) * sr / 1000.0)
    x[:k] = 0.0
    fi = max(2, int(float(block.get('fade_in_ms', 1.0)) * sr / 1000.0))
    x[k:k + fi] *= np.linspace(0.0, 1.0, min(fi, len(x) - k))[:, None]
    x /= np.sqrt((x ** 2).sum(0, keepdims=True).mean()) + 1e-12
    out = x.astype(np.float32)
    _CACHE[key] = out
    return out
