# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""motivic.py - develop a theme instead of repeating a cell.

The expression report could already say "one cell, not a theme that develops", and `theory.vary_phrase` offered
three transforms (transpose, invert, displace). A theme that argues needs the rest of the classical vocabulary:
retrograde, augmentation, diminution, fragmentation, sequence and intervallic expansion/contraction, placed by a
written plan (statement, sequence, fragmentation, liquidation, return).

Notes are the engine's plain dicts {"t": beat, "d": beats, "p": midi, "v": 0..1, optional "deg"}. Every function
returns new dicts and never edits its input, so a motif can be developed in several directions from one copy.

    from motivic import develop
    plan = [{"kind": "statement"},
            {"kind": "sequence", "copies": 2, "step_beats": 2, "degrees": -1},
            {"kind": "fragment", "at": 0.0, "length": 0.5},
            {"kind": "augment", "factor": 2.0},
            {"kind": "return", "transform": "invert"}]
    notes, events = develop(motif, plan, bb=4, key=key)

The transforms are data too: `references/data/presets/development/transforms.json` names them and what each one is
for, read by `load_transforms()`; a plan is JSON in `references/data/presets/development/plans.json`, so a new
development shape is a preset edit, never a script. Nothing here judges taste: `economy()` measures recurrence and
transformation (how much of the figure returns, and how much of it returns changed), which is what the previous
`identical_bar_share` could not see.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
TRANSFORMS_PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'development', 'transforms.json')
PLANS_PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'development', 'plans.json')

TRANSFORMS = ('statement', 'transpose', 'invert', 'retrograde', 'augment', 'diminish', 'fragment', 'sequence',
              'expand', 'contract', 'displace')


# ------------------------------------------------------------------------------------------------ helpers

def _copy(n, **kw):
    out = dict(n)
    out.update(kw)
    return out


def _sorted(notes):
    return sorted(notes, key=lambda n: (float(n['t']), int(n.get('p', 0))))


def bounds(notes):
    """(first beat, last beat) of the notes as written; (0, 0) for an empty phrase."""
    if not notes:
        return 0.0, 0.0
    lo = min(float(n['t']) for n in notes)
    hi = max(float(n['t']) + float(n.get('d', 0.0)) for n in notes)
    return lo, hi


def _anchor(notes):
    return min(float(n['t']) for n in notes) if notes else 0.0


def _shift(notes, beats):
    return [_copy(n, t=float(n['t']) + beats) for n in notes]


def _scale_time(notes, factor):
    """Multiply offsets from the phrase's first beat and every duration by `factor`."""
    lo = _anchor(notes)
    return [_copy(n, t=lo + (float(n['t']) - lo) * factor, d=max(1e-3, float(n.get('d', 0.0)) * factor))
            for n in notes]


# ------------------------------------------------------------------------------------------------ transforms

def transpose(notes, semitones=0, degrees=0, key=None):
    """Move the phrase by semitones, or by scale degrees when a Key is given and degrees != 0."""
    if degrees and key is not None:
        out = []
        for n in notes:
            d = n.get('deg')
            if d is None:
                d = key.degree_of(int(n['p']))
            deg = int(d) + int(degrees)
            out.append(_copy(n, p=key.pitch(deg), deg=deg))
        return out
    return [_copy(n, p=int(n['p']) + int(semitones)) for n in notes]


def invert(notes, axis=None, key=None):
    """Mirror the contour. `axis` is a MIDI pitch (default: the phrase's first note)."""
    if not notes:
        return []
    if axis is None:
        axis = int(_sorted(notes)[0]['p'])
    out = []
    for n in notes:
        p = 2 * int(axis) - int(n['p'])
        n2 = _copy(n, p=p)
        if key is not None:
            n2['deg'] = key.degree_of(p)
        out.append(n2)
    return out


