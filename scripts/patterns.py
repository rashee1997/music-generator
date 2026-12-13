"""Pattern clips, step clips and the chord lane: generated notes that keep hand edits.

The score may carry two blocks next to `modifiers` (modifiers.py) and `buses` (render_plan.py):

    "chords": [{"t": 0, "chord": "i"}, {"t": 8, "chord": "VI"}, {"t": 16, "chord": "Bbmaj7"}],
    "patterns": {
      "keys": [
        {"id": "arp1", "mode": "arp", "rate": 0.5, "octave": 4, "span": 1, "gate": 0.8, "velocity": 0.6,
         "style": "updown", "seed": 1, "place": [{"at": 0, "length": 16}], "overrides": []},
        {"id": "beat", "mode": "steps", "rate": 0.25, "velocity": 0.8,
         "rows": [{"p": 36, "cells": [1, 0, 0, 0, 0.6, 0, 0, 0]}], "place": [{"at": 0, "length": 8}]}
      ]
    }

`chords` is the chord lane: each chord holds from its beat to the next one. A chord is a roman numeral read in the
score's key (`i`, `VI`, `V7/V`, `IVmaj7`: theory.Key.chord) or a name (`Dm`, `Bbmaj7`, `F#sus4`). With no lane the
patterns follow the key's tonic chord.

A pattern belongs to one part. `mode` is arp, chords, bass, melody or steps; `rate` is the step in beats; `gate` the
note length as a share of a step; `velocity` 0..1; `octave` where it sits (MIDI octave of its lowest note); `style`
depends on the mode (STYLES); `seed` makes random choices repeat. `place` lists where it plays, in beats. A step
pattern plays its `rows` (a pitch and one cell per step: 0 is off, otherwise the velocity) over and over.

The generator writes ordinary notes into the part, each marked `kw.pattern = id`, so the render needs nothing new.
`overrides` keeps the hand edits made to those notes ({t, p, del} / {t, p, set: {p, d, v}} / {add: note}): when a
pattern changes, `regenerate` works out what the hands changed against the old pattern, makes the new one and puts
the hand edits back, so changing the generator never loses them.

Pure Python over theory.py: no audio, so the page's server and the tests run it anywhere.
"""
import random
import re

import theory

MODES = ('arp', 'chords', 'bass', 'melody', 'steps')
STYLES = {
    'arp': ('up', 'down', 'updown', 'random', 'outside'),
    'chords': ('block', 'stab', 'offbeat'),
    'bass': ('root', 'root5', 'octave', 'walk'),
    'melody': ('steps', 'leaps', 'sparse'),
    'steps': ('grid',),
}
RATES = (0.125, 0.25, 1 / 3, 0.5, 2 / 3, 1.0, 2.0, 4.0)
MAX_PATTERNS = 16
MAX_NOTES = 4000
DEFAULTS = dict(rate=0.5, octave=4, span=1, gate=0.8, velocity=0.6, seed=1, density=0.7)
DEFAULT_OCTAVE = {'bass': 2, 'chords': 3, 'arp': 4, 'melody': 5, 'steps': 3}
DEFAULT_STYLE = {m: s[0] for m, s in STYLES.items()}
NAME_RE = re.compile(r'^([A-G][b#]?)(.*)$')


def _key_of(score):
    key = str(score.get('key') or 'C')
    mode = str(score.get('mode') or 'major')
    if ' ' in key:
        key, mode = key.split(None, 1)
        mode = mode.lower().replace(' ', '_')
    if mode not in theory.MODES:
        mode = 'major'
    if key not in theory.NOTE_PC:
        key = 'C'
    return theory.Key(key, mode)


