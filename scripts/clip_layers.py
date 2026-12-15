"""Clip layers: an ordered list of offline edits on one recorded clip, `kw.layers` on its note.

A recorded part plays a file clip by clip (audio_clip.py). A clip may carry layers, applied to its audio in order before
its fades and its gain, the way a region's processing works in a DAW (Ardour's region gain, Waveform's clip effects):

    {"type": "gain", "points": [[u, db], ...]}   a gain envelope over the clip, u 0..1 of its length, db -60..+24,
                                                 straight lines in dB between the points, held flat past the ends
    {"type": "reverse"}                          the clip's audio played backwards (the same stretch of the file)
    {"type": "normalise", "peak_db": -1.0}       the clip's peak brought to peak_db (-30..0) at this point of the list
    {"type": "varispeed", "semitones": 0.0}      tape speed: pitch and speed move together, so the clip reads
                                                 2**(s/12) seconds of the file per second (-24..+24). It acts where the
                                                 file is read, so there is at most one and it is applied first
    {"type": "invert"}                           polarity flipped

Warp markers are not a layer: a clip's `kw.warp` (warp.py) changes how the file is read (a pitch-kept WSOLA stretch
between markers), and the layers then apply to what was read. split() keeps each half's markers.

Layers render here with numpy only and are kept in a small in-memory cache keyed by the file, the stretch of it and the
list, so a render that did not touch a clip does not redo its layers.
"""
import json

import numpy as np

TYPES = ('gain', 'reverse', 'normalise', 'varispeed', 'invert', 'stretch')
MAX_LAYERS = 16                   # more are allowed: each layer is one more pass over the clip (render_budget.py)
MAX_POINTS = 64
_CACHE = {}
_CACHE_BYTES = 256 * 1024 * 1024


def problems(layers, where='layers'):
    """Problems with a clip's `kw.layers` (empty = good)."""
    if layers is None:
        return []
    if not isinstance(layers, list):
        return [f'{where}: a list of layers']
    out, speeds = [], 0
    for i, ly in enumerate(layers):
        at = f'{where}[{i}]'
        if not isinstance(ly, dict) or ly.get('type') not in TYPES:
            out.append(f'{at}: type is one of {", ".join(TYPES)}')
            continue
        kind = ly['type']
        try:
            if kind == 'gain':
                pts = ly.get('points')
                if not isinstance(pts, list) or not 1 <= len(pts) <= MAX_POINTS:
                    out.append(f'{at}: points is a list of 1..{MAX_POINTS} [u, db] pairs')
                    continue
                last = -1.0
                for p in pts:
                    u, db = float(p[0]), float(p[1])
                    if not 0.0 <= u <= 1.0 or not -60.0 <= db <= 24.0:
                        out.append(f'{at}: point {[u, db]} is outside u 0..1, db -60..+24')
                        break
                    if u < last:
                        out.append(f'{at}: points are in order of u')
                        break
                    last = u
            elif kind == 'normalise':
                pk = float(ly.get('peak_db', -1.0))
                if not -30.0 <= pk <= 0.0:
                    out.append(f'{at}: peak_db {pk} is outside -30..0')
            elif kind == 'varispeed':
                s = float(ly.get('semitones', 0.0))
                if not -24.0 <= s <= 24.0:
                    out.append(f'{at}: semitones {s} is outside -24..+24')
                speeds += 1
        except (TypeError, ValueError, IndexError):
            out.append(f'{at}: numbers expected')
    if speeds > 1:
        out.append(f'{where}: at most one varispeed layer')
    return out


def clean(layers):
    """The list as the score keeps it: numbers rounded, defaults written, unknown keys dropped. Assumes problems() == []."""
    out = []
    for ly in layers or []:
        kind = ly['type']
        if kind == 'gain':
            out.append(dict(type='gain', points=[[round(float(u), 4), round(float(db), 2)] for u, db, *_ in ly['points']]))
        elif kind == 'normalise':
            out.append(dict(type='normalise', peak_db=round(float(ly.get('peak_db', -1.0)), 2)))
        elif kind == 'varispeed':
            out.append(dict(type='varispeed', semitones=round(float(ly.get('semitones', 0.0)), 3)))
        else:
            out.append(dict(type=kind))
    return out


def rate(layers):
    """Seconds of the file read per second of the clip (1.0 without a varispeed layer)."""
    for ly in layers or []:
        if ly.get('type') == 'varispeed':
            return float(2.0 ** (float(ly.get('semitones', 0.0)) / 12.0))
    return 1.0


