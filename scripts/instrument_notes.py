#!/usr/bin/env python3
"""instrument_notes.py - the musical notes for each instrument: what to write, how to play it, what to layer it with.

A part is not finished when it plays the right pitches. The notes in `references/data/presets/orchestra/instrument_notes.json` say, per
instrument, the register where it speaks, what the Hollywood idiom does with it, the dynamics it needs, the articulation that fits, which
SSO patch and which SoundFont program play it, and the hybrid recipes (SSO + SF2, or either with a model) that give it what neither source
has alone. They are craft starting values, not measurements; the agent chooses, and writes the choice and the reason in the sheet.

    python scripts/instrument_notes.py list [--family strings]
    python scripts/instrument_notes.py show <instrument>                   # the full page for one instrument
    python scripts/instrument_notes.py suggest "<the brief>" [--limit 6]   # SSO + SF2 hybrid recipes whose tags fit the brief
    python scripts/instrument_notes.py scaffold-hybrid <instrument>/<recipe> --project <dir> [--name <preset name>]
    python scripts/instrument_notes.py check                                # every recipe is a valid hybrid, every GM name exists
    python scripts/instrument_notes.py dynamics                            # the dynamics ladder and arc shapes (Hollywood-level pressure)

`scaffold-hybrid` writes `<project>/presets/hybrids/<name>.json` from a recipe, ready to edit. It never decides for you: the recipe's `use_when`
and `avoid_when` say when it is the right colour, and a recipe copied without a reason of your own is the inherited palette again.
SFZ (SSO) is the secondary source of the skill: recipes put it under or beside a SoundFont or a model, as a layer; a part played by an SFZ
library alone needs the user's request or a written reason (AGENTS.md section 1).
"""
import argparse
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PATH = os.path.join(ROOT, 'references', 'data', 'presets', 'orchestra', 'instrument_notes.json')
STOP = set('the a an and of in on to for with through into from over under at by is are was were this that it its as or'.split())


def load(project=None):
    """The notes document; a project's `presets/orchestra/instrument_notes.json` adds or overrides instruments (and recipes by name)."""
    with open(PATH, encoding='utf-8') as fh:
        doc = json.load(fh)
    if project:
        mine = os.path.join(project, 'presets', 'orchestra', 'instrument_notes.json')
        if os.path.exists(mine):
            with open(mine, encoding='utf-8') as fh:
                over = json.load(fh)
            for k, v in (over.get('instruments') or {}).items():
                doc['instruments'][k] = v
    return doc


def _words(text):
    return {w for w in re.findall(r'[a-z][a-z\-]{2,}', str(text).lower()) if w not in STOP}


def recipes(doc):
    """[(instrument key, recipe)] for every recipe in the document."""
    return [(k, r) for k, v in doc['instruments'].items() for r in v.get('hybrid_recipes', [])]


def build_preset(inst_key, recipe):
    """The `hybrids` preset a recipe stands for (valid on its own: `hybrid.problems` passes it)."""
    layers = copy.deepcopy(recipe['layers'])
    inst = recipe.get('range')
    out = dict(name=recipe['name'], character=recipe['character'], invention=bool(recipe.get('invention', False)),
               sustain=bool(recipe.get('sustain', True)), layers=layers, sources=list(recipe['sources']))
    if inst:
        out['range'] = inst
    return out


def problems(doc):
    """Every reason the notes document cannot be used (empty = good)."""
    import hybrid
    import soundbank as sb
    out = []
    seen = set()
    for k, v in doc.get('instruments', {}).items():
        for key in ('label', 'family', 'musical_notes', 'hollywood', 'sso_vs_sf2', 'hybrid_recipes'):
            if key not in v:
                out.append(f'{k}: missing "{key}"')
        gm = v.get('gm')
        if gm and str(gm).lower().replace(' ', '_').replace('-', '_') not in sb.GM:
            out.append(f'{k}: gm "{gm}" is not a General MIDI instrument (soundbank.GM)')
        for r in v.get('hybrid_recipes', []):
            w = f'{k}/{r.get("name", "?")}'
            if r.get('name') in seen:
                out.append(f'{w}: recipe names are unique across the file')
            seen.add(r.get('name'))
            for key in ('name', 'character', 'layers', 'sources', 'use_when', 'avoid_when', 'tags'):
                if not r.get(key):
                    out.append(f'{w}: missing "{key}"')
            if not r.get('layers'):
                continue
            out += [f'{w}: {x}' for x in hybrid.problems(build_preset(k, r))]
            kinds = {ly.get('source') for ly in r['layers']}
            if 'sfz' in kinds and 'sf2' not in kinds and 'model' not in kinds:
                out.append(f'{w}: an sfz layer alone is not a hybrid')
    return out


def _fmt_list(items, indent='  - '):
    return '\n'.join(indent + str(i) for i in items)


