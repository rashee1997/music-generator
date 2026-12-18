# SPDX-License-Identifier: AGPL-3.0-or-later
"""variation.py - the variation engine: write fresh variations of a piece's returns instead of copying bars.

Measured in December 2026 on the 30 full-length scores in projects/: a median 52% of all bars (every part) and 24% of
the tune's bars repeat an earlier bar of the same part exactly (same onsets, pitches and lengths), and 21 of the 30
pieces copy 40% or more. `motivic.py` develops a motif into new material and `composer_brief.py` warns about a copied
part; nothing rewrote the copies. This module does, bar by bar and part by part, with the techniques composers use
to vary a return (references/scoring/theme-variation.md):

    tune and counter-lines   passing and neighbour notes, a new rhythm, one note moved, a new last note at a phrase end
    chords and pads          another spread of the same chord, one note left out
    arpeggios and ostinatos  the pattern run backwards, an octave inside the part's range
    bass                     a walk into the next bar, an octave
    drums                    a fill at a phrase end, a ghost hit, one hit left out
    any part                 the stress moved to another beat (an extra touch: it is not counted as a change)

What it keeps: the first statement of every bar, the first return when the level says so (a basic idea and its
repetition, Caplin's presentation), the parts that repeat by design (the composer brief's `copy_ok`,
direction/variation.json `keep_exact`), colour parts (drones, textures, effects, ambience) and protected bars. Later
returns are varied before earlier ones (exact repetition first makes a tune familiar; Margulis 2014), phrase ends
first of all. A changed line is landed on the harmony under it by `harmony_fit.fit`. Every change is listed, in
everyday words, with the bar it came from.

How much is varied is the person's answer to "when the tune comes back" in the plan (direction/plan.json
`plan.returns`: the same each time | a little different each time | changes a lot each time), or the plan's
`experiment` when they were not asked. The numbers are in references/data/presets/variation/variation.json.

    python scripts/variation.py measure <score> [--project DIR] [--json]
    python scripts/variation.py vary <score> --project DIR [--level "..."] [--seed N] [-o out.json | --in-place]
    python scripts/variation.py check <project>          # direction/variation.json against its schema

The quality gate row `variation.repeats` (tier 2) measures the tune against the level the plan asked for.
"""
import argparse
import copy
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROW = 'variation.repeats'
DOC = os.path.join('direction', 'variation.json')
REPORT = os.path.join('reports', 'variation.json')
SCHEMA = 'variation'
EPS = 1e-6


# ------------------------------------------------------------------------------------------------ data

def config():
    import engine_data
    return engine_data.load('variation')


def levels(cfg=None):
    return list((cfg or config())['levels'])


def _pitched(n):
    p = n.get('p')
    return isinstance(p, (int, float)) and not isinstance(p, bool)


def _name(track, i=0):
    return str(track.get('name') or track.get('instrument') or f'track_{i}')


def group_of(track, cfg=None):
    """line | chord | arp | bass | drum | untouched, from what the part does (scripts/roles.py)."""
    cfg = cfg or config()
    notes = [n for n in track.get('notes') or [] if isinstance(n, dict)]
    if any(isinstance(n.get('p'), str) for n in notes):
        return 'drum'
    role = str(track.get('role') or '').strip()
    if not role:
        return 'untouched'
    try:
        import roles
        role = roles.canonical(role, default=None) or role
    except Exception:
        pass
    for g, members in cfg['groups'].items():
        if g != 'provenance' and role in members:
            return g
    return 'untouched'


def _vel_scale(notes):
    vs = [float(n['v']) for n in notes if isinstance(n.get('v'), (int, float))]
    return 127.0 if vs and max(vs) > 1.5 else 1.0


# ------------------------------------------------------------------------------------------------ bars

def bars_of(score):
    """[(start_beat, end_beat)] for every bar, through the score's meter plan when it has one."""
    try:
        import meter
        bm = meter.bar_map(score)
        if bm:
            return [(float(b['start_beat']), float(b['end_beat'])) for b in bm]
    except Exception:
        pass
    ts = score.get('ts') or [4, 4]
    if isinstance(ts, str):
        a, b = ts.split('/')
        ts = [int(a), int(b)]
    bb = float(ts[0]) * 4.0 / float(ts[1])
    end = 0.0
    for tr in score.get('tracks') or []:
        for n in (tr.get('notes') or []) if isinstance(tr, dict) else []:
            if isinstance(n, dict) and 't' in n:
                end = max(end, float(n['t']) + float(n.get('d', 0.0)))
    return [(i * bb, (i + 1) * bb) for i in range(max(1, int(math.ceil(end / bb - EPS))))]


