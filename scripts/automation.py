"""Track automation: a part's level, pan, reverb send and effect parameters moving over the piece.

A score may carry one top-level block, written in beats like everything else in a score, so a tempo or meter change
moves every point with the music:

    "automation": {
      "<track>": {
        "gain_db": [[0, -6], [16, 0, "s"], {"bar": 25, "v": -3}, {"section": "outro", "edge": "end", "v": -24}],
        "pan":     [[0, -0.4], [32, 0.4]],
        "send":    {"points": [[48, 1.0], [56, 1.8, "exp"]]},
        "fx.0.wet_db": [[0, -18], [64, -6, "s"]]
      }
    }

A point is `[beat, value]` or `[beat, value, shape]`, or an object placed by bar (`{"bar": 9, "beat": 0, "v": ...}`,
bars counted from 1 through the meter plan) or by a section of `plan.sections` (`{"section": "B", "edge": "start" |
"end", "beats": -2, "v": ...}`). `shape` belongs to the segment that leaves the point:

    linear  straight line                 exp   slow start, fast arrival (a swell)
    log     fast start, slow arrival      s     eased at both ends (a breath)
    step    holds the value, jumps at the next point

Before the first point a lane holds the first value; after the last point, the last value.

What each parameter means (the render and the browser preview read it the same way):

    gain_db     dB added to the part's level (0 = as mixed). -60..+12.
    pan         the balance of a part with no `spatial` block, -1 (left) .. +1 (right); replaces its `pan` while the
                lane runs. A placed part moves through `spatial.trajectory` instead (preflight says so).
    send        a factor on the part's reverb send, 0..2 (1 = as mixed): open the room at a phrase end, dry a line.
    fx.<i>.<p>  parameter <p> of effect <i> of the part's `fx` chain, inside that parameter's own range. Every effect of
                the library can be automated (`mix` and the timing keys are not lanes); effects marked automatable run
                the move smoothly, the rest in cross-faded slices. The lane becomes that effect's `automate` keyframes.

More owners and settings (params.py is the registry): a key "bus:<name>" automates a bus (gain_db, mute, its fx),
"master" the master (gain_db, its mastering.fx), and a part also takes mute, send.<bus> (dB on its send to an aux
bus), fx.<i>.params.<name> (a pedalboard / VST3 value) and inst.<key> (its synth: preset, read per note).

This module only reads and evaluates the block. The mix applies it (mix_engine/chains.py, bus.py, placement.py) and
the page edits it (mixer-ui). Nothing here decides anything musical.
"""
import math
import re

import numpy as np

SHAPES = ('linear', 'exp', 'log', 's', 'step')
PARAMS = {                     # name: (low, high, neutral)
    'gain_db': (-60.0, 12.0, 0.0),
    'pan': (-1.0, 1.0, 0.0),
    'send': (0.0, 2.0, 1.0),
}
FX_PARAM = re.compile(r'^fx\.(\d+)\.([A-Za-z_][A-Za-z0-9_]*)$')
_EXP_K = 3.0


# ------------------------------------------------------------------------------------------------ shapes
def shape(u, kind):
    """The fraction of the way from one point's value to the next at `u` (0..1) of the segment."""
    u = np.clip(np.asarray(u, dtype=np.float64), 0.0, 1.0)
    if kind == 'exp':
        return np.expm1(_EXP_K * u) / math.expm1(_EXP_K)
    if kind == 'log':
        return 1.0 - np.expm1(_EXP_K * (1.0 - u)) / math.expm1(_EXP_K)
    if kind == 's':
        return 0.5 - 0.5 * np.cos(np.pi * u)
    if kind == 'step':
        return np.where(u >= 1.0, 1.0, 0.0)
    return u


# ------------------------------------------------------------------------------------------------ reading
def _bar_beat(score, bar, total=None):
    """Beat where bar `bar` (1-based) starts, through the meter plan; past the last bar the last bar length repeats."""
    import meter
    bars = meter.bar_map(score, total)
    i = int(bar) - 1
    if i < 0:
        raise ValueError(f'bar {bar}: bars count from 1')
    if not bars:
        ts = score.get('ts') or [4, 4]
        return i * float(ts[0]) * 4.0 / float(ts[1])
    if i < len(bars):
        return float(bars[i]['start_beat'])
    last = bars[-1]
    return float(last['end_beat']) + (i - len(bars)) * float(last['beats'])


