#!/usr/bin/env python3
"""validate_world_instruments.py - check, summarise and scaffold from knowledgebase/world_instruments_db.json.

    python scripts/helpers/validate_world_instruments.py                  # validate; print the totals and the feasibility breakdown
    python scripts/helpers/validate_world_instruments.py --scaffold <id>   # write references/data/presets/instruments/<id>.json and check it
    python scripts/helpers/validate_world_instruments.py --write-md        # regenerate knowledgebase/world_instruments_db.md from the JSON
    python scripts/helpers/validate_world_instruments.py --list            # id, feasibility, backend

The database lists how each instrument makes sound and the `instrument/2` recipe that models it. A recipe is checked with the engine's own
schema (`instrument_engine.schema.problems`), so a recipe that the engine would refuse is a validation error here, not a surprise at render.
`--scaffold` only writes an entry whose feasibility is `native_instrument_2` or `waveguide_required`, never overwrites an existing preset
(without `--force`), and then runs `scripts/instrument_synth.py check <id>`.
"""
import argparse
import collections
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)

DB = os.path.join(ROOT, 'knowledgebase', 'world_instruments_db.json')
MD = os.path.join(ROOT, 'knowledgebase', 'world_instruments_db.md')
PRESETS = os.path.join(ROOT, 'references', 'data', 'presets', 'instruments')

FEASIBILITY = ('native_instrument_2', 'waveguide_required', 'closed_loop_future')
REGIONS = ('South Asia', 'Middle East & Central Asia', 'East Asia', 'Southeast Asia', 'Sub-Saharan Africa',
           'Europe & Celtic', 'Americas & Andes', 'Oceania')
CATEGORIES = ('Idiophone', 'Membranophone', 'Chordophone', 'Aerophone', 'Electrophone')
CATEGORY_OF_CODE = {'1': 'Idiophone', '2': 'Membranophone', '3': 'Chordophone', '4': 'Aerophone', '5': 'Electrophone'}
FAMILIES = ('bowed', 'blown_reed', 'blown_brass', 'struck_membrane', 'struck_pitched', 'plucked', 'voice', 'keys', 'synth')
MECHANICS = ('bowed', 'wind', 'plucked', 'keys', 'drum')
TOP = {'id', 'name', 'aliases', 'region', 'hornbostel_sachs', 'musical_profile', 'acoustics_and_sound',
       'engine_synthesis_blueprint', 'sources'}
HS = {'code', 'code_precision', 'category', 'subcategory'}
PROFILE = {'midi_range', 'typical_tuning', 'microtonal_capable', 'roles', 'signature_articulations'}
ACOUSTICS = {'timbre_summary', 'excitation_physics', 'resonator_physics', 'dominant_body_modes_hz', 'body_modes_status',
             'inharmonicity_or_buzz', 'typical_t60_s', 'values_status'}
BLUEPRINT = {'feasibility', 'recommended_backend', 'instrument_2_recipe', 'approximation', 'recipe_range_limited_to_midi',
             'family_dsp_profile', 'mechanics_class', 'missing_physics_notes', 'missing_primitive'}
REQUIRED_BLUEPRINT = BLUEPRINT - {'missing_primitive', 'recipe_range_limited_to_midi', 'approximation'}


def load(path=DB):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _keys(where, obj, allowed, required, out):
    if not isinstance(obj, dict):
        out.append(f'{where}: must be an object')
        return False
    out += [f'{where}: missing "{k}"' for k in sorted(required - set(obj))]
    out += [f'{where}: unknown key "{k}"' for k in sorted(set(obj) - allowed)]
    return True


