"""Markers, the loop region and moves of whole sections, written in the score in beats.

Two small blocks a score may carry, beside `plan.sections`:

    "markers": [{"beat": 32, "name": "door opens"}, {"bar": 17, "name": "reprise"}]
    "loop":    {"a": 64, "b": 96}

A marker is a named place: `beat` (quarter-note beats, like every time in a score) or `bar` (1-based, through the meter
plan) with an optional `beat` inside that bar. Sections and `hits_at` are markers already; these are the cue points the
form does not name (a picture cut, a line of dialogue, a place to come back to). The loop is the range the mixer page
plays round and the range a render can be limited to.

Section moves change the form without rewriting a note. Each takes a section of `plan.sections` (bars, 1-based,
`end_bar` inclusive) and moves everything inside it, in every track, as one block:

    delete_section(score, "bridge")                 the bars go; what follows moves earlier
    copy_section(score, "chorus", before="outro")   a second chorus right before the outro (default: right after itself)
    move_section(score, "intro", before=None)       the intro moved to the end (before=None) or before another section

What moves with the bars: notes (a note that starts before the cut and rings into it is shortened to the cut), the
`automation` lanes, `hits_at`, `markers`, `fermata`, `elastic.breaths`, `tempo_points` and `dynamics` (the value on each
side of the join is kept), `meter_plan` (the meter after the join is the one the music had there), the other sections'
bars and seconds, a part's `spatial.trajectory` keyframes placed by bar, and the `loop` region. Anything placed in
seconds (`t_s`, a part's fade in seconds) does not move; `report` names it.

Every function returns a new score and leaves the one it was given as it was. Nothing here decides anything musical.

    python scripts/score_ops.py SCORE --delete-section bridge
    python scripts/score_ops.py SCORE --copy-section chorus --before outro --write
    python scripts/score_ops.py SCORE --move-section intro --to-end --write
    python scripts/score_ops.py SCORE --check
"""
import argparse
import copy
import json
import math
import os
import sys

EPS = 1e-6


# ------------------------------------------------------------------------------------------------ the bar map
def _bars(score, end=None):
    """[(start_beat, end_beat)] of every bar, far enough past the last note for a cut or an insert near the end."""
    import meter
    total = end if end is not None else meter._score_end(score)
    bars = meter.bar_map(score, total + 64.0)
    return [(float(b['start_beat']), float(b['end_beat'])) for b in bars]


def bar_beat(score, bar):
    """Beat where bar `bar` (1-based) starts."""
    bars = _bars(score)
    i = int(bar) - 1
    if i < 0:
        raise ValueError(f'bar {bar}: bars count from 1')
    if i >= len(bars):
        a, b = bars[-1]
        return b + (i - len(bars)) * (b - a)
    return bars[i][0]


def bar_index(score, beat):
    """0-based index of the bar that starts exactly at `beat`, or ValueError when `beat` is inside a bar."""
    for i, (a, _b) in enumerate(_bars(score, beat)):
        if abs(a - beat) < EPS:
            return i
        if a > beat:
            break
    raise ValueError(f'beat {beat:g} is not on a bar line')


def sections(score):
    """[{name, start_bar, end_bar, a, b}] of `plan.sections` with their beats, in order."""
    out = []
    for s in (score.get('plan') or {}).get('sections') or []:
        if not isinstance(s, dict) or s.get('start_bar') is None:
            continue
        sb = int(s['start_bar'])
        eb = int(s.get('end_bar', sb))
        out.append(dict(name=str(s.get('name', f'bar {sb}')), start_bar=sb, end_bar=eb,
                        a=bar_beat(score, sb), b=bar_beat(score, eb + 1)))
    return sorted(out, key=lambda x: x['a'])


def section_span(score, name):
    for s in sections(score):
        if s['name'] == name:
            return s['a'], s['b']
    names = ', '.join(s['name'] for s in sections(score)) or 'none'
    raise ValueError(f'no section "{name}" in plan.sections (the score has: {names})')