def retrograde(notes, span=None):
    """Play the phrase backwards: the last note starts where the phrase ends."""
    if not notes:
        return []
    lo, hi = span if span is not None else bounds(notes)
    out = []
    for n in notes:
        t = hi - (float(n['t']) - lo) - float(n.get('d', 0.0))
        out.append(_copy(n, t=max(lo, t)))
    return _sorted(out)


def augment(notes, factor=2.0):
    """Stretch the rhythm (and the spaces) by `factor`; pitch is untouched."""
    if factor <= 0:
        raise ValueError('augment: factor must be > 0')
    return _scale_time(notes, float(factor))


def diminish(notes, factor=0.5):
    """Compress the rhythm by `factor`; a factor >= 1 is augmentation and is refused as a separate name."""
    if not 0 < factor < 1:
        raise ValueError('diminish: factor must be between 0 and 1 (use augment for >= 1)')
    return _scale_time(notes, float(factor))


def fragment(notes, at=0.0, length=None, span=None):
    """Keep one window of the phrase: `at` is a share of the span (or a beat when `span` is given)."""
    if not notes:
        return []
    lo, hi = span if span is not None else bounds(notes)
    total = max(1e-6, hi - lo)
    start = lo + (float(at) * total if span is None else float(at))
    end = hi if length is None else start + (float(length) * total if span is None else float(length))
    out = []
    for n in _sorted(notes):
        t = float(n['t'])
        d = float(n.get('d', 0.0))
        if t < end and t + d > start:
            nt = max(start, t)
            nd = min(end, t + d) - nt
            if nd > 1e-6:
                out.append(_copy(n, t=nt, d=nd))
    return out


def sequence(notes, copies=3, step_beats=None, semitones=0, degrees=0, key=None):
    """Repeat the phrase `copies` times, each entry later in time and further along the scale."""
    if copies < 1:
        raise ValueError('sequence: copies must be >= 1')
    lo, hi = bounds(notes)
    step = float(step_beats) if step_beats is not None else max(1e-6, hi - lo)
    out = []
    for k in range(int(copies)):
        seg = transpose(notes, semitones=float(semitones) * k, degrees=float(degrees) * k, key=key)
        out.extend(_shift(seg, step * k))
    return _sorted(out)


def expand(notes, factor=1.5):
    """Stretch the intervals away from the first note; the rhythm stays as written."""
    if not notes or factor <= 0:
        return list(notes)
    axis = int(_sorted(notes)[0]['p'])
    return [_copy(n, p=int(round(axis + (int(n['p']) - axis) * float(factor)))) for n in notes]


def contract(notes, factor=0.5):
    """Pull the intervals toward the first note; `factor` is the same as expand's."""
    return expand(notes, factor)


def displace(notes, beats=0.5):
    """Move the phrase inside its bars without changing a pitch."""
    return _sorted(_shift(notes, float(beats)))


def transform(notes, kind, **kw):
    """One entry point for the vocabulary; an unknown kind is an error, never a silent repeat."""
    table = {
        'statement': lambda ns, **_: list(ns),
        'transpose': transpose,
        'invert': invert,
        'retrograde': retrograde,
        'augment': augment,
        'diminish': diminish,
        'fragment': fragment,
        'sequence': sequence,
        'expand': expand,
        'contract': contract,
        'displace': displace,
    }
    if kind not in table:
        raise ValueError(f'motivic.transform: unknown kind {kind!r}; use one of {sorted(table)}')
    return table[kind](notes, **kw)


# ------------------------------------------------------------------------------------------------ plans

def load_transforms(path=TRANSFORMS_PATH):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_plans(path=PLANS_PATH):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def plan(name, path=PLANS_PATH):
    """A shipped development plan by name, e.g. 'classical_arc' or 'loop_development'."""
    plans = load_plans(path)
    if name not in plans:
        raise KeyError(f'motivic.plan: {name!r} is not in {sorted(plans)}')
    return list(plans[name]['steps'])


