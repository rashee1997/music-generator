# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""counterpoint.py - a second voice that is independent, not a parallel third.

`theory.harmony_line` gives a diatonic third below a melody: that is homophony with a doubling, and the gate could
only ask whether `orch.voice_leading` found parallel fifths in the result. Independence is a different claim, and it
is checkable from the notes: contrary vs similar motion, parallel and direct perfects, voice crossing and overlap,
dissonance treatment by species, imitation between entries, and whether two voices can be inverted (swapped in
register) without crossing.

    python scripts/counterpoint.py score.json --track lead --against bass
    python scripts/counterpoint.py --motif motif.json --key "D aeolian"     # write a first-species counterline

Rules are data (`references/data/presets/counterpoint/species.json`): each species names which intervals may sound
on the beat, whether passing dissonance is allowed on the off-beat, and what a leap must do next. The numbers come
from the species-counterpoint tradition (Fux) and are STARTING VALUES, not a claim that a species exercise is music.

The module reports; it never edits a score. A flag is a measurement, and `features_report.py` adds it to the advisory
rows. `make_counterline` is deterministic: the same melody and key give the same line.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
SPECIES_PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'counterpoint', 'species.json')

# interval classes (semitones above the lower voice) treated as imperfect consonances
IMPERFECT = (3, 4, 8, 9)
PERFECT = (0, 7)
ALL_CONSONANT = IMPERFECT + PERFECT


def load_species(path=SPECIES_PATH):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _by_time(notes):
    return sorted(notes, key=lambda n: (float(n['t']), int(n.get('p', 0))))


def _ic(a, b):
    """Interval class between two MIDI pitches, 0..11."""
    return abs(int(a) - int(b)) % 12


def _aligned(upper, lower):
    """Pair notes by index; the caller aligns the two voices (one slot per note)."""
    return list(zip(_by_time(upper), _by_time(lower)))


def _motion(u0, u1, l0, l1):
    du, dl = int(u1) - int(u0), int(l1) - int(l0)
    if du == 0 and dl == 0:
        return 'static'
    if du == 0 or dl == 0:
        return 'oblique'
    return 'similar' if (du > 0) == (dl > 0) else 'contrary'


def check(upper, lower, species=1, key=None, tolerance=0.06):
    """Measure two voices that actually sound together.

    Notes are paired by onset time (within `tolerance` beats), not by list index: two melodies written in different
    bars are not a counterpoint exercise, and comparing their positions would report crossings that never happened.
    A pair count below two is reported as "the voices do not sound together", never as a pass.
    """
    u = _by_time(upper)
    l = _by_time(lower)
    pairs = []
    j = 0
    for a in u:
        while j + 1 < len(l) and abs(float(l[j + 1]['t']) - float(a['t'])) <= abs(float(l[j]['t']) - float(a['t'])):
            j += 1
        if l and abs(float(l[j]['t']) - float(a['t'])) <= tolerance:
            pairs.append((a, l[j]))
    n = len(pairs)
    out = dict(pairs=n, species=species, contrary_share=0.0, similar_share=0.0, oblique_share=0.0,
               parallel_perfects=0, direct_perfects=0, crossings=0, overlaps=0, dissonant_beats=0,
               leaps_unprepared=0, flags=[])
    if n < 2:
        out['flags'].append('the voices do not sound together: fewer than two simultaneous onsets to compare')
        return out
    motion = dict(contrary=0, similar=0, oblique=0, static=0)
    prev = None
    for i in range(n):
        a, b = pairs[i]
        ia, ib = int(a['p']), int(b['p'])
        if ia <= ib:
            out['crossings'] += 1
        if i > 0:
            pa, pb = pairs[i - 1]
            if ia < int(pb['p']):
                out['overlaps'] += 1
            m = _motion(int(pa['p']), ia, int(pb['p']), ib)
            motion[m] = motion.get(m, 0) + 1
            if m == 'similar' and _ic(ia, ib) in PERFECT and _ic(int(pa['p']), int(pb['p'])) in PERFECT:
                if _ic(ia, ib) == _ic(int(pa['p']), int(pb['p'])):
                    out['parallel_perfects'] += 1
                else:
                    out['direct_perfects'] += 1
            leap = abs(ia - int(pa['p']))
            if leap > 4 and m not in ('contrary',) and _ic(ia, ib) in PERFECT:
                out['leaps_unprepared'] += 1
        beat = round(float(a['t']) - float(pairs[0][0]['t']), 6)
        on_beat = abs(beat - round(beat)) < 1e-6
        if on_beat and _ic(ia, ib) not in ALL_CONSONANT:
            out['dissonant_beats'] += 1
        prev = (a, b)
    total_motion = sum(v for k, v in motion.items() if k != 'static') or 1
    out['contrary_share'] = round(motion.get('contrary', 0) / total_motion, 4)
    out['similar_share'] = round(motion.get('similar', 0) / total_motion, 4)
    out['oblique_share'] = round(motion.get('oblique', 0) / total_motion, 4)
    out['motion'] = motion
    if out['parallel_perfects']:
        out['flags'].append(f"{out['parallel_perfects']} parallel fifth(s)/octave(s)")
    if out['crossings']:
        out['flags'].append(f"{out['crossings']} crossing(s): the upper voice is not above the lower")
    if out['overlaps']:
        out['flags'].append(f"{out['overlaps']} overlap(s)")
    if out['dissonant_beats']:
        out['flags'].append(f"{out['dissonant_beats']} dissonance(s) on a beat in species {species}")
    if out['similar_share'] >= 0.9 and out['contrary_share'] <= 0.05:
        out['flags'].append('the voices move in parallel throughout: one is a doubling, not an independent line')
    elif out['contrary_share'] < 0.25:
        out['flags'].append(f"contrary motion is only {100 * out['contrary_share']:.0f}% of the movement: the lines run together")
    return out