# ------------------------------------------------------------------------------------------------ markers and loop
def marker_beat(score, m):
    if not isinstance(m, dict):
        raise ValueError(f'{m!r}: a marker is {{"beat": b, "name": ...}} or {{"bar": n, "name": ...}}')
    if 'bar' in m:
        b = bar_beat(score, int(m['bar'])) + float(m.get('beat', 0.0))
    elif 'beat' in m:
        b = float(m['beat'])
    else:
        raise ValueError(f'{m!r}: place a marker with "beat" or "bar"')
    if not math.isfinite(b) or b < 0:
        raise ValueError(f'{m!r}: not a place in the piece')
    return b


def markers(score):
    """[{beat, name}] of the score's own markers, in order."""
    out = []
    for i, m in enumerate(score.get('markers') or []):
        out.append(dict(beat=round(marker_beat(score, m), 4), name=str(m.get('name') or f'mark {i + 1}')))
    return sorted(out, key=lambda m: m['beat'])


def loop(score):
    """(a, b) in beats, or None."""
    lp = score.get('loop')
    if not lp:
        return None
    a, b = float(lp['a']), float(lp['b'])
    return (a, b)


def problems(score):
    """What is wrong with `markers` and `loop`, as sentences (empty = good)."""
    out = []
    ms = score.get('markers')
    if ms is not None:
        if not isinstance(ms, list):
            out.append('markers: a list of {"beat" or "bar", "name"}')
        else:
            for i, m in enumerate(ms):
                try:
                    marker_beat(score, m)
                except (TypeError, ValueError) as exc:
                    out.append(f'markers[{i}]: {exc}')
                    continue
                if 'name' in m and not isinstance(m['name'], str):
                    out.append(f'markers[{i}]: "name" is text')
    lp = score.get('loop')
    if lp is not None:
        try:
            a, b = float(lp['a']), float(lp['b'])
            if not (math.isfinite(a) and math.isfinite(b)) or a < 0 or b <= a:
                out.append(f'loop: "a" ({a:g}) must be 0 or later and before "b" ({b:g})')
        except (KeyError, TypeError, ValueError):
            out.append('loop: {"a": beat, "b": beat}')
    return out


# ------------------------------------------------------------------------------------------------ the three primitives
# A "piece" is what lies in [a, b): every timed item relative to a, its length in beats and in bars.
def _interp(points, x):
    pts = sorted((float(p[0]), float(p[1])) for p in points)
    if not pts:
        return None
    if x <= pts[0][0]:
        return pts[0][1]
    for (b0, v0), (b1, v1) in zip(pts, pts[1:]):
        if b0 <= x <= b1:
            return v0 if b1 - b0 < EPS else v0 + (v1 - v0) * (x - b0) / (b1 - b0)
    return pts[-1][1]


def _dedupe(points):
    out = {}
    for p in sorted(points, key=lambda p: float(p[0])):
        out[round(float(p[0]), 4)] = [round(float(p[0]), 4)] + list(p[1:])
    return list(out.values())


def _meters(score):
    import meter
    return [(float(s['at_beat']), int(s['num']), int(s['den'])) for s in meter.plan_for(score)]


def _meter_at(meters, x):
    cur = meters[0]
    for m in meters:
        if m[0] <= x + EPS:
            cur = m
    return cur


def _set_meters(score, rows):
    rows = sorted(rows, key=lambda r: r[0])
    clean = []
    for at, num, den in rows:
        if clean and abs(clean[-1][0] - at) < EPS:
            clean[-1] = (at, num, den)
        elif not clean or (clean[-1][1], clean[-1][2]) != (num, den):
            clean.append((at, num, den))
    ts = score.get('ts') or [4, 4]
    if len(clean) == 1 and (clean[0][1], clean[0][2]) == (int(ts[0]), int(ts[1])):
        score.pop('meter_plan', None)
    else:
        score['meter_plan'] = [dict(at_beat=round(a, 4), num=n, den=d) for a, n, d in clean]