def _bucket(notes, bars):
    """{bar index: [notes]} by onset."""
    import bisect
    starts = [a for a, _ in bars]
    out = {}
    for n in notes:
        if not isinstance(n, dict) or 't' not in n or 'p' not in n:
            continue
        t = float(n['t'])
        i = bisect.bisect_right(starts, t + EPS) - 1
        if i < 0:
            continue
        out.setdefault(min(i, len(bars) - 1), []).append(n)
    return out


def signature(notes, start):
    """What makes a bar a copy: onset in the bar, length and pitch of every note (velocity is the performance)."""
    return tuple(sorted((round(float(n['t']) - start, 3), round(float(n.get('d', 0.0)), 3), str(n.get('p')))
                        for n in notes))


def measure_track(notes, bars):
    """{bars, copies, share, copy_of: {bar: source bar}, longest_run} for one part; bars are 0-based here."""
    by = _bucket(notes, bars)
    seen, copy_of = {}, {}
    for b in sorted(by):
        sig = signature(by[b], bars[b][0])
        if sig in seen:
            copy_of[b] = seen[sig]
        else:
            seen[sig] = b
    run = best = 0
    prev = None
    for b in sorted(copy_of):
        run = run + 1 if prev is not None and b == prev + 1 else 1
        best = max(best, run)
        prev = b
    n = len(by)
    return dict(bars=n, copies=len(copy_of), share=round(len(copy_of) / n, 4) if n else 0.0,
                copy_of=copy_of, longest_run=best)


def measure(score, keep=(), cfg=None):
    """Every part's exact-copy share, the tune's, and the piece's, with the parts kept by design marked."""
    cfg = cfg or config()
    bars = bars_of(score)
    keep = set(keep or ())
    tracks, tot, rep = {}, 0, 0
    tune, tune_bars = None, -1
    for i, tr in enumerate(score.get('tracks') or []):
        if not isinstance(tr, dict):
            continue
        notes = [n for n in tr.get('notes') or [] if isinstance(n, dict) and 'p' in n and 't' in n]
        if not notes:
            continue
        name = _name(tr, i)
        m = measure_track(notes, bars)
        g = group_of(tr, cfg)
        tracks[name] = dict(group=g, role=tr.get('role'), bars=m['bars'], copies=m['copies'], share=m['share'],
                            longest_run=m['longest_run'], kept=name in keep)
        tot += m['bars']
        rep += m['copies']
        if g == 'line' and _figure(tr) and m['bars'] > tune_bars:
            tune, tune_bars = name, m['bars']
    return dict(tracks=tracks, tune=tune, tune_share=tracks[tune]['share'] if tune else None,
                piece_share=round(rep / tot, 4) if tot else 0.0, bars=len(bars))


def _figure(track):
    try:
        import roles
        return roles.family(roles.canonical(track.get('role') or '', default=None) or '') == 'figure'
    except Exception:
        return str(track.get('role') or '') in ('melody', 'lead', 'vocal')


# ------------------------------------------------------------------------------------------------ project inputs

def load_doc(project_dir):
    p = os.path.join(str(project_dir or ''), DOC)
    if not project_dir or not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def doc_problems(doc, cfg=None):
    """[(level, message)] for direction/variation.json against references/schemas/variation.schema.json (a test keeps
    the schema's levels and techniques the same as the config's)."""
    cfg = cfg or config()
    out = []
    try:
        import schema_check
        for where, msg in schema_check.validate(doc, schema_check.load(SCHEMA)):
            out.append(('FAIL', f'{where}: {msg}' if where else msg))
    except FileNotFoundError:
        out.append(('FAIL', 'references/schemas/variation.schema.json is missing'))
    return out


def plan_level(project_dir, cfg=None):
    """The level the person's plan asks for: plan.returns, else from plan.experiment, else None."""
    cfg = cfg or config()
    p = os.path.join(str(project_dir or ''), 'direction', 'plan.json')
    if not project_dir or not os.path.exists(p):
        return None
    try:
        with open(p, encoding='utf-8') as fh:
            plan = (json.load(fh) or {}).get('plan') or {}
    except (OSError, ValueError):
        return None
    if plan.get('returns') in cfg['levels']:
        return plan['returns']
    return (cfg.get('from_experiment') or {}).get(plan.get('experiment'))


def keep_exact(project_dir):
    """The parts that repeat by design: the composer brief's copy_ok and direction/variation.json keep_exact."""
    out = set()
    if not project_dir:
        return out
    bp = os.path.join(str(project_dir), 'direction', 'composer_brief.json')
    for path, key in ((bp, 'copy_ok'), (os.path.join(str(project_dir), DOC), 'keep_exact')):
        try:
            with open(path, encoding='utf-8') as fh:
                out |= set((json.load(fh) or {}).get(key) or [])
        except (OSError, ValueError, AttributeError):
            pass
    return out