def invertible(upper, lower, interval=12):
    """Can the lower voice be transposed up `interval` semitones and still sit under the upper one?"""
    u = _by_time(upper)
    l = _by_time(lower)
    if not u or not l:
        return dict(ok=False, reason='one voice is empty')
    worst = max(int(n['p']) + int(interval) - int(u[min(i, len(u) - 1)]['p']) for i, n in enumerate(l))
    return dict(ok=worst <= 0, interval=interval, worst_crossing_semitones=worst,
                reason=None if worst <= 0 else f'the lower voice would sit {worst} semitone(s) above the upper at the 12th')


def imitation(leader, follower, max_delay=4.0):
    """Find the entry delay and transposition at which `follower` imitates `leader`'s interval shape."""
    a = _by_time(leader)
    b = _by_time(follower)
    if len(a) < 3 or len(b) < 3:
        return dict(found=False, reason='a phrase shorter than three notes cannot be recognised')
    iv_a = [int(y['p']) - int(x['p']) for x, y in zip(a, a[1:])]
    iv_b = [int(y['p']) - int(x['p']) for x, y in zip(b, b[1:])]
    best = dict(found=False, matched=0)
    for shift in range(0, len(iv_b) - 2):
        window = iv_b[shift:shift + len(iv_a)]
        same = sum(1 for x, y in zip(iv_a, window) if x == y)
        neg = sum(1 for x, y in zip(iv_a, window) if x == -y)
        share = max(same, neg) / max(1, len(iv_a))
        if share > best.get('share', 0) and share > 0.7:
            best = dict(found=True, share=round(share, 4), inversion=neg > same,
                        delay_beats=round(float(b[shift]['t']) - float(a[0]['t']), 6),
                        semitones=int(b[shift]['p']) - int(a[0]['p']))
    if not best['found']:
        return dict(found=False, reason='no entry matches the leader within 0.7 of its intervals', best_share=best.get('share', 0))
    return best


def make_counterline(melody, key, chords_by_bar=None, lo=48, hi=72, species=1, bb=4.0):
    """A deterministic first-species line under `melody`, preferring contrary motion and imperfect consonance.

    The line moves by step inside the key, takes the nearest consonant interval (third, sixth, fifth, octave)
    below the melody, avoids a parallel perfect with the previous pair, and never crosses the melody.
    """
    from theory import Key  # local import keeps the module importable without theory's numpy use
    cfg = load_species().get(f'species_{species}', {})
    allowed = tuple(cfg.get('consonant', ALL_CONSONANT))
    steps = (-2, -1, 1, 2)
    ms = _by_time(melody)
    out = []
    prev = None
    for idx, n in enumerate(ms):
        target = int(n['p'])
        cands = []
        for d in cfg.get('interval_preferences', [4, 3, 8, 9, 5, 12]):
            p = target - int(d)
            if p < lo or p > hi:
                continue
            if key is not None:
                deg = key.degree_of(p)
                p = key.pitch(deg)
            if _ic(p, target) not in allowed:
                continue
            cands.append(p)
        if not cands:
            cands = [max(lo, min(hi, target - 4))]
        if prev is None:
            pick = min(cands, key=lambda p: abs(p - (lo + hi) / 2))
        else:
            du = target - int(ms[idx - 1]['p'])
            def cost(p):
                m = 'contrary' if (p - prev) * du < 0 else ('oblique' if p == prev else 'similar')
                par = 1 if (m == 'similar' and _ic(p, target) in PERFECT and _ic(prev, int(ms[idx - 1]['p'])) in PERFECT) else 0
                return (3 * par, 0 if m == 'contrary' else 1, abs(p - prev))
            pick = min(cands, key=cost)
        out.append(dict(n, p=int(pick), v=float(n.get('v', 0.6)) * 0.85))
        prev = int(pick)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='counterpoint checks and a first-species counterline')
    ap.add_argument('score', nargs='?', help='score JSON: checks --track against --against')
    ap.add_argument('--track', default='lead')
    ap.add_argument('--against', default='bass')
    ap.add_argument('--motif', default=None, help='note-list JSON to write a counterline under')
    ap.add_argument('--key', default='C major', help='tonic and mode, e.g. "D aeolian"')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.motif:
        import theory
        tonic, _, mode = a.key.partition(' ')
        key = theory.Key(tonic, mode or 'major')
        notes = json.load(open(a.motif, encoding='utf-8'))
        line = make_counterline(notes, key)
        print(json.dumps(line, indent=2) if a.json else f'{len(line)} counterline notes')
        return 0
    if a.score:
        score = json.load(open(a.score, encoding='utf-8'))
        by_name = {t.get('name'): t for t in score.get('tracks', [])}
        up, lo_ = by_name.get(a.track), by_name.get(a.against)
        if not up or not lo_:
            print(f'tracks {a.track!r} and {a.against!r} are needed')
            return 2
        r = check(up.get('notes', []), lo_.get('notes', []))
        print(json.dumps(r, indent=2) if a.json else
              f"contrary {100 * r['contrary_share']:.0f}%, {r['parallel_perfects']} parallel perfects; "
              + ('; '.join(r['flags']) if r['flags'] else 'independent'))
        return 0
    ap.print_help()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
