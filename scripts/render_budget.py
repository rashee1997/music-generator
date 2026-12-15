"""render_budget.py - what a score asks of the CPU, as preflight WARN rows (never a FAIL).

The old hard caps (8 buses, 8 modifiers a part, 16 patterns a part, 16 layers a clip, lanes only on the "smooth" effects)
are gone: a score may hold more, and each extra one only costs render time. This module counts them and says what they cost,
so a big score still renders and the person sees why it is slow:

    bus beyond 8            one more summing pass over the whole song (and its fx chain)
    modifier beyond 8/part  one more control curve per part
    pattern beyond 16/part  more generated notes
    clip layer beyond 16    one more pass over that clip's audio
    fx lane                 the chain is cut into slices and cross-faded (automation.fx_chain_with_lanes)
    inst.* lane             the part is drawn note by note with its own preset; only synth: parts read it
    lane points             a slice per few points, up to 96 per lane

    python scripts/render_budget.py <score.json>          prints the rows and a rough cost figure
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import params as reg  # noqa: E402

SOFT = {'buses': 8, 'modifiers': 8, 'patterns': 16, 'clip_layers': 16, 'lane_points': 64}
WHERE = 'preflight.budget'


def _tracks(score):
    return [t for t in score.get('tracks') or [] if isinstance(t, dict)]


def _name(t):
    return str(t.get('name') or t.get('instrument'))


def estimate(score):
    """A rough cost in 'passes' (one pass = one stereo song-length stream processed once) and a list of notes on what adds it."""
    notes, cost = [], 0.0
    tracks = _tracks(score)
    cost += len(tracks)
    buses = [b for b in score.get('buses') or [] if isinstance(b, dict)]
    cost += len(buses)
    if len(buses) > SOFT['buses']:
        notes.append(f'{len(buses)} buses (first page holds {SOFT["buses"]}): each extra one is another summing pass')
    mods = score.get('modifiers') or {}
    if isinstance(mods, dict):
        for part, rows in mods.items():
            if isinstance(rows, list) and len(rows) > SOFT['modifiers']:
                notes.append(f'"{part}": {len(rows)} modifiers (first row holds {SOFT["modifiers"]})')
                cost += 0.05 * len(rows)
    pats = score.get('patterns') or {}
    if isinstance(pats, dict):
        for part, rows in pats.items():
            if isinstance(rows, list) and len(rows) > SOFT['patterns']:
                notes.append(f'"{part}": {len(rows)} patterns (first row holds {SOFT["patterns"]})')
    for t in tracks:
        for i, n in enumerate(t.get('notes') or []):
            kw = n.get('kw') if isinstance(n, dict) else None
            layers = (kw or {}).get('layers') if isinstance(kw, dict) else None
            if isinstance(layers, list) and len(layers) > SOFT['clip_layers']:
                notes.append(f'"{_name(t)}" clip {i}: {len(layers)} layers, each one more pass over the clip')
    auto = score.get('automation') or {}
    if isinstance(auto, dict):
        kinds = {_name(t): str(t.get('instrument') or '') for t in tracks}
        for owner, lanes in auto.items():
            if not isinstance(lanes, dict):
                continue
            for param, pts in lanes.items():
                n = len(pts) if isinstance(pts, list) else 0
                if n > SOFT['lane_points']:
                    notes.append(f'automation.{owner}.{param}: {n} points, sliced up to 96 times')
                if str(param).startswith('inst.'):
                    if not kinds.get(owner, '').startswith('synth:'):
                        notes.append(f'automation.{owner}.{param}: inst lanes are read by synth: parts only; this one is ignored')
                    else:
                        cost += 0.5
                        notes.append(f'automation.{owner}.{param}: the part is drawn note by note with its own preset')
                if reg.FX_RE.match(str(param)) or reg.FX_NESTED_RE.match(str(param)):
                    cost += 0.25
    return cost, notes


def rows(score):
    """Preflight rows: one WARN per note, or one PASS when the score stays inside the first pages."""
    try:
        cost, notes = estimate(score)
    except Exception as exc:                         # a broken block is the other checks' job; never stop the lint here
        return [('WARN', WHERE, f'could not estimate the render cost: {exc}')]
    if not notes:
        return [('PASS', WHERE, f'render cost about {cost:.1f} passes')]
    return [('WARN', WHERE, f'render cost about {cost:.1f} passes; allowed, but slower: ' + ' | '.join(notes))]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    with open(argv[0], encoding='utf-8') as f:
        score = json.load(f)
    for level, where, msg in rows(score):
        print(f'{level:5} {where}: {msg}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