def gain_curve(points, n):
    """(n,) linear gain of a gain layer: straight lines in dB between the points, flat past the ends."""
    if n <= 0:
        return np.zeros(0, np.float32)
    pts = sorted(([float(u), float(db)] for u, db, *_ in points), key=lambda p: p[0])
    u = np.arange(n, dtype=np.float64) / (n - 1) if n > 1 else np.zeros(1)
    db = np.interp(u, [p[0] for p in pts], [p[1] for p in pts])
    return (10.0 ** (db / 20.0)).astype(np.float32)


def _read(x, off, n, r):
    """n frames of x from frame `off`, read at `r` file frames per output frame (linear interpolation), zero past the end."""
    if n <= 0:
        return np.zeros((0, x.shape[1] if x.ndim == 2 else 2), np.float32)
    if abs(r - 1.0) < 1e-9:
        seg = x[off:off + n]
        if len(seg) < n:
            seg = np.concatenate([seg, np.zeros((n - len(seg), x.shape[1]), np.float32)])
        return np.array(seg, np.float32, copy=True)
    pos = off + np.arange(n, dtype=np.float64) * r
    i0 = np.floor(pos).astype(np.int64)
    fr = (pos - i0)[:, None].astype(np.float32)
    def at(i):
        ok = (i >= 0) & (i < len(x))
        y = np.zeros((len(i), x.shape[1]), np.float32)
        y[ok] = x[i[ok]]
        return y
    return at(i0) * (1.0 - fr) + at(i0 + 1) * fr


def render(x, off, n, layers, key=None, read=None):
    """(n, 2) float32: the clip's audio from frame `off` of x for n frames, its layers applied in order.

    `key` (the file's identity, e.g. its path, mtime and rate) lets an unchanged clip come from the cache. `read`, when
    given, is (cache tag, fn() -> (n, 2) audio) that reads the file in place of the plain read (warp.py: warp markers)."""
    layers = layers or []
    ck = None
    if key is not None:
        ck = (key, int(off), int(n), json.dumps(layers, sort_keys=True), read[0] if read else None)
        hit = _CACHE.get(ck)
        if hit is not None:
            return hit
    y = np.array(read[1](), np.float32, copy=True) if read else _read(x, int(off), int(n), rate(layers))
    for ly in layers:
        kind = ly.get('type')
        if kind == 'gain':
            y *= gain_curve(ly.get('points') or [[0, 0]], len(y))[:, None]
        elif kind == 'reverse':
            y = np.ascontiguousarray(y[::-1])
        elif kind == 'normalise':
            pk = float(np.max(np.abs(y))) if len(y) else 0.0
            if pk > 1e-9:
                y *= np.float32(10.0 ** (float(ly.get('peak_db', -1.0)) / 20.0) / pk)
        elif kind == 'invert':
            y = -y
        elif kind == 'stretch':
            ratio = float(ly.get('ratio', 1.0))
            pitch_st = float(ly.get('pitch_st', 0.0))
            sr = float(ly.get('sr', 44100.0))
            if abs(ratio - 1.0) > 1e-4 or abs(pitch_st) > 1e-4:
                try:
                    import musicgen_dsp_rs as _rs
                    if hasattr(_rs, 'time_stretch_f32'):
                        y = np.asarray(_rs.time_stretch_f32(np.ascontiguousarray(y, dtype=np.float32), ratio, pitch_st, sr), dtype=np.float32)
                        continue
                except Exception:
                    pass
                m = max(1, int(round(len(y) * ratio)))
                idx = np.linspace(0, max(0, len(y) - 1), m)
                y = np.column_stack([np.interp(idx, np.arange(len(y)), y[:, c]) for c in range(y.shape[1])]).astype(np.float32)
    y = y.astype(np.float32, copy=False)
    if ck is not None:
        size = sum(v.nbytes for v in _CACHE.values())
        while _CACHE and size + y.nbytes > _CACHE_BYTES:
            old = next(iter(_CACHE))
            size -= _CACHE.pop(old).nbytes
        _CACHE[ck] = y
    return y


