"""guides.py - the instructions an AI (or a person) gets with a JSON example of each preset kind.

Each guide is a list of text lines carried inside the example JSON as `for_an_ai`, exactly like the
instrument designer's `testbed.single_guide`: one copy of the JSON is a whole prompt. Every field list is
read from the engine's own tables (its key sets, its number table, its library), never typed twice, so a
guide cannot promise a field the check would refuse.

    GOAL           what the preset is for
    RESEARCH FIRST what to look up, and to cite only what was read
    CHOOSE         how to be creative within what the engine can really do
    WRITE          every accepted field, one line each
    RULES          this kind's strictness (what is refused, warned or ignored)
    EXAMPLE        where the copy above came from

`guide(kind, preset)` returns the lines for a kind (with the preset it was made from, when one is given).
"""
import preset_schema

# how each kind treats a key its engine does not know, and a number out of range (the strictness the
# validators really have; a guide must say the same thing the check does)
STRICTNESS = {
    'model': ('an unknown key is an error', 'a number out of range is an error'),
    'hybrid': ('an unknown key is an error', 'a number out of range is an error'),
    'vocal': ('an unknown key is reported and ignored', 'a number out of range is clamped, with a warning'),
    'sfx': ('an unknown key is an error', 'a value out of range is an error'),
    'environment': ('a scene/biome refuses unknown keys; a layers ambience reports them (a warning, an error in a project)',
                    'a number out of range is a problem'),
    'space': ('an unknown top-level key is ignored (say only what the engine reads)', 'a number out of range is ignored'),
    'fx': ('an unknown effect or parameter is an error', 'a value out of range is an error'),
}

OPEN = ['GOAL: write one preset as JSON. It is checked by the engine before it is saved, and a save is refused while the check finds a problem.']
RESEARCH = ['RESEARCH FIRST: look up the instrument, place, room or effect in the references/, and cite only what you read. Never invent a source.']
RULES_TAIL = ['- numbers as numbers, not strings; only the keys listed above',
              '- say "starting values, not measured" for any number you guessed',
              '- never claim a field renders if the engine ignores it']


def _instrument_fields():
    from instrument_engine import schema
    out = ['- engine: "instrument/2"', '- name, summary, character, family',
           '- range: [low, high] MIDI notes', '- voices: 1..%d, each an exciter through a resonator chain' % schema.MAX_VOICES,
           '- sources: where the numbers come from (a preset without one is a guess)']
    for k in sorted(schema.TOP_V2):
        if k in ('kind', 'type', 'name', 'engine', 'summary', 'range', 'voices', 'sources', 'character', 'family', 'invention'):
            continue
        out.append(f'- {k}')
    out.append('  excite.kind: ' + ' | '.join(schema.EXCITERS_V2) + '; its parameters by kind:')
    out += [f'    {k}: {", ".join(sorted(v)) or "none"}' for k, v in schema.EXCITE_PARAMS.items()]
    out.append('  resonators[].kind: ' + ' | '.join(schema.RESONATORS_V2) + '; its parameters by kind:')
    out += [f'    {k}: {", ".join(sorted(v)) or "none"}' for k, v in schema.RESONATOR_PARAMS.items()]
    out.append('  velocity: ' + ', '.join(sorted(schema.VELOCITY_KEYS)) + '; vibrato: ' + ', '.join(sorted(schema.VIBRATO_KEYS)))
    return out


def _hybrid_fields():
    return ['- engine: "hybrid/1"', '- name, summary, character', '- layers: one or more layers, each {"source": "model" | "sfz" | "gm", "instrument" | "sfz" | "gm", gain_db, expr_range, ...}',
            '- a model layer plays an instrument/2 preset, an sfz layer a registered library patch, a gm layer a SoundFont program',
            '- macros: named 0..1 knobs that set layer values (instrument_engine/shaping.py)']


def _vocal_fields():
    from vocal_engine import config as vcfg, data
    d = data.defaults()
    schema = data._read('vocal.schema.json').get('properties') or {}
    ranges = d.get('ranges') or {}
    preset_schema.register_fields('vocals', [
        dict(path=k, type=(m.get('type') if isinstance(m, dict) else None) or 'number',
             range=list(ranges[k]) if isinstance(ranges.get(k), (list, tuple)) and len(ranges[k]) == 2 else None,
             default=d.get(k), unit=(m.get('unit') if isinstance(m, dict) else None),
             doc=(m.get('description') if isinstance(m, dict) else None) or '')
        for k, m in schema.items()])
    out = ['- sections (each an object of keys): ' + ', '.join(vcfg.SECTIONS),
           '- ignored keys (harmless, never read): ' + ', '.join(sorted(vcfg.IGNORED))]
    for k, meta in schema.items():
        desc = meta.get('description') if isinstance(meta, dict) else None
        rg = ranges.get(k)
        out.append(f'- {k}: {desc or ""}' + (f' [{rg[0]:g}..{rg[1]:g}]' if isinstance(rg, (list, tuple)) and len(rg) == 2 else ''))
    return out