def _section_beat(score, name, edge):
    for s in (score.get('plan') or {}).get('sections') or []:
        if str(s.get('name')) == str(name):
            if edge == 'end':
                if 'end_bar' not in s:
                    raise ValueError(f'section "{name}" has no end_bar')
                return _bar_beat(score, int(s['end_bar']) + 1)
            if 'start_bar' not in s:
                raise ValueError(f'section "{name}" has no start_bar')
            return _bar_beat(score, int(s['start_bar']))
    names = [str(s.get('name')) for s in (score.get('plan') or {}).get('sections') or []]
    raise ValueError(f'no section "{name}" in plan.sections ({", ".join(names) or "none"})')


def point(score, p):
    """One point as (beat, value, shape). Raises ValueError with what is wrong."""
    if isinstance(p, (list, tuple)):
        if len(p) not in (2, 3):
            raise ValueError(f'{p!r}: a point is [beat, value] or [beat, value, shape]')
        b, v = float(p[0]), float(p[1])
        sh = str(p[2]) if len(p) == 3 else 'linear'
    elif isinstance(p, dict):
        if 'v' not in p and 'value' not in p:
            raise ValueError(f'{p!r}: a point needs "v"')
        v = float(p.get('v', p.get('value')))
        sh = str(p.get('shape', 'linear'))
        if 'beat_abs' in p:
            b = float(p['beat_abs'])
        elif 'bar' in p:
            b = _bar_beat(score, int(p['bar'])) + float(p.get('beat', 0.0))
        elif 'section' in p:
            edge = str(p.get('edge', 'start'))
            if edge not in ('start', 'end'):
                raise ValueError(f'{p!r}: "edge" is "start" or "end"')
            b = _section_beat(score, p['section'], edge) + float(p.get('beats', 0.0))
        else:
            raise ValueError(f'{p!r}: place a point with "bar" or "section" (or write [beat, value])')
    else:
        raise ValueError(f'{p!r}: a point is [beat, value(, shape)] or an object with "bar"/"section" and "v"')
    if not (math.isfinite(b) and math.isfinite(v)):
        raise ValueError(f'{p!r}: not a finite number')
    if b < 0:
        raise ValueError(f'{p!r}: the beat is before the start of the piece')
    if sh not in SHAPES:
        raise ValueError(f'{p!r}: shape "{sh}" is not one of {", ".join(SHAPES)}')
    return b, v, sh


def lane_points(lane):
    """The raw points of a lane written as a list or as {"points": [...]}."""
    if isinstance(lane, dict):
        lane = lane.get('points')
    if not isinstance(lane, list):
        raise ValueError('a lane is a list of points (or {"points": [...]})')
    return lane


def param_range(param, track=None):
    """(low, high, neutral) of a lane, or None when `param` is not one this module knows. For fx.<i>.<name> the range
    comes from the effect library when the track's chain is known; otherwise (None, None, None). `track` is the owner
    key of the automation block (a part, "bus:<name>" or "master"); a part when left out."""
    if param in PARAMS:
        return PARAMS[param]
    import params as reg
    try:
        got = reg.info(track if track is not None else '_part', param)
    except ValueError:
        return None
    return (got['low'], got['high'], got['neutral'])


def lanes(score):
    """{track: {param: [(beat, value, shape), ...]}} sorted by beat, from a valid block (raises on the first problem)."""
    out = {}
    for tname, block in (score.get('automation') or {}).items():
        for param, lane in (block or {}).items():
            pts = sorted((point(score, p) for p in lane_points(lane)), key=lambda q: q[0])
            if pts:
                out.setdefault(str(tname), {})[str(param)] = pts
    return out


