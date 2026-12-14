# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""daw_automation.py - the score's moving settings, as a DAW can hold them.

The render reads a part's automation (`automation.py`), its modifiers and the mix macros (`modifiers.py`) as curves in
seconds on the renderer's own clock. A DAWproject session holds automation as points on a channel parameter, with two
kinds of segment only: `linear` and `hold`. This module turns the first into the second, and nothing else:

    gain_db   -> the channel's Volume (dB): the part's level in the session plus the lane, as the render adds them
    pan       -> the channel's Pan (0..1 normalised): (balance + 1) / 2. A part placed by its `spatial` block does not
                 play its pan lane in the render, so it is not written either, and the report says so
    send      -> the room send's Volume (0..1 normalised): the part's send times the lane's factor
    fx.<i>.<p> -> not a lane: the effect has no device in the format, so the lane is printed into the part's bounce
                 (daw_export.bounce_track) and the report says so

Curved segments (`exp`, `log`, `s`) are sampled into short straight segments that stay within a small tolerance of the
curve; `step` becomes a `hold` point. A modifier's curve (50 values a second) is thinned to the points that matter.

Times are seconds on the render's clock (`humanize.tempo_map_for`, the one `mix_engine.bus` uses), so a move lands on
the audio it moved in the render, rubato and tempo points included. Without the humanize engine the lanes fall back to
the score's beats and the session's tempo map, and the report says which.
"""
from __future__ import annotations

import math

import automation

CURVE_STEPS = 8                                   # straight segments per curved segment before thinning
TOLERANCE = {'gain_db': 0.1, 'pan': 0.005, 'send': 0.005}   # in each param's own unit, before conversion
CHANNEL_PARAMS = ('gain_db', 'pan', 'send')


# ------------------------------------------------------------------------------------------------ reading the score
def score_lanes(score, stems=None, sr=48000, statics=None):
    """{'time_unit': 'seconds' | 'beats', 'lanes': {track: {param: [[t, v, shape], ...]}}, 'notes': [...]}.

    Seconds go through the renderer's tempo map and include the modifiers and macros, as `bus._attach_automation`
    builds them. `stems` ({name: (frames, 2) audio from 0 s}) feeds modifier followers; without it a follower rests.
    `statics` ({track: {'pan': p}}) is each part's own setting where it has no lane (the resolved pan, as the mix has it).
    Never raises: a score whose automation does not read is reported and exports with no lanes.
    """
    notes = []
    if not (score or {}).get('automation') and not (score or {}).get('modifiers') and not (score or {}).get('macros'):
        return dict(time_unit='seconds', lanes={}, notes=notes)
    bad = automation.problems(score)
    if bad:
        return dict(time_unit='seconds', lanes={}, notes=['automation not exported: ' + '; '.join(bad)])
    try:
        import humanize as hz
        tm = hz.tempo_map_for(score, seed=score.get('seed', 7))
    except Exception as exc:                      # no humanize engine: beats, on the session's own tempo map
        notes.append(f'render clock unavailable ({exc}): lanes are written in beats on the score tempo, '
                     'and modifiers and macros are not exported')
        return dict(time_unit='beats', lanes=automation.lanes(score), notes=notes)
    lanes_s = automation.to_seconds(score, tm)
    if score.get('modifiers') or score.get('macros'):
        try:
            import modifiers
            bad = modifiers.problems(score)
            if bad:
                notes.append('modifiers not exported: ' + '; '.join(bad))
            else:
                statics = statics if statics is not None else {
                    str(t.get('name') or t.get('instrument')): {'pan': float(t.get('pan') or 0.0)}
                    for t in score.get('tracks') or [] if isinstance(t, dict)}
                dur = max([len(v) for v in (stems or {}).values()] + [0]) / float(sr)
                lanes_s, more = modifiers.apply(score, tm, lanes_s, statics, dur, stems=stems, sr=sr)
                notes.extend(more)
        except Exception as exc:
            notes.append(f'modifiers not exported ({exc})')
    return dict(time_unit='seconds', lanes=lanes_s, notes=notes)


def needs_followers(score):
    """True when a modifier follows a part's level, so the stems have to be read to evaluate it."""
    for ml in ((score or {}).get('modifiers') or {}).values():
        for m in ml or []:
            if isinstance(m, dict) and m.get('type') == 'follower':
                return True
    return False