def apply_plan(notes, steps, bb=4.0, key=None, gap_beats=0.0):
    """Place each plan step after the previous one.

    A step is {"kind": <transform or statement>, ...transform arguments..., optional "gap_beats": n}.
    Returns (notes, events), where each event records what was placed, where and by which transform.
    """
    if not notes:
        return [], []
    cursor = _anchor(notes)
    out, events = [], []
    for i, step in enumerate(steps):
        kind = step.get('kind', 'statement')
        kw = {k: v for k, v in step.items() if k not in ('kind', 'gap_beats', 'at_beat')}
        if kind == 'statement':
            seg = list(notes)
        else:
            seg = transform(notes, kind, **kw)
        if 'at_beat' in step:
            cursor = float(step['at_beat'])
        lo, hi = bounds(seg)
        seg = _shift(seg, cursor - lo)
        out.extend(seg)
        events.append(dict(index=i, kind=kind, start_beat=round(cursor, 6), end_beat=round(cursor + (hi - lo), 6),
                           notes=len(seg)))
        cursor = cursor + (hi - lo) + float(step.get('gap_beats', gap_beats))
    return _sorted(out), events


def develop(notes, steps=None, bb=4.0, key=None, name=None, gap_beats=0.0):
    """`develop(motif, plan_name='classical_arc')` or an explicit step list."""
    if steps is None:
        steps = plan(name or 'classical_arc')
    return apply_plan(notes, steps, bb=bb, key=key, gap_beats=gap_beats)


# ------------------------------------------------------------------------------------------------ measurement

def _signature(notes, transpose_invariant=True):
    """(interval list, duration list) of a phrase, by onset order."""
    ns = _sorted(notes)
    if len(ns) < 2:
        return (), ()
    ps = [int(n['p']) for n in ns]
    iv = [b - a for a, b in zip(ps, ps[1:])]
    du = [round(float(n.get('d', 0.0)), 3) for n in ns]
    if transpose_invariant:
        return tuple(iv), tuple(du)
    return (ps[0], tuple(iv)), tuple(du)


def _normalise(notes, bar_beats):
    """Move a phrase to beat 0 so two statements in different bars compare."""
    lo = _anchor(notes)
    return [_copy(n, t=float(n['t']) - lo) for n in notes]


def _onsets(notes):
    return tuple(round(float(n['t']), 3) for n in _sorted(notes))   # relative to the bar the caller cut


def _contour(iv, flip=False):
    sign = lambda x: (x > 0) - (x < 0)
    return tuple(-sign(x) if flip else sign(x) for x in iv)