def resolve(project_dir=None, level=None, cfg=None):
    """(level, where it came from, the project's variation doc or {})."""
    cfg = cfg or config()
    doc = load_doc(project_dir) or {}
    if level:
        return level, 'asked on the command line', doc
    if doc.get('level'):
        return doc['level'], DOC, doc
    lv = plan_level(project_dir, cfg)
    if lv:
        return lv, 'the plan', doc
    return cfg['from_experiment']['balanced'], 'the default (no plan says)', doc


# ------------------------------------------------------------------------------------------------ techniques
# Each technique takes the notes of one bar (copies) and a context, and returns new notes or None when it does not
# apply. None of them edits its input.

class Ctx:
    def __init__(self, start, end, key, lo, hi, vmax, nxt, limits, turn):
        self.start, self.end, self.key, self.lo, self.hi = start, end, key, lo, hi
        self.vmax, self.next_first, self.limits, self.turn = vmax, nxt, limits, turn


def _c(n, **kw):
    out = dict(n)
    out.update(kw)
    return out


def _mono(ns):
    ts = [round(float(n['t']), 4) for n in ns]
    return len(set(ts)) == len(ts) and all(_pitched(n) for n in ns)


def _step(p, direction, ctx):
    """The next pitch of the key from p in a direction (+1 / -1); a whole step when the key is unknown."""
    if ctx.key is None:
        return p + 2 * direction
    pcs = ctx.key.pcs()
    q = p + direction
    while q % 12 not in pcs:
        q += direction
    return q


def _in_range(p, ctx):
    return ctx.lo <= p <= ctx.hi


def t_passing(ns, ctx):
    if len(ns) < 2 or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    best = None
    for i in range(len(ns) - 1):
        a, b = ns[i], ns[i + 1]
        gap = int(round(b['p'])) - int(round(a['p']))
        d = float(a.get('d', 0.0))
        if abs(gap) < int(ctx.limits['min_passing_leap']) or d < 0.5 - EPS:
            continue
        if float(a['t']) + d > float(b['t']) + EPS:
            continue
        if best is None or abs(gap) > best[0]:
            best = (abs(gap), i, gap)
    if best is None:
        return None
    _, i, gap = best
    a, b = ns[i], ns[i + 1]
    pa, pb = int(round(a['p'])), int(round(b['p']))
    direction = 1 if gap > 0 else -1
    cands, q = [], _step(pa, direction, ctx)
    while (q - pb) * direction < 0:
        cands.append(q)
        q = _step(q, direction, ctx)
    if not cands:
        return None
    mid = (pa + pb) / 2.0
    p = min(cands, key=lambda x: (abs(x - mid), x))
    d = float(a.get('d', 0.0))
    out = [dict(n) for n in ns]
    out[i] = _c(a, d=round(d / 2.0, 4))
    extra = _c(a, t=round(float(a['t']) + d / 2.0, 4), d=round(d / 2.0, 4), p=p,
               v=round(float(a.get('v', 0.8 * ctx.vmax)) * 0.9, 4) if 'v' in a else a.get('v'))
    extra.pop('syl', None)
    return sorted(out + [extra], key=lambda n: float(n['t']))


def t_neighbor(ns, ctx):
    if not ns or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    longs = [i for i, n in enumerate(ns) if float(n.get('d', 0.0)) >= float(ctx.limits['min_neighbor_beats']) - EPS]
    if not longs:
        return None
    i = max(longs, key=lambda j: (float(ns[j].get('d', 0.0)), -j))
    n = ns[i]
    p, d, t = int(round(n['p'])), float(n.get('d', 0.0)), float(n['t'])
    up = ctx.turn % 2 == 0
    q = _step(p, 1 if up else -1, ctx)
    if not _in_range(q, ctx):
        q = _step(p, -1 if up else 1, ctx)
        if not _in_range(q, ctx):
            return None
    first, turn, back = round(d / 2.0, 4), round(d / 4.0, 4), round(d - d / 2.0 - d / 4.0, 4)
    out = [dict(x) for x in ns]
    out[i] = _c(n, d=first)
    v = n.get('v')
    mid = _c(n, t=round(t + first, 4), d=turn, p=q, v=round(float(v) * 0.85, 4) if isinstance(v, (int, float)) else v)
    end = _c(n, t=round(t + first + turn, 4), d=back)
    for x in (mid, end):
        x.pop('syl', None)
    return sorted(out + [mid, end], key=lambda x: float(x['t']))


