# SPDX-License-Identifier: AGPL-3.0-or-later
"""idioms.py - orchestral figures as data, realised over a chord plan, varied on every repeat.

An idiom (references/data/presets/idioms/<name>.json, or the project's presets/idioms/) is a cell of steps over a chord:

    {"name": "string_ostinato_drive", "family": "bowed", "roles": ["ostinato"], "what": "...", "source": "...",
     "register": [50, 69], "art": "staccato", "cell_beats": 2,
     "steps": [[0, "r", 0.4, 1.0], [0.5, "5", 0.4, 0.6], ...],    # [beat, token(s), length in beats, accent 0..1]
     "vary": ["accent_shift", "neighbour", "octave_lift", "thin", "fill", "invert_contour"],
     "cadence": "thin"}                                               # the variation a phrase's last bar takes

Tokens: r (root), 3, 5, 7 (the chord's third, fifth, seventh; a triad's 7 is the octave), 8 (root an octave up),
b (root an octave down), s (the scale step above the previous tone), joined with + for a chord ("r+3+5"), "-" a rest.

A cell is tiled across the bar; every bar after the first takes one or two variation operators, chosen by a seeded
generator so that no bar content repeats an earlier one while an unused combination exists. The same figure, played by a
person, is never the same twice: accents move, a neighbour note slips in, the last note lifts, a beat drops out. Every
variation stays on the chord or the scale. Velocities follow the `dyn` line across the bars, shaped by each step's accent.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SHIPPED = os.path.join(HERE, '..', 'references', 'data', 'presets', 'idioms')
KEYS = {'name', 'family', 'roles', 'what', 'source', 'register', 'art', 'cell_beats', 'steps', 'vary', 'cadence'}
VARIATIONS = ('accent_shift', 'neighbour', 'octave_lift', 'thin', 'fill', 'invert_contour', 'drop_octave')
TOKENS = {'r', '3', '5', '7', '8', 'b', 's', '-'}


def _dirs():
    out = []
    try:
        import presets
        out += [os.path.join(r, 'idioms') for r in reversed(presets.PROJECT_ROOTS)]
    except Exception:
        pass
    return out + [SHIPPED]


def library():
    lib = {}
    for d in reversed(_dirs()):
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith('.json'):
                with open(os.path.join(d, f), encoding='utf-8') as fh:
                    lib[f[:-5]] = json.load(fh)
    return lib


def problems(d):
    out = []
    for k in d:
        if k not in KEYS:
            out.append(f'unknown key "{k}"')
    for k in ('name', 'what', 'source', 'register', 'steps', 'cell_beats'):
        if k not in d:
            out.append(f'missing "{k}"')
    reg = d.get('register') or []
    if not (isinstance(reg, list) and len(reg) == 2 and 0 <= reg[0] < reg[1] <= 127):
        out.append('register must be [low, high] MIDI')
    for i, s in enumerate(d.get('steps') or []):
        if not (isinstance(s, list) and len(s) == 4):
            out.append(f'steps[{i}] must be [beat, token, length, accent]')
            continue
        for tok in str(s[1]).split('+'):
            if tok not in TOKENS:
                out.append(f'steps[{i}]: unknown token "{tok}"')
        if not (0 <= float(s[0]) < float(d.get('cell_beats', 1e9))):
            out.append(f'steps[{i}]: beat outside the cell')
        if not (0.0 <= float(s[3]) <= 1.0):
            out.append(f'steps[{i}]: accent must be 0..1')
    for v in d.get('vary') or []:
        if v not in VARIATIONS:
            out.append(f'vary: unknown variation "{v}" (known: {", ".join(VARIATIONS)})')
    if d.get('cadence') and d['cadence'] not in VARIATIONS:
        out.append(f'cadence: unknown variation "{d["cadence"]}"')
    return out


def _chord_tones(key, sym, register):
    ch = key.chord(sym)
    tones = ch['tones']
    lo = int(register[0])
    root = lo + ((ch['root_pc'] - lo) % 12)
    third = root + (tones[1] if len(tones) > 1 else 4)
    fifth = root + (tones[2] if len(tones) > 2 else 7)
    seventh = root + (tones[3] if len(tones) > 3 else 12)
    return {'r': root, '3': third, '5': fifth, '7': seventh, '8': root + 12, 'b': root - 12}


def _cell(d, key, sym):
    reg = d['register']
    ct = _chord_tones(key, sym, reg)
    steps, prev = [], ct['r']
    for beat, tok, length, acc in d['steps']:
        ps = []
        for t in str(tok).split('+'):
            if t == '-':
                continue
            if t == 's':
                p = key.pitch(key.degree_of(prev) + 1)
            else:
                p = ct[t]
            ps.append(int(p))
        if ps:
            prev = ps[-1]
        steps.append([float(beat), ps, float(length), float(acc)])
    return steps


def _vary(steps, op, key, reg, rng, cell_beats):
    s = [[b, list(ps), l, a] for b, ps, l, a in steps]
    played = [i for i, x in enumerate(s) if x[1]]
    if op == 'accent_shift' and len(s) > 1:
        acc = [x[3] for x in s]
        acc = acc[-1:] + acc[:-1]
        for x, a in zip(s, acc):
            x[3] = a
    elif op == 'neighbour' and len(played) > 1:
        i = int(rng.choice(played[1:]))
        s[i][1] = [int(key.pitch(key.degree_of(p) + 1)) for p in s[i][1]]
    elif op == 'octave_lift' and played:
        i = played[-1]
        if max(s[i][1]) + 12 <= reg[1] + 12:
            s[i][1] = [p + 12 for p in s[i][1]]
    elif op == 'drop_octave' and played:
        i = played[0]
        if min(s[i][1]) - 12 >= reg[0] - 12:
            s[i][1] = [p - 12 for p in s[i][1]]
    elif op == 'thin' and len(played) > 2:
        i = int(rng.choice(played[1:]))
        s[i][1] = []
    elif op == 'fill' and played:
        last = s[played[-1]]
        p = last[1][-1]
        t0 = cell_beats - 0.5
        s = [x for x in s if x[0] < t0]
        s.append([t0, [int(key.pitch(key.degree_of(p) + 1))], 0.25, 0.55])
        s.append([t0 + 0.25, [int(key.pitch(key.degree_of(p) + 2))], 0.25, 0.65])
    elif op == 'invert_contour' and len(played) > 2:
        ps = [s[i][1] for i in played]
        for i, p in zip(played, ps[::-1]):
            s[i][1] = p
    return s


def realise(name_or_dict, chords, key, bars, bb=4.0, seed=0, dyn=(0.6, 0.6), at=0.0, register=None, art=None):
    """Notes `{t, d, p, v, art?}` (t in beats from `at`) for `bars` bars over `chords` (one symbol per bar, cycled)."""
    d = library()[name_or_dict] if isinstance(name_or_dict, str) else dict(name_or_dict)
    bad = problems(d)
    if bad:
        raise ValueError(f'idiom {d.get("name")}: ' + '; '.join(bad))
    if register:
        d['register'] = list(register)
    reg = d['register']
    cb = float(d['cell_beats'])
    rng = np.random.default_rng(int(seed))
    ops = list(d.get('vary') or [])
    art = art or d.get('art')
    out, seen = [], set()
    for bar in range(int(bars)):
        sym = chords[bar % len(chords)] if chords else 'i'
        base = _cell(d, key, sym)
        reps = max(1, int(round(bb / cb)))
        cadence = (bar % 4 == 3) and d.get('cadence')
        chosen = None
        for _attempt in range(12):
            plan = []
            if bar > 0 and ops:
                k = int(rng.integers(1, 3))
                plan = [str(x) for x in rng.choice(ops, size=min(k, len(ops)), replace=False)]
            if cadence:
                plan = plan[:1] + [d['cadence']]
            cells = []
            for r in range(reps):
                c = base
                for op in plan:
                    if op == 'fill' and r < reps - 1:
                        continue
                    c = _vary(c, op, key, reg, rng, cb)
                cells.append(c)
            sig = (sym, json.dumps(cells))
            chosen = cells
            if sig not in seen or not ops:
                break
        seen.add((sym, json.dumps(chosen)))
        frac = bar / max(int(bars) - 1, 1)
        level = float(dyn[0]) + (float(dyn[1]) - float(dyn[0])) * frac
        for r, cell in enumerate(chosen):
            for beat, ps, length, acc in cell:
                t = at + bar * bb + r * cb + beat
                if beat + r * cb >= bb:
                    continue
                for p in ps:
                    v = level * (0.72 + 0.28 * acc) * (1.0 + 0.04 * float(rng.uniform(-1, 1)))
                    n = {'t': round(t, 4), 'd': round(min(length, bb - (beat + r * cb)), 4), 'p': int(p),
                         'v': round(float(np.clip(v, 0.05, 1.0)), 3)}
                    if art:
                        n['art'] = art
                    out.append(n)
    return out
