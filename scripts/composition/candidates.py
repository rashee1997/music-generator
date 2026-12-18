# SPDX-License-Identifier: AGPL-3.0-or-later
"""candidates.py - many developments of a motif, scored, the best kept. Rules and arithmetic only: no model.

    python scripts/candidates.py motif.json --key D --mode minor --n 24 --top 4 [--seed 7] [--json out.json]

motif.json is a list of notes `[{t, d, p, v}, ...]` with `t` and `d` in beats.

A candidate is the motif put through one to three operations of `motivic.py` (transpose by degrees, invert,
retrograde, augment, diminish, fragment, sequence, displace, expand), snapped back into the key. It is scored on:

  entropy     interval entropy in bits (a line that uses several interval sizes, not one)
  contour     share of direction changes (a line that turns, not a scale)
  recovery    share of leaps (> 4 semitones) answered by a step the other way (common-practice voice leading)
  relation    how much of the reference's interval shape survives under identity, inversion, retrograde or both
  novelty     0 when the candidate is the reference moved in time (a copy), 1 otherwise
  copy        share of bars that repeat an earlier bar exactly (`bar_copy_share`)

total = the weighted sum of these, with the weights of references/data/presets/composition/composition.json.
The weights are starting values: they rank a development above a copy and a related line above a random one, which the
tests check; they do not say which candidate is beautiful. The agent chooses among the top few and says why.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import motivic  # noqa: E402

def _cfg():
    """Weights and interval sizes: references/data/presets/composition/composition.json `candidates`."""
    import engine_data
    return engine_data.block('composition', 'candidates')


def _bars(notes, bb):
    bars = {}
    for n in notes:
        b = int(float(n['t']) // bb + 1e-9)
        p = n['p']
        p = p if isinstance(p, str) else int(round(float(p)))          # a drum note is named ('snare'), not numbered
        bars.setdefault(b, []).append((round(float(n['t']) - b * bb, 3), str(p), round(float(n.get('d', 0.0)), 2)))
    return {b: tuple(sorted(v)) for b, v in bars.items()}


def bar_copy_share(notes, bb=4.0):
    """Share of bars (with notes) whose content (onset in the bar, pitch, length) repeats an earlier bar exactly."""
    bars = _bars(notes, float(bb))
    if not bars:
        return 0.0
    seen, copies = set(), 0
    for b in sorted(bars):
        if bars[b] in seen:
            copies += 1
        seen.add(bars[b])
    return copies / len(bars)


def _line(notes):
    """The top voice: one pitch per onset (the highest), in time order."""
    by = {}
    for n in notes:
        t = round(float(n['t']), 4)
        by[t] = max(by.get(t, -1), int(round(float(n['p']))))
    return [by[t] for t in sorted(by)], sorted(by)


def _intervals(notes):
    ps, _ = _line(notes)
    return [b - a for a, b in zip(ps, ps[1:])]


def entropy(iv):
    if not iv:
        return 0.0
    vals, counts = np.unique(np.abs(iv), return_counts=True)
    p = counts / counts.sum()
    return float(-(p * np.log2(p)).sum())


def contour(iv):
    s = [np.sign(x) for x in iv if x]
    if len(s) < 2:
        return 0.0
    return sum(1 for a, b in zip(s, s[1:]) if a != b) / (len(s) - 1)


def recovery(iv):
    c = _cfg()
    leaps = [(i, x) for i, x in enumerate(iv[:-1]) if abs(x) > int(c['leap_semitones'])]
    if not leaps:
        return 1.0
    ok = sum(1 for i, x in leaps if 0 < abs(iv[i + 1]) <= int(c['step_semitones']) and np.sign(iv[i + 1]) != np.sign(x))
    return ok / len(leaps)


def relation(iv, ref_iv):
    """Best share of matching intervals (within a semitone) under identity, inversion, retrograde, retrograde-inversion."""
    if not iv or not ref_iv:
        return 0.0
    forms = [ref_iv, [-x for x in ref_iv], [-x for x in ref_iv[::-1]], list(ref_iv[::-1])]
    best = 0.0
    for f in forms:
        n = min(len(f), len(iv))
        hit = sum(1 for a, b in zip(f[:n], iv[:n]) if abs(a - b) <= 1)
        best = max(best, hit / max(len(f), 1))
    return best


def _is_copy(notes, ref):
    a, ta = _line(notes)
    b, tb = _line(ref)
    if len(a) != len(b) or not a:
        return False
    da = [round(x - ta[0], 3) for x in ta]
    db = [round(x - tb[0], 3) for x in tb]
    return da == db and [x - a[0] for x in a] == [x - b[0] for x in b]


def score(notes, ref=None, bb=4.0):
    iv = _intervals(notes)
    out = {'entropy': entropy(iv), 'contour': contour(iv), 'recovery': recovery(iv), 'copy': bar_copy_share(notes, bb)}
    if ref is not None:
        out['relation'] = relation(iv, _intervals(ref))
        out['novelty'] = 0.0 if _is_copy(notes, ref) else 1.0
    else:
        out['relation'], out['novelty'] = 0.5, 1.0
    w = _cfg()['weights']
    out['total'] = float(sum(float(w[k]) * out[k] for k in w))
    return out


def _snap(notes, key):
    return [dict(n, p=int(key.pitch(key.degree_of(int(n['p']))))) for n in notes]


OPS = [
    ('transpose', lambda r: {'degrees': int(r.choice([-3, -2, -1, 1, 2, 3, 4]))}),
    ('invert', lambda r: {}),
    ('retrograde', lambda r: {}),
    ('augment', lambda r: {'factor': float(r.choice([1.5, 2.0]))}),
    ('diminish', lambda r: {'factor': 0.5}),
    ('fragment', lambda r: {'at': float(r.choice([0.0, 0.25, 0.5])), 'length': 0.5}),
    ('sequence', lambda r: {'copies': 2, 'degrees': int(r.choice([-2, -1, 1, 2]))}),
    ('displace', lambda r: {'beats': float(r.choice([0.5, 1.0, 1.5]))}),
    ('expand', lambda r: {'factor': float(r.choice([1.25, 1.5]))}),
]
_KEYED = {'transpose', 'sequence', 'invert'}


def generate(motif, key, n=16, seed=0):
    """n candidates: [{ops: [[kind, params], ...], notes}], seeded, every one snapped into `key`."""
    rng = np.random.default_rng(int(seed))
    out, seen = [], set()
    tries = 0
    while len(out) < n and tries < n * 20:
        tries += 1
        chain = []
        notes = [dict(x) for x in motif]
        for _ in range(int(rng.integers(1, 4))):
            kind, mk = OPS[int(rng.integers(len(OPS)))]
            params = mk(rng)
            kw = dict(params, key=key) if kind in _KEYED else params
            try:
                notes = motivic.transform(notes, kind, **kw)
            except ValueError:
                continue
            chain.append([kind, params])
        if not chain or not notes:
            continue
        notes = _snap(notes, key)
        sig = json.dumps(chain, sort_keys=True)
        if sig in seen:
            continue
        seen.add(sig)
        out.append({'ops': chain, 'notes': notes})
    return out


def best(motif, key, n=16, top=4, seed=0, bb=4.0):
    cands = generate(motif, key, n=n, seed=seed)
    for c in cands:
        c['score'] = score(c['notes'], ref=motif, bb=bb)
    return sorted(cands, key=lambda c: -c['score']['total'])[:top]


def main(argv=None):
    import theory
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('motif')
    ap.add_argument('--key', default='C')
    ap.add_argument('--mode', default='major')
    ap.add_argument('--n', type=int, default=24)
    ap.add_argument('--top', type=int, default=4)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--json')
    a = ap.parse_args(argv)
    with open(a.motif, encoding='utf-8') as fh:
        motif = json.load(fh)
    top = best(motif, theory.Key(a.key, a.mode), a.n, a.top, a.seed)
    for i, c in enumerate(top, 1):
        s = c['score']
        print(f"{i}. total {s['total']:.3f}  ops {c['ops']}  entropy {s['entropy']:.2f} relation {s['relation']:.2f} "
              f"novelty {s['novelty']:.0f} contour {s['contour']:.2f} recovery {s['recovery']:.2f}")
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(top, fh, indent=1)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
