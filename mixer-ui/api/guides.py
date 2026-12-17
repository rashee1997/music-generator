"""guides.py - the instructions an AI (or a person) gets with a JSON example of each preset kind.

Each guide is a list of text lines carried inside the example JSON as `for_an_ai`, exactly like the
instrument designer's `testbed.single_guide`: one copy of the JSON is a whole prompt. Every field list is
read from the engine's own tables (its key sets, its number table, its library), never typed twice, so a
guide cannot promise a field the check would refuse.

    GOAL           what the preset is for
    RESEARCH FIRST what to look up, and to cite only what was read
    CHOOSE         how to be creative within what the engine can really do
    WRITE          every accepted field, one line each
    NAMING         a real name for the file and every element in it (never my_*, bird2, layer_copy)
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
# a name says what the thing is: the file, every layer, voice, source and section inside it. One line for every kind, then
# what each kind names inside itself.
NAMING = ['NAMING (the file and everything inside it):',
          '- name the preset after what it really is, in lower_snake_case, 2-4 words: "monsoon_canopy_dusk", "iron_door_slam", '
          '"breathy_alto_lullaby", "stone_chapel_nave". Never a placeholder: my_*, new_*, untitled, test, *_mine, *_copy, *_2',
          '- every name inside it is the real element it stands for, specific enough that two of them never need a number: '
          '"scarlet_macaw_calls" and "howler_monkey_troop", not "bird", "bird2", "animal"; "distant_creek_riffle", not "water"; '
          '"tin_roof_rain", not "rain_layer"',
          '- when two elements are the same kind of thing, the name says how they differ (where, how far, which species, which '
          'surface): "near_cicada_chorus" / "far_ridge_cicadas", never "cicadas_1" / "cicadas_2"',
          '- a name is a label, not a description of settings: no gain, dB, numbers or version marks in it']
NAMING_INSIDE = {
    'environment': '- ambience: each layer\'s "name" is the real sound source (species, surface, place, machine): it becomes the stem a project exports '
                   '(stems/components/<part>__<layer>.wav), so a mixer reads it as a track name',
    'sfx': '- effect: each entry in "layers" is named by its job in the hit and what it is: "sub_thump", "oak_body_crack", "glass_shard_tail", '
           '"reversed_air_swell"; never "layer", "layer2"',
    'model': '- instrument: each voice is named by the physical part it models: "bowed_string", "body_resonance", "key_click"',
    'hybrid': '- hybrid: each layer is named by what it adds: "modelled_bow_noise", "sampled_section_body", "gm_air_pad"',
    'vocal': '- voice: the name says who sings and how: "breathy_alto_lullaby", "bright_tenor_call", "whispered_child_chant"',
    'space': '- room: the name is the place: "stone_chapel_nave", "tiled_subway_platform", "pine_cabin_loft"',
    'fx': '- fx chain: the name says what it does to which part and where: "intro_vocal_tape_wobble", "drop_drum_bus_crush"',
}

RULES_TAIL = ['- numbers as numbers, not strings; only the keys listed above',
              '- say "starting values, not measured" for any number you guessed',
              '- never claim a field renders if the engine ignores it']


# the plainest model the engine plays: shown in the guide as a skeleton and tested to render (tests/test_guides.py)
MODEL_SKELETON = {
    'kind': 'instrument', 'engine': 'instrument/2', 'name': 'oak_marimba_bar', 'summary': 'A struck oak bar over a tube.',
    'character': 'A warm, woody strike that rings for about a second, softer and darker at low velocity.',
    'range': [48, 79], 'sustain': False, 'velocity': {'level_exp': 1.2, 'brightness': 0.3},
    'voices': [{'name': 'struck_bar', 'excite': {'kind': 'impact', 'tau': 0.002},
                'resonators': [{'kind': 'modal', 'law': 'bar', 'f1': 'note', 'n': 5, 't60': 1.0, 'damp_exp': 0.6, 'gain_exp': 1.0}],
                'events': {'kind': 'single'}}],
    'sources': ['starting values, not measured: replace with the knowledge-base ids you read'],
    'notes': 'starting values, not measured'}


def _instrument_fields():
    import json
    import sound_model as sm
    from instrument_engine import schema

    def rng(kind_tables, k, keys):
        d = kind_tables.get(k, {})
        out = []
        for name in sorted(keys):
            v = d.get(name)
            out.append(f'{name} [{v[1]:g}..{v[2]:g}]' if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else name)
        return ', '.join(out) or 'none'
    top = sorted(k for k in schema.TOP_V2 if k not in ('kind', 'type'))
    out = ['- the whole preset (top-level keys, nothing else): ' + ', '.join(top),
           '- REQUIRED: ' + ', '.join(schema.REQUIRED_V2) + ', and "character" (one sentence: what it is and how it sounds; a save is refused without it)',
           '- engine: "instrument/2"; kind: "instrument"; range: [lowest, highest] MIDI note numbers (60 = middle C)',
           '- sustain: true for an instrument that holds a note (bowed, blown, an organ), false for one that is struck or plucked and rings out',
           '- sources: a list of at least one non-empty line naming where the numbers come from (knowledge-base ids, papers, a '
           'measurement). An empty list is refused. For guessed numbers write one line that says so: "starting values, not measured: ..." '
           '(the project gate\'s research check still asks for real ones)',
           '- every mode must stay under half the sample rate (22 kHz) on the highest note of "range": a bar or membrane law '
           'spreads its overtones fast, so a high range needs a small "n" (the check names the note and the mode that crosses)',
           '- voices: 1..%d. A voice is one sounding part of the instrument (the string, the body, the breath, the key click); '
           'they are summed. Voice keys: %s' % (schema.MAX_VOICES, ', '.join(sorted(schema.VOICE_V2))),
           '  each voice = "excite" (what sets it going) -> "resonators" (a LIST, applied in order) -> "events" (when it fires)',
           '  PITCH: write "note" for f0 / f1 to follow the played note (f1: "note" on a resonator, f0: "note" on a periodic exciter); '
           'a number fixes it in Hz (a drum body, a key click)',
           '  events.kind: ' + ' | '.join(schema.EVENTS_V2) + ' - "single" fires once per note (strike, pluck); "continuous" '
           'keeps exciting while the note is held (bow, breath, reed): a sustained instrument needs it, or it falls silent after the attack',
           '  matching pairs that sound: impact or burst -> modal / waveguide (struck, plucked); friction -> waveguide (bowed); '
           'blow -> reed_bore (reeds; events continuous); periodic -> formant / bandpass / none (voices, synth); noise -> bandpass / formant (breath, air)',
           '  excite.kind: ' + ' | '.join(schema.EXCITERS_V2) + '; parameters [range]:']
    out += [f'    {k}: {rng(sm.EXCITE, k, v)}' for k, v in schema.EXCITE_PARAMS.items()]
    out.append('  resonators[].kind: ' + ' | '.join(schema.RESONATORS_V2) + '; parameters [range]:')
    out += [f'    {k}: {rng(sm.RESONATOR, k, v)}' for k, v in schema.RESONATOR_PARAMS.items()]
    out += ['    law (modal): ' + ' | '.join(schema.LAWS) + ' - how the overtones are spaced (string harmonic, bar and membrane inharmonic); '
            '"custom" with "ratios": [1, 2.76, 5.4, ...]',
            '    t60: seconds to ring down 60 dB (a short wood tick 0.1, a bell 4+); n: how many modes (more = richer, slower; up to %d)' % schema.MAX_MODES,
            '  velocity (per preset or voice): ' + ', '.join(sorted(schema.VELOCITY_KEYS)) + ' - level_exp: how much louder harder playing is; brightness: 0..1 how much brighter',
            '  vibrato: ' + ', '.join(sorted(schema.VIBRATO_KEYS)) + '; gain_db per voice balances them',
            '- the work the engine allows for one render is capped: many voices x many modes x long t60 is refused as too heavy',
            '',
            'A MINIMAL PRESET THAT PLAYS (copy its shape, then make it yours):',
            '  ' + json.dumps(MODEL_SKELETON, separators=(', ', ': '))]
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
    """The whole SFX engine, read from its own tables: a hit is designed from physics and synthesis, not picked from a
    list. The built-in recipes are the last, compatibility way."""
    import sfx
    import sound_model as sm
    import phys_core.geometry as geo
    import phys_core.materials as mat
    import phys_core.mechanisms as mech
    import phys_core.render as prender
    import phys_core.scene as scene
    from sfx_engine import layers as sfx_layers
    preset_schema.register_fields('sfx', [
        dict(path='character', type='string', doc='one sentence (required)'),
        dict(path='generator', type='string', choices=sorted(sfx.GENERATORS), doc='a built-in recipe (compatibility)'),
        dict(path='seconds', type='number', doc='the hit length'),
        *[dict(path=k, type='any', doc='a mix key') for k in sorted(sfx.MIX_KEYS)]])

    def rng(d):
        out = []
        for k, v in d.items():
            out.append(f'{k} [{v[1]:g}..{v[2]:g}]' if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else k)
        return ', '.join(out) or 'no parameters'
    lines = ['- character: one sentence (required); seconds: the hit length',
             '- DESIGN THE SOUND, do not pick one: every way below is a synthesis or physics engine you configure freely. '
             'Choose the way that matches how the sound is really made, and combine ways with "layers".',
             '',
             'WAY 1 - "scene" (physics: real materials, objects and what happens to them; phys_core):',
             '  scene keys: ' + ', '.join(scene.LIVE),
             '  objects: {"<name>": {"material", "geometry": {"shape", ...}, "modes"}}; materials: ' + ', '.join(sorted(mat.PRESETS)),
             '  shapes: ' + ', '.join(geo.SHAPES),
             '  timeline: [{"at": s, "interaction": <one below>, "target": <object>, ...action keys}]',
             '  interactions: ' + ', '.join(prender.INTERACTIONS),
             '  action keys: ' + ', '.join(scene.ACTION_KEYS),
             '  mechanisms that need no object (a source of their own): ' + '; '.join(
                 f'{k} ({(m.get("doc") or "").rstrip(".")}; starts from {m.get("defaults")})' for k, m in mech.catalog().items()),
             '  propagation: ' + ', '.join(scene.PROPAGATION_KEYS) + '; occluder: ' + ', '.join(scene.OCCLUDER_KEYS),
             '',
             'WAY 2 - "model" (synthesis voices: an excitation into a resonator, fired by events; sound_model):',
             '  model: {"seconds", "voices": [VOICE, ...]} (up to %d voices); voice keys: %s' % (sm.MAX_VOICES, ', '.join(sorted(sm.VOICE_KEYS))),
             *[f'  excite.kind "{k}": {rng(v)}' for k, v in sm.EXCITE.items()],
             *[f'  resonator.kind "{k}": {rng(v)}' for k, v in sm.RESONATOR.items()],
             *[f'  events.kind "{k}": {rng(v)}' for k, v in sm.EVENTS.items()],
             '  choices: ' + '; '.join(f'{k}: {" | ".join(v)}' for k, v in sm.CHOICES.items()),
             '  vary keys: ' + ', '.join(sorted(sm.VARY_KEYS)) + '; control (gain_db, pitch over time): curve | lfo | ou | env',
             '',
             'WAY 3 - "layers" (several sources on one timeline, up to %d): [{"name", "source": {ONE way}, ...}, ...]' % sfx_layers.MAX_LAYERS,
             '  a source is one of: ' + ' | '.join(sfx_layers.SOURCE_KEYS) + ' ("preset": another sfx preset by name, played whole; '
             'a "scene" or "model" source is a whole design of its own)',
             '  layer keys: ' + ', '.join(sorted(sfx_layers.LAYER_KEYS)),
             '  ' + '; '.join(f'{k} [{lo:g}..{hi:g}]' for k, (lo, hi) in sfx_layers.RANGES.items()),
             '  "alternatives": [source, ...] in place of "source": each hit picks one, so no two hits are one sample',
             '  "gain_curve": [[seconds from the layer start, dB], ...] rising from 0; "vary": {' + ', '.join(f'{k}: 0..{v[1]:g}' for k, v in sorted(sfx_layers.VARY_KEYS.items())) + '}',
             '  "fx": an fx_engine chain on this layer alone (see the fx guide for every effect); "reverse", "mute": true/false; "hp" below "lp"',
             '  build it like a sound designer: a sub for weight, a body for the event, a transient for the edge, a tail for the space, '
             'each in its own band so they do not mask each other',
             '',
             'WAY 4 - "spec" (plain synthesis layers): {"seconds", "layers": [{"kind": noise | glide | tone | click, "band" | "f0", "env": {"attack", "decay"}, "gain"}]}',
             'WAY 5 - "recorded": WAV files the person brings, each with its source and licence: {"files", "source", "licence", "loop"}',
             'WAY 6 - "trailer": a 4-part kit (sub, body, transient, tail) from CC0/CC-BY recordings that must be downloaded first '
             '(python scripts/trailer_fetch.py, with the person\'s yes): use it only when they are on disk',
             'LAST - "generator": a fixed built-in recipe, kept so old scores render: ' + ' | '.join(sorted(sfx.GENERATORS)) +
             '. Prefer a scene or a model: a recipe has no parameters of its own',
             '',
             '- "space": a space of its own baked into the hit (texture.space)',
             '- mix keys (how the part sits in the mix, not how it is made): ' + ', '.join(sorted(sfx.MIX_KEYS))]
    return lines


def _environment_fields():
    import environment
    return ['Two forms, one file:',
            '- layers form: {"layers": [LAYER, ...], "blending": {...}}',
            '  primitive: ' + ' | '.join(sorted(environment.PRIMITIVES)),
            '  layer keys: ' + ', '.join(sorted(environment.LAYER_KEYS)),
            '  window (any layer): start_s, end_s = when it sounds on the piece\'s own clock (seconds; leave out = the whole time), '
            f'fade_s = its rise and fall (default {environment.WINDOW_DEFAULT_FADE_S:g} s, equal power); end_s after start_s',
            '  "sfx_hits": one-shot effects at set times, {"primitive": "sfx_hits", "sfx": <default sfx preset>, "hits": '
            '[{' + ', '.join(sorted(environment.SFX_HIT_KEYS)) + '}, ...]}: at_s = seconds on the clock, sfx = an sfx preset '
            '(else the layer\'s), seconds = hit length (default 3), gain_db (default 0); every hit needs an sfx that exists',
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
    if kind in SINGERS:
        return SINGERS_STRICTNESS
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


# an arrangement of singers (vocal_arrangement/1) is not a preset kind: its guide lives with its check in vocalarr.py,
# and is found here by the same names so an AI asks for it the same way
SINGERS = ('singers', 'vocal_arrangement', 'vocal_arrangements')
SINGERS_STRICTNESS = ('an unknown key is an error', 'a number out of range is an error')


def guide(kind, preset=None, name=None):
    """The for_an_ai lines for a preset kind, as a list of strings: a designer kind (model, vocal, ...), any
    presets.KINDS kind (cultures, mix, ...), or "singers" (a vocal arrangement)."""
    import presets
    if kind in SINGERS:
        import vocalarr
        return vocalarr.guide()
    if kind not in STRICTNESS and kind not in presets.KINDS:
        raise ValueError(f'no guide for kind {kind!r} (have: {", ".join(sorted(set(STRICTNESS) | set(presets.KINDS) | {"singers"}))})')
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
    lines += [''] + NAMING + ([NAMING_INSIDE[kind]] if kind in NAMING_INSIDE else [])
    lines += ['', 'RULES:', f'- unknown keys: {unknown}', f'- out of range: {rng}'] + RULES_TAIL
    own = preset_schema.project_guide(FOLDER.get(kind, kind))
    if own:
        lines += ['', 'THIS PROJECT ADDS:', *own]
    if preset is not None:
        lines += ['', f'EXAMPLE: the JSON above is the shipped preset "{name}" (its own check accepts it). Change it, or apply it as it is.']
    return lines