def t_rhythm(ns, ctx):
    if len(ns) < 2 or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    for i in range(len(ns) - 1):
        a, b = ns[i], ns[i + 1]
        da, db = float(a.get('d', 0.0)), float(b.get('d', 0.0))
        if abs(da - db) < EPS and da >= 0.5 - EPS and abs(float(a['t']) + da - float(b['t'])) < EPS:
            out = [dict(n) for n in ns]
            out[i] = _c(a, d=round(da * 1.5, 4))
            out[i + 1] = _c(b, t=round(float(a['t']) + da * 1.5, 4), d=round(db * 0.5, 4))
            return out
    for i in range(1, len(ns)):          # no even pair: anticipate a note half a beat
        a, b = ns[i - 1], ns[i]
        da = float(a.get('d', 0.0))
        tb = float(b['t'])
        if da >= 1.0 - EPS and abs(float(a['t']) + da - tb) < EPS and tb - 0.5 > ctx.start + EPS:
            out = [dict(n) for n in ns]
            out[i - 1] = _c(a, d=round(da - 0.5, 4))
            out[i] = _c(b, t=round(tb - 0.5, 4), d=round(float(b.get('d', 0.0)) + 0.5, 4))
            return out
    return None


def t_interval(ns, ctx):
    if len(ns) < 3 or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    inner = list(range(1, len(ns) - 1))
    i = inner[ctx.turn % len(inner)]
    p = int(round(ns[i]['p']))
    for direction in ((1, -1) if ctx.turn % 2 == 0 else (-1, 1)):
        q = _step(p, direction, ctx)
        if _in_range(q, ctx) and q != int(round(ns[i - 1]['p'])) and q != int(round(ns[i + 1]['p'])):
            out = [dict(n) for n in ns]
            out[i] = _c(ns[i], p=q)
            return out
    return None


def t_cadence(ns, ctx):
    pitched = [n for n in ns if _pitched(n)]
    if not pitched or ctx.key is None:
        return None
    last_t = max(float(n['t']) for n in pitched)
    lasts = [n for n in pitched if abs(float(n['t']) - last_t) < EPS]
    top = max(lasts, key=lambda n: n['p'])
    p = int(round(top['p']))
    stable = {(ctx.key.tpc + ctx.key.scale[k]) % 12 for k in (0, 2, 4) if k < len(ctx.key.scale)}
    cands = [q for q in range(p - 5, p + 6) if q != p and q % 12 in stable and _in_range(q, ctx)]
    if not cands:
        return None
    q = min(cands, key=lambda x: (abs(x - p), x))
    d = float(top.get('d', 0.0))
    hold = float(ctx.limits['cadence_hold_beats'])
    nd = d + hold if last_t + d + hold <= ctx.end + EPS else d
    out = [dict(n) for n in ns if n is not top]
    out.append(_c(top, p=q, d=round(nd, 4)))
    return sorted(out, key=lambda n: (float(n['t']), str(n.get('p'))))


def _clusters(ns):
    by = {}
    for n in ns:
        by.setdefault(round(float(n['t']), 4), []).append(n)
    return [by[t] for t in sorted(by)]


def t_revoice(ns, ctx):
    if not all(_pitched(n) for n in ns):
        return None
    out, changed = [], False
    for cl in _clusters(ns):
        ps = sorted(int(round(n['p'])) for n in cl)
        new = None
        if len(cl) >= 3:
            low = min(cl, key=lambda n: n['p'])
            q = int(round(low['p'])) + 12
            if _in_range(q, ctx) and q not in ps:
                new = [(_c(n, p=q) if n is low else dict(n)) for n in cl]
            else:
                high = max(cl, key=lambda n: n['p'])
                q = int(round(high['p'])) - 12
                if _in_range(q, ctx) and q not in ps:
                    new = [(_c(n, p=q) if n is high else dict(n)) for n in cl]
        if new:
            changed = True
            out += new
        else:
            out += [dict(n) for n in cl]
    return sorted(out, key=lambda n: (float(n['t']), str(n.get('p')))) if changed else None


def _main_beat(n, ctx):
    off = float(n['t']) - ctx.start
    return abs(off - round(off)) < EPS


def t_thin(ns, ctx):
    if len(ns) < 3:
        return None
    cls = _clusters(ns)
    off = [cl for cl in cls if not _main_beat(cl[0], ctx)]
    if off and len(cls) >= 3:
        drop = off[-1]
        return [dict(n) for n in ns if not any(n is x for x in drop)]
    big = [cl for cl in cls if len(cl) >= 3 and all(_pitched(n) for n in cl)]
    if big:
        cl = big[-1]
        top = max(cl, key=lambda n: n['p'])
        return [dict(n) for n in ns if n is not top]
    return None


def t_reorder(ns, ctx):
    if len(ns) < 3 or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    ps = [n['p'] for n in ns]
    rp = list(reversed(ps))
    if rp == ps:
        return None
    return [_c(n, p=p) for n, p in zip(ns, rp)]


