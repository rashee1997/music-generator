# SPDX-License-Identifier: AGPL-3.0-or-later
"""phrase.py - write music as phrases, not note loops: motifs, developments, idioms and a dynamic line, compiled to notes.

    python scripts/phrase.py spec.json --score scores/x_score.json -o scores/x_score.json

spec.json
    {"key": "D", "mode": "minor", "ts": [4, 4],
     "motifs": {"cell": {"degrees": [1, 5, 3, 6], "rhythm": [2, 2, 2, 2], "octave": 4}},     # degrees from 1 = tonic
     "tracks": {
       "horn_theme": [
          {"at_bar": 5, "motif": "cell", "dyn": [0.5, 0.8], "art": "legato"},
          {"at_bar": 9, "motif": "cell", "ops": [["sequence", {"copies": 2, "degrees": 2}], ["augment", {"factor": 1.5}]]}],
       "strings_bed": [
          {"at_bar": 1, "bars": 8, "idiom": "string_pad_breathing", "chords": "i i VI VI iv iv V V", "dyn": [0.4, 0.6]}]}}

A motif event places the motif at a bar and develops it with `motivic.py` operations (transpose by degrees, invert,
retrograde, augment, diminish, fragment, sequence, expand, contract, displace). Every development is snapped back into the
key unless the event says `"chromatic": true`. `dyn` is a [start, end] velocity line across the phrase with a gentle arch
(peak at 60 % of the phrase, +6 %); the first note of each bar carries a small metric accent. An idiom event realises an
idiom over a chord plan (idioms.py), varied on every repeat. An unknown key or operation is an error, never ignored.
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

import idioms   # noqa: E402
import motivic  # noqa: E402
import theory   # noqa: E402

EVENT_KEYS = {'at_bar', 'at_beat', 'motif', 'ops', 'dyn', 'art', 'octave', 'chromatic', 'bars', 'idiom', 'chords',
              'seed', 'register', 'transpose_octaves'}
SPEC_KEYS = {'key', 'mode', 'ts', 'motifs', 'tracks', 'track_info'}
MOTIF_KEYS = {'degrees', 'rhythm', 'octave', 'rests'}
_KEYED = {'transpose', 'sequence', 'invert'}


def _check(d, allowed, where):
    bad = set(d) - allowed
    if bad:
        raise ValueError(f'{where}: unknown key(s) {sorted(bad)}; known: {sorted(allowed)}')


def motif_notes(m, key, octave=None):
    """A motif's notes from degrees (1 = tonic, may exceed 7 or go below 1) and a rhythm in beats; `null` is a rest."""
    _check(m, MOTIF_KEYS, 'motif')
    degs, rhy = m['degrees'], m['rhythm']
    if len(degs) != len(rhy):
        raise ValueError('motif: degrees and rhythm must have the same length')
    oc = int(octave if octave is not None else m.get('octave', 4))
    k = theory.Key(key.tonic_name, key.mode, oc)
    out, t = [], 0.0
    for d, r in zip(degs, rhy):
        if d is not None:
            deg = int(d) - 1
            out.append({'t': t, 'd': float(r), 'p': int(k.pitch(deg)), 'v': 0.6, 'deg': deg})
        t += float(r)
    return out


def _dyn(notes, line):
    if not notes:
        return notes
    a, b = (float(line[0]), float(line[1])) if line else (0.6, 0.6)
    t0 = min(n['t'] for n in notes)
    t1 = max(n['t'] + n['d'] for n in notes)
    span = max(t1 - t0, 1e-6)
    out = []
    for n in notes:
        x = (n['t'] - t0) / span
        v = a + (b - a) * x + 0.06 * math.sin(math.pi * min(x / 0.6, 1.0) if x <= 0.6 else math.pi * (1 - (x - 0.6) / 0.8))
        out.append(dict(n, v=round(max(0.05, min(1.0, v)), 3)))
    return out


def compile_event(ev, spec, key, bb):
    _check(ev, EVENT_KEYS, 'event')
    start = float(ev.get('at_beat', (float(ev.get('at_bar', 1)) - 1.0) * bb))
    if 'idiom' in ev:
        chords = ev.get('chords') or 'i'
        chords = chords.split() if isinstance(chords, str) else list(chords)
        return idioms.realise(ev['idiom'], chords, key, int(ev.get('bars', 4)), bb, seed=int(ev.get('seed', 0)),
                              dyn=tuple(ev.get('dyn') or (0.6, 0.6)), at=start, register=ev.get('register'), art=ev.get('art'))
    if 'motif' not in ev:
        raise ValueError('event: needs "motif" or "idiom"')
    motifs = spec.get('motifs') or {}
    if ev['motif'] not in motifs:
        raise ValueError(f'event: unknown motif {ev["motif"]!r}; known: {sorted(motifs)}')
    notes = motif_notes(motifs[ev['motif']], key, ev.get('octave'))
    for op in ev.get('ops') or []:
        kind, params = (op[0], op[1] if len(op) > 1 else {}) if isinstance(op, (list, tuple)) else (op, {})
        kw = dict(params, key=key) if kind in _KEYED else dict(params)
        notes = motivic.transform(notes, kind, **kw)
    if ev.get('transpose_octaves'):
        notes = [dict(n, p=int(n['p']) + 12 * int(ev['transpose_octaves'])) for n in notes]
    if not ev.get('chromatic'):
        notes = [dict(n, p=int(key.pitch(key.degree_of(int(n['p']))))) for n in notes]
    lo = min(n['t'] for n in notes) if notes else 0.0
    notes = [dict(n, t=round(n['t'] - lo + start, 4)) for n in notes]
    notes = _dyn(notes, ev.get('dyn'))
    out = []
    for n in notes:
        n = {k: v for k, v in n.items() if k in ('t', 'd', 'p', 'v')}
        if ev.get('art'):
            n['art'] = ev['art']
        out.append(n)
    return out


def compile_spec(spec):
    """{track name: notes} for a spec."""
    _check(spec, SPEC_KEYS, 'spec')
    key = theory.Key(spec.get('key', 'C'), spec.get('mode', 'major'), 4)
    bb = float((spec.get('ts') or [4, 4])[0]) * 4.0 / float((spec.get('ts') or [4, 4])[1])
    out = {}
    for name, events in (spec.get('tracks') or {}).items():
        notes = []
        for ev in events:
            notes.extend(compile_event(ev, spec, key, bb))
        out[name] = sorted(notes, key=lambda n: (n['t'], n['p']))
    return out


def apply_to_score(score, spec):
    """A copy of `score` whose tracks named in the spec carry the compiled notes (a missing one is added)."""
    out = copy.deepcopy(score)
    compiled = compile_spec(spec)
    info = spec.get('track_info') or {}
    by = {t.get('name'): t for t in out.get('tracks', [])}
    for name, notes in compiled.items():
        if name in by:
            by[name]['notes'] = notes
        else:
            tr = {'name': name, 'instrument': name}
            tr.update(info.get(name) or {})
            tr['notes'] = notes
            out.setdefault('tracks', []).append(tr)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('spec')
    ap.add_argument('--score', required=True)
    ap.add_argument('-o', '--out', required=True)
    a = ap.parse_args(argv)
    with open(a.spec, encoding='utf-8') as fh:
        spec = json.load(fh)
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    out = apply_to_score(score, spec)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=1)
    print(f'{a.out}: {len(compile_spec(spec))} track(s) compiled')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
