#!/usr/bin/env python3
"""palette.py - think wide about what plays, before the first note.

A General MIDI program is a legitimate choice and a bad default. This tool widens the search for a brief and checks the palette a score ended up with.

    python scripts/palette.py --suggest "tense chase through a hostile desert"        # candidates, by source
    python scripts/palette.py --report scores/<title>_score.json [--sheet <sheet>]      # what the score fields, and what is inherited

`--suggest` lists, for the brief's own words (and the timbre words data/presets/palette/moods.json maps them to):
  - ANCHORS    the instruments the brief names (a duduk is a duduk), from the world-instruments database and the hybrids;
  - COLOURS    database instruments whose sound fits the brief's feel, each with its `synth:<id>` backend and scaffold command;
  - HYBRIDS    model + SoundFont instruments (`hybrid:<name>`) whose character fits;
  - WILDCARDS  unconventional picks the brief did not ask for (an invented model or hybrid), chosen deterministically from the brief so a
               different brief widens differently - the instrument a human would not have thought of;
  - GM         the General MIDI fallback, last.
It never picks for you: write the choice in the sheet's `instrumentation.parts[]` with a `why` and two instruments you rejected.

`--report` is advisory (tier 3, `feature.palette`): how many different instruments play, how many are custom (a model, a hybrid or a database
instrument), whether every part says why, and whether the whole palette is inherited General MIDI.
"""
import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB = os.path.join(ROOT, 'knowledgebase', 'world_instruments_db.json')
MOODS = os.path.join(ROOT, 'references', 'data', 'presets', 'palette', 'moods.json')
STOP = set('the a an and of in on to for with through into from over under at by is are was were this that it its as or'.split())


def _words(text):
    return [w for w in re.findall(r'[a-z][a-z\-]{2,}', str(text).lower()) if w not in STOP]


def moods(project=None):
    doc = json.load(open(MOODS, encoding='utf-8'))
    if project:
        extra = os.path.join(project, 'presets', 'palette', 'moods.json')
        if os.path.exists(extra):
            mine = json.load(open(extra, encoding='utf-8'))
            doc['words'].update(mine.get('words', {}))
            doc['rules'].update(mine.get('rules', {}))
    return doc


def _db():
    return json.load(open(DB, encoding='utf-8'))['instruments']


def _hybrids():
    sys.path.insert(0, HERE)
    import presets
    return presets.load('hybrids')


def _entry_text(e):
    a = e['acoustics_and_sound']
    return ' '.join([e['name'], ' '.join(e['aliases']), e['id'].replace('_', ' '), e['region'], e['hornbostel_sachs']['subcategory'],
                     a['timbre_summary'], ' '.join(e['musical_profile']['roles'])]).lower()


def _avoided(e, avoid):
    """True when a database entry matches an avoid word: its id, name, an alias, its family, its mechanism words or its category."""
    text = ' '.join([e['id'].replace('_', ' '), e['name'], ' '.join(e['aliases']), e['engine_synthesis_blueprint']['family_dsp_profile'],
                     e['hornbostel_sachs']['subcategory']]).lower()
    return any(a and a in text for a in avoid)


def suggest(brief, project=None, per_group=4, avoid=()):
    """Candidates for a brief, in the groups above. Each is {backend, name, why, how}. `avoid` is the sheet's avoid_sounds: words (an id, a name,
    'flute', 'reed') whose instruments are never offered."""
    avoid = [str(a).lower().strip() for a in avoid if str(a).strip()]
    doc = moods(project)
    bw = _words(brief)
    feel = {t for w in bw for t in doc['words'].get(w, [])}
    out = dict(anchors=[], colours=[], hybrids=[], wildcards=[], gm=[], brief_words=bw, feel_words=sorted(feel))
    seen = set()
    scored = []
    for e in _db():
        if _avoided(e, avoid):
            continue
        text = _entry_text(e)
        named = [w for w in bw if len(w) > 3 and (w in text.split() or w in e['id'] or any(w in a.lower() for a in e['aliases'] + [e['name']]))]
        felt = [t for t in feel if t in text]
        scored.append((len(named) * 10 + len(felt), named, felt, e))
    for score, named, felt, e in sorted(scored, key=lambda s: -s[0]):
        b = e['engine_synthesis_blueprint']
        item = dict(backend=b['recommended_backend'], id=e['id'], name=e['name'], feasibility=b['feasibility'],
                    why=('the brief names it: ' + ', '.join(named)) if named else ('its sound fits: ' + ', '.join(felt)),
                    how=f'python scripts/helpers/validate_world_instruments.py --scaffold {e["id"]}',
                    approximation=bool(b.get('approximation')))
        if named and len(out['anchors']) < per_group:
            out['anchors'].append(item)
            seen.add(e['id'])
        elif felt and not named and len(out['colours']) < per_group and e['id'] not in seen:
            out['colours'].append(item)
            seen.add(e['id'])
    hy = _hybrids()
    for name, p in hy.items():
        text = (name.replace('_', ' ') + ' ' + p.get('character', '')).lower()
        named = [w for w in bw if len(w) > 3 and w in text]
        felt = [t for t in feel if t in text]
        if avoid and any(a in (name + ' ' + p.get('character', '')).lower() or a in ' '.join(ly['instrument'] for ly in p['layers']).lower() for a in avoid):
            continue
        if (named or felt) and len(out['hybrids']) < per_group:
            out['hybrids'].append(dict(backend='hybrid:' + name, name=name, why='its character fits: ' + ', '.join(named + felt),
                                       how='used as is (references/data/presets/hybrids/)'))
    # wildcards: an unconventional pick the brief did not ask for, stable per brief so different briefs widen differently
    pool = [dict(backend='hybrid:' + n, name=n, why='unconventional: a model and a SoundFont layer that do not exist as one instrument',
                 how='used as is') for n in hy if all(n != h['name'] for h in out['hybrids'])]
    pool += [dict(backend=e['engine_synthesis_blueprint']['recommended_backend'], id=e['id'], name=e['name'], why='unconventional for this brief: a database instrument its words did not ask for',
                  how=f'python scripts/helpers/validate_world_instruments.py --scaffold {e["id"]}')
             for e in _db() if e['id'] not in seen and e['engine_synthesis_blueprint']['feasibility'] != 'closed_loop_future' and not _avoided(e, avoid)]
    pool.sort(key=lambda it: hashlib.sha256((str(brief) + it['backend']).encode()).hexdigest())
    out['wildcards'] = pool[:int(doc['rules']['wildcards'])]
    out['gm'] = [dict(backend='<general midi name>', name='a GM program', why='the fallback or a layer under a custom part, never the default',
                      how='python scripts/soundbank_audit.py <bank>')]
    out['rules'] = doc['rules']
    return out