def t_octave(ns, ctx):
    if not ns or not all(_pitched(n) for n in ns):
        return None
    order = (12, -12) if ctx.turn % 2 == 0 else (-12, 12)
    for shift in order:
        if all(_in_range(int(round(n['p'])) + shift, ctx) for n in ns):
            return [_c(n, p=int(round(n['p'])) + shift) for n in ns]
    return None


def t_approach(ns, ctx):
    if not ns or ctx.next_first is None or not _mono(ns):
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    last = ns[-1]
    target = int(round(ctx.next_first))
    p = int(round(last['p']))
    cands = [q for q in (target - 1, target + 1, target - 2, target + 2) if q != p and q != target and _in_range(q, ctx)]
    if not cands:
        return None
    q = cands[0]
    d, t = float(last.get('d', 0.0)), float(last['t'])
    out = [dict(n) for n in ns[:-1]]
    if d >= 1.0 - EPS:
        out.append(_c(last, d=round(d - 0.5, 4)))
        out.append(_c(last, t=round(t + d - 0.5, 4), d=0.5, p=q))
    else:
        out.append(_c(last, p=q))
    return out


def t_fill(ns, ctx):
    if not ns:
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    last = ns[-1]
    v = float(last.get('v', 0.8 * ctx.vmax)) if isinstance(last.get('v'), (int, float)) else 0.8 * ctx.vmax
    have = {(round(float(n['t']), 3), str(n.get('p'))) for n in ns}
    rise = float(ctx.limits['fill_velocity_rise'])
    hits = []
    for k, frac in enumerate((0.75, 0.5, 0.25)):
        t = round(ctx.end - frac, 4)
        if t <= ctx.start + EPS or (round(t, 3), str(last.get('p'))) in have:
            continue
        vv = min(ctx.vmax, v * (0.7 + (0.3 + rise) * k / 2.0))
        hits.append(_c(last, t=t, d=0.2, v=round(vv, 4) if ctx.vmax <= 1.5 else int(round(vv))))
    if not hits:
        return None
    return sorted([dict(n) for n in ns] + hits, key=lambda n: (float(n['t']), str(n.get('p'))))


def t_ghost(ns, ctx):
    if len(ns) < 2:
        return None
    ns = sorted(ns, key=lambda n: float(n['t']))
    onsets = sorted({round(float(n['t']), 4) for n in ns})
    gaps = [(b - a, a, b) for a, b in zip(onsets, onsets[1:]) if b - a >= 0.5 - EPS]
    if not gaps:
        return None
    _, a, b = max(gaps, key=lambda g: (g[0], -g[1]))
    src = next(n for n in ns if abs(float(n['t']) - a) < EPS)
    v = float(src.get('v', 0.8 * ctx.vmax)) if isinstance(src.get('v'), (int, float)) else 0.8 * ctx.vmax
    vv = v * float(ctx.limits['ghost_velocity_share'])
    g = _c(src, t=round((a + b) / 2.0, 4), d=round(min(float(src.get('d', 0.25)), (b - a) / 2.0), 4),
           v=round(vv, 4) if ctx.vmax <= 1.5 else max(1, int(round(vv))))
    return sorted([dict(n) for n in ns] + [g], key=lambda n: (float(n['t']), str(n.get('p'))))


def t_accent(ns, ctx):
    vs = [n for n in ns if isinstance(n.get('v'), (int, float))]
    onsets = sorted({round(float(n['t']), 4) for n in vs})
    if len(onsets) < 2:
        return None
    loud = max(vs, key=lambda n: (float(n['v']), -float(n['t'])))
    others = [t for t in onsets if abs(t - float(loud['t'])) > EPS]
    to = others[ctx.turn % len(others)]
    boost, cut = float(ctx.limits['accent_boost']), float(ctx.limits['accent_cut'])
    out = []
    for n in ns:
        if not isinstance(n.get('v'), (int, float)):
            out.append(dict(n))
            continue
        v = float(n['v'])
        if n is loud:
            v *= 1.0 - cut
        elif abs(float(n['t']) - to) < EPS:
            v = min(ctx.vmax, v * (1.0 + boost))
        out.append(_c(n, v=round(v, 4) if ctx.vmax <= 1.5 else int(round(v))))
    return out


TECHNIQUES = {
    'passing': t_passing, 'neighbor': t_neighbor, 'rhythm': t_rhythm, 'interval': t_interval, 'cadence': t_cadence,
    'revoice': t_revoice, 'thin': t_thin, 'reorder': t_reorder, 'octave': t_octave, 'approach': t_approach,
    'fill': t_fill, 'ghost': t_ghost, 'accent': t_accent,
}
COUNT_PRESERVING = {'rhythm', 'interval', 'cadence', 'accent', 'octave', 'reorder', 'approach'}