def validate_entry(e, kinds):
    """Every problem of one entry (empty = good). `kinds` = (exciter kinds, resonator kinds) of scripts/sound_model.py."""
    import roles as rolelib
    from instrument_engine import schema
    out = []
    i = e.get('id', '?') if isinstance(e, dict) else '?'
    if not _keys(i, e, TOP, TOP, out) or TOP - set(e):
        return out                                   # a missing section cannot be read further
    if not isinstance(e['id'], str) or not e['id'] or e['id'] != e['id'].lower() or ' ' in e['id']:
        out.append(f'{i}: id must be a lower-case slug')
    if not isinstance(e['aliases'], list):
        out.append(f'{i}: aliases must be a list')
    if e['region'] not in REGIONS:
        out.append(f'{i}: region "{e["region"]}" is not one of {", ".join(REGIONS)}')
    hs = e['hornbostel_sachs']
    if _keys(f'{i}.hornbostel_sachs', hs, HS, {'code', 'category', 'subcategory'}, out):
        code = str(hs.get('code', ''))
        if not code[:1].isdigit() or code[0] not in CATEGORY_OF_CODE:
            out.append(f'{i}: Hornbostel-Sachs code "{code}" must start with 1-5')
        elif hs.get('category') != CATEGORY_OF_CODE[code[0]]:
            out.append(f'{i}: category "{hs.get("category")}" does not match code {code} ({CATEGORY_OF_CODE[code[0]]})')
        if hs.get('category') not in CATEGORIES:
            out.append(f'{i}: category must be one of {", ".join(CATEGORIES)}')
    mp = e['musical_profile']
    if _keys(f'{i}.musical_profile', mp, PROFILE, PROFILE, out):
        r = mp.get('midi_range')
        if not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, int) for x in r) and 0 <= r[0] < r[1] <= 127):
            out.append(f'{i}: midi_range must be [low, high] integers with 0 <= low < high <= 127')
        if not isinstance(mp.get('microtonal_capable'), bool):
            out.append(f'{i}: microtonal_capable must be true or false')
        if not isinstance(mp.get('roles'), list) or not mp['roles']:
            out.append(f'{i}: roles must be a non-empty list')
        else:
            for role in mp['roles']:
                try:
                    rolelib.canonical(role, strict=True)
                except rolelib.UnknownRole:
                    out.append(f'{i}: role "{role}" is not a role of scripts/roles.py')
        if not isinstance(mp.get('signature_articulations'), list) or not mp['signature_articulations']:
            out.append(f'{i}: signature_articulations must be a non-empty list')
    ac = e['acoustics_and_sound']
    if _keys(f'{i}.acoustics_and_sound', ac, ACOUSTICS, ACOUSTICS, out):
        for k in ('timbre_summary', 'excitation_physics', 'resonator_physics', 'inharmonicity_or_buzz'):
            if not isinstance(ac.get(k), str) or len(ac[k]) < 20:
                out.append(f'{i}: {k} must be a real sentence')
        t = ac.get('typical_t60_s')
        if t is not None and not (isinstance(t, list) and len(t) == 2 and 0 < t[0] <= t[1] <= 60):
            out.append(f'{i}: typical_t60_s must be null (a sustained instrument) or [low, high] seconds, 0 < low <= high <= 60')
        b = ac.get('dominant_body_modes_hz')
        if b is not None and not (isinstance(b, list) and b and all(isinstance(x, (int, float)) and 20 <= x <= 12000 for x in b)):
            out.append(f'{i}: dominant_body_modes_hz must be null or a list of Hz from 20 to 12000')
    bp = e['engine_synthesis_blueprint']
    if _keys(f'{i}.engine_synthesis_blueprint', bp, BLUEPRINT, REQUIRED_BLUEPRINT, out):
        if bp.get('feasibility') not in FEASIBILITY:
            out.append(f'{i}: feasibility must be one of {", ".join(FEASIBILITY)}')
        if not str(bp.get('recommended_backend', '')).startswith('synth:'):
            out.append(f'{i}: recommended_backend must be "synth:<name>"')
        if bp.get('family_dsp_profile') not in FAMILIES:
            out.append(f'{i}: family_dsp_profile must be one of {", ".join(FAMILIES)}')
        if bp.get('mechanics_class') not in MECHANICS:
            out.append(f'{i}: mechanics_class must be one of {", ".join(MECHANICS)} (the classes of mix_defaults render.mechanics)')
        if bp.get('feasibility') == 'closed_loop_future' and not bp.get('missing_physics_notes'):
            out.append(f'{i}: a closed_loop_future entry must say what physics is missing')
        rec = bp.get('instrument_2_recipe')
        if not isinstance(rec, dict) or rec.get('engine') != 'instrument/2':
            out.append(f'{i}: instrument_2_recipe.engine must be "instrument/2"')
        else:
            ex_kinds, res_kinds = kinds
            for vi, v in enumerate(rec.get('voices') or []):
                if (v.get('excite') or {}).get('kind') not in ex_kinds:
                    out.append(f'{i}: voice {vi} excite kind "{(v.get("excite") or {}).get("kind")}" is not in sound_model.EXCITE')
                for rs in (v.get('resonators') or ([v['resonator']] if v.get('resonator') else [])):
                    if rs.get('kind') not in res_kinds:
                        out.append(f'{i}: voice {vi} resonator kind "{rs.get("kind")}" is not in sound_model.RESONATOR')
            out += [f'{i}: recipe: {p}' for p in schema.problems(as_preset(e))]
            r = rec.get('range')
            if isinstance(r, list) and isinstance(mp.get('midi_range'), list) and not (mp['midi_range'][0] <= r[0] and r[1] <= mp['midi_range'][1] + 0):
                if r[0] < mp['midi_range'][0] or r[1] > mp['midi_range'][1]:
                    out.append(f'{i}: recipe range {r} lies outside the instrument range {mp["midi_range"]}')
    if not isinstance(e['sources'], list) or not e['sources'] or not all(isinstance(s, str) and s.strip() for s in e['sources']):
        out.append(f'{i}: sources must be a non-empty list of citations')
    elif any('http' in s.lower() for s in e['sources']):
        out.append(f'{i}: no URLs in sources (name the book, paper or repository note)')
    return out