def classify(raw):
    raw = str(raw or '')
    for prefix, kind in (('hybrid:', 'hybrid'), ('synth:', 'model'), ('sfz:', 'sfz'), ('clone:', 'clone'), ('vst3:', 'plugin'), ('clap:', 'plugin'), ('audio:', 'recorded'), ('voice:', 'recorded'), ('sfx:', 'sfx'), ('env:', 'env')):
        if raw.startswith(prefix):
            return kind
    return 'gm'


def report(score, sheet=None, project=None):
    """{distinct, kinds, custom_share, flags} for a score's tracks (environments and effects are not instruments)."""
    rules = moods(project)['rules']
    played = [t for t in (score or {}).get('tracks', []) or [] if t.get('notes') and classify(t.get('instrument')) not in ('env', 'sfx')]
    names = [str(t.get('instrument')) for t in played]
    kinds = {}
    for t in played:
        kinds[classify(t.get('instrument'))] = kinds.get(classify(t.get('instrument')), 0) + 1
    custom = sum(kinds.get(k, 0) for k in ('model', 'hybrid', 'clone'))
    share = custom / len(played) if played else 0.0
    flags = []
    if len(played) >= 3 and len(set(names)) < int(rules['min_distinct']):
        flags.append(f'only {len(set(names))} different instrument(s) play ({len(played)} parts); a palette usually fields at least {rules["min_distinct"]}, or says in the sheet why fewer serve this piece')
    if played and custom == 0:
        flags.append('every part is a General MIDI or SFZ program: the palette is inherited. Run `python scripts/palette.py --suggest "<the brief>"` and field at least one custom or hybrid colour')
    elif played and share < float(rules['min_custom_share']) and len(played) >= 4:
        flags.append(f'{custom} of {len(played)} parts are custom (a model, a hybrid or a clone); the palette leans on stock programs (aim for about {rules["min_custom_share"]:.0%})')
    if sheet is not None:
        parts = ((sheet.get('instrumentation') or {}).get('parts')) or []
        if not parts:
            flags.append('the sheet\'s instrumentation.parts[] is empty: write why each part plays and the instruments you weighed and rejected')
        else:
            bare = [p.get('part', '?') for p in parts if len(str(p.get('why', '')).strip()) < 12]
            if bare:
                flags.append(f'parts with no reason: {", ".join(map(str, bare[:5]))}')
    return dict(distinct=len(set(names)), parts=len(played), kinds=kinds, custom_share=round(share, 2), flags=flags)


def main(argv=None):
    ap = argparse.ArgumentParser(description='widen the palette for a brief, and check a score\'s palette')
    ap.add_argument('--suggest', metavar='BRIEF')
    ap.add_argument('--report', metavar='SCORE')
    ap.add_argument('--sheet')
    ap.add_argument('--project')
    ap.add_argument('--avoid', default='', help='comma-separated words whose instruments are never offered (the sheet\'s avoid_sounds)')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.suggest:
        r = suggest(a.suggest, a.project, avoid=a.avoid.split(','))
        if a.json:
            print(json.dumps(r, indent=2))
            return 0
        print(f'brief words: {", ".join(r["brief_words"])}\nfeel words : {", ".join(r["feel_words"]) or "none matched (add a mood word)"}')
        for label, key in (('ANCHORS (the brief names them)', 'anchors'), ('COLOURS (their sound fits)', 'colours'), ('HYBRIDS (model + SoundFont)', 'hybrids'),
                           ('WILDCARDS (what a human would not have thought of)', 'wildcards'), ('FALLBACK', 'gm')):
            print(f'\n{label}')
            for it in r[key]:
                print(f'  {it["backend"]:<28} {it["name"]}: {it["why"]}' + (f'  [{it["how"]}]' if key != 'gm' else ''))
        print(f'\nA common start is {r["rules"]["min_distinct"]} different instruments (not a floor), about {r["rules"]["min_custom_share"]:.0%} of parts custom, one colour a human would not have '
              'thought of. Write each in the sheet\'s instrumentation.parts[] with a why and two you rejected.')
        return 0
    if a.report:
        score = json.load(open(a.report, encoding='utf-8'))
        sheet = json.load(open(a.sheet, encoding='utf-8')) if a.sheet else None
        r = report(score, sheet, a.project)
        print(json.dumps(r, indent=2) if a.json else f'{r["parts"]} parts, {r["distinct"]} different instruments, kinds {r["kinds"]}, custom share {r["custom_share"]}'
              + ''.join(f'\n - {f}' for f in r['flags']))
        return 0
    ap.print_help()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