def _auto_points(score, lane):
    import automation as auto
    raw = auto.lane_points(lane)
    return [(p, auto.point(score, p)) for p in raw]


def extract(score, a, b, section=None):
    """The content of [a, b) as a piece (beats relative to a). Automation points placed on a section by name stay
    with that section, except those on `section` (the one being copied), which come along written in beats."""
    L = b - a
    nb = bar_index(score, b) - bar_index(score, a)
    piece = dict(len=L, bars=nb, notes={}, automation={}, hits=[], markers=[], fermata=[], breaths=[],
                 tempo=[], dynamics=[], meters=[], traj={})
    for tr in score.get('tracks') or []:
        name = str(tr.get('name'))
        piece['notes'][name] = [dict(copy.deepcopy(n), t=round(float(n['t']) - a, 4)) for n in tr.get('notes') or []
                                if a - EPS <= float(n['t']) < b - EPS]
        bb = float((score.get('ts') or [4, 4])[0])
        kfs = (((tr.get('spatial') or {}).get('trajectory') or {}).get('keyframes')) or []
        piece['traj'][name] = [dict(k, _rel=(float(k['bar']) - 1) * bb - a) for k in kfs
                               if isinstance(k, dict) and 'bar' in k and 'section' not in k and 't_s' not in k
                               and a - EPS <= (float(k['bar']) - 1) * bb < b - EPS]
    for tname, lanes in (score.get('automation') or {}).items():
        for param, lane in lanes.items():
            pts = [[round(bt - a, 4), v] + ([sh] if sh != 'linear' else []) for p, (bt, v, sh) in _auto_points(score, lane)
                   if a - EPS <= bt < b - EPS and not _other_section(p, section)]
            if pts:
                piece['automation'].setdefault(tname, {})[param] = pts
    piece['hits'] = [round(float(h) - a, 4) for h in score.get('hits_at') or [] if a - EPS <= float(h) < b - EPS]
    piece['markers'] = [dict(beat=round(m['beat'] - a, 4), name=m['name']) for m in markers(score)
                        if a - EPS <= m['beat'] < b - EPS]
    piece['fermata'] = [[round(float(f[0]) - a, 4)] + list(f[1:]) for f in score.get('fermata') or []
                        if a - EPS <= float(f[0]) < b - EPS]
    piece['breaths'] = [round(float(x) - a, 4) for x in (score.get('elastic') or {}).get('breaths') or []
                        if a - EPS <= float(x) < b - EPS]
    for key in ('tempo_points', 'dynamics'):
        pts = score.get(key) or []
        if pts:
            inside = [[round(float(p[0]) - a, 4), float(p[1])] for p in pts if a + EPS < float(p[0]) < b - EPS]
            piece['tempo' if key == 'tempo_points' else 'dynamics'] = [[0.0, _interp(pts, a)]] + inside
    ms = _meters(score)
    m0 = _meter_at(ms, a)
    piece['meters'] = [(0.0, m0[1], m0[2])] + [(m[0] - a, m[1], m[2]) for m in ms if a + EPS < m[0] < b - EPS]
    return piece


def _other_section(p, name):
    """A point placed on a section other than `name`: it follows its own section wherever that goes."""
    return isinstance(p, dict) and 'section' in p and p.get('section') != name


def _shift_auto_point(score, p, bt, delta, dbars):
    """A raw automation point moved by `delta` beats (= `dbars` bars), keeping the form it was written in."""
    if isinstance(p, dict):
        if 'section' in p:
            return copy.deepcopy(p)          # the section moves itself
        if 'bar' in p:
            return dict(p, bar=int(p['bar']) + dbars)
        if 'beat_abs' in p:
            return dict(p, beat_abs=round(float(p['beat_abs']) + delta, 4))
    q = list(p)
    q[0] = round(float(q[0]) + delta, 4)
    return q