# ------------------------------------------------------------------------------------------------ curves -> points
def _sample(points):
    """[[t, v, shape], ...] with every curved segment replaced by straight pieces. Returns [(t, v, hold)]."""
    out = []
    for i, p in enumerate(points):
        t, v = float(p[0]), float(p[1])
        sh = p[2] if len(p) > 2 else 'linear'
        out.append((t, v, sh == 'step'))
        if i + 1 < len(points) and sh in ('exp', 'log', 's'):
            t1, v1 = float(points[i + 1][0]), float(points[i + 1][1])
            for k in range(1, CURVE_STEPS):
                u = k / float(CURVE_STEPS)
                out.append((t + (t1 - t) * u, v + (v1 - v) * float(automation.shape(u, sh)), False))
    return out


def _thin(pts, tol):
    """Drop points on a straight run that a line through their neighbours already passes within `tol` of
    (Ramer-Douglas-Peucker over each run between hold points). Hold points and the ends always stay."""
    if len(pts) <= 2:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    for i, p in enumerate(pts):
        if p[2] or (i > 0 and pts[i - 1][2]):
            keep[i] = True
    anchors = [i for i, k in enumerate(keep) if k]
    for a, b in zip(anchors, anchors[1:]):
        stack = [(a, b)]
        while stack:
            lo, hi = stack.pop()
            if hi - lo < 2:
                continue
            t0, v0 = pts[lo][0], pts[lo][1]
            t1, v1 = pts[hi][0], pts[hi][1]
            span = (t1 - t0) or 1e-12
            worst, at = -1.0, None
            for j in range(lo + 1, hi):
                line = v0 + (v1 - v0) * (pts[j][0] - t0) / span
                d = abs(pts[j][1] - line)
                if d > worst:
                    worst, at = d, j
            if worst > tol:
                keep[at] = True
                stack.append((lo, at))
                stack.append((at, hi))
    return [p for p, k in zip(pts, keep) if k]


def channel_points(param, points, static):
    """One lane as [(time, value, hold)] in the DAWproject parameter's own unit.

    `static` is the parameter as the session writes it: the channel level in dB for gain_db, the send level (0..1)
    for send; pan needs none. Values are kept inside the parameter's range."""
    pts = _thin(_sample(points), TOLERANCE.get(param, 0.0))
    out = []
    for t, v, hold in pts:
        if param == 'gain_db':
            val = float(static) + v
        elif param == 'pan':
            val = (max(-1.0, min(1.0, v)) + 1.0) / 2.0
        elif param == 'send':
            val = max(0.0, min(1.0, float(static) * max(0.0, v)))
        else:
            raise ValueError(f'{param}: not a channel parameter')
        if not math.isfinite(val):
            continue
        out.append((round(float(t), 6), round(val, 6), bool(hold)))
    return out


def plan(session, lanes):
    """What each track's lanes become: {track: {'write': {param: points}, 'print': [params], 'skip': [(param, why)]}}.

    `session` is daw_session.build's result with `level_db` on each track (the channel level the session writes) and
    `bounced` where the part is printed; `lanes` is score_lanes(...)['lanes']."""
    by_name = {tr['name']: tr for tr in session['tracks']}
    out = {}
    for tname, params in (lanes or {}).items():
        tr = by_name.get(str(tname))
        if tr is None:
            out[str(tname)] = dict(write={}, print=[], skip=[(p, 'no track of that name in the session')
                                                            for p in params])
            continue
        rec = dict(write={}, print=[], skip=[])
        for param, pts in params.items():
            if not pts:
                continue
            if param.startswith('fx.'):
                if tr.get('bounced'):
                    rec['print'].append(param)
                else:
                    rec['skip'].append((param, 'an effect parameter has no device in the format, and the part '
                                               'could not be bounced'))
                continue
            if param not in CHANNEL_PARAMS:
                rec['skip'].append((param, 'not a channel parameter'))
                continue
            if not tr.get('audio'):
                rec['skip'].append((param, 'the part has no audio track in the session'))
                continue
            if param == 'pan' and tr.get('spatial'):
                rec['skip'].append((param, 'the part is placed by its spatial block, so the render does not play '
                                           'its pan lane either'))
                continue
            if param == 'send' and float(tr.get('send') or 0.0) <= 0.0:
                rec['skip'].append((param, 'the part has no room send to move'))
                continue
            static = tr.get('level_db', tr.get('gain_db', 0.0)) if param == 'gain_db' else tr.get('send', 0.0)
            rec['write'][param] = channel_points(param, pts, static)
        out[str(tname)] = rec
    return out