# ------------------------------------------------------------------------------------------------ the engine

def _phrase_ends(score, bars, every):
    """0-based bars that end a phrase: the last bar of each declared section, else every `every` bars."""
    ends = set()
    try:
        import form
        for s in form.sections(score):
            ends.add(int(s['end_bar']) - 1)
    except Exception:
        pass
    if not ends:
        ends = {i for i in range(len(bars)) if (i + 1) % max(1, int(every)) == 0}
    return ends


def _key(score):
    try:
        import theory
        tonic = str(score.get('key') or 'C').split()[0]
        return theory.Key(tonic, score.get('mode') or 'major')
    except Exception:
        return None


def vary(score, level=None, keep=(), parts=None, protect_bars=(), seed=0, cfg=None, fit=True):
    """(new score, report). Rewrites the exact copies of each part down to the level's target share; never edits
    `score`. `protect_bars` are 1-based. `parts` is {track: {level, techniques, off}}."""
    cfg = cfg or config()
    level = level or cfg['from_experiment']['balanced']
    if level not in cfg['levels']:
        raise ValueError(f'level: one of {levels(cfg)}')
    s = copy.deepcopy(score)
    bars = bars_of(s)
    key = _key(s)
    limits = {k: v for k, v in cfg['limits'].items() if k != 'provenance'}
    pe_cfg = cfg['phrase_end']
    ends = _phrase_ends(s, bars, pe_cfg.get('every_bars', 4))
    protect = {int(b) - 1 for b in protect_bars or ()}
    keep = set(keep or ())
    parts = parts or {}
    extra = list(cfg.get('extra') or [])
    report = dict(level=level, plain=cfg['levels'][level].get('plain'), tracks={}, events=[],
                  before=measure(score, keep, cfg), seed=int(seed))
    windows_by_track = {}
    for ti, tr in enumerate(s.get('tracks') or []):
        if not isinstance(tr, dict):
            continue
        name = _name(tr, ti)
        g = group_of(tr, cfg)
        spec = parts.get(name) or {}
        notes = [n for n in tr.get('notes') or [] if isinstance(n, dict) and 'p' in n and 't' in n]
        if not notes:
            continue
        why_not = ('kept exact by design' if name in keep else 'turned off for this part' if spec.get('off') else
                   'a colour part (drone, texture, effect or ambience) holds by design' if g == 'untouched' else None)
        m = measure_track(notes, bars)
        if why_not:
            report['tracks'][name] = dict(group=g, share_before=m['share'], share_after=m['share'], changed=0,
                                          note=why_not)
            continue
        lv = spec.get('level') or level
        lcfg = cfg['levels'][lv]
        tkey = 'line' if g == 'line' else 'other'
        target = float(lcfg['target_copy_share'][tkey])
        allowed = int(math.floor(target * m['bars'] + EPS))
        need = m['copies'] - allowed
        if need <= 0 or int(lcfg.get('max_changes_per_bar', 1)) <= 0:
            report['tracks'][name] = dict(group=g, share_before=m['share'], share_after=m['share'], changed=0,
                                          note='already within the level' if need <= 0 else 'the level keeps every return')
            continue
        first_return = set()
        if lcfg.get('keep_first_return'):
            seen_src = set()
            for b in sorted(m['copy_of']):
                src = m['copy_of'][b]
                if src not in seen_src:
                    first_return.add(b)
                    seen_src.add(src)
        eligible = [b for b in m['copy_of'] if b not in protect and b not in first_return]
        eligible.sort(key=lambda b: (b not in ends, -b))
        techs = list(spec.get('techniques') or cfg['techniques'].get(g) or [])
        pitched = [int(round(n['p'])) for n in notes if _pitched(n)]
        lo, hi = (min(pitched), max(pitched)) if pitched else (0, 127)
        vmax = _vel_scale(notes)
        by = _bucket(notes, bars)
        firsts = {b: min((n for n in ns if _pitched(n)), key=lambda n: float(n['t']), default=None)
                  for b, ns in by.items()}
        turns = {}
        changed = []
        sigs = {signature(ns, bars[b2][0]) for b2, ns in by.items()}
        for b in eligible:
            if len(changed) >= need:
                break
            src = m['copy_of'][b]
            k = turns.get(src, 0) + int(seed)
            nf = firsts.get(b + 1)
            ctx = Ctx(bars[b][0], bars[b][1], key, lo, hi, vmax, nf['p'] if nf else None, limits, k)
            old = by[b]
            order = techs[k % len(techs):] + techs[:k % len(techs)] if techs else []
            pe = pe_cfg.get(g)
            if b in ends and pe in techs:
                order = [pe] + [t for t in order if t != pe]
            if any('syl' in n for n in old):
                order = [t for t in order if t in COUNT_PRESERVING]
            new, used = None, None
            # A variation must be new: one that matches another bar of the part is still a copy (two returns varied
            # the same way). Single techniques first, then two in a row.
            tries = [(t,) for t in order] + [(t1, t2) for t1 in order for t2 in order if t1 != t2]
            for combo in tries:
                cand = old
                for t in combo:
                    fn = TECHNIQUES.get(t)
                    cand = fn(cand, ctx) if (fn and cand) else None
                if not cand:
                    continue
                sig = signature(cand, bars[b][0])
                if sig not in sigs:
                    new, used = cand, '+'.join(combo)
                    break
            if new is None:
                continue
            sigs.add(signature(new, bars[b][0]))
            touches = [used]
            if int(lcfg.get('max_changes_per_bar', 1)) >= 2:
                for t in extra:
                    more = TECHNIQUES[t](new, ctx)
                    if more:
                        new, touches = more, touches + [t]
                        break
            turns[src] = turns.get(src, 0) + 1
            by[b] = new
            changed.append(b)
            report['events'].append(dict(track=name, bar=b + 1, copy_of=src + 1, technique=used, touches=touches,
                                         what=', and '.join(cfg['defs'][t]['plain'] for t in used.split('+')),
                                         phrase_end=b in ends))
        if changed:
            others = [n for n in tr.get('notes') or [] if not (isinstance(n, dict) and 'p' in n and 't' in n)]
            tr['notes'] = sorted([n for b2 in sorted(by) for n in by[b2]] + others,
                                 key=lambda n: (float(n.get('t', 0.0)), str(n.get('p'))))
            if g == 'line' and tr.get('name'):
                windows_by_track[tr['name']] = [bars[b] for b in changed]
        after = measure_track([n for n in tr.get('notes') or [] if isinstance(n, dict) and 'p' in n and 't' in n], bars)
        report['tracks'][name] = dict(group=g, share_before=m['share'], share_after=after['share'], changed=len(changed),
                                      level=lv, target=target)
    moved = 0
    if fit and key is not None and windows_by_track:
        try:
            import harmony_fit
            for tname, wins in windows_by_track.items():
                s, n_moved = harmony_fit.fit(s, tname, wins)
                moved += n_moved
        except Exception as exc:      # a score the fit cannot read keeps the varied notes as written
            report['harmony_fit'] = f'not run: {exc}'
    report['harmony_fit_moved'] = moved
    report['after'] = measure(s, keep, cfg)
    return s, report