def _write_lane(old_lane, pts):
    if isinstance(old_lane, dict):
        return dict(old_lane, points=pts)
    return pts


def remove(score, a, b, drop_section=None):
    """The score with [a, b) taken out and everything after it moved earlier. `drop_section` names the section that
    was [a, b): automation points placed on it go with it."""
    s = copy.deepcopy(score)
    L = b - a
    nb = bar_index(score, b) - bar_index(score, a)
    moved = lambda x: x - L if x >= b - EPS else x
    gone = lambda x: a - EPS <= x < b - EPS
    for tr in s.get('tracks') or []:
        notes = []
        for n in tr.get('notes') or []:
            t = float(n['t'])
            if gone(t):
                continue
            if t < a and t + float(n.get('d', 0)) > a + EPS:
                n = dict(n, d=round(a - t, 4))
            elif t >= b - EPS:
                n = dict(n, t=round(t - L, 4))
            notes.append(n)
        if 'notes' in tr:
            tr['notes'] = sorted(notes, key=lambda n: (float(n['t']), n.get('p', 0)))
        _move_traj(score, tr, a, b, L, mode='remove')
    auto = {}
    for tname, lanes in (score.get('automation') or {}).items():
        for param, lane in lanes.items():
            kept = []
            for p, (bt, v, sh) in _auto_points(score, lane):
                if isinstance(p, dict) and drop_section and p.get('section') == drop_section:
                    continue
                if _other_section(p, drop_section):
                    kept.append((moved(bt), copy.deepcopy(p)))
                    continue
                if gone(bt):
                    continue
                if bt >= b - EPS:
                    kept.append((bt - L, _shift_auto_point(score, p, bt, -L, -nb)))
                else:
                    kept.append((bt, copy.deepcopy(p)))
            if kept:
                auto.setdefault(tname, {})[param] = _write_lane(lane, [q for _b, q in sorted(kept, key=lambda x: x[0])])
    _put(s, 'automation', auto)
    _put(s, 'hits_at', [round(moved(float(h)), 4) for h in score.get('hits_at') or [] if not gone(float(h))])
    _put(s, 'markers', [_shift_marker(m, -L, -nb) for m in score.get('markers') or [] if not gone(marker_beat(score, m))
                        ] if score.get('markers') else None, keep_empty=bool(score.get('markers')))
    _put(s, 'fermata', [[round(moved(float(f[0])), 4)] + list(f[1:]) for f in score.get('fermata') or []
                        if not gone(float(f[0]))])
    if (score.get('elastic') or {}).get('breaths'):
        s['elastic']['breaths'] = [round(moved(float(x)), 4) for x in score['elastic']['breaths'] if not gone(float(x))]
    for key in ('tempo_points', 'dynamics'):
        pts = score.get(key) or []
        if pts:
            new = [[round(moved(float(p[0])), 4)] + list(p[1:]) for p in pts if not gone(float(p[0]))]
            new.append([round(a, 4), _interp(pts, b)])
            s[key] = _dedupe(new)
    ms = _meters(score)
    rows = [m for m in ms if m[0] < a - EPS] + [(a, *_meter_at(ms, b)[1:])] + [(m[0] - L, m[1], m[2]) for m in ms if m[0] >= b - EPS]
    _set_meters(s, rows)
    lp = loop(score)
    if lp:
        la, lb = moved(lp[0]) if not gone(lp[0]) else a, moved(lp[1]) if not gone(lp[1]) else a
        s['loop'] = dict(a=round(la, 4), b=round(lb, 4)) if lb - la > EPS else None
        if s['loop'] is None:
            s.pop('loop')
    _move_sections(s, score, a, b, nb, mode='remove', name=drop_section)
    return s


