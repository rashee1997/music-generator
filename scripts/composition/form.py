# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""form.py - does the form state an idea, leave it, and bring it back changed?

`compose.py` builds an arc and a genre recipe; the director-craft pass asks for six answers; nothing checked that the
hook actually *returns*, or that the section the sheet calls a return contains one. This module reads the sections of
the score (or the sheet's own windows) and the figure's motif economy, and reports:

    statement      where the opening motif is stated
    departure      the section(s) with no motif material
    return         every bar that restates the motif, exact or transformed, and which section holds it
    payoff         does the declared loudest/return section contain a return, and is it transformed?

The rules are data-free on purpose: a form is what the piece says it is (the sheet's section roles and energies), so
this module compares the declaration with the notes and reports the disagreement. It never edits, and nothing here
is a FAIL: `features_report.py` publishes it as an advisory row.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import motivic  # noqa: E402

FIGURE_ROLES = ('melody', 'lead', 'vocal')
RETURN_ROLES = ('return', 'recap', 'reprise', 'chorus', 'hook', 'finale', 'payoff')


def figure_track(score):
    """The track that carries the piece's figure (the same choice expression_report makes)."""
    for role in FIGURE_ROLES:
        for tr in score.get('tracks', []):
            if tr.get('role') == role and tr.get('notes'):
                return tr
    return None


def _bar_beats(score):
    ts = score.get('ts') or [4, 4]
    return float(ts[0]) * 4.0 / float(ts[1])


def sections(score, sheet=None):
    """Sections as {name, role, energy, start_bar, end_bar, start_beat, end_beat}.

    The score's own `sections` (bars, 1-based, inclusive) win; the sheet's `start_s`/`end_s` windows are the
    fallback, converted through the score's bpm. A section with neither is skipped, never guessed.
    """
    bpb = _bar_beats(score)
    bpm = float(score.get('bpm', 90.0))
    out = []
    for sec in score.get('sections') or []:
        bars = sec.get('bars') or []
        if len(bars) == 2:
            start_bar, end_bar = int(bars[0]), int(bars[1])
            out.append(dict(name=sec.get('name') or f'bar {start_bar}', role=sec.get('role'), energy=sec.get('energy'),
                            start_bar=start_bar, end_bar=end_bar,
                            start_beat=(start_bar - 1) * bpb, end_beat=end_bar * bpb))
    if out:
        return out
    for sec in (sheet or {}).get('sections') or []:
        if 'start_s' not in sec or 'end_s' not in sec:
            continue
        a, b = float(sec['start_s']) * bpm / 60.0, float(sec['end_s']) * bpm / 60.0
        out.append(dict(name=sec.get('name') or '?', role=sec.get('role'), energy=sec.get('energy'),
                        start_bar=int(a // bpb) + 1, end_bar=max(1, int((b - 1e-9) // bpb) + 1),
                        start_beat=a, end_beat=b))
    return out


def _section_of(secs, beat):
    for s in secs:
        if s['start_beat'] <= beat < s['end_beat'] - 1e-9:
            return s
    return None


def report(score, sheet=None, motif_bars=1.0):
    """Measure the declared form against the figure's returns."""
    bpb = _bar_beats(score)
    track = figure_track(score)
    secs = sections(score, sheet)
    out = dict(sections=[dict(name=s['name'], role=s['role'], energy=s['energy'], bars=[s['start_bar'], s['end_bar']])
                         for s in secs], returns=[], flags=[])
    if track is None:
        out['flags'].append('no figure track (melody/lead/vocal): the form has no theme to return')
        return out
    eco = motivic.economy(track.get('notes', []), bar_beats=bpb, motif_bars=motif_bars)
    out['economy'] = eco
    exact = 0
    transformed = 0
    for r in eco.get('returns', []):
        beat = (r['bar'] - 1) * bpb
        sec = _section_of(secs, beat)
        entry = dict(bar=r['bar'], kind=r['kind'], section=(sec or {}).get('name'))
        out['returns'].append(entry)
        if r['kind'] == 'exact':
            exact += 1
        else:
            transformed += 1
    out['return_count'] = len(out['returns'])
    out['transformed_returns'] = transformed
    if not out['returns']:
        out['flags'].append('the figure never returns after its statement')
    if out['returns'] and transformed == 0:
        out['flags'].append('every return is an exact copy: change one (invert it, augment it, fragment it)')
    if secs:
        declared = [s for s in secs if (s.get('role') or '').lower() in RETURN_ROLES]
        for s in declared:
            inside = [r for r in out['returns'] if r['section'] == s['name']]
            if not inside:
                out['flags'].append(f"section {s['name']!r} is declared a {s.get('role')} but the motif does not "
                                    "return in it")
        peak = max(secs, key=lambda s: float(s.get('energy') or 0.0))
        if peak.get('role') and (peak.get('role') or '').lower() in RETURN_ROLES:
            inside = [r for r in out['returns'] if r['section'] == peak['name']]
            if inside and all(r['kind'] == 'exact' for r in inside):
                out['flags'].append(f"the payoff section {peak['name']!r} restates the motif unchanged")
        if all(not s.get('role') for s in secs):
            out['flags'].append('no section declares a role: the form is a list of windows, not a plan')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='form report: statement, departure, return and payoff')
    ap.add_argument('score')
    ap.add_argument('--sheet', default=None)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    score = json.load(open(a.score, encoding='utf-8'))
    sheet = json.load(open(a.sheet, encoding='utf-8')) if a.sheet else None
    r = report(score, sheet)
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(f"{len(r['sections'])} sections, {r.get('return_count', 0)} motif returns "
              f"({r.get('transformed_returns', 0)} transformed)")
        for f in r['flags']:
            print(' -', f)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