def as_preset(e):
    """The full `instrument/2` preset an entry describes: the recipe plus the name, summary, notes and sources the engine requires."""
    bp = e['engine_synthesis_blueprint']
    rec = json.loads(json.dumps(bp['instrument_2_recipe']))
    name = bp['recommended_backend'].split(':', 1)[1]
    notes = (e['acoustics_and_sound']['excitation_physics'] + ' ' + e['acoustics_and_sound']['resonator_physics'] + ' '
             + (bp.get('missing_physics_notes') or '') + ' Values are starting values, not measurements of one instrument.')
    out = {'kind': 'instrument', 'name': name, 'summary': f'{e["name"]}: {e["acoustics_and_sound"]["timbre_summary"]}'}
    out.update(rec)
    # the family picks the velocity law and the air the engine applies (tests/test_library_pipeline.py ModelLaws)
    out.setdefault('family', bp['family_dsp_profile'])
    out['notes'] = notes.strip()
    out['sources'] = e['sources']
    return out


def validate(doc):
    import sound_model
    kinds = (set(sound_model.EXCITE), set(sound_model.RESONATOR))
    out, seen = [], set()
    if not isinstance(doc, dict) or not isinstance(doc.get('instruments'), list):
        return ['the database must be {"instruments": [...]}']
    for e in doc['instruments']:
        eid = e.get('id') if isinstance(e, dict) else None
        if eid in seen:
            out.append(f'{eid}: duplicate id')
        seen.add(eid)
        out += validate_entry(e, kinds)
    return out


def summary(doc):
    ins = doc['instruments']
    return dict(total=len(ins),
                by_feasibility=collections.Counter(e['engine_synthesis_blueprint']['feasibility'] for e in ins),
                by_category=collections.Counter(e['hornbostel_sachs']['category'] for e in ins),
                by_region=collections.Counter(e['region'] for e in ins))