def economy(track_notes, bar_beats=4.0, motif_bars=2.0):
    """How much of the figure is the motif, how much is the motif transformed, and where it returns.

    motif_bars is the opening window taken as the motif. A bar is "exact" when its interval and duration
    signature equals the motif's, "transformed" when it matches under inversion, retrograde or augmentation,
    and "new" otherwise. This is a starting-value measurement, not a verdict on taste.
    """
    if not track_notes or bar_beats <= 0:
        return dict(bars=0, motif_bars=motif_bars, exact_share=0.0, transformed_share=0.0, new_share=0.0,
                    returns=[], flags=['no figure to develop'])
    notes = _sorted(track_notes)
    lo, hi = bounds(notes)
    n_bars = max(1, int(round((hi - lo) / bar_beats)))
    window = float(motif_bars) * bar_beats
    motif = [_copy(n, t=float(n['t']) - lo) for n in notes if lo <= float(n['t']) < lo + window]
    if len(motif) < 2:
        return dict(bars=n_bars, motif_bars=motif_bars, exact_share=0.0, transformed_share=0.0, new_share=1.0,
                    returns=[], flags=['the opening window holds fewer than two notes'])
    base_iv, base_du = _signature(motif)
    variants = {'exact': (base_iv, base_du),
                'augment': (base_iv, tuple(round(x * 2.0, 3) for x in base_du))}
    # a single interval is its own inversion and its own retrograde: only a phrase with at least two
    # intervals can be said to be transformed in either way
    if len(base_iv) >= 2:
        variants['inversion'] = (tuple(-x for x in base_iv), base_du)
        variants['retrograde'] = (tuple(reversed(base_iv)), tuple(reversed(base_du)))
    bars = []
    for b in range(n_bars):
        a = lo + b * window
        seg = [_copy(n, t=float(n['t']) - a) for n in notes if a <= float(n['t']) < a + window]
        if len(seg) < 2:
            bars.append(('new', b))
            continue
        iv, du = _signature(seg)
        kind = 'new'
        for name, (v_iv, v_du) in variants.items():
            if iv == v_iv and du == v_du:
                kind = name
                break
        if kind == 'exact' and _onsets(seg) != _onsets(motif):
            kind = 'displace'      # the same pitches and lengths, moved inside the bar
        elif kind == 'new' and len(iv) >= 2 and du == base_du and _contour(iv) == _contour(base_iv, flip=True):
            kind = 'inversion'     # the contour mirrored, the rhythm kept; a chord-snapped inversion shifts some intervals
        bars.append((kind, b))
    exact = sum(1 for k, _ in bars if k == 'exact')
    transformed = sum(1 for k, _ in bars if k in ('inversion', 'retrograde', 'augment', 'displace'))
    total = len(bars)
    flags = []
    if exact == 0 and transformed == 0:
        flags.append('the opening motif never returns: the figure has no home')
    elif transformed == 0:
        flags.append('the motif returns only as an exact copy: vary it (invert, augment, fragment)')
    if total >= 4 and (exact + transformed) / total > 0.9:
        flags.append('nearly every bar restates the motif: develop it, do not repeat it')
    if total >= 6 and transformed / max(1, exact + transformed) < 0.2:
        flags.append('less than a fifth of the returns are transformed')
    # a return is a restatement after the statement: bar 1 is where the motif is introduced, not a return
    returns = [dict(bar=b + 1, kind=k) for k, b in bars if k != 'new' and b > 0]
    return dict(bars=total, motif_bars=motif_bars, exact_share=round(exact / total, 4),
                transformed_share=round(transformed / total, 4), new_share=round((total - exact - transformed) / total, 4),
                returns=returns, flags=flags)


def main(argv=None):
    ap = argparse.ArgumentParser(description='theme transformations, development plans and motif economy')
    ap.add_argument('score', nargs='?', help='a score JSON to measure (figures are read from the melody/lead/vocal track)')
    ap.add_argument('--plan', default=None, help='write a shipped development plan as notes (needs --motif)')
    ap.add_argument('--motif', default=None, help='a JSON file holding a note list to develop')
    ap.add_argument('--list', action='store_true', help='list shipped plans')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.list:
        for name, p in load_plans().items():
            print(f'{name}: {p.get("why", "")} ({len(p["steps"])} steps)')
        return 0
    if a.plan and a.motif:
        motif = json.load(open(a.motif, encoding='utf-8'))
        notes, events = develop(motif, steps=plan(a.plan))
        print(json.dumps(dict(events=events, notes=notes), indent=2) if a.json else f'{len(notes)} notes in {len(events)} steps')
        return 0
    if a.score:
        score = json.load(open(a.score, encoding='utf-8'))
        track = next((t for t in score.get('tracks', []) if t.get('role') in ('melody', 'lead', 'vocal')), None)
        if track is None:
            print('no figure track (melody/lead/vocal)')
            return 2
        ts = score.get('ts') or [4, 4]
        bar_beats = float(ts[0]) * 4.0 / float(ts[1])
        e = economy(track.get('notes', []), bar_beats=bar_beats)
        print(json.dumps(e, indent=2) if a.json else
              f"bars {e['bars']}: {100 * e['exact_share']:.0f}% exact, {100 * e['transformed_share']:.0f}% transformed; "
              + ('; '.join(e['flags']) if e['flags'] else 'the motif develops'))
        return 0
    ap.print_help()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