def _sfx_fields():
    import sfx
    preset_schema.register_fields('sfx', [
        dict(path='character', type='string', doc='one sentence (required)'),
        dict(path='generator', type='string', choices=sorted(sfx.GENERATORS), doc='how the hit is made'),
        dict(path='seconds', type='number', doc='the hit length'),
        *[dict(path=k, type='any', doc='a mix key') for k in sorted(sfx.MIX_KEYS)]])
    return ['- character: one sentence (required)',
            '- one way of making the hit: scene | model | spec | generator + params (or recorded)',
            '- generator: ' + ' | '.join(sorted(sfx.GENERATORS)),
            '- mix keys: ' + ', '.join(sorted(sfx.MIX_KEYS)),
            '- seconds: the hit length']


def _environment_fields():
    import environment
    return ['Two forms, one file:',
            '- layers form: {"layers": [LAYER, ...], "blending": {...}}',
            '  primitive: ' + ' | '.join(sorted(environment.PRIMITIVES)),
            '  layer keys: ' + ', '.join(sorted(environment.LAYER_KEYS)),
            '  blending keys: ' + ', '.join(sorted(environment.BLENDING_KEYS)),
            '- biome form: "schema": "biome/1" with world, medium, materials, generators, fauna, ecology (its own guide is the biome schema)']


def _space_fields():
    from spatial_hrtf import room
    keys = getattr(room, 'SPACE_KEYS', None)
    if keys:
        preset_schema.register_fields('spaces', [dict(path=k, type='any', doc='read by the room engine') for k in keys])
    return ['- required: room (the box), distance',
            '- read by the engine: ' + (', '.join(keys) if keys else 'room, distance, geometry, materials, absorbers, late, reflections'),
            '- a physical room: engine "physical", a shape, faces, materials, absorbers, coupled volumes']


def _fx_fields():
    import fx_engine
    fx_engine.spec.register_fields()
    lib = fx_engine.spec.library()['effects']
    out = ['- chain: a list of effects, each {"type": <type>, "mix": 0..1, <its parameters>}',
           '- character: one sentence']
    for t in sorted(lib):
        ps = lib[t].get('params') or {}
        out.append(f'- {t}: ' + (', '.join(f'{k} [{v.get("min")}..{v.get("max")}]' if isinstance(v, dict) and v.get('min') is not None else k for k, v in ps.items()) or 'no parameters'))
    return out


FIELDS = {
    'model': _instrument_fields,
    'hybrid': _hybrid_fields,
    'vocal': _vocal_fields,
    'sfx': _sfx_fields,
    'environment': _environment_fields,
    'space': _space_fields,
    'fx': _fx_fields,
}


# a designer kind -> its presets folder; every other presets.KINDS kind is its own name and gets the generic guide
FOLDER = {'model': 'instruments', 'hybrid': 'hybrids', 'vocal': 'vocals', 'sfx': 'sfx', 'environment': 'environments',
          'space': 'spaces', 'fx': 'fx'}
# the kinds whose own validator runs in presets.preset_problems (beyond the required keys)
CHECKED = ('voice', 'mics', 'mix', 'humanize', 'performance', 'outputs')


_DESIGNER = {v: k for k, v in FOLDER.items()}


def strictness(kind):
    """(unknown keys, out of range) in plain words, as the kind's check really treats them."""
    kind = _DESIGNER.get(kind, kind)
    if kind in STRICTNESS:
        return STRICTNESS[kind]
    if kind in CHECKED:
        return ('its own check runs on save (the problems it reports say what it refuses)',
                'its own check runs on save (the problems it reports say what it refuses)')
    return ('not refused: only the required keys are checked, and a key the engine does not read is ignored',
            'not checked: test it and say "starting values, not measured"')


def _generic_fields(kind):
    out = []
    for r in preset_schema.fields(kind):
        req = ' (required)' if r.get('required') else ''
        typ = f' {r["type"]}' if r.get('type') and r['type'] != 'any' else ''
        out.append(f'- {r["path"]}{req}:{typ} {r.get("doc") or ""}'.rstrip())
    return out or ['- (no shipped preset of this kind to read its fields from)']


def guide(kind, preset=None, name=None):
    """The for_an_ai lines for a preset kind, as a list of strings: a designer kind (model, vocal, ...) or any
    presets.KINDS kind (cultures, mix, ...)."""
    import presets
    if kind not in STRICTNESS and kind not in presets.KINDS:
        raise ValueError(f'no guide for kind {kind!r} (have: {", ".join(sorted(set(STRICTNESS) | set(presets.KINDS)))})')
    kind = _DESIGNER.get(kind, kind)                              # instruments -> model, vocals -> vocal, ...
    unknown, rng = strictness(kind)
    lines = list(OPEN)
    lines += [''] + RESEARCH + ['',
              'CHOOSE, CREATIVELY: combine what the engine really has (layers, effects, parts in a chain); prefer an installed plugin or an existing preset when the effect you want does not exist.',
              '', 'WRITE (every accepted field):']
    try:
        lines += FIELDS[kind]() if kind in FIELDS else _generic_fields(kind)
    except Exception as e:                       # the engine could not be read here: say so, never guess
        lines.append(f'- (the field list could not be read from the engine: {e})')
    lines += ['', 'RULES:', f'- unknown keys: {unknown}', f'- out of range: {rng}'] + RULES_TAIL
    own = preset_schema.project_guide(FOLDER.get(kind, kind))
    if own:
        lines += ['', 'THIS PROJECT ADDS:', *own]
    if preset is not None:
        lines += ['', f'EXAMPLE: the JSON above is the shipped preset "{name}" (its own check accepts it). Change it, or apply it as it is.']
    return lines
