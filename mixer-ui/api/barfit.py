"""barfit.py - put a bar line on a picture hit: the tempo points that make bar N's downbeat land at a time.

A composer scoring to picture fits the music to the cut, not the cut to the music: the tempo from an earlier bar line
(the anchor) to the hit's bar is changed so that bar's downbeat falls on the hit, and the tempo written after it
comes back. Everything before the anchor stays where it is, so hits fitted earlier (left to right) keep their bars.

  fit(pid, body)   {t, bar?, anchor_bar?, after_t?, tempo_points?, keep?, score?} -> the fitted tempo points

  t             where the bar line must fall: timeline seconds (the page adds the picture offset to the hit's time)
  bar           the bar whose downbeat goes there; by default the bar line nearest t now
  anchor_bar    the bar line that stays put; by default the last bar line at or before `after_t` (the hit before this
                one, which was fitted first), else bar 1
  tempo_points  the page's unsaved tempo points, when it has some (they are what it shows); else the score's own
  keep          {track: [beats]}: notes that belong to the picture, not to the bar (sound effects, the hit stingers):
                answered with the beats that keep each one at the same second under the new tempo

Times are the engine's own (humanize_engine.timemap.tempo_map_for: the written tempo with the score's rubato, wander
and closing ritardando), the same map the page's ruler and the render use, so the bar lands where it is heard.
The tempo between the anchor and the bar is one constant tempo, solved against that map to well under a millisecond.

Nothing is written here: the page stages the answer as its tempo points and the moved notes, shows them in the save
plan, and the ordinary save writes them (backed up, as every save is).
"""
import json
import os

from common import ENGINE_LOCK
from projects import pick_score, project_dir

BPM_RANGE = (20.0, 400.0)       # the range edits.py accepts for a tempo point
STEP_BEATS = 1 / 16             # the tempo changes over a sixteenth of a beat: a step at the bar line, as a click track
MAX_BARS = 20000
TOL_S = 0.0002
LOUD_CHANGE = 0.08              # a tempo change above 8 % is heard as one: the answer says so


def _bpm_at(points, bpm, beat):
    """The written tempo at a beat: tempo points interpolated linearly (TempoMap's own rule, clamped at the ends)."""
    if not points:
        return float(bpm)
    pts = sorted((float(b), float(v)) for b, v in points)
    if beat <= pts[0][0]:
        return pts[0][1]
    for (b0, v0), (b1, v1) in zip(pts, pts[1:]):
        if b0 <= beat <= b1:
            return v0 if b1 == b0 else v0 + (v1 - v0) * (beat - b0) / (b1 - b0)
    return pts[-1][1]


def _points_with(points, bpm, a, b, x):
    """`points` with the span [a, b] set to the constant tempo x and the written tempo resumed after b."""
    old = sorted([float(p[0]), float(p[1])] for p in points or [])
    old_a, old_b = _bpm_at(old, bpm, a), _bpm_at(old, bpm, b)
    eps = 1e-6
    out = [p for p in old if p[0] < a - eps or p[0] > b + STEP_BEATS + eps]
    if a > eps:
        out.append([a, old_a])
        out.append([a + STEP_BEATS, x])
    else:
        out.append([0.0, x])
    out.append([b, x])
    out.append([b + STEP_BEATS, old_b])
    if not points and not any(p[0] < a - eps for p in out) and a > eps:
        out.insert(0, [0.0, float(bpm)])
    return sorted([round(p[0], 4), round(p[1], 3)] for p in out)


def _bar_beats(score):
    """bar number (1-based) -> its first beat, from the score's meter plan."""
    import daw_session
    import meter
    plan = meter.plan_for(score)
    return lambda n: daw_session._bar_beat(plan, n)


