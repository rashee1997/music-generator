"""envmix.py - an environment part heard again from its own components.

POST /api/project/<p>/components/mix {track, edits: {<part>: {gain_db?, mute?}}, solo?: [<part>]}
  -> a WAV: the track's components (stems/components/<track>__<part>.wav, stems/components.json) summed with the page's
     unsaved gain / mute / solo edits, laid out like the track's own stem (the same start), so the page can swap it in for
     the bed while the edit is tried. The bed is the sum of its parts when the preset is linear (a `target_lufs` match
     is measured on the whole and stays on the bed: `exact` says whether the sum with no edit equals the bed).
"""
import io
import json
import os

import numpy as np
import soundfile as sf

from common import _load_json
from projects import project_dir

MAX_PARTS = 64
MAX_DB = 24.0


def _gain(e):
    if e.get('mute'):
        return 0.0
    g = float(e.get('gain_db') or 0.0)
    if not -120.0 <= g <= MAX_DB:
        raise ValueError(f'gain_db {g:g} is outside -120..{MAX_DB:g}')
    return 10.0 ** (g / 20.0)


def mix(pid, body):
    pdir = project_dir(pid)
    track = str(body.get('track') or '')
    edits = body.get('edits') or {}
    solo = set(str(x) for x in (body.get('solo') or []))
    if not isinstance(edits, dict) or len(edits) > MAX_PARTS:
        raise ValueError('edits: an object of parts')
    man = _load_json(os.path.join(pdir, 'stems', 'components.json'), None)
    if man is None:
        man = _load_json(os.path.join(pdir, 'stems', 'components', 'components.json'), {}) or {}
    comps = {k: v for k, v in man.items() if isinstance(v, dict) and v.get('track') == track}
    if not comps:
        raise KeyError(f'no components for track {track!r}: render the project first')
    bed = os.path.join(pdir, 'stems', f'{track}.wav')
    smeta = (_load_json(os.path.join(pdir, 'stems', 'stems.json'), {}) or {}).get(track) or {}
    b0 = float(smeta.get('start_s', 0.0))
    info = sf.info(bed) if os.path.exists(bed) else None
    sr = info.samplerate if info else int(sf.info(os.path.join(pdir, 'stems', 'components', next(iter(comps)) + '.wav')).samplerate)
    n = info.frames if info else int(max(float(c.get('start_s', 0)) + float(c.get('length_s', 0)) for c in comps.values()) * sr)
    out = np.zeros((n, 2), np.float32)
    exact = True
    for cname, cm in comps.items():
        part = str(cm.get('part') or cname)
        e = edits.get(part) or {}
        g = 0.0 if (solo and part not in solo) else _gain(e)
        exact = exact and not e and not solo
        if g == 0.0:
            continue
        x, fs = sf.read(os.path.join(pdir, 'stems', 'components', cname + '.wav'), dtype='float32', always_2d=True)
        if fs != sr:
            raise ValueError(f'{cname}: {fs} Hz, the bed is {sr} Hz')
        if x.shape[1] == 1:
            x = np.repeat(x, 2, axis=1)
        o = int(round((float(cm.get('start_s', 0.0)) - b0) * sr))
        a, b = max(0, o), min(n, o + len(x))
        if b > a:
            out[a:b] += x[a - o:b - o, :2] * g
    buf = io.BytesIO()
    sf.write(buf, out, sr, format='WAV', subtype='FLOAT')
    return buf.getvalue(), dict(exact=exact, parts=len(comps))
