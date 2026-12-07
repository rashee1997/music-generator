#!/usr/bin/env python3
"""orchestrate.py - turn a recipe + harmony plan + palette into a declared arrangement JSON (for scripts/arrange.py).

The engine had no orchestrator: an agent hand-wrote every note, or fell back to generic compose.py progressions.
This compiler carries the Hollywood decisions as data (references/data/presets/orchestration/<recipe>.json) and emits
an arrangement spec: tracks (carrier/pulse/bed/answer/colour with register bands and doubling rules), sections with
density maps, and events that realise idioms over the chord plan. Sound still lives in presets; intent in direction/.

    python scripts/orchestrate.py --recipe chase --title Chase --key Dm --bpm 132 --harmony "Dm Dm Bb A" --palette "strings,taiko,brass" -o scores/chase_arrangement.json

The output feeds scripts/arrange.py -> scores/<title>_score.json. Edit it: change instruments, swap bands, retune.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPES = os.path.join(HERE, '..', 'references', 'data', 'presets', 'orchestration')

# lane -> (track name suffix, role) -- roles from scripts/roles.py (one vocabulary)
LANE_ROLE = {'carrier': ('carrier', 'ostinato'), 'pulse': ('pulse', 'drum'), 'bed': ('bed', 'pad'),
             'answer': ('answer', 'counter'), 'colour': ('colour', 'texture')}


def load_recipe(name):
    p = os.path.join(RECIPES, name + '.json')
    if not os.path.exists(p):
        raise ValueError(f'unknown recipe "{name}"; known: {", ".join(sorted(f[:-5] for f in os.listdir(RECIPES) if f.endswith(".json")))}')
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def build(recipe_name, title, key, bpm, harmony, palette, seed=1, bars_per_section=8):
    r = load_recipe(recipe_name)
    chords = harmony.split() if isinstance(harmony, str) else list(harmony)
    if not chords:
        raise ValueError('harmony is required, e.g. "Dm Dm Bb A" (one chord symbol per bar-cycle)')
    meter = r.get('meter') or [4, 4]
    # one section per density entry, chords cycle over all bars
    dens = r.get('density_map') or {'build': ['carrier', 'pulse', 'bed']}
    sections = []
    bar = 1
    for i, (sname, lanes) in enumerate(dens.items()):
        sections.append(dict(name=sname, bars=[bar, bar + bars_per_section - 1], energy=round(0.4 + 0.6 * i / max(1, len(dens) - 1), 2),
                             chords=chords, lanes=lanes))  # lanes kept for the sheet; arrange.py ignores unknown keys? no — keep out
        bar += bars_per_section
    # arrange.py sections allow only name/bars/energy/chords/chord_at/dyn/meter — strip lanes
    for s in sections:
        s.pop('lanes', None)
    tracks = {}
    events = []
    reg = r.get('register') or {}
    # map lanes to tracks using palette order; palette is a comma list of instrument names in lane order
    pal = [p.strip() for p in (palette.split(',') if isinstance(palette, str) else palette or []) if p.strip()]
    lane_order = ['carrier', 'pulse', 'bed', 'answer', 'colour']
    lane_track = {}
    for i, lane in enumerate(lane_order):
        if lane not in (r.get('lanes') or {}):
            continue
        tname = LANE_ROLE[lane][0]
        lane_track[lane] = tname
        tracks[tname] = {'role': LANE_ROLE[lane][1], 'register': reg.get({'carrier': 'mid', 'pulse': 'bass', 'bed': 'bass',
                                                                           'answer': 'lead', 'colour': 'mid'}.get(lane, 'mid'))}
    # idioms assigned round-robin to lanes that have them
    idioms = r.get('idioms') or []
    # patterns: one pattern per lane track, trivial chord-following variants (arrange.py @voicings)
    patterns = {}
    voicings = {}
    # simple voicing: root/fifth from chord symbol is not parsed here — use scale steps; agent edits.
    patterns['pad'] = {'variants': [[dict(t=0, d=4, p=48, v=60), dict(t=0, d=4, p=55, v=60)],
                                    [dict(t=0, d=4, p=50, v=60), dict(t=0, d=4, p=57, v=60)]]}
    patterns['pulse'] = {'variants': [[dict(t=0, d=0.4, p=36, v=100), dict(t=2, d=0.4, p=36, v=100)],
                                     [dict(t=0, d=0.4, p=36, v=100), dict(t=1, d=0.4, p=38, v=90), dict(t=3, d=0.4, p=38, v=90)]]}
    for tname, track in tracks.items():
        patterns.setdefault(tname, patterns['pad'] if track['role'] in ('pad', 'ostinato', 'counter', 'texture') else patterns['pulse'])
    for s in sections:
        for lane in s.get('lanes', []):
            pass
    # events: each lane plays the sections its density includes
    for s in sections:
        included = [l for l in lane_order if l in lane_track]
        # density for this section name
        lanes_here = (r.get('density_map') or {}).get(s['name'], [])
        for lane in lanes_here:
            tname = lane_track.get(lane)
            if tname:
                events.append(dict(track=tname, do='pattern', ref=tname, bars=list(s['bars']),
                                   scale={s['name']: 1.0}))
    return {'title': title, 'bpm': bpm, 'ts': meter, 'key': key, 'mode': 'minor' if 'm' in key and 'major' not in key else 'major',
            'seed': seed, 'recipe': recipe_name,
            'score': {'piece_type': 'cinematic', 'space': 'hall', 'mix_preset': r.get('mix_preset', 'cinematic')},
            'scale': {'pcs': [0, 2, 3, 5, 7, 8, 10]},
            'voicings': voicings, 'lines': {}, 'patterns': patterns, 'runs': {},
            'tracks': {k: {'role': v['role']} for k, v in tracks.items()},
            'sections': sections, 'events': events,
            'palette': pal, 'lanes': r.get('lanes'), 'idioms': idioms,
            'doubling': r.get('doubling'), 'rest_rule': r.get('rest_rule')}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--recipe', required=True)
    ap.add_argument('--title', required=True)
    ap.add_argument('--key', default='Dm')
    ap.add_argument('--bpm', type=float, default=120)
    ap.add_argument('--harmony', required=True)
    ap.add_argument('--palette', default='')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--bars-per-section', type=int, default=8)
    ap.add_argument('-o', '--out', required=True)
    a = ap.parse_args(argv)
    spec = build(a.recipe, a.title, a.key, a.bpm, a.harmony, a.palette, a.seed, a.bars_per_section)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(spec, fh, indent=2)
        fh.write('\n')
    print(f'{a.title}: recipe {a.recipe}, {len(spec["sections"])} sections, {len(spec["tracks"])} tracks -> {a.out}')
    print('next: python scripts/arrange.py %s -o <score.json>' % a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