def insert(score, at, piece, section=None):
    """The score with `piece` placed at `at` (a bar line) and everything from `at` on moved later. `section` is
    {name, ...} to add to plan.sections for the inserted bars (a copy of a section)."""
    s = copy.deepcopy(score)
    L, nb = piece['len'], piece['bars']
    bar_index(score, at)
    moved = lambda x: x + L if x >= at - EPS else x
    for tr in s.get('tracks') or []:
        name = str(tr.get('name'))
        notes = []
        for n in tr.get('notes') or []:
            t = float(n['t'])
            if t < at - EPS and t + float(n.get('d', 0)) > at + EPS:
                n = dict(n, d=round(at - t, 4))
            elif t >= at - EPS:
                n = dict(n, t=round(t + L, 4))
            notes.append(n)
        notes += [dict(copy.deepcopy(n), t=round(float(n['t']) + at, 4)) for n in piece['notes'].get(name, [])]
        if 'notes' in tr:
            tr['notes'] = sorted(notes, key=lambda n: (float(n['t']), n.get('p', 0)))
        _move_traj(score, tr, at, at, L, mode='insert', extra=piece['traj'].get(name, []))
    auto = {}
    for tname, lanes in (score.get('automation') or {}).items():
        for param, lane in lanes.items():
            kept = []
            for p, (bt, v, sh) in _auto_points(score, lane):
                if bt >= at - EPS:
                    kept.append((bt + L, _shift_auto_point(score, p, bt, L, nb)))
                else:
                    kept.append((bt, copy.deepcopy(p)))
            for q in (piece['automation'].get(tname) or {}).get(param, []):
                kept.append((q[0] + at, [round(q[0] + at, 4)] + q[1:]))
            if kept:
                auto.setdefault(tname, {})[param] = _write_lane(lane, [q for _b, q in sorted(kept, key=lambda x: x[0])])
    for tname, lanes in piece['automation'].items():           # lanes the score did not have at the target
        for param, pts in lanes.items():
            if param not in auto.get(tname, {}):
                auto.setdefault(tname, {})[param] = [[round(q[0] + at, 4)] + q[1:] for q in pts]
    _put(s, 'automation', auto)
    _put(s, 'hits_at', sorted([round(moved(float(h)), 4) for h in score.get('hits_at') or []] +
                              [round(h + at, 4) for h in piece['hits']]))
    if score.get('markers') or piece['markers']:
        s['markers'] = [_shift_marker(m, L, nb) if marker_beat(score, m) >= at - EPS else copy.deepcopy(m)
                        for m in score.get('markers') or []] + [dict(beat=round(m['beat'] + at, 4), name=m['name'])
                                                                for m in piece['markers']]
    _put(s, 'fermata', sorted([[round(moved(float(f[0])), 4)] + list(f[1:]) for f in score.get('fermata') or []] +
                              [[round(f[0] + at, 4)] + list(f[1:]) for f in piece['fermata']], key=lambda f: f[0]))
    if (score.get('elastic') or {}).get('breaths') or piece['breaths']:
        s.setdefault('elastic', {})['breaths'] = sorted([round(moved(float(x)), 4) for x in (score.get('elastic') or {}).get('breaths') or []] +
                                                        [round(x + at, 4) for x in piece['breaths']])
    for key, pk in (('tempo_points', 'tempo'), ('dynamics', 'dynamics')):
        pts = score.get(key) or []
        if pts:
            new = [[round(moved(float(p[0])), 4)] + list(p[1:]) for p in pts]
            new += [[round(q[0] + at, 4), q[1]] for q in piece[pk]]
            new.append([round(at + L, 4), _interp(pts, at)])
            s[key] = _dedupe(new)
    ms = _meters(score)
    rows = [m for m in ms if m[0] < at - EPS] + [(m[0] + at, m[1], m[2]) for m in piece['meters']] + \
           [(at + L, *_meter_at(ms, at)[1:])] + [(m[0] + L, m[1], m[2]) for m in ms if m[0] >= at - EPS]
    _set_meters(s, rows)
    if s.get('markers'):
        s['markers'].sort(key=lambda m: _marker_sort(s, m))
    lp = loop(score)
    if lp:
        s['loop'] = dict(a=round(moved(lp[0]), 4), b=round(lp[1] + L if lp[1] > at + EPS else lp[1], 4))
    _move_sections(s, score, at, at, nb, mode='insert', new_section=section)
    return s