def problems(score, fx_of=None):
    """Everything wrong with the score's `automation` block, as sentences (empty = good).

    `fx_of(owner)` may return an owner's effect chain (a part's preset `fx` list; "bus:<name>" and "master" too) so fx
    lanes are checked against the effect and its parameter range; without it only their form is checked (a bus's own
    `fx` in the score is always read)."""
    import params as reg
    block = score.get('automation')
    if block is None:
        return []
    if not isinstance(block, dict):
        return ['automation: an object {owner: {param: [points]}} (owner: a part, "bus:<name>" or "master")']
    names = {str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or [] if isinstance(t, dict)}
    buses = {str(b.get('name')): b for b in score.get('buses') or [] if isinstance(b, dict)}
    aux = {n for n, b in buses.items() if b.get('kind') == 'aux'}
    out = []
    for tname, params in block.items():
        kind, oname = reg.owner(tname)
        if kind == 'part' and names and str(tname) not in names:
            out.append(f'automation.{tname}: not a part of the score ({", ".join(sorted(names))}), "bus:<name>" or "master"')
            continue
        if kind == 'bus' and oname not in buses:
            out.append(f'automation.{tname}: no bus "{oname}" in the score\'s buses')
            continue
        if not isinstance(params, dict):
            out.append(f'automation.{tname}: an object {{param: [points]}}')
            continue
        chain = None
        if kind == 'bus':
            chain = buses[oname].get('fx') or []
        if fx_of is not None:
            try:
                got = fx_of(tname)
            except Exception:
                got = None
            if got is not None:
                chain = got
        for param, lane in params.items():
            where = f'automation.{tname}.{param}'
            try:
                rng = reg.info(tname, str(param), chain=chain, buses=aux if kind == 'part' else None)
            except ValueError as exc:
                out.append(f'{where}: {exc}')
                continue
            try:
                pts = [point(score, p) for p in lane_points(lane)]
            except (TypeError, ValueError) as exc:
                out.append(f'{where}: {exc}')
                continue
            if not pts:
                out.append(f'{where}: no points')
                continue
            lo, hi = rng['low'], rng['high']
            if lo is not None:
                bad = [v for _b, v, _s in pts if not lo <= v <= hi]
                if bad:
                    out.append(f'{where}: value {bad[0]} is outside {lo:g}..{hi:g}')
            beats = sorted(b for b, _v, _s in pts)
            if any(b1 - b0 < 1e-9 for b0, b1 in zip(beats, beats[1:])):
                out.append(f'{where}: two points on one beat; write a "step" shape on the first point for a jump')
    return out


def _fx_range(chain, index, name):
    """(low, high, problem) of parameter `name` of effect `index` of a chain (params.fx_info)."""
    import params as reg
    got, msg = reg.fx_info(chain, index, name)
    if msg:
        return None, None, msg
    return got['low'], got['high'], None


# ------------------------------------------------------------------------------------------------ evaluating
def to_seconds(score, tm, lanes_beats=None):
    """{track: {param: [[t_s, value, shape], ...]}}: every lane through the renderer's tempo map. JSON-friendly, so
    it can sit in a mix spec and in the processed-stem cache key."""
    lanes_beats = lanes(score) if lanes_beats is None else lanes_beats
    out = {}
    for tname, params in lanes_beats.items():
        for param, pts in params.items():
            out.setdefault(tname, {})[param] = [[round(float(tm.sec(b)), 6), float(v), sh] for b, v, sh in pts]
    return out


def curve(points_s, t):
    """The lane's value at times `t` (seconds, an array). `points_s` is [[t_s, value, shape], ...] sorted."""
    t = np.asarray(t, dtype=np.float64)
    pts = list(points_s or [])
    if not pts:
        return np.zeros_like(t)
    ts = np.array([p[0] for p in pts], dtype=np.float64)
    vs = np.array([p[1] for p in pts], dtype=np.float64)
    out = np.full(t.shape, vs[0], dtype=np.float64)
    out[t >= ts[-1]] = vs[-1]
    for i in range(len(pts) - 1):
        a, b = ts[i], ts[i + 1]
        m = (t >= a) & (t < b)
        if not m.any():
            continue
        sh = pts[i][2] if len(pts[i]) > 2 else 'linear'
        u = (t[m] - a) / max(b - a, 1e-12)
        out[m] = vs[i] + (vs[i + 1] - vs[i]) * shape(u, sh)
    return out


def sample_curve(points_s, n, sr, hop=64):
    """The lane at every sample of an `n`-sample stem: evaluated every `hop` samples and joined linearly (an automation
    move is never faster than a few milliseconds, and a full-rate evaluation of a 10-minute stem is wasted work)."""
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    grid = np.arange(0, n + hop, hop, dtype=np.int64)
    vals = curve(points_s, grid / float(sr))
    steps = [i for i, p in enumerate(points_s[:-1]) if (p[2] if len(p) > 2 else 'linear') == 'step']
    full = np.interp(np.arange(n), grid, vals)
    for i in steps:                         # a step lands on its sample: the hop around it is evaluated exactly
        j = int(round(points_s[i + 1][0] * sr))
        a, b = max(0, j - hop), min(n, j + hop)
        if a < b:
            full[a:b] = curve(points_s, np.arange(a, b) / float(sr))
    return full.astype(np.float32)


def gain_curve(points_s, n, sr):
    """Linear gain per sample from a gain_db lane."""
    return (10.0 ** (sample_curve(points_s, n, sr) / 20.0)).astype(np.float32)


