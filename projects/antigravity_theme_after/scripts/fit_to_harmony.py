# SPDX-License-Identifier: AGPL-3.0-or-later
"""fit_to_harmony.py - land the developed horn returns on the harmony that sounds under them (notes only).

The inversion and the escape sequence are made in the scale (develop_returns.py), not in the chord: measured on the first
render, 6 of 8 tension notes of the horn sat a semitone from a sounding chord tone and leapt away
(harmonic_resolution_feel, 75 % against a 40 % limit). A tonal answer is adjusted the same way a composer adjusts it:
each note in a developed window that clashes by a semitone with the harmony sounding at its onset moves to the nearest
scale pitch that does not, a chord tone first, in the direction the line was already moving. Notes outside the windows
and notes that do not clash are untouched.

    .venv/bin/python projects/antigravity_theme_after/scripts/fit_to_harmony.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJ, '..', '..', 'scripts'))
import theory  # noqa: E402

KEY = theory.Key('D', 'minor')
SCALE = KEY.pcs()
PATH = os.path.join(PROJ, 'scores', 'antigravity_score.json')
TRACK = 'horn_theme'
WINDOWS = [(32.0, 48.0), (78.0, 88.0), (92.0, 104.0)]       # Orbit, Escape, the last ascent (beats)
HARM_ROLES = {'chord', 'arp', 'pad', 'bass'}


def clashes(p, pcs):
    pc = p % 12
    return pc not in pcs and any(min((pc - h) % 12, (h - pc) % 12) == 1 for h in pcs)


def main():
    s = json.load(open(PATH))
    harm = [(float(n['t']), float(n['t']) + float(n.get('d', 1.0)) + 0.25, int(round(n['p'])) % 12)
            for t in s['tracks'] if t.get('role') in HARM_ROLES for n in t['notes'] if 'p' in n]
    horn = [t for t in s['tracks'] if t['name'] == TRACK][0]
    notes = sorted(horn['notes'], key=lambda n: n['t'])
    moved = 0
    for i, n in enumerate(notes):
        t = float(n['t'])
        if not any(a <= t < b for a, b in WINDOWS):
            continue
        pcs = {pc for a, b, pc in harm if a <= t < b}
        p = int(n['p'])
        if not pcs or not clashes(p, pcs):
            continue
        direction = (p - int(notes[i - 1]['p'])) if i else 0
        cands = []
        for q in range(p - 3, p + 4):
            if q == p or q % 12 not in SCALE or clashes(q, pcs):
                continue
            score = abs(q - p) - (1.5 if q % 12 in pcs else 0) + (0.5 if direction and (q - p) * direction < 0 else 0)
            cands.append((score, q))
        if cands:
            n['p'] = min(cands)[1]
            moved += 1
    json.dump(s, open(PATH, 'w'), indent=1)
    print(f'{TRACK}: {moved} note(s) moved onto the sounding harmony')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