def show(doc, key):
    v = doc['instruments'][key]
    h = v['hollywood']
    lines = [f'{v["label"]}  [{v["family"]}]', '']
    if v.get('sweet_range'):
        lines.append(f'Register    sweet {v["sweet_range"]} (MIDI), limits {v.get("limits")}; {v.get("register_note", "")}'.rstrip('; '))
    lines += ['SSO patches ' + ', '.join(f'{a}: {p}' for a, p in (v.get('sso') or {}).items()) if v.get('sso') else 'SSO patches (none: SSO does not have this instrument)',
              f'SoundFont   GM "{v.get("gm")}"' + (f' (also {", ".join(v["gm_also"])})' if v.get('gm_also') else ''), '',
              'Musical notes (what to write):', _fmt_list(v['musical_notes']), '',
              'Hollywood idiom:']
    for k in ('job', 'dynamics', 'articulation', 'phrasing', 'in_a_chase', 'ending'):
        if h.get(k):
            lines.append(f'  {k:<12}{h[k]}')
    s = v['sso_vs_sf2']
    lines += ['', 'SSO against SF2:', f'  SSO gives    {s.get("sso_gives")}', f'  SF2 gives    {s.get("sf2_gives")}', f'  pair when    {s.get("pair_when")}']
    if v.get('mix'):
        lines += ['', f'Mix: {v["mix"]}']
    lines += ['', 'Hybrid recipes (a starting point: choose, then say why):']
    for r in v['hybrid_recipes']:
        combo = '+'.join(sorted({ly['source'] for ly in r['layers']}, key=lambda s: ('sfz', 'sf2', 'model').index(s)))
        lines += [f'  {r["name"]}  [{combo}]  {r["character"]}',
                  f'      use when   {r["use_when"]}', f'      avoid when {r["avoid_when"]}',
                  f'      scaffold   python scripts/instrument_notes.py scaffold-hybrid {key}/{r["name"]} --project <dir>']
    return '\n'.join(lines)


def suggest(doc, brief, limit=6, project=None):
    """Recipes ranked by how many of their tags (and the instrument's own words) the brief's words hit. Returns [(score, key, recipe)].

    A brief that hits nothing returns the first recipes of the document in a fixed order: a way to see what exists, never a pick."""
    import palette
    words = _words(brief)
    feel = {t for w in words for t in palette.moods(project)['words'].get(w, [])}
    scored = []
    for k, r in recipes(doc):
        tags = _words(' '.join(r.get('tags', []) + [r['name'].replace('_', ' ')]))
        inst = _words(' '.join([k.replace('_', ' ')] + doc['instruments'][k].get('aliases', [])))
        hit = (words & tags) | (words & inst) | (feel & tags)
        scored.append((len(words & tags) * 3 + len(words & inst) * 2 + len(feel & tags), sorted(hit), k, r))
    scored.sort(key=lambda s: (-s[0], s[2], s[3]['name']))
    return scored[:limit]


def dynamics(doc):
    d = doc.get('dynamics', {})
    lines = ['Dynamics ladder (MIDI velocity, a starting value; humanize adds its own spread):']
    for name, v in (d.get('ladder') or {}).items():
        lines.append(f'  {name:<5}{v}')
    lines += ['', 'Arc shapes a Hollywood cue uses:']
    for name, v in (d.get('arcs') or {}).items():
        lines.append(f'  {name}: {v}')
    lines += ['', 'Rules of thumb:', _fmt_list(d.get('rules', []))]
    return '\n'.join(lines)


def scaffold(doc, ref, project, name=None, force=False):
    key, _, rname = ref.partition('/')
    if key not in doc['instruments']:
        raise SystemExit(f'unknown instrument "{key}"; python scripts/instrument_notes.py list')
    r = next((r for r in doc['instruments'][key].get('hybrid_recipes', []) if r['name'] == rname), None)
    if r is None:
        raise SystemExit(f'no recipe "{rname}" for {key}: ' + ', '.join(x['name'] for x in doc['instruments'][key].get('hybrid_recipes', [])))
    p = build_preset(key, r)
    p['name'] = name or p['name']
    d = os.path.join(project, 'presets', 'hybrids')
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, p['name'] + '.json')
    if os.path.exists(path) and not force:
        raise SystemExit(f'{path} exists (use --force to replace it)')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(p, fh, indent=2)
        fh.write('\n')
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('list')
    a.add_argument('--family')
    a = sub.add_parser('show')
    a.add_argument('instrument')
    a = sub.add_parser('suggest')
    a.add_argument('brief')
    a.add_argument('--limit', type=int, default=6)
    a.add_argument('--project')
    a.add_argument('--json', action='store_true')
    a = sub.add_parser('scaffold-hybrid')
    a.add_argument('ref', help='<instrument>/<recipe>')
    a.add_argument('--project', required=True)
    a.add_argument('--name')
    a.add_argument('--force', action='store_true')
    sub.add_parser('check')
    sub.add_parser('dynamics')
    args = ap.parse_args(argv)
    doc = load(getattr(args, 'project', None))
    if args.cmd == 'list':
        for k, v in doc['instruments'].items():
            if args.family and v['family'] != args.family:
                continue
            print(f'{k:<18}{v["family"]:<11}{v["label"]:<34}{len(v["hybrid_recipes"])} recipe(s): ' + ', '.join(r['name'] for r in v['hybrid_recipes']))
    elif args.cmd == 'show':
        if args.instrument not in doc['instruments']:
            raise SystemExit(f'unknown instrument "{args.instrument}"; python scripts/instrument_notes.py list')
        print(show(doc, args.instrument))
    elif args.cmd == 'suggest':
        got = suggest(doc, args.brief, args.limit, args.project)
        if args.json:
            print(json.dumps([dict(score=s, hit=h, instrument=k, recipe=r['name'], character=r['character']) for s, h, k, r in got], indent=2))
            return 0
        for s, hit, k, r in got:
            combo = '+'.join(sorted({ly['source'] for ly in r['layers']}))
            print(f'{r["name"]:<22}{k:<14}[{combo}] {r["character"]}\n    hits: {", ".join(hit) or "none (shown to widen the search)"}   use when: {r["use_when"]}')
    elif args.cmd == 'scaffold-hybrid':
        print('wrote', scaffold(doc, args.ref, args.project, args.name, args.force))
    elif args.cmd == 'check':
        bad = problems(doc)
        print('\n'.join(bad) if bad else f'{len(doc["instruments"])} instruments, {len(recipes(doc))} recipes: all valid')
        return 1 if bad else 0
    elif args.cmd == 'dynamics':
        print(dynamics(doc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