def pan_gains(points_s, n, sr):
    """(left, right) per-sample gains of the constant-power balance the static pan uses (dsp_utils._pan_inplace)."""
    p = np.clip(sample_curve(points_s, n, sr), -1.0, 1.0)
    th = (p + 1.0) * np.pi / 4.0
    return (np.cos(th) * np.sqrt(2.0)).astype(np.float32), (np.sin(th) * np.sqrt(2.0)).astype(np.float32)


def fx_keyframes(points_s, start_s, end_s, per_segment=4):
    """A lane as fx_engine `automate` keyframes [[fraction, value], ...] over an effect's span. Curved segments are
    sampled so the effect's piecewise-linear keyframes follow the shape."""
    span = max(float(end_s) - float(start_s), 1e-6)
    ts = []
    for i, p in enumerate(points_s):
        ts.append(p[0])
        if i + 1 < len(points_s) and (p[2] if len(p) > 2 else 'linear') != 'linear':
            a, b = p[0], points_s[i + 1][0]
            ts += list(np.linspace(a, b, per_segment + 2)[1:-1])
            if (p[2] if len(p) > 2 else 'linear') == 'step':
                ts.append(b - 1e-4)
    ts = sorted(set([float(start_s), float(end_s)] + [t for t in ts if start_s <= t <= end_s]))
    vals = curve(points_s, np.array(ts))
    return [[round(float((t - start_s) / span), 6), round(float(v), 6)] for t, v in zip(ts, vals)]


def fx_chain_with_lanes(chain, lanes_s, dur_s):
    """A copy of a part's fx chain with its fx.<i>.<name> lanes written into each effect's `automate`. Returns
    (chain, problems): a lane on an effect that cannot take it is reported, never silently dropped."""
    chain = [dict(x) if isinstance(x, dict) else x for x in (chain or [])]
    probs = []
    import params as reg
    for param, pts in (lanes_s or {}).items():
        m = FX_PARAM.match(param) or reg.FX_NESTED_RE.match(param)
        if not m:
            continue
        i, name = int(m.group(1)), m.group(2)
        if reg.FX_NESTED_RE.match(param):
            name = 'params.' + name
        if not 0 <= i < len(chain) or not isinstance(chain[i], dict) or 'type' not in chain[i]:
            probs.append(f'{param}: no effect object at fx[{i}]')
            continue
        item = chain[i]
        a = float(item.get('start_s') or 0.0)
        b = float(item['end_s']) if item.get('end_s') is not None else float(dur_s)
        auto = dict(item.get('automate') or {})
        auto[name] = fx_keyframes(pts, a, b)
        item['automate'] = auto
        item['steps'] = max(int(item.get('steps') or 8), min(96, 4 * len(pts)))
    return chain, probs


def clip_envelope(n, sr, fade_in_s, fade_out_s, kind='linear'):
    """The gain of one clip of `n` samples with its fades (each at most half the clip)."""
    g = np.ones(n, dtype=np.float32)
    half = n // 2
    fi = min(half, int(round(max(0.0, float(fade_in_s or 0.0)) * sr)))
    fo = min(half, int(round(max(0.0, float(fade_out_s or 0.0)) * sr)))
    kind = kind if kind in SHAPES and kind != 'step' else 'linear'
    if fi > 1:
        g[:fi] = shape(np.linspace(0.0, 1.0, fi), kind)
    if fo > 1:
        g[n - fo:] = shape(np.linspace(1.0, 0.0, fo), kind)
    return g


# ------------------------------------------------------------------------------------------------ the old page file
def from_sidecar(sidecar, beat_of):
    """The page's old automation.json ({track: {param: [[seconds, value], ...]}}, pan in degrees) as a score block in
    beats. `beat_of(seconds)` is the inverse of the tempo map."""
    out = {}
    for tname, params in (sidecar or {}).items():
        if not isinstance(params, dict):
            continue
        for param, pts in params.items():
            if param not in PARAMS or not isinstance(pts, list):
                continue
            lane = []
            for p in pts:
                try:
                    s, v = float(p[0]), float(p[1])
                except (TypeError, ValueError, IndexError):
                    continue
                if param == 'pan':
                    v = max(-1.0, min(1.0, v / 90.0)) if abs(v) > 1.0 else v
                lo, hi, _n = PARAMS[param]
                lane.append([round(float(beat_of(s)), 4), round(max(lo, min(hi, v)), 4)])
            if lane:
                out.setdefault(str(tname), {})[param] = sorted(lane)
    return out