def chord_info(sym, key):
    """A chord symbol (roman numeral in the key, or a name such as Dm7) as theory's chord dict. Raises ValueError."""
    s = str(sym or '').strip()
    if not s:
        raise ValueError('an empty chord')
    m = NAME_RE.match(s)
    if m and not re.match(r'^[b#]?(VII|VI|IV|V|III|II|I|vii|vi|iv|v|iii|ii|i)', s):
        root, suf = m.groups()
        bass = None
        if '/' in suf:
            suf, bass = suf.split('/', 1)
            if bass not in theory.NOTE_PC:
                raise ValueError(f'{s}: "{bass}" after the slash is not a note')
        minor = suf.startswith('m') and not suf.startswith('maj')
        _r, tones = key._symbol(('i' + suf[1:]) if minor else ('I' + suf))
        rp = theory.NOTE_PC[root]
        out = dict(sym=s, root_pc=rp, root_off=(rp - key.tpc) % 12, tones=sorted(set(tones)),
                   pcs={(rp + t) % 12 for t in tones}, function='named')
        if bass:
            out['bass_pc'] = theory.NOTE_PC[bass]
        return out
    return key.chord(s)


def _triad(key, i, sevenths=False):
    """The roman numeral of the chord built in thirds on degree i of the key's 7-note parent scale."""
    sc = key.parent
    root = sc[i]
    third, fifth = (sc[(i + 2) % 7] - root) % 12, (sc[(i + 4) % 7] - root) % 12
    num = ('I', 'II', 'III', 'IV', 'V', 'VI', 'VII')[i]
    if third == 4:
        sym = num + ('aug' if fifth == 8 else '')
    else:
        sym = num.lower() + ('dim' if fifth == 6 else '')
    if sevenths and 'dim' not in sym and 'aug' not in sym:
        seventh = (sc[(i + 6) % 7] - root) % 12
        sym += 'maj7' if seventh == 11 else '7'
    return sym


def tonic(key):
    return key.chord(_triad(key, 0) if len(key.parent) == 7 else 'I')


def lane(score):
    """The chord lane as [(beat, chord dict)], sorted; empty when the score has none."""
    key = _key_of(score)
    out = []
    for c in score.get('chords') or []:
        out.append((float(c['t']), chord_info(c['chord'], key)))
    return sorted(out, key=lambda x: x[0])


def chord_at(ln, beat, key):
    if not ln:
        return tonic(key)
    cur = ln[0][1]
    for t, ch in ln:
        if t <= beat + 1e-9:
            cur = ch
        else:
            break
    return cur


HARMONY_ROLES = ('chord', 'arp', 'pad', 'bass')


