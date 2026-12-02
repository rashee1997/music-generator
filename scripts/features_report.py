# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""features_report.py - one scoreboard for the musical-structure checks.

The audio gate asks whether the render is faulty; `expression_report.py` asks whether the written cues follow the
declared energy and whether the figure varies. This report adds the four questions those could not answer:

    feature.theme          does the motif return, and does it return transformed? (motivic.economy)
    feature.counterpoint   are two melodic parts independent, or doubled? (counterpoint.check)
    feature.harmony        do the chords move, cadence and modulate as declared? (theory + sheet harmony_plan)
    feature.meter          is the meter plan valid, and do the section edges land on bar lines? (meter.report)
    feature.palette        how many different instruments play, how many are custom, is every part reasoned? (palette.report)
    feature.form           does the declared form state, depart and return? (form.report)

Every row is advisory: INFO when there is nothing to say, WARN when a measurement names a problem, never FAIL. They
are listed in `references/data/presets/gate/data/tiers.json` under `reported` as tier 3, so a reader can find them
beside the other telemetry. Nothing here edits a score or a preset.

    python scripts/features_report.py score.json [--sheet direction.json] [--json report.json]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import counterpoint  # noqa: E402
import form  # noqa: E402
import meter  # noqa: E402
import motivic  # noqa: E402
import theory  # noqa: E402


def _rows(state, row, message):
    return dict(state=state, row=row, message=message)


def harmony_report(score, sheet=None):
    """Harmonic motion from the score's declared key and the sheet's harmony plan."""
    out = dict(flags=[], sections=[])
    plan = (sheet or {}).get('harmony_plan') or []
    if not plan:
        out['flags'].append('no harmony_plan: a piece of several sections should say how each one moves')
    else:
        seen = []
        for s in plan:
            name = s.get('section') or s.get('name') or '?'
            move = s.get('move') or ('pedal' if s.get('pedal') else None)
            out['sections'].append(dict(section=name, root=s.get('root'), key=s.get('key'), move=move))
            if move:
                seen.append(move)
        if len(plan) >= 3 and len(set(str(x) for x in seen)) == 1:
            out['flags'].append(f'every section declares the same move ({seen[0]!r}): the harmony is static')
        if len(plan) >= 3 and not any(s.get('key') or s.get('root') for s in plan):
            out['flags'].append('no section names a root or key: modulation cannot be read')
    trip = None
    for tr in score.get('tracks', []):
        if tr.get('role') in ('chord', 'pad'):
            ps = [int(n['p']) for n in tr.get('notes', []) if isinstance(n.get('p'), (int, float))]
            if len(set(p % 12 for p in ps)) >= 4:
                trip = tr
                break
    if trip is None:
        out['flags'].append('no chord/pad track with four or more pitch classes: the harmony is implied, not written')
    return out


def collect(score, sheet=None, motif_bars=1.0):
    """Every advisory row for one score, in a stable order."""
    rows = []
    bpb = meter.beats_per_bar(*(score.get('ts') or [4, 4]))
    track = form.figure_track(score)
    if track is None:
        rows.append(_rows('WARN', 'feature.theme', 'no figure track (melody/lead/vocal)'))
    else:
        eco = motivic.economy(track.get('notes', []), bar_beats=bpb, motif_bars=motif_bars)
        state = 'WARN' if eco['flags'] else 'PASS'
        msg = (f"{100 * eco['transformed_share']:.0f}% of bars are transformed returns, "
               f"{100 * eco['exact_share']:.0f}% exact")
        rows.append(_rows(state, 'feature.theme', msg + ('; ' + '; '.join(eco['flags']) if eco['flags'] else '')))
    melodic = [t for t in score.get('tracks', []) if t.get('role') in ('melody', 'lead', 'counter', 'vocal')
               and len(t.get('notes', [])) >= 4]
    best = None
    for i in range(len(melodic)):
        for j in range(i + 1, len(melodic)):
            a, b = melodic[i], melodic[j]
            # the upper voice is the one that sits higher on average, so a crossing means a real one
            ma = sum(int(n['p']) for n in a.get('notes', []) if isinstance(n.get('p'), (int, float))) / max(1, len(a.get('notes', [])))
            mb = sum(int(n['p']) for n in b.get('notes', []) if isinstance(n.get('p'), (int, float))) / max(1, len(b.get('notes', [])))
            hi, lo = (a, b) if ma >= mb else (b, a)
            cp = counterpoint.check(hi.get('notes', []), lo.get('notes', []))
            if cp['pairs'] >= 4 and (best is None or cp['pairs'] > best[2]['pairs']):
                best = (hi, lo, cp)
    if best is not None:
        a, b, cp = best
        state = 'WARN' if cp.get('flags') else 'PASS'
        rows.append(_rows(state, 'feature.counterpoint',
                          f"{a.get('name')!r} vs {b.get('name')!r}: contrary {100 * cp.get('contrary_share', 0):.0f}%, "
                          f"{cp.get('parallel_perfects', 0)} parallel perfects"
                          + ('; ' + '; '.join(cp['flags']) if cp.get('flags') else '')))
    elif len(melodic) >= 2:
        rows.append(_rows('INFO', 'feature.counterpoint',
                          'no two melodic tracks sound together: counterpoint is not judged'))
    else:
        rows.append(_rows('INFO', 'feature.counterpoint', 'fewer than two melodic tracks: nothing independent to compare'))
    hr = harmony_report(score, sheet)
    rows.append(_rows('WARN' if hr['flags'] else 'PASS', 'feature.harmony', '; '.join(hr['flags']) or 'harmony moves'))
    mr = meter.report(score, sheet)
    rows.append(_rows('WARN' if mr['flags'] else 'PASS', 'feature.meter', '; '.join(mr['flags']) or 'meter plan is valid'))
    import palette
    pr = palette.report(score, sheet)
    rows.append(_rows('WARN' if pr['flags'] else 'PASS', 'feature.palette',
                      '; '.join(pr['flags']) or f"{pr['distinct']} different instruments, {pr['custom_share']:.0%} custom"))
    fr = form.report(score, sheet, motif_bars=motif_bars)
    rows.append(_rows('WARN' if fr['flags'] else 'PASS', 'feature.form', '; '.join(fr['flags']) or 'the form returns'))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description='advisory musical-structure rows for one score')
    ap.add_argument('score')
    ap.add_argument('--sheet', default=None)
    ap.add_argument('--json', default=None)
    a = ap.parse_args(argv)
    score = json.load(open(a.score, encoding='utf-8'))
    sheet = json.load(open(a.sheet, encoding='utf-8')) if a.sheet else None
    rows = collect(score, sheet)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(rows, f, indent=2)
    for r in rows:
        print(f"[{r['state']:4s}] {r['row']}: {r['message']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
