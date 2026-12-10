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


def _cfg(block='load'):
    """The numbers of references/data/presets/measured_ir/measured_ir.json (a project may override them)."""
    import engine_data
    return engine_data.block('measured_ir', block)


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
    """Index of the first arrival: the first frame above `onset_share` of the peak."""
    m = np.abs(x).max(axis=1)
    return int(np.argmax(m > float(_cfg()['onset_share']) * m.max()))


def noise_floor_cut(x, sr):
    """Frame where the smoothed energy first falls to `floor_margin_db` above the floor measured on the file's tail."""
    c = _cfg()
    e = (x.astype(np.float64) ** 2).mean(axis=1)
    floor = float(e[-max(1, int(len(e) * float(c['floor_tail_share']))):].mean())
    w = max(1, int(float(c['smooth_s']) * sr))
    sm = np.convolve(e, np.ones(w) / w, 'same')
    start = onset(x)
    below = np.where(sm[start:] < 10 ** (float(c['floor_margin_db']) / 10.0) * floor)[0]
    return start + int(below[0]) if len(below) else len(x)


def t30(m, sr):
    """Reverberation time from the Schroeder integral (noise floor subtracted, the `t30` range, extrapolated to 60 dB)."""
    c, t = _cfg(), _cfg('t30')
    m = np.asarray(m, dtype=np.float64)
    e = m ** 2
    n0 = float(e[-max(1, int(len(e) * float(c['floor_tail_share']))):].mean())
    on = int(np.argmax(np.abs(m) > float(c['onset_share']) * np.abs(m).max()))
    ee = np.maximum(e[on:] - n0, 0.0)
    E = np.cumsum(ee[::-1])[::-1]
    L = 10 * np.log10(E / (E[0] + 1e-30) + 1e-30)
    a, b = float(t['from_db']), float(t['to_db'])
    i5, i25 = int(np.argmax(L < a)), int(np.argmax(L < b))
    return 60.0 / (a - b) * (i25 - i5) / sr


REPORT = {}


def verify(x, sr, declared_rt60=None):
    """(t30 s, declared s or None, ok) for a processed IR: the measurement a declared `rt60` is checked against.

    `t30` has always been here and nothing called it, so a room whose file decays in 3 s could declare 1.2 s and every
    reader of `rt60` (the late geometry, the LFE rows, the room rows) believed the declaration. A tolerance of 15 % is
    the width of the measurement itself (T20 over a truncated tail); beyond it the preset is what is wrong, not the
    render. Measured on the channel with the most energy.
    """
    mono = np.asarray(x, dtype=np.float64)
    if mono.ndim == 2:
        mono = mono[:, int(np.argmax(np.sum(mono ** 2, axis=0)))]
    got = float(t30(mono, sr))
    ok = True
    if declared_rt60:
        d = float(declared_rt60)
        ok = abs(got - d) <= max(0.15 * d, 0.05)
    return got, (float(declared_rt60) if declared_rt60 else None), ok


def load(block, sr, declared_rt60=None):
    """The processed stereo IR (float32, unit energy) for a `room.ir` block at rate `sr`.

    The t30 of the processed IR is measured and reported (`REPORT[path]`), and compared with the space preset's
    `room.rt60` when the caller passes it: a measured room is a recording, and a recording's decay is a fact that can
    disagree with the preset.
    """
    _check(block)
    path = resolve(str(block['file']))
    c = _cfg()
    cut_ms = float(block.get('direct_cut_ms', c['direct_cut_ms']))
    fade_ms = float(block.get('fade_in_ms', c['fade_in_ms']))
    key = (path, int(sr), cut_ms, fade_ms, float(declared_rt60 or 0.0))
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
    nf = min(len(x) // 4, int(float(c['tail_fade_s']) * sr))
    if nf > 1:
        x[-nf:] *= np.linspace(1.0, 0.0, nf)[:, None]
    on = onset(x)
    k = on + int(cut_ms * sr / 1000.0)
    x[:k] = 0.0
    fi = max(2, int(fade_ms * sr / 1000.0))
    x[k:k + fi] *= np.linspace(0.0, 1.0, min(fi, len(x) - k))[:, None]
    x /= np.sqrt((x ** 2).sum(0, keepdims=True).mean()) + 1e-12
    out = x.astype(np.float32)
    got_t30, declared, ok = verify(out, sr, declared_rt60)
    REPORT[str(path)] = dict(t30_s=round(got_t30, 3), declared_s=declared, agrees=bool(ok),
                             length_s=round(len(out) / float(sr), 3))
    if not ok:
        print(f'  [WARN] measured room "{block.get("file")}": the file decays in {got_t30:.2f} s, the space preset '
              f'declares {declared:.2f} s. Set room.rt60 to the measurement (measured_ir.t30) or use another IR.')
    _CACHE[key] = out
    return out