# ------------------------------------------------------------------------------------------------ gate

def gate_rows(project_dir, score, gp=None):
    """variation.repeats: the tune's exact-copy share against the level the plan asked for; other parts are named
    when they copy more than part_warn_share and are not kept by design."""
    if gp is not None and not gp.on(ROW):
        return []
    par = (lambda name, d: gp.param(ROW, name)) if gp is not None else (lambda name, d: d)
    warn, fail = float(par('figure_warn_share', 0.35)), float(par('figure_fail_share', 0.5))
    part_warn, min_bars = float(par('part_warn_share', 0.6)), int(par('min_bars', 8))
    cfg = config()
    level, where, _doc = resolve(project_dir, cfg=cfg)
    keep = keep_exact(project_dir)
    m = measure(score, keep, cfg)
    fix = 'python scripts/variation.py vary <score> --project <dir>'
    loud = sorted(n for n, t in m['tracks'].items()
                  if not t['kept'] and t['group'] not in ('untouched',) and n != m['tune']
                  and t['bars'] >= min_bars and t['share'] > part_warn)
    tail = (f'; {len(loud)} other part(s) copy more than {part_warn:.0%} of their bars: '
            + ', '.join(f"{n} {m['tracks'][n]['share']:.0%}" for n in loud[:4])) if loud else ''
    if m['tune'] is None or m['tracks'][m['tune']]['bars'] < min_bars:
        return [('WARN' if loud else 'INFO', ROW, 'no tune of %d bars or more to measure' % min_bars + tail)]
    t = m['tracks'][m['tune']]
    msg = (f"{m['tune']}: {t['share']:.0%} of its {t['bars']} bars repeat an earlier bar exactly "
           f"(the plan asks for '{level}', from {where}; the whole piece {m['piece_share']:.0%})")
    if t['kept']:
        return [('WARN' if loud else 'PASS', ROW, msg + '; the tune is kept exact by design' + tail)]
    if level == 'the same each time':
        return [('PASS', ROW, msg + '; the person asked for the tune to come back the same' + tail)]
    if t['share'] > fail:
        return [('FAIL', ROW, msg + f': more than {fail:.0%} is a loop, not a return. Vary the returns ({fix}) or ask '
                 'the person whether the tune should come back the same each time' + tail)]
    if t['share'] > warn or loud:
        return [('WARN', ROW, msg + (f': above {warn:.0%}' if t['share'] > warn else '') + tail)]
    return [('PASS', ROW, msg)]


