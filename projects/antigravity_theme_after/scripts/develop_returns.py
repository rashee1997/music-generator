# SPDX-License-Identifier: AGPL-3.0-or-later
"""develop_returns.py - write the theme's developed returns into the arrangement as lines (notes only).

The composer brief (direction/composer_brief.json) decides three changes to how the theme comes back; this script only
computes their notes with the skill's development tools (motivic.py transforms snapped into D minor) and stores them as
`lines` in scores/antigravity_arrangement.json, then points the horn's events at them. arrange.py turns the arrangement
into the score as before.

    .venv/bin/python projects/antigravity_theme_after/scripts/develop_returns.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJ, '..', '..', 'scripts'))
import candidates  # noqa: E402
import motivic     # noqa: E402
import theory      # noqa: E402

KEY = theory.Key('D', 'minor')
PATH = os.path.join(PROJ, 'scores', 'antigravity_arrangement.json')


def as_notes(line):
    return [dict(t=float(t), d=float(d), p=int(p), v=float(v)) for t, d, p, v in line]


def as_line(notes, vel_from):
    """Back to [t, d, p, vel] rows; the velocity shape of the source line is kept position by position."""
    out = []
    t0 = min(n['t'] for n in notes)
    for i, n in enumerate(sorted(notes, key=lambda n: n['t'])):
        out.append([round(n['t'] - t0, 4), round(n['d'], 4), int(KEY.pitch(KEY.degree_of(int(n['p'])))), vel_from[i % len(vel_from)]])
    return out


def main():
    a = json.load(open(PATH))
    theme = as_notes(a['lines']['theme'])
    vel = [row[3] for row in a['lines']['theme']]
    # 1. Orbit: the horn answers the strings' statement with the inversion (contrary motion, not a doubling)
    inv = motivic.transform(theme, 'invert', key=KEY)
    # 2. Escape: the opening of the theme sequenced up a degree, in half values, backwards: it runs away
    esc = motivic.transform(motivic.transform(motivic.transform(theme[:4], 'sequence', copies=2, degrees=1, key=KEY),
                                              'diminish', factor=0.5), 'retrograde')
    # 3. the last ascent climbs one scale step above the Singularity's
    asc = motivic.transform(as_notes(a['lines']['ascent']), 'transpose', degrees=1, key=KEY)
    a['lines']['theme_inverted'] = as_line(inv, vel)
    a['lines']['theme_escape'] = as_line(esc, vel)
    a['lines']['ascent_higher'] = as_line(asc, [row[3] for row in a['lines']['ascent']])
    for e in a['events']:
        if e['track'] == 'horn_theme' and e.get('do') == 'line':
            if e.get('bar') == 9:
                e['ref'] = 'theme_inverted'
            elif e.get('bar') == 21:
                e['ref'], e.pop('from', None), e.pop('to', None)
                e['ref'] = 'theme_escape'
            elif e.get('bar') == 25:
                e['ref'] = 'ascent_higher'
    json.dump(a, open(PATH, 'w'), indent=1)
    ref = theme
    for name in ('theme_inverted', 'theme_escape', 'ascent_higher'):
        s = candidates.score([dict(n, t=n['t'] + 64) for n in as_notes(a['lines'][name])], ref=ref)
        print(f"{name}: pitches {[r[2] for r in a['lines'][name]]} score {s['total']:.3f} relation {s['relation']:.2f}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