def _marker_sort(s, m):
    try:
        return marker_beat(s, m)
    except ValueError:
        return 0.0


def _shift_marker(m, delta, dbars):
    if 'bar' in m:
        return dict(m, bar=int(m['bar']) + dbars)
    return dict(m, beat=round(float(m['beat']) + delta, 4))


def _put(s, key, value, keep_empty=False):
    if value:
        s[key] = value
    elif not keep_empty:
        s.pop(key, None)
    else:
        s[key] = []


def _move_traj(score, tr, a, b, L, mode, extra=()):
    traj = ((tr.get('spatial') or {}).get('trajectory') or {})
    kfs = traj.get('keyframes')
    if not isinstance(kfs, list) or not (kfs or extra):
        return
    bb = float((score.get('ts') or [4, 4])[0])
    out = []
    for k in kfs:
        if not isinstance(k, dict) or 'bar' not in k or 'section' in k or 't_s' in k:
            out.append(k)
            continue
        beat = (float(k['bar']) - 1) * bb
        if mode == 'remove':
            if a - EPS <= beat < b - EPS:
                continue
            if beat >= b - EPS:
                beat -= L
        elif beat >= a - EPS:
            beat += L
        out.append(dict(k, bar=round(1 + beat / bb, 4)))
    for k in extra:
        k = dict(k)
        rel = k.pop('_rel')
        out.append(dict(k, bar=round(1 + (a + rel) / bb, 4)))
    out.sort(key=lambda k: float(k.get('bar', 0)) if isinstance(k, dict) and 'bar' in k and 'section' not in k else 0)
    traj['keyframes'] = out


def _move_sections(s, old, a, b, nb, mode, name=None, new_section=None):
    plan = s.get('plan')
    if not isinstance(plan, dict) or not plan.get('sections'):
        return
    ia = bar_index(old, a) + 1                       # 1-based bar where the change happens
    secs = []
    for sec in plan['sections']:
        if not isinstance(sec, dict) or sec.get('start_bar') is None:
            secs.append(sec)
            continue
        sb, eb = int(sec['start_bar']), int(sec.get('end_bar', sec['start_bar']))
        if mode == 'remove':
            if sec.get('name') == name or (sb >= ia and eb < ia + nb):
                continue
            if sb >= ia + nb:
                sec = dict(sec, start_bar=sb - nb, end_bar=eb - nb)
            elif eb >= ia:                           # a section the cut runs through gets shorter
                sec = dict(sec, end_bar=max(sb, eb - nb))
        else:
            if sb >= ia:
                sec = dict(sec, start_bar=sb + nb, end_bar=eb + nb)
            elif eb >= ia:
                sec = dict(sec, end_bar=eb + nb)
        secs.append(sec)
    if new_section:
        secs.append(dict(new_section, start_bar=ia, end_bar=ia + nb - 1))
    secs.sort(key=lambda x: int(x.get('start_bar', 0)) if isinstance(x, dict) else 0)
    plan['sections'] = secs
    _section_seconds(s)


def _section_seconds(s):
    """A section that carried start_s/end_s gets them again from the new bars (the tempo map is the engine's)."""
    secs = (s.get('plan') or {}).get('sections') or []
    if not any(isinstance(x, dict) and ('start_s' in x or 'end_s' in x) for x in secs):
        return
    try:
        import humanize
        import gate_clock
        tm = gate_clock.render_tempo_map(s)
    except Exception:
        for x in secs:
            if isinstance(x, dict):
                x.pop('start_s', None)
                x.pop('end_s', None)
        return
    for x in secs:
        if isinstance(x, dict) and x.get('start_bar') is not None:
            x['start_s'] = round(float(tm.sec(bar_beat(s, int(x['start_bar'])))), 4)
            x['end_s'] = round(float(tm.sec(bar_beat(s, int(x.get('end_bar', x['start_bar'])) + 1))), 4)