# ------------------------------------------------------------------------------------------------ CLI

def _print_measure(m):
    for name, t in sorted(m['tracks'].items(), key=lambda kv: -kv[1]['share']):
        flag = ' (kept by design)' if t['kept'] else ''
        print(f"  {name:28s} {t['group']:9s} {t['share']:5.0%} of {t['bars']:4d} bars copied, "
              f"longest run {t['longest_run']}{flag}")
    print(f"tune: {m['tune'] or '-'} {'' if m['tune_share'] is None else format(m['tune_share'], '.0%')}; "
          f"whole piece {m['piece_share']:.0%}")


def write_report(project_dir, report, score_path=None):
    if not project_dir:
        return None
    path = os.path.join(str(project_dir), REPORT)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = dict(report)
    doc['score'] = os.path.relpath(score_path, str(project_dir)) if score_path else None
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('measure', help='every part\'s share of bars that repeat an earlier bar exactly')
    m.add_argument('score')
    m.add_argument('--project')
    m.add_argument('--json', action='store_true')
    v = sub.add_parser('vary', help='rewrite the copies of each part as variations')
    v.add_argument('score')
    v.add_argument('--project')
    v.add_argument('--level', help='the same each time | a little different each time | changes a lot each time')
    v.add_argument('--seed', type=int, default=None)
    v.add_argument('-o', '--out')
    v.add_argument('--in-place', action='store_true')
    v.add_argument('--dry-run', action='store_true', help='print what would change and write nothing')
    c = sub.add_parser('check', help='direction/variation.json against its schema')
    c.add_argument('project')
    sub.add_parser('levels', help='the levels and what each means in everyday words')
    a = ap.parse_args(argv)
    cfg = config()
    if a.cmd == 'levels':
        for name, lv in cfg['levels'].items():
            print(f'{name}: {lv.get("plain")}')
        return 0
    if a.cmd == 'check':
        doc = load_doc(a.project)
        if doc is None:
            print(f'[INFO] no {DOC}: the level comes from the plan')
            return 0
        bad = doc_problems(doc, cfg)
        for lvl, msg in bad:
            print(f'[{lvl}] variation.{msg}')
        if not bad:
            print(f'[PASS] {DOC}')
        return 1 if any(lvl == 'FAIL' for lvl, _ in bad) else 0
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    project = a.project or (os.path.dirname(os.path.dirname(os.path.abspath(a.score)))
                            if os.path.basename(os.path.dirname(os.path.abspath(a.score))) == 'scores' else None)
    if a.cmd == 'measure':
        res = measure(score, keep_exact(project), cfg)
        if a.json:
            print(json.dumps(res, indent=1))
        else:
            _print_measure(res)
            for lvl, row, msg in gate_rows(project, score):
                print(f'[{lvl}] {row}: {msg}')
        return 0
    level, where, doc = resolve(project, a.level, cfg)
    if doc:
        bad = [msg for lvl, msg in doc_problems(doc, cfg) if lvl == 'FAIL']
        if bad:
            print('[FAIL] ' + DOC + ': ' + '; '.join(bad))
            return 1
    seed = a.seed if a.seed is not None else int(doc.get('seed') or 0)
    new, rep = vary(score, level=level, keep=keep_exact(project), parts=doc.get('parts'),
                    protect_bars=doc.get('protect_bars') or (), seed=seed, cfg=cfg)
    print(f"level: {level} (from {where})")
    for name, t in rep['tracks'].items():
        if t.get('changed'):
            print(f"  {name:28s} {t['share_before']:5.0%} -> {t['share_after']:5.0%} copied ({t['changed']} bars varied)")
    print(f"whole piece {rep['before']['piece_share']:.0%} -> {rep['after']['piece_share']:.0%}; "
          f"{rep['harmony_fit_moved']} varied note(s) landed on the harmony")
    if a.dry_run:
        for e in rep['events'][:40]:
            print(f"  bar {e['bar']:4d} {e['track']}: {e['what']} (a copy of bar {e['copy_of']})")
        return 0
    out = a.score if a.in_place else (a.out or os.path.splitext(a.score)[0] + '_varied.json')
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(new, fh, indent=1, ensure_ascii=False)
    rp = write_report(project, rep, out)
    print(f'wrote {out}' + (f' and {rp}' if rp else ''))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