def scaffold(doc, iid, force=False, project=None, name=None, approximate=False):
    by = {e['id']: e for e in doc['instruments']}
    if iid not in by:
        raise SystemExit(f'no instrument "{iid}" in the database (try --list)')
    e = by[iid]
    bp = e['engine_synthesis_blueprint']
    if bp['feasibility'] == 'closed_loop_future' and approximate:
        pass                                           # allowed, and stamped as an approximation below
    elif bp['feasibility'] not in ('native_instrument_2', 'waveguide_required'):
        raise SystemExit(f'{iid} is "{bp["feasibility"]}": it needs physics the engine does not have yet ({bp.get("missing_physics_notes")}); not scaffolded (--approximate plays its stand-in recipe and labels it so)')
    p = as_preset(e)
    if bp['feasibility'] == 'closed_loop_future':
        p['summary'] = 'APPROXIMATION (physics the engine lacks): ' + p['summary']
        p['notes'] = 'APPROXIMATION: this is a stand-in recipe, not a model of the instrument. ' + p['notes']
    if name:
        p['name'] = name
    # a project's own preset (CHECKLIST.md 2.2: write only into the project); the shipped folder only when no project is given
    dest = os.path.join(project, 'presets', 'instruments') if project else PRESETS
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, p['name'] + '.json')
    if os.path.exists(path) and not force:
        raise SystemExit(f'{path} exists: an existing preset is never overwritten (use --force only for a preset you scaffolded)')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(p, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    print(f'wrote {os.path.relpath(path, ROOT)}')
    from instrument_engine import schema
    bad = schema.problems(p)           # the engine's own check, in process, so a project preset is found where it was written
    print(f'{p["name"]}: ' + ('instrument/2 preset is valid' if not bad else '; '.join(bad)))
    return 1 if bad else 0


# ---- the markdown reference ------------------------------------------------------------------------------------------
MATRIX = [
    ('Struck bar (wood or metal)', 'impact, tau 0.4-0.6 ms', 'modal, law bar (1 : 2.757 : 5.404 : 8.933) or tuned wooden ratios; closed tube voice (tube_closed, odd 1:3)', 'marimba.json'),
    ('Struck bell, gong, bowl', 'impact', 'modal, free ratios (bell/hum partials), long t60', 'bell.json, singing_bowl.json'),
    ('Stretched membrane (struck)', 'impact', 'modal, law membrane (Bessel 1, 1.594, 2.136, 2.296, 2.653, 2.918) plus a body voice', 'timpani.json'),
    ('Loaded membrane (tabla, mridangam)', 'impact', 'modal, harmonic ratios 1:2:3:4:5 (Raman 1934)', 'generated recipes (drum_tuned)'),
    ('Helmholtz cavity (pot, goblet, handpan gu)', 'burst, pink', 'modal, ratios [1, 1.72] near the cavity frequency', 'handpan.json'),
    ('Plucked or struck string course', 'impact, tau 0.5-2.4 ms', 'waveguide (strings, detune, strike_ratio, stiffness, pitch_droop) + a body modal voice', 'santoor.json'),
    ('Bowed string', 'periodic (Helmholtz sawtooth) with bow noise', 'modal law string + formant body', 'violin.json'),
    ('Air-jet flute (edge, fipple, panpipe)', 'periodic + noise_mix (jet)', 'modal tube law (open: all harmonics; closed-end: odd) + breath noise', 'flute.json'),
    ('Single reed', 'periodic, reed noise', 'modal tube_closed (odd harmonics) + bell formants', 'clarinet.json'),
    ('Lip-reed brass', 'periodic, brightness law', 'modal string law + bell formants', 'trumpet.json'),
    ('Double reed, bagpipe, free reed', 'periodic (approximation: no reed-bore coupling)', 'clarinet.json as the stand-in', 'closed_loop_future (see the roadmap)'),
    ('Cantilever tine (mbira, kalimba)', 'impact', 'modal, ratios 1 : 6.267 : 17.55 + a rattle burst', 'generated recipes (lamellophone)'),
]


def write_md(doc, path=MD):
    ins = sorted(doc['instruments'], key=lambda e: (REGIONS.index(e['region']), e['hornbostel_sachs']['category'], e['id']))
    s = summary(doc)
    L = ['---', 'id: world_instruments_db', 'title: World musical instruments - how each makes sound and how the instrument engine models it',
         'domain: sound-design', 'status: partly-sourced',
         'sources: [fletcher_rossing_physics_of_musical_instruments, rossing_percussion_update_2004, raman_indian_musical_drums_1934, sethares_tuning_timbre_spectrum_scale_2005, smith_physical_audio_signal_processing]',
         'used_by: [scripts/helpers/validate_world_instruments.py, scripts/instrument_synth.py, references/workflow/music-direction.md, AGENTS.md]',
         'updated: 2026-12-02', '---', '',
         '> **Partly sourced; not verified by listening.** Generated from `knowledgebase/world_instruments_db.json` by',
         '> `python scripts/helpers/validate_world_instruments.py --write-md`; edit the JSON, not this file. Mode ratios of bars, membranes and tubes are the',
         '> textbook laws; every other number (t60, contact time, body mode, detune) is a **starting value taken from the mechanism, not a measurement of one',
         '> instrument**. Hornbostel-Sachs codes are at group or class precision.', '',
         '# World musical instruments', '',
         'A custom (modelled) instrument is the **primary** source for these instruments: `synth:<id>` through `scripts/instrument_synth.py`, heard through the',
         'simulated microphone array (`performance.mic_array`). A GM program or an SFZ patch is the fallback. `--scaffold <id>` writes the preset.', '',
         '## 1. Summary', '', f'**{s["total"]} instruments.**', '',
         '| Feasibility | Count |', '|---|---|']
    L += [f'| `{k}` | {s["by_feasibility"].get(k, 0)} |' for k in FEASIBILITY]
    L += ['', '| Hornbostel-Sachs | Count |', '|---|---|'] + [f'| {k} | {s["by_category"].get(k, 0)} |' for k in CATEGORIES]
    L += ['', '| Region | Count |', '|---|---|'] + [f'| {k} | {s["by_region"].get(k, 0)} |' for k in REGIONS]
    L += ['', '## 2. Engine capability matrix', '', '| Mechanism | Exciter (`sound_model.py`) | Resonator | Shipped example |', '|---|---|---|---|']
    L += [f'| {a} | {b} | {c} | {d} |' for a, b, c, d in MATRIX]
    L += ['', '## 3. Instrument directory', '']
    region = None
    for e in ins:
        if e['region'] != region:
            region = e['region']
            L += ['', f'### {region}', '']
        a, m, b, h = e['acoustics_and_sound'], e['musical_profile'], e['engine_synthesis_blueprint'], e['hornbostel_sachs']
        t60 = 'sustained' if a['typical_t60_s'] is None else f'T60 {a["typical_t60_s"][0]:g}-{a["typical_t60_s"][1]:g} s'
        L.append(f'- **{e["name"]}** (`{e["id"]}`; {h["category"]} {h["code"]}; MIDI {m["midi_range"][0]}-{m["midi_range"][1]}; {t60}): '
                 f'{a["timbre_summary"]} `{b["recommended_backend"]}`, `{b["feasibility"]}`' + (' (approximation)' if b.get('approximation') else '')
                 + f', family `{b["family_dsp_profile"]}`, mechanics `{b["mechanics_class"]}`.'
                 + (f' Missing: {b["missing_physics_notes"]}' if b['missing_physics_notes'] else ''))
    prim = collections.defaultdict(list)
    for e in ins:
        p = e['engine_synthesis_blueprint'].get('missing_primitive')
        if p:
            prim[p].append(e['id'])
    names = {'jawari': 'A nonlinear unilateral bridge contact (jawari, jivari, sawari, trompette)',
             'double_reed': 'A reed-flow and bore-pressure coupled oscillator (double reeds, bagpipes)',
             'timevarying': 'A time-varying body or tension (talking drum squeeze, berimbau gourd, didgeridoo vocal tract)'}
    L += ['## 4. Prioritised DSP roadmap', '',
          'Ranked by how many catalogued instruments each missing primitive would unlock (counted from `missing_primitive` in the JSON).', '',
          '| Rank | Primitive | Unlocks | Instruments |', '|---|---|---|---|']
    for rank, (k, v) in enumerate(sorted(prim.items(), key=lambda kv: -len(kv[1])), 1):
        L.append(f'| {rank} | {names.get(k, k)} | {len(v)} | {", ".join(v)} |')
    L += ['', 'Approximated today (not in the count above): reeds, bagpipes and free reeds ride the `clarinet` model, bowed strings the `violin` model, and flutes the `flute` model;',
          'each entry says so in `missing_physics_notes`. A bowed string with a real stick-slip loop (Helmholtz motion with bow force and speed) and a sympathetic-string',
          'coupling between courses are the next two primitives after the three above, but are not counted until an entry depends on them.', '']
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L))
    print(f'wrote {os.path.relpath(path, ROOT)} ({len(ins)} instruments)')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--db', default=DB)
    ap.add_argument('--scaffold', metavar='ID')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--project', help='with --scaffold: write into <project>/presets/instruments/ instead of the shipped presets')
    ap.add_argument('--approximate', action='store_true', help='with --scaffold: also scaffold a closed_loop_future entry, as a stamped APPROXIMATION')
    ap.add_argument('--name', help='with --scaffold: the preset name (default: the entry\'s backend name)')
    ap.add_argument('--write-md', action='store_true')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args(argv)
    doc = load(a.db)
    problems = validate(doc)
    if problems:
        print(f'{len(problems)} schema error(s):')
        for p in problems:
            print(' -', p)
        return 1
    s = summary(doc)
    if a.list:
        for e in doc['instruments']:
            print(f'{e["id"]:<22} {e["engine_synthesis_blueprint"]["feasibility"]:<20} {e["engine_synthesis_blueprint"]["recommended_backend"]}')
        return 0
    if a.write_md:
        write_md(doc)
    if a.scaffold:
        return scaffold(doc, a.scaffold, a.force, a.project, a.name, a.approximate)
    print(f'0 schema errors; {s["total"]} instruments cataloged')
    print('feasibility:', ', '.join(f'{k}={s["by_feasibility"].get(k, 0)}' for k in FEASIBILITY))
    print('category   :', ', '.join(f'{k}={v}' for k, v in sorted(s['by_category'].items())))
    print('region     :', ', '.join(f'{k}={v}' for k, v in sorted(s['by_region'].items())))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