def guess(score, max_bars=512):
    """A chord lane read from the notes the score already holds: per bar, the key's chord (triad) whose notes the
    harmony parts (chord, arp, pad and bass roles; every pitched part when there are none) sound longest, the bass
    counting double. Repeats merge. Empty when the score has no pitched notes. Never saved by itself: the page offers
    it as a starting lane."""
    key = _key_of(score)
    if len(key.parent) != 7:
        return []
    ts = score.get('ts') or [4, 4]
    bar = ts[0] * 4.0 / ts[1] if isinstance(ts, (list, tuple)) and len(ts) == 2 and ts[1] else 4.0
    try:
        import roles
        role = lambda t: roles.canonical(t.get('role', '') or '')
    except Exception:
        role = lambda t: t.get('role')
    tracks = [t for t in score.get('tracks') or [] if t.get('notes') and not t.get('audio') and not t.get('drums')
              and 'drum' not in str(t.get('instrument', '')) and 'perc' not in str(t.get('role', ''))]
    harm = [t for t in tracks if role(t) in HARMONY_ROLES] or tracks
    weight = {}
    for t in harm:
        bass = role(t) == 'bass'
        for n in t['notes']:
            t0, d = float(n.get('t', 0)), float(n.get('d', 0))
            b = int(t0 // bar)
            if b >= max_bars:
                continue
            w = weight.setdefault(b, [0.0] * 12)
            w[int(n.get('p', 0)) % 12] += min(d, bar) * (2.0 if bass else 1.0)
    cands = [(sym, key.chord(sym)) for sym in diatonic(key)]
    out = []
    for b in sorted(weight):
        w = weight[b]
        if sum(w) <= 0:
            continue
        best = max(cands, key=lambda c: (sum(w[pc] for pc in c[1]['pcs']) - 0.5 * sum(w[pc] for pc in range(12)
                                                                                     if pc not in c[1]['pcs'])
                                         + 0.3 * w[c[1]['root_pc']]))
        if not out or out[-1]['chord'] != best[0]:
            out.append(dict(t=round(b * bar, 4), chord=best[0]))
    return out


def in_key(sym, key):
    """True when every note of the chord is in the key's scale (the chord lane offers these first)."""
    try:
        return chord_info(sym, key)['pcs'] <= key.pcs()
    except ValueError:
        return False


def diatonic(key, sevenths=False):
    """The key's own chords, as roman numerals in degree order, for the chord lane's picker."""
    if len(key.parent) != 7:
        return ['I']
    return [_triad(key, i, sevenths) for i in range(7)]


def clean(p):
    """A pattern with its defaults filled in. Raises ValueError with what is wrong."""
    if not isinstance(p, dict):
        raise ValueError('a pattern is an object {id, mode, ...}')
    mode = p.get('mode')
    if mode not in MODES:
        raise ValueError(f'mode "{mode}" is not one of {", ".join(MODES)}')
    out = dict(DEFAULTS, octave=DEFAULT_OCTAVE[mode], style=DEFAULT_STYLE[mode])
    out.update({k: v for k, v in p.items() if v is not None})
    out['id'] = str(out.get('id') or mode)
    if out['style'] not in STYLES[mode]:
        raise ValueError(f'{out["id"]}: style "{out["style"]}" is not one of {", ".join(STYLES[mode])}')
    for k, lo, hi in (('rate', 1 / 32, 8), ('gate', 0.05, 4), ('velocity', 0.01, 1), ('octave', 0, 8), ('span', 1, 4),
                      ('density', 0, 1)):
        v = float(out[k])
        if not lo <= v <= hi:
            raise ValueError(f'{out["id"]}: {k} is {lo:g}..{hi:g}')
        out[k] = v
    out['octave'], out['span'], out['seed'] = int(out['octave']), int(out['span']), int(out['seed'])
    place = out.get('place') or []
    if not isinstance(place, list) or not place:
        raise ValueError(f'{out["id"]}: place is a list of {{at, length}} in beats')
    for q in place:
        if not isinstance(q, dict) or float(q.get('at', -1)) < 0 or float(q.get('length', 0)) <= 0:
            raise ValueError(f'{out["id"]}: each place is {{at >= 0, length > 0}} in beats')
    if mode == 'steps':
        rows = out.get('rows') or []
        if not isinstance(rows, list) or not rows:
            raise ValueError(f'{out["id"]}: a step pattern needs rows [{{p, cells}}]')
        for r in rows:
            cells = r.get('cells') if isinstance(r, dict) else None
            if not isinstance(cells, list) or not 1 <= len(cells) <= 64 or not 0 <= int(r.get('p', -1)) <= 127:
                raise ValueError(f'{out["id"]}: a row is {{p 0..127, cells: 1 to 64 values 0..1}}')
            if any(not 0 <= float(c) <= 1 for c in cells):
                raise ValueError(f'{out["id"]}: a cell is 0 (off) to 1')
    if not isinstance(out.get('overrides') or [], list):
        raise ValueError(f'{out["id"]}: overrides is a list')
    return out


def problems(score, track_names=None):
    """Everything wrong with the score's `chords` and `patterns`, as sentences (empty = good)."""
    out = []
    key = _key_of(score)
    ch = score.get('chords')
    if ch is not None:
        if not isinstance(ch, list):
            out.append('chords: a list of {t, chord}')
        else:
            for i, c in enumerate(ch):
                try:
                    if float(c['t']) < 0:
                        raise ValueError('t is a beat >= 0')
                    chord_info(c['chord'], key)
                except (TypeError, KeyError, ValueError) as exc:
                    out.append(f'chords[{i}]: {exc}')
    names = set(track_names if track_names is not None else
                (str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or []))
    block = score.get('patterns')
    if block is not None:
        if not isinstance(block, dict):
            return out + ['patterns: an object {part: [pattern]}']
        for tname, pats in block.items():
            if names and tname not in names:
                out.append(f'patterns.{tname}: not a part of the score')
                continue
            if not isinstance(pats, list):
                out.append(f'patterns.{tname}: a list of patterns')
                continue
            if len(pats) > MAX_PATTERNS:
                out.append(f'patterns.{tname}: at most {MAX_PATTERNS}')
            seen = set()
            for p in pats:
                try:
                    c = clean(p)
                except (TypeError, ValueError) as exc:
                    out.append(f'patterns.{tname}: {exc}')
                    continue
                if c['id'] in seen:
                    out.append(f'patterns.{tname}: the id "{c["id"]}" is used twice')
                seen.add(c['id'])
    return out


def _n(t, d, p, v, pid):
    return dict(t=round(t, 4), d=round(max(0.01, d), 4), p=int(max(0, min(127, p))), v=round(max(0.01, min(1.0, v)), 3),
                kw={'pattern': pid})


def _scale_pitches(key, lo, hi):
    return [m for m in range(lo, hi + 1) if m % 12 in key.pcs()]


def generate(pattern, score, ln=None):
    """The notes one pattern writes (no overrides), sorted by time."""
    p = clean(pattern)
    key = _key_of(score)
    ln = lane(score) if ln is None else ln
    rng = random.Random(p['seed'])
    ts = score.get('ts') or [4, 4]
    bar = ts[0] * 4.0 / ts[1] if isinstance(ts, (list, tuple)) and len(ts) == 2 and ts[1] else 4.0
    rate, gate, vel, mode, style, pid = p['rate'], p['gate'], p['velocity'], p['mode'], p['style'], p['id']
    lo = 12 * (p['octave'] + 1)
    hi = lo + 12 * p['span'] + (7 if mode == 'chords' else 0)
    out = []
    for q in p['place']:
        at, length = float(q['at']), float(q['length'])
        steps = int(length / rate + 1e-6)
        prev_v, prev_b, prev_m, last_ch, idx = None, None, None, None, 0
        for k in range(steps):
            t = at + k * rate
            ch = chord_at(ln, t, key)
            if ch is not last_ch:
                idx, last_ch = 0, ch
            down = (t - at) % bar < 1e-6
            accent = 0.1 if down else 0.0
            d = rate * gate
            if mode == 'arp':
                pool = theory.chord_midis(ch, lo, hi) or [lo + ch['root_pc'] % 12]
                n = len(pool)
                if style == 'up':
                    m = pool[idx % n]
                elif style == 'down':
                    m = pool[-1 - idx % n]
                elif style == 'updown':
                    cyc = list(range(n)) + list(range(n - 2, 0, -1)) or [0]
                    m = pool[cyc[idx % len(cyc)]]
                elif style == 'outside':
                    order = [i // 2 if i % 2 == 0 else n - 1 - i // 2 for i in range(n)]
                    m = pool[order[idx % n]]
                else:
                    m = rng.choice(pool)
                out.append(_n(t, d, m, vel + accent, pid))
            elif mode == 'chords':
                if style == 'offbeat' and k % 2 == 0:
                    idx += 1
                    continue
                v = theory.voice_lead(ch, prev_v, lo, hi)
                prev_v = v
                dd = min(d, rate * 0.35) if style == 'stab' else d
                for m in v:
                    out.append(_n(t, dd, m, vel + accent, pid))
            elif mode == 'bass':
                root = theory.bass_note(ch, prev_b, lo, lo + 16)
                if style == 'root':
                    m = root
                elif style == 'root5':
                    m = root + 7 if idx % 2 else root
                elif style == 'octave':
                    m = root + 12 if idx % 2 else root
                else:                                       # walk: root, chord tones, then a step into the next chord
                    beat = idx % 4
                    nxt = chord_at(ln, t + rate, key)
                    if beat == 0:
                        m = root
                    elif beat in (1, 2):
                        up = [x for x in theory.chord_midis(ch, root + 1, root + 12)]
                        m = up[min(beat - 1, len(up) - 1)] if up else root
                    else:
                        target = theory.bass_note(nxt, prev_b, lo, lo + 16)
                        sc = _scale_pitches(key, target - 3, target + 3)
                        near = [x for x in sc if x != target] or [target - 1]
                        m = min(near, key=lambda x: (abs(x - prev_b) + abs(x - target), x))
                prev_b = root if style != 'walk' else m
                out.append(_n(t, d, m, vel + accent, pid))
            elif mode == 'melody':
                dens = p['density'] * (0.6 if style == 'sparse' else 1.0)
                if not down and rng.random() > dens:
                    idx += 1
                    continue
                sc = _scale_pitches(key, lo, lo + 14)
                tones = [x for x in sc if x % 12 in ch['pcs']] or sc
                if prev_m is None or down:
                    pool = tones
                    m = rng.choice(pool) if prev_m is None else min(pool, key=lambda x: abs(x - prev_m))
                else:
                    i = min(range(len(sc)), key=lambda j: abs(sc[j] - prev_m))
                    jump = rng.choice((-2, -1, 1, 2)) if style != 'leaps' else rng.choice((-4, -3, -2, 2, 3, 4))
                    m = sc[max(0, min(len(sc) - 1, i + jump))]
                prev_m = m
                out.append(_n(t, d, m, vel * (0.85 + 0.15 * rng.random()) + accent, pid))
            else:                                           # steps
                for r in p['rows']:
                    cells = r['cells']
                    c = float(cells[k % len(cells)])
                    if c > 0:
                        out.append(_n(t, rate * float(r.get('gate', gate)), int(r['p']), vel * c, pid))
            idx += 1
            if len(out) > MAX_NOTES:
                raise ValueError(f'{pid}: more than {MAX_NOTES} notes; shorten it or slow the rate')
    out.sort(key=lambda n: (n['t'], n['p']))
    return out


def _k(n):
    return round(float(n['t']), 3), int(n['p'])


def apply_overrides(notes, overrides):
    """The generated notes with the hand edits put back."""
    by = {_k(n): dict(n) for n in notes}
    for o in overrides or []:
        if 'add' in o:
            a = dict(o['add'])
            by[_k(a)] = a
            continue
        k = (round(float(o['t']), 3), int(o['p']))
        if k not in by:
            continue                                        # the note it edited is no longer made: the edit has nothing to hold
        if o.get('del'):
            by.pop(k)
        elif o.get('set'):
            by[k].update({kk: v for kk, v in o['set'].items() if kk in ('p', 'd', 'v')})
    return sorted(by.values(), key=lambda n: (n['t'], n['p']))


def diff(made, current, pid):
    """The hand edits that turn `made` (a pattern's own notes) into `current` (the part's notes of that pattern)."""
    a = {_k(n): n for n in made}
    b = {_k(n): n for n in current}
    out = []
    for k, n in a.items():
        m = b.get(k)
        if m is None:
            out.append(dict(t=k[0], p=k[1], **{'del': True}))
        else:
            ch = {f: m[f] for f, tol in (('d', 1e-3), ('v', 0.006)) if abs(float(m.get(f, 0)) - float(n.get(f, 0))) > tol}
            if ch:
                out.append(dict(t=k[0], p=k[1], set=ch))
    for k, m in b.items():
        if k not in a:
            add = {f: m[f] for f in ('t', 'd', 'p', 'v') if f in m}
            add['kw'] = {'pattern': pid}
            out.append({'add': add})
    return out


def regenerate(old, new, current, score):
    """(notes, new pattern with its overrides): `new` made, with the hand edits that `current` holds against `old`."""
    newc = clean(new)
    edits = diff(apply_overrides(generate(old, score), []), current, newc['id']) if old else list(newc.get('overrides') or [])
    newc['overrides'] = edits
    return apply_overrides(generate(newc, score), edits), newc