# ------------------------------------------------------------------------------------------------ section moves
def _need_notes(score):
    if any(isinstance(t, dict) and 'notes' not in t for t in score.get('tracks') or []):
        raise ValueError('a part of this score has no notes yet (it is written as lines or events): move sections in '
                         'the arrangement it is built from, or after it is resolved to notes')


def _unique(score, name):
    names = {s['name'] for s in sections(score)}
    if name not in names:
        return name
    i = 2
    while f'{name} {i}' in names:
        i += 1
    return f'{name} {i}'


def _section_row(score, name):
    for sec in (score.get('plan') or {}).get('sections') or []:
        if isinstance(sec, dict) and sec.get('name') == name:
            return sec
    return {}


def _target(score, before):
    if before is None:                               # the end of the form, or the bar after the last note
        secs = sections(score)
        return max(x['b'] for x in secs) if secs else _round_up_bar(score)
    return section_span(score, before)[0]


def _round_up_bar(score):
    import meter
    end = meter._score_end(score)
    for a, b in _bars(score):
        if a >= end - EPS:
            return a
    return end


def delete_section(score, name):
    _need_notes(score)
    a, b = section_span(score, name)
    return remove(score, a, b, drop_section=name)


def copy_section(score, name, before=None, after_itself=True):
    """A copy of section `name`, right after itself (default) or before section `before` ('end' = at the end)."""
    _need_notes(score)
    a, b = section_span(score, name)
    piece = extract(score, a, b, section=name)
    if before == 'end':
        at = _target(score, None)
    elif before is not None:
        at = _target(score, before)
    else:
        at = b
    row = {k: v for k, v in _section_row(score, name).items() if k not in ('start_bar', 'end_bar', 'start_s', 'end_s')}
    row['name'] = _unique(score, name)
    return insert(score, at, piece, section=row)


def move_section(score, name, before=None):
    """Section `name` moved before section `before`, or to the end when `before` is None."""
    _need_notes(score)
    a, b = section_span(score, name)
    if before == name:
        raise ValueError(f'"{name}" cannot move before itself')
    at = _target(score, before)
    if a - EPS <= at <= b + EPS:
        return copy.deepcopy(score)                  # already there
    piece = extract(score, a, b, section=name)
    row = {k: v for k, v in _section_row(score, name).items() if k not in ('start_bar', 'end_bar', 'start_s', 'end_s')}
    s = remove(score, a, b, drop_section=name)
    if at > b:
        at -= (b - a)
    s = insert(s, at, piece, section=row)
    # automation placed on the moved section by name keeps working: put those points back on it
    for tname, lanes in (score.get('automation') or {}).items():
        for param, lane in lanes.items():
            import automation as auto
            mine = [p for p in auto.lane_points(lane) if isinstance(p, dict) and p.get('section') == name]
            if not mine:
                continue
            tgt = s.setdefault('automation', {}).setdefault(tname, {})
            cur = tgt.get(param)
            pts = auto.lane_points(cur) if cur is not None else []
            taken = {round(auto.point(s, m)[0], 4) for m in mine}
            keep = [q for q in pts if round(auto.point(s, q)[0], 4) not in taken]
            merged = sorted(keep + [copy.deepcopy(m) for m in mine], key=lambda q: auto.point(s, q)[0])
            tgt[param] = _write_lane(cur, merged) if cur is not None else merged
    return s