def fit(pid, body):
    body = body or {}
    pdir = project_dir(pid)
    try:
        t = float(body['t'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('t (the timeline second the bar line must fall on) is required') from None
    if not t > 0:
        raise ValueError('a bar line can be fitted to a time after the start only')
    with ENGINE_LOCK:
        from humanize_engine.timemap import tempo_map_for
        path, _ = pick_score(pdir, body.get('score'))
        if not path:
            raise ValueError('this project has no score yet, so it has no bar lines to fit')
        with open(path, encoding='utf-8') as fh:
            score = json.load(fh)
        bpm = float(score.get('bpm') or 120.0)
        if body.get('tempo_points') is not None:
            tp = body['tempo_points']
            if not isinstance(tp, list):
                raise ValueError('tempo_points is a list of [beat, bpm]')
            score['tempo_points'] = [[float(p[0]), float(p[1])] for p in tp]
        points = score.get('tempo_points') or []
        tm0 = tempo_map_for(score)
        sec0 = lambda b: float(tm0.sec(b))
        bar_beat = _bar_beats(score)

        def nearest_bar(at):
            best = None
            for n in range(1, MAX_BARS):
                b = bar_beat(n)
                if b is None:
                    break
                d = abs(sec0(b) - at)
                if best is None or d < best[0]:
                    best = (d, n)
                elif sec0(b) > at:
                    break
            return best[1]

        def bar_at_or_before(at):
            last = 1
            for n in range(1, MAX_BARS):
                b = bar_beat(n)
                if b is None or sec0(b) > at + 0.005:
                    break
                last = n
            return last

        bar = int(body['bar']) if body.get('bar') is not None else nearest_bar(t)
        if body.get('anchor_bar') is not None:
            anchor = int(body['anchor_bar'])
        elif body.get('after_t') is not None and float(body['after_t']) < t:
            anchor = bar_at_or_before(float(body['after_t']))
        else:
            anchor = 1
        if anchor >= bar:
            anchor = max(1, bar - 1)
        if bar < 2:
            raise ValueError('bar 1 starts the piece at 0 s and cannot move: fit a later bar')
        a, b = bar_beat(anchor), bar_beat(bar)
        ta, was = sec0(a), sec0(b)
        if t <= ta + 0.05:
            raise ValueError(f'the time {t:.3f} s is not after bar {anchor} ({ta:.3f} s), which stays where it is: '
                             'fit an earlier hit first, or choose an earlier anchor bar')

        def landed(x):
            return float(tempo_map_for(dict(score, tempo_points=_points_with(points, bpm, a, b, x))).sec(b))

        written = 60.0 * (b - a) / max(1e-9, sum(60.0 / _bpm_at(points, bpm, a + (k + 0.5) * (b - a) / 64) * (b - a) / 64
                                                 for k in range(64)))
        x0 = min(BPM_RANGE[1], max(BPM_RANGE[0], written * (was - ta) / (t - ta)))
        f0 = landed(x0) - t
        x1 = min(BPM_RANGE[1], max(BPM_RANGE[0], x0 * (1.0 + (f0 / max(1e-6, t - ta)))))
        f1 = landed(x1) - t
        x, err = (x0, f0) if abs(f0) < abs(f1) else (x1, f1)
        for _ in range(16):
            if abs(f1) < TOL_S or f1 == f0:
                break
            x2 = x1 - f1 * (x1 - x0) / (f1 - f0)
            x2 = min(BPM_RANGE[1], max(BPM_RANGE[0], x2))
            x0, f0, x1, f1 = x1, f1, x2, landed(x2) - t
            if abs(f1) < abs(err):
                x, err = x1, f1
        x = round(x, 3)
        new_points = _points_with(points, bpm, a, b, x)
        tm1 = tempo_map_for(dict(score, tempo_points=new_points))
        err = float(tm1.sec(b)) - t
        if not BPM_RANGE[0] < x < BPM_RANGE[1] or abs(err) > 0.002:
            raise ValueError(f'bar {bar} cannot land at {t:.3f} s from bar {anchor}: it would need a tempo outside '
                             f'{BPM_RANGE[0]:g}-{BPM_RANGE[1]:g} bpm. Choose another bar or anchor')
        keep = {}
        for name, beats in (body.get('keep') or {}).items():
            if not isinstance(beats, list):
                raise ValueError(f'keep.{name} is a list of beats')
            keep[name] = [round(max(0.0, float(tm1.beat(float(tm0.sec(float(q)))))), 4) for q in beats]
        change = x / written - 1.0
        notes = []
        if abs(change) > LOUD_CHANGE:
            notes.append(f'the tempo from bar {anchor} to bar {bar} changes by {change * 100:+.1f} %, which is heard as a '
                         'tempo change: an earlier anchor bar spreads it over more bars')
        return dict(ok=True, bar=bar, beat=round(b, 4), anchor_bar=anchor, anchor_beat=round(a, 4),
                    anchor_t=round(ta, 4), t=round(t, 4), was_t=round(was, 4), moved_s=round(t - was, 4),
                    bpm=x, written_bpm=round(written, 3), change_pct=round(change * 100, 2), error_ms=round(err * 1000, 3),
                    tempo_points=new_points, keep=keep, notes=notes, score=os.path.basename(path))