def split(note, at_beat, sec):
    """Two clips from one, cut at `at_beat` (inside it): [left, right], or None when the cut is not inside.

    `sec(beat)` is the tempo map's seconds. The file stretch each half reads follows the clip's varispeed and reverse; a
    gain envelope is cut where it stands; the left half keeps the fade-in and the right half the fade-out (each at most
    half its new length). A normalise layer normalises each half on its own."""
    t, d = float(note['t']), float(note.get('d', 1.0))
    if not t < at_beat < t + d:
        return None
    kw = dict(note.get('kw') or {})
    layers = kw.get('layers') or []
    if kw.get('warp'):
        return _split_warped(note, kw, layers, t, d, at_beat, sec)
    r = rate(layers)
    s0, s1, sa = float(sec(t)), float(sec(t + d)), float(sec(at_beat))
    left_s, whole_s = sa - s0, s1 - s0
    off = float(kw.get('offset_s', 0.0))
    rev = any(ly.get('type') == 'reverse' for ly in layers)
    a = left_s / whole_s if whole_s > 0 else 0.5

    def cut(pts, lo, hi):
        def g(u):
            return float(np.interp(u, [p[0] for p in pts], [p[1] for p in pts]))
        inside = [[(p[0] - lo) / (hi - lo), p[1]] for p in pts if lo < p[0] < hi]
        return [[0.0, round(g(lo), 2)]] + [[round(u, 4), db] for u, db in inside] + [[1.0, round(g(hi), 2)]]

    def half(t0, d0, offset, lo, hi, keep):
        k = {key: v for key, v in kw.items() if key not in ('fade_in', 'fade_out', 'offset_s', 'layers')}
        for f in keep:
            if kw.get(f):
                k[f] = round(min(float(kw[f]), d0 / 2), 4)
        if not (k.get('fade_in') or k.get('fade_out')):
            k.pop('fade_shape', None)
        if offset > 1e-6:
            k['offset_s'] = round(offset, 4)
        if layers:
            k['layers'] = [dict(ly, points=cut(sorted(ly['points'], key=lambda p: p[0]), lo, hi)) if ly.get('type') == 'gain' else dict(ly)
                           for ly in layers]
        out = {key: v for key, v in note.items() if key not in ('t', 'd', 'kw')}
        out.update(t=round(t0, 4), d=round(d0, 4))
        if k:
            out['kw'] = k
        return out

    lo_off, hi_off = (off + (whole_s - left_s) * r, off) if rev else (off, off + left_s * r)
    return [half(t, at_beat - t, lo_off, 0.0, a, ('fade_in',)),
            half(at_beat, t + d - at_beat, hi_off, a, 1.0, ('fade_out',))]


def _split_warped(note, kw, layers, t, d, at_beat, sec):
    """split() of a clip with warp markers (warp.py): each half keeps the markers on its side, the right half reads
    the file from where the warp has reached at the cut. A reversed warped clip is not cut (None)."""
    import warp
    if any(ly.get('type') == 'reverse' for ly in layers):
        return None
    w = kw['warp']
    a_rel = at_beat - t
    s0 = float(sec(t))
    f_cut = float(warp.file_seconds(w, [a_rel], lambda b: np.array([float(sec(t + float(v))) for v in np.atleast_1d(b)]) - s0)[0])
    mk = [[float(f), float(b)] for f, b, *_ in (w.get('markers') or [])]
    left_w = {k: v for k, v in (('markers', [p for p in mk if p[1] < a_rel - 1e-6]), ('source_bpm', w.get('source_bpm'))) if v}
    right_w = {k: v for k, v in (('markers', [[round(f - f_cut, 5), round(b - a_rel, 5)] for f, b in mk if b > a_rel + 1e-6 and f > f_cut]),
                                 ('source_bpm', w.get('source_bpm'))) if v}
    off = float(kw.get('offset_s', 0.0))
    whole_s = float(sec(t + d)) - s0
    a = (float(sec(at_beat)) - s0) / whole_s if whole_s > 0 else 0.5

    def half(t0, d0, offset, lo, hi, keep, ww):
        k = {key: v for key, v in kw.items() if key not in ('fade_in', 'fade_out', 'offset_s', 'layers', 'warp')}
        for f in keep:
            if kw.get(f):
                k[f] = round(min(float(kw[f]), d0 / 2), 4)
        if not (k.get('fade_in') or k.get('fade_out')):
            k.pop('fade_shape', None)
        if offset > 1e-6:
            k['offset_s'] = round(offset, 4)
        if ww:
            k['warp'] = ww
        if layers:
            k['layers'] = [dict(ly, points=_cut_points(sorted(ly['points'], key=lambda p: p[0]), lo, hi)) if ly.get('type') == 'gain' else dict(ly)
                           for ly in layers]
        out = {key: v for key, v in note.items() if key not in ('t', 'd', 'kw')}
        out.update(t=round(t0, 4), d=round(d0, 4))
        if k:
            out['kw'] = k
        return out

    return [half(t, a_rel, off, 0.0, a, ('fade_in',), left_w),
            half(at_beat, t + d - at_beat, off + f_cut, a, 1.0, ('fade_out',), right_w)]


def _cut_points(pts, lo, hi):
    def g(u):
        return float(np.interp(u, [p[0] for p in pts], [p[1] for p in pts]))
    inside = [[(p[0] - lo) / (hi - lo), p[1]] for p in pts if lo < p[0] < hi]
    return [[0.0, round(g(lo), 2)]] + [[round(u, 4), db] for u, db in inside] + [[1.0, round(g(hi), 2)]]
