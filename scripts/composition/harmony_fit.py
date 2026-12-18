# SPDX-License-Identifier: AGPL-3.0-or-later
"""harmony_fit.py - land a developed line on the harmony that sounds under it (notes only).

A development made with motivic.py or candidates.py is snapped to the key's scale, not to the chord under each note: an
inversion of a chord-tone theme lands on passing tones, and when they leap away `harmonic_resolution_feel` fails. This
moves every note of `track` whose onset falls in a window and whose pitch class sits a semitone from a sounding harmony
pitch class (the score's chord, arp, pad and bass parts) to the nearest scale pitch that does not, a chord tone first,
keeping the direction the line was moving. Notes outside the windows, and notes that do not clash, are untouched.

    python scripts/harmony_fit.py scores/x_score.json --track horn_theme --window 32:48 --window 78:88 [-o out.json]
"""
import argparse
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import roles   # noqa: E402
import theory  # noqa: E402

HARMONY_ROLES = ('chord', 'arp', 'pad', 'bass')       # the roles pattern_audit.harmonic_resolution_feel reads as harmony


def clashes(p, pcs):
    pc = int(p) % 12
    return pc not in pcs and any(min((pc - h) % 12, (h - pc) % 12) == 1 for h in pcs)


def _role(t):
    try:
        return roles.canonical(t.get('role', ''))
    except Exception:
        return t.get('role')


def tension_windows(score):
    """[(start_beat, end_beat)] of the sections a notes plan declares tense (score['notes_plan_sections'], written by
    notes_plan.py build), when arranging.json says a clash there is kept."""
    import engine_data
    arr = engine_data.load('arranging')
    if not arr.get('harmony_fit', {}).get('keep_in_tension', True):
        return []
    import notes_plan
    thr = float(arr['notes_plan']['tense_threshold'])
    return [(notes_plan.bar_start(score, s['from_bar']), notes_plan.bar_start(score, int(s['to_bar']) + 1)) for s in score.get('notes_plan_sections') or []
            if float(s.get('tension', 0.0)) >= thr]


def fit(score, track, windows, keep=None):
    """(new score, notes moved). `windows` is [(start_beat, end_beat)]. A note inside a `keep` window (default: the
    sections the notes plan declares tense) is left where it is: there the semitone clash is the device, not a fault."""
    import engine_data
    cfg = engine_data.block('composition', 'harmony_fit')
    reach, bonus, against = int(cfg['max_move_semitones']), float(cfg['chord_tone_bonus']), float(cfg['against_direction_cost'])
    s = copy.deepcopy(score)
    key = theory.Key(str(s.get('key', 'C')).split()[0], s.get('mode', 'major'))
    scale = key.pcs()
    tail = float(cfg['harmony_tail_beats'])
    harm = [(float(n['t']), float(n['t']) + float(n.get('d', 1.0)) + tail, int(round(n['p'])) % 12)
            for t in s.get('tracks', []) if _role(t) in HARMONY_ROLES for n in t.get('notes', []) if 'p' in n]
    tr = [t for t in s.get('tracks', []) if t.get('name') == track]
    if not tr:
        raise ValueError(f'no track "{track}" in the score')
    notes = sorted(tr[0]['notes'], key=lambda n: float(n['t']))
    keep = tension_windows(s) if keep is None else keep
    moved = 0
    for i, n in enumerate(notes):
        t = float(n['t'])
        if 'p' not in n or not any(a <= t < b for a, b in windows) or any(a <= t < b for a, b in keep):
            continue
        pcs = {pc for a, b, pc in harm if a <= t < b}
        p = int(n['p'])
        if not pcs or not clashes(p, pcs):
            continue
        direction = (p - int(notes[i - 1]['p'])) if i else 0
        cands = []
        for q in range(p - reach, p + reach + 1):
            if q == p or q % 12 not in scale or clashes(q, pcs):
                continue
            cost = abs(q - p) - (bonus if q % 12 in pcs else 0.0) + (against if direction and (q - p) * direction < 0 else 0.0)
            cands.append((cost, q))
        if cands:
            n['p'] = min(cands)[1]
            moved += 1
    return s, moved


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('score')
    ap.add_argument('--track', required=True)
    ap.add_argument('--window', action='append', required=True, help='start:end in beats; repeat for several')
    ap.add_argument('-o', '--out')
    a = ap.parse_args(argv)
    with open(a.score, encoding='utf-8') as fh:
        score = json.load(fh)
    wins = [tuple(float(x) for x in w.split(':')) for w in a.window]
    out, moved = fit(score, a.track, wins)
    with open(a.out or a.score, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, indent=1)
    print(f'{a.track}: {moved} note(s) moved onto the sounding harmony')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