def _tidy_lanes(s):
    """Two points a move brought onto one beat: the one written by bar or section wins, else the later one."""
    import automation as auto
    for lanes in (s.get('automation') or {}).values():
        for param, lane in list(lanes.items()):
            pts = auto.lane_points(lane)
            by = {}
            for q in pts:
                k = round(auto.point(s, q)[0], 4)
                if k in by and isinstance(by[k], dict) and not isinstance(q, dict):
                    continue
                by[k] = q
            if len(by) != len(pts):
                lanes[param] = _write_lane(lane, [by[k] for k in sorted(by)])
    return s


def apply(score, op):
    """One operation from the mixer page or the command line: {"op": "delete"|"copy"|"move", "section": name,
    "before": name | "end" | None}."""
    kind = op.get('op')
    name = op.get('section')
    if not name:
        raise ValueError('a section move needs "section"')
    if kind == 'delete':
        return _tidy_lanes(delete_section(score, name))
    if kind == 'copy':
        return _tidy_lanes(copy_section(score, name, before=op.get('before')))
    if kind == 'move':
        before = op.get('before')
        return _tidy_lanes(move_section(score, name, before=None if before in (None, 'end') else before))
    raise ValueError(f'"op" is delete, copy or move, not {kind!r}')


def report(old, new):
    """Lines on what a move changed and what it could not move (things placed in seconds)."""
    lines = []
    import meter
    lines.append(f'length: {meter._score_end(old):g} -> {meter._score_end(new):g} beats')
    lines.append('sections: ' + ', '.join(f"{s['name']} {s['start_bar']}-{s['end_bar']}" for s in sections(new)))
    secs_t = [t.get('name') for t in new.get('tracks') or []
              if any(isinstance(k, dict) and 't_s' in k
                     for k in (((t.get('spatial') or {}).get('trajectory') or {}).get('keyframes') or []))]
    if secs_t:
        lines.append('placed in seconds, not moved: spatial keyframes of ' + ', '.join(secs_t))
    if any(isinstance(x, dict) and x.get('start_s') is not None and x.get('start_bar') is None
           for x in (new.get('plan') or {}).get('sections') or []):
        lines.append('sections placed only in seconds were not moved')
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('score')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--delete-section')
    g.add_argument('--copy-section')
    g.add_argument('--move-section')
    g.add_argument('--check', action='store_true', help='check markers and loop, list sections')
    ap.add_argument('--before', help='the section to land before')
    ap.add_argument('--to-end', action='store_true', help='land at the end of the piece')
    ap.add_argument('--write', action='store_true', help='write the score (a copy is kept as <score>.bak.json)')
    a = ap.parse_args(argv)
    with open(a.score) as fh:
        score = json.load(fh)
    if a.check:
        bad = problems(score)
        for s in sections(score):
            print(f"{s['name']}: bars {s['start_bar']}-{s['end_bar']} (beats {s['a']:g}-{s['b']:g})")
        for m in markers(score):
            print(f"marker {m['name']}: beat {m['beat']:g}")
        if loop(score):
            print('loop: beats %g-%g' % loop(score))
        for p in bad:
            print('PROBLEM', p)
        return 1 if bad else 0
    before = 'end' if a.to_end else a.before
    if a.delete_section:
        op = dict(op='delete', section=a.delete_section)
    elif a.copy_section:
        op = dict(op='copy', section=a.copy_section, before=before)
    else:
        op = dict(op='move', section=a.move_section, before=before)
    try:
        new = apply(score, op)
    except ValueError as exc:
        print(f'refused: {exc}', file=sys.stderr)
        return 2
    for line in report(score, new):
        print(line)
    if a.write:
        bak = os.path.splitext(a.score)[0] + '.bak.json'
        with open(bak, 'w') as fh:
            json.dump(score, fh, indent=1)
        with open(a.score, 'w') as fh:
            json.dump(new, fh, indent=1)
        print(f'written; the score before is {bak}')
    else:
        print('dry run: add --write to write it')
    return 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
