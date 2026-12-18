"""guides.py - the instructions an AI (or a person) gets with a JSON example of each preset kind.

Each guide is a list of text lines carried inside the example JSON as `for_an_ai`, exactly like the
instrument designer's `testbed.single_guide`: one copy of the JSON is a whole prompt. Every field list is
read from the engine's own tables (its key sets, its number table, its library), never typed twice, so a
guide cannot promise a field the check would refuse.

A guide stands alone: an outside AI (ChatGPT, Gemini, ...) has no copy of the app, so it never points at a repo
file, doc or tool. It lists the names this app really has (saved models, hybrids, sfx, GM names, SFZ libraries,
voices, styles, surfaces) and each parameter's range and default inline.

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

# an outside AI (ChatGPT, Gemini, ...) gets these lines with no repo, no files and no tools: every name it may use must
# be written out here, and its answer must paste straight into the JSON box
STANDALONE = [
    'FOR ANY AI (ChatGPT, Gemini, Claude or another): you do not have this app, its files or its presets, and you do not need '
    'them. Everything you may write is in these lines and in the example JSON that comes with them. A key, preset, library, '
    'file or plugin that is not named here does not exist for you: never use one, and never cite one.',
    'OUTPUT: reply with ONE JSON object and nothing else: plain JSON, no comments, no trailing commas, no "..." placeholders '
    '(one ```json code block is fine). Leave "for_an_ai" out of your answer. The person pastes it into the app\'s JSON box and '
    'presses Apply; the app checks it and lists every problem. When they paste problems back to you, fix those and send the whole '
    'JSON again.']
OPEN = ['GOAL: write one preset as JSON. The app checks it before it is saved, and a save is refused while the check finds a problem.']
RESEARCH = ['RESEARCH FIRST: use what is really known about the sound, place, room or effect (books, papers, measurements, maker '
            'specs, recordings you can name). Cite only what you know or read; never invent a source. Write "starting values, '
            'not measured" for any number you chose by ear.']
CHOOSE = ['CHOOSE, CREATIVELY: combine what is listed below (layers, voices, effects in a chain). When the sound you want has no '
          'listed way to make it, say so in your reply instead of inventing a key or a name.']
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
    'environment': '- ambience: each layer\'s "name" is the real sound source (species, surface, place, machine): it becomes the name of '
                   'that layer\'s exported track, so a mixer reads it as a track name',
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
    'sources': ['starting values, not measured: replace with the books, papers or measurements you used'],
    'notes': 'starting values, not measured'}


def _short(v, n=48):
    import json
    t = json.dumps(v, separators=(', ', ': '))
    return t if len(t) <= n else t[:n - 3] + '...'


def _param(name, v, choices=None):
    """One parameter as an outside AI needs it: its range, its choices or its default (never a bare name)."""
    if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return f'{name} [{v[1]:g}..{v[2]:g}] (default {v[0]:g})'
    if choices and name in choices:
        return f'{name}: ' + ' | '.join(choices[name]) + (f' (default {v})' if v is not None else '')
    if v is None:
        return f'{name} (optional, no default)'
    return f'{name} (default {_short(v)})'


def _names(folder, keep=None):
    """The preset names of a folder the app has here (the project's, the person's library and the shipped set)."""
    import presets
    try:
        d = presets.load(folder)
    except Exception:
        return []
    return sorted(n for n, p in d.items() if isinstance(p, dict) and not str(n).startswith('_') and (keep is None or keep(p)))


def gm_names():
    """Every General MIDI name the SoundFont bank plays (aliases included)."""
    try:
        import soundbank
        return list(soundbank.GM)
    except Exception:
        return []


def sfz_lines():
    """The SFZ libraries the app knows, each with its instruments, plus the engine behind them (A0) and the
    opcodes it does not play; [] when none."""
    try:
        import sfz_libs
        reg = sfz_libs.registry()
    except Exception:
        return []
    out = []
    for n, e in sorted(reg.items()):
        if not isinstance(e, dict) or e.get('type') != 'library':
            continue
        inst = sorted(k for k, v in (e.get('instruments') or {}).items() if isinstance(v, dict) and v.get('articulations'))
        if inst:
            out.append(f'    {n}: ' + ', '.join(inst))
    # The engine and the opcodes it skips: an AI law (no SFZ 1 vs 2, register the knob in BLOCK_KEYS,
    # a skipped opcode costs a <25% wrong timbre and a played one costs percentage points elsewhere).
    try:
        import sfz_py
        eng = sfz_py.info().get('engine') or 'python'
    except Exception:
        eng = 'python'
    try:
        import sfz_rs
        eng = 'rust (sfz_core)' if sfz_rs.available() else eng
    except Exception:
        pass
    out.append(f'  playing on {eng}; opcodes it skips are listed by scripts/sfz_libs.py opcodes <library> ')
    try:
        import sfz_libs as _sl
        skipped = sum(1 for r in _sl.OPCODE_STATUS if r['since'] != '-')
        out.append(f'  ({skipped} opcode families not played yet; see references/instruments-and-vocals/sfz-opcode-status.md)')
    except Exception:
        pass
    return out


def _no_files(text):
    """A description without the repo files it points at (an outside AI cannot open them)."""
    import re
    text = re.sub(r'\s*\([^()]*(?:\.json|\.py|\.md|references/|knowledgebase/)[^()]*\)', '', str(text))
    return re.sub(r'\s*(?:in|see) (?:references|knowledgebase)/\S+', '', text).strip()


def names_line(label, names, none='none here'):
    return f'- {label}: ' + (', '.join(names) if names else none)


def _instrument_fields():
    import json
    import sound_model as sm
    from instrument_engine import schema

    def rng(kind_tables, k, keys):
        d = kind_tables.get(k, {})
        return ', '.join(_param(name, d.get(name), sm.CHOICES) for name in sorted(keys)) or 'none'
    top = sorted(k for k in schema.TOP_V2 if k not in ('kind', 'type'))
    out = ['- the whole preset (top-level keys, nothing else): ' + ', '.join(top),
           '- REQUIRED: ' + ', '.join(schema.REQUIRED_V2) + ', and "character" (one sentence: what it is and how it sounds; a save is refused without it)',
           '- engine: "instrument/2"; kind: "instrument"; range: [lowest, highest] MIDI note numbers (60 = middle C)',
           '- sustain: true for an instrument that holds a note (bowed, blown, an organ), false for one that is struck or plucked and rings out',
           '- sources: a list of at least one non-empty line naming where the numbers come from (a book, a paper, a '
           'measurement). An empty list is refused. For guessed numbers write one line that says so: "starting values, not measured: ..."',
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
    from vocal_engine import expression as vexp
    d = data.defaults()
    schema = data._read('vocal.schema.json').get('properties') or {}
    ranges = d.get('ranges') or {}
    preset_schema.register_fields('vocals', [
        dict(path=k, type=(m.get('type') if isinstance(m, dict) else None) or 'number',
             range=list(ranges[k]) if isinstance(ranges.get(k), (list, tuple)) and len(ranges[k]) == 2 else None,
             default=d.get(k), unit=(m.get('unit') if isinstance(m, dict) else None),
             doc=(m.get('description') if isinstance(m, dict) else None) or '')
        for k, m in schema.items()])

    def rg(path):
        r = ranges.get(path)
        return f' [{r[0]:g}..{r[1]:g}]' if isinstance(r, (list, tuple)) and len(r) == 2 else ''
    try:
        expr = sorted(vexp.names())
    except Exception:
        expr = []
    vowels = sorted((d.get('tract') or {}).get('vowels') or {})
    cons = sorted(k for k in ((d.get('consonants') or {}).get('inventory') or {}) if not str(k).startswith('_'))
    out = ['- REQUIRED: name, "character" (one sentence, 20 characters or more, on what this voice is and how it sounds) and '
           '"sources" (a list with at least one line naming what it rests on: a book, a recording, a measurement, or '
           '"starting values, not measured: ...")',
           '- every other key is optional: what you leave out keeps the engine\'s default (shown below). A small preset that '
           'sets a few keys well is better than a long one.',
           '- top-level keys:']
    for k, meta in schema.items():
        desc = _no_files((meta.get('description') if isinstance(meta, dict) else None) or '')
        if k in vcfg.SECTIONS or k in ('style', 'expression', 'vowel'):
            continue
        dflt = f' (default {_short(d[k], 40)})' if k in d and not isinstance(d[k], dict) else ''
        typ = meta.get('type') if isinstance(meta, dict) else None
        lo, hi = (meta.get('minimum'), meta.get('maximum')) if isinstance(meta, dict) else (None, None)
        span = f' [{lo:g}..{hi:g}]' if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and not rg(k) else ''
        kind_ = {'array': 'list of numbers', 'integer': 'whole number'}.get(typ, typ or '')
        out.append(f'  {k}: {kind_}{"; " if kind_ and desc else ""}{desc}{rg(k)}{span}{dflt}'.rstrip())
    out += ['  style: one of ' + ', '.join(sorted(data.styles())) + ' (or a name you define in "styles")',
            '  expression: one of ' + (', '.join(expr) or 'none here'),
            '  vowel: one of ' + ', '.join(vowels) + ' ("m" is the closed-mouth hum)',
            '- sections: each an object; set only the keys you change. Each key is shown as key = default [range]:']
    for sec in vcfg.SECTIONS:
        v = d.get(sec)
        desc = _no_files(schema.get(sec, {}).get('description') or '') if isinstance(schema.get(sec), dict) else ''
        out.append(f'  {sec}: {desc}'.rstrip())
        if isinstance(v, dict):
            bits = []
            for k, x in v.items():
                if str(k).startswith('_'):
                    continue
                if isinstance(x, (dict, list)) and len(_short(x, 400)) > 60:
                    bits.append(f'{k} (object: keep the default)' if isinstance(x, dict) else f'{k} (list: keep the default)')
                else:
                    bits.append(f'{k} = {_short(x, 60)}{rg(sec + "." + k)}')
            out.append('    ' + '; '.join(bits))
    out += ['- consonants the engine can sing (a note\'s "consonant"): ' + ', '.join(cons),
            '- ignored keys (harmless, never read): ' + ', '.join(sorted(vcfg.IGNORED))]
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
        return ', '.join(_param(k, v, sm.CHOICES) for k, v in d.items()) or 'no parameters'
    lines = ['- character: one sentence (required); seconds: the hit length',
             '- DESIGN THE SOUND, do not pick one: every way below is a synthesis or physics engine you configure freely. '
             'Choose the way that matches how the sound is really made, and combine ways with "layers".',
             '',
             'WAY 1 - "scene" (physics: real materials, objects and what happens to them):',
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
             'WAY 2 - "model" (synthesis voices: an excitation into a resonator, fired by events):',
             '  model: {"seconds", "voices": [VOICE, ...]} (up to %d voices); voice keys: %s' % (sm.MAX_VOICES, ', '.join(sorted(sm.VOICE_KEYS))),
             *[f'  excite.kind "{k}": {rng(v)}' for k, v in sm.EXCITE.items()],
             *[f'  resonator.kind "{k}": {rng(v)}' for k, v in sm.RESONATOR.items()],
             *[f'  events.kind "{k}": {rng(v)}' for k, v in sm.EVENTS.items()],
             '  choices: ' + '; '.join(f'{k}: {" | ".join(v)}' for k, v in sm.CHOICES.items()),
             '  vary keys: ' + ', '.join(sorted(sm.VARY_KEYS)) + '; control (gain_db, pitch over time): curve | lfo | ou | env',
             '',
             'WAY 3 - "layers" (several sources on one timeline, up to %d): [{"name", "source": {ONE way}, ...}, ...]' % sfx_layers.MAX_LAYERS,
             '  a source is one of: ' + ' | '.join(sfx_layers.SOURCE_KEYS) + ' ("preset": another sfx preset by name, played whole, '
             'one of SFX PRESETS below; a "scene" or "model" source is a whole design of its own)',
             '  layer keys: ' + ', '.join(sorted(sfx_layers.LAYER_KEYS)),
             '  ' + '; '.join(f'{k} [{lo:g}..{hi:g}]' for k, (lo, hi) in sfx_layers.RANGES.items()),
             '  "alternatives": [source, ...] in place of "source": each hit picks one, so no two hits are one sample',
             '  "gain_curve": [[seconds from the layer start, dB], ...] rising from 0; "vary": {' + ', '.join(f'{k}: 0..{v[1]:g}' for k, v in sorted(sfx_layers.VARY_KEYS.items())) + '}',
             '  "fx": an effect chain on this layer alone, [{"type": <an effect from EFFECTS below>, "mix": 0..1, <its parameters>}, ...]; '
             '"reverse", "mute": true/false; "hp" below "lp"',
             '  build it like a sound designer: a sub for weight, a body for the event, a transient for the edge, a tail for the space, '
             'each in its own band so they do not mask each other',
             '',
             'WAY 4 - "spec" (plain synthesis layers): {"seconds", "layers": [{"kind": noise | glide | tone | click, "band" | "f0", "env": {"attack", "decay"}, "gain"}]}',
             'WAY 5 - "recorded": WAV files the person brings, each with its source and licence: {"files", "source", "licence", "loop"}; '
             'use it only with file paths the person gives you',
             'WAY 6 - "trailer": a 4-part kit (sub, body, transient, tail) from recordings the person must download first: use it only '
             'when they say the trailer kit is on their computer',
             'LAST - "generator": a fixed built-in recipe, kept so old scores render: ' + ' | '.join(sorted(sfx.GENERATORS)) +
             '. Prefer a scene or a model: a recipe has no parameters of its own',
             '',
             '- "space": a space of its own baked into the hit (texture.space)',
             '- mix keys (how the part sits in the mix, not how it is made): ' + ', '.join(sorted(sfx.MIX_KEYS)),
             '',
             names_line('SFX PRESETS (for a "preset" source)', _names('sfx')),
             '',
             'EFFECTS (type: parameter range unit (default)):',
             *fx_lines()]
    return lines


PROSE = {'measured_ir_option', 'provenance', 'name', 'character', 'summary', 'notes', 'note', 'about', 'description', 'why', 'sources', 'source', 'licence',
         'license', 'attribution', 'homepage', 'url', 'kind', 'type'}


def _seen(folder, items=None, group='primitive', depth=2):
    """Keys the shipped presets of a folder really carry, with the values they carry (a number's span, a word's choices):
    for an engine with no parameter table, the shapes an outside AI can copy. items picks the list to read (e.g.
    "layers"), grouped by its `group` key; None reads the top level."""
    import presets
    try:
        d = presets.load(folder, only=[presets.SKILL_PRESETS])
    except Exception:
        return []
    seen = {}

    import re
    path_like = re.compile(r'(?:presets|references|knowledgebase|scripts)/|\.(?:json|md|py)\b')

    def add(grp, path, v, lvl):
        if path_like.search(_short(v, 2000)):           # a repo path an outside AI cannot open
            return
        if isinstance(v, dict) and lvl < depth and v:
            for k, x in v.items():
                if not str(k).startswith('_') and k not in PROSE:
                    add(grp, f'{path}.{k}', x, lvl + 1)
            return
        slot = seen.setdefault(grp, {}).setdefault(path, [])
        slot.append(v)
    for _n, p in d.items():
        if not isinstance(p, dict):
            continue
        rows = p.get(items) if items else [p]
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict):
                g = str(r.get(group) or '') if items else ''
                for k, v in r.items():
                    if not str(k).startswith('_') and k != group and k not in PROSE:
                        add(g, k, v, 1)
    out = []
    for g in sorted(seen):
        bits = []
        for path, vals in sorted(seen[g].items()):
            nums = [x for x in vals if isinstance(x, (int, float)) and not isinstance(x, bool)]
            words = sorted({x for x in vals if isinstance(x, str)})
            if nums and len(nums) == len(vals):
                lo, hi = min(nums), max(nums)
                bits.append(f'{path} {lo:g}' + (f'..{hi:g}' if hi != lo else ''))
            elif words and len(words) == len(vals) or (words and not nums):
                bits.append(f'{path} ' + '|'.join(f'"{w}"' for w in words[:8]) + ('|...' if len(words) > 8 else ''))
            elif all(isinstance(x, bool) for x in vals):
                bits.append(f'{path} true|false')
            else:
                bits.append(f'{path} e.g. {_short(vals[0], 50)}')
        out.append((g, '; '.join(bits)))
    return out


def _environment_fields():
    import environment
    import inspect
    out = ['- write the layers form: {"name", "character", "layers": [LAYER, ...], "blending": {...}}',
           '  every LAYER: "name" (the real sound source), "primitive" (one below), its parameters, and any of the layer keys',
           '  primitive: ' + ' | '.join(sorted(environment.PRIMITIVES)),
           '  layer keys: ' + ', '.join(sorted(environment.LAYER_KEYS)),
           '  window (any layer): start_s, end_s = when it sounds on the piece\'s own clock (seconds; leave out = the whole time), '
           f'fade_s = its rise and fall (default {environment.WINDOW_DEFAULT_FADE_S:g} s, equal power); end_s after start_s',
           '  "sfx_hits": one-shot effects at set times, {"primitive": "sfx_hits", "sfx": <default sfx preset>, "hits": '
           '[{' + ', '.join(sorted(environment.SFX_HIT_KEYS)) + '}, ...]}: at_s = seconds on the clock, sfx = an sfx preset '
           '(else the layer\'s), seconds = hit length (default 3), gain_db (default 0); every hit needs a name from SFX PRESETS',
           '  blending keys: ' + ', '.join(sorted(environment.BLENDING_KEYS)),
           '- (a second form, "schema": "biome/1", needs its own long schema that is not included here: use the layers form)',
           '',
           'PRIMITIVE PARAMETERS (primitive: key (default); leave a key out to keep its default):']
    for prim, fn in sorted(environment.PRIMITIVES.items()):
        try:
            ps = [(k, v.default) for k, v in inspect.signature(fn).parameters.items()
                  if k not in ('sec', 'sr', 'rng', 'seconds') and v.default is not inspect.Parameter.empty]
        except (TypeError, ValueError):
            ps = []
        out.append(f'- {prim}: ' + (', '.join(f'{k} ({_short(v, 30)})' for k, v in ps) or 'only the layer keys'))
    out += ['', names_line('SFX PRESETS (for sfx_hits)', _names('sfx'))]
    return out


def _space_fields():
    from spatial_hrtf import room
    keys = getattr(room, 'SPACE_KEYS', None)
    if keys:
        preset_schema.register_fields('spaces', [dict(path=k, type='any', doc='read by the room engine')
                                                 for k in ('room',) + tuple(k for k in keys if k != 'room')])
    try:
        surf = sorted(room.material_table().get('surfaces') or {})
    except Exception:
        surf = []
    try:
        from room_engine import materials as phys
        built = sorted(phys.names())
    except Exception:
        built = []
    try:
        import rooms_physical as rp
        shapes = [f'{k} ({", ".join(f"{d} {rp.DIM[d][0]:g}..{rp.DIM[d][1]:g}" for d in v["keys"])}): {v.get("note", "")}'
                  for k, v in rp.SHAPES.items()]
    except Exception:
        shapes = []
    out = ['- REQUIRED: name, character (one sentence about the place, 20 characters or more), "room" {rt60: the decay in '
           'seconds, 0.05..30, ...} and "distance" {...}',
           '- the usual shape: "room" {rt60, pre_delay_ms, hf_decay 0..1, early_level 0..1}, "distance" {ref_m, falloff, '
           'air_damping, min_cutoff_hz, reverb_exponent, pre_delay_law {base_ms, per_m, max_ms}}, "binaural" {bed, spot}, and '
           '"reflections" {path_physics, ref_m, geometry {...}, late {...}}',
           '- a box geometry: width_m, depth_m, height_m (0.5..500 m), listener {x, y, z} in metres strictly inside it, materials '
           '{floor, ceiling, walls} each one of SURFACES, "material_set": "room_materials", absorbers [{surface (one of SURFACES), '
           'area_m2 >= 0}], max_order 1..3, max_taps, min_level_db',
           '- SURFACES: ' + (', '.join(surf) or 'none here'),
           '- a physical room: a geometry with "engine": "physical" and a "shape" (the listener at least 5 cm inside every face). '
           'Its materials may also name BUILT SURFACES, and it may set faces by name (floor, ceiling, walls, front, back, left, '
           'right, default)',
           '- SHAPES: ' + ('; '.join(shapes) or 'box'),
           '- BUILT SURFACES (physical rooms only): ' + (', '.join(built) or 'none here'),
           '- other top-level keys the engine reads: ' + (', '.join(k for k in keys if k not in ('name', 'character'))
                                                          if keys else 'none'),
           '- a measured hall response needs an IR file on the person\'s computer: leave it out unless they give you one',
           'KEYS AND VALUES AS THE APP\'S OWN ROOMS USE THEM (a span is what was used, not a limit):']
    out += ['- ' + _no_files(line) for _g, line in _seen('spaces', depth=4)]
    return out


HOSTED_FX = ('clap', 'vst3', 'external')     # these load a plugin file or a download: an outside AI cannot know one


def fx_lines(detail=False, mark=()):
    """Every effect of the fx engine with its parameters (range, choices, default, unit), read from its library. detail adds
    what the effect and each parameter do. A type in `mark` gets a * (the rack's own types)."""
    import fx_engine
    lib = fx_engine.spec.library()['effects']
    out = []
    for t in sorted(lib):
        if t in HOSTED_FX:
            continue
        e = lib[t] or {}
        bits = []
        for k, v in (e.get('params') or {}).items():
            if not isinstance(v, dict):
                continue
            unit = f' {v["unit"]}' if v.get('unit') else ''
            if v.get('choices'):
                b = f'{k} ' + '|'.join(map(str, v['choices'])) + (f' (default {v["default"]})' if v.get('default') is not None else '')
            elif v.get('min') is not None and v.get('max') is not None:
                b = f'{k} {v["min"]:g}..{v["max"]:g}{unit}' + (f' (default {_short(v.get("default"), 24)})' if v.get('default') is not None else ' (optional)')
            else:
                b = f'{k} ({v.get("type") or "value"}' + (f', default {_short(v.get("default"), 24)}' if v.get('default') not in (None, {}, []) else ', optional') + ')'
            if detail and v.get('text'):
                b += f': {v["text"]}'
            bits.append(b)
        head = f'- {t}{" *" if t in mark else ""}'
        if detail and e.get('character'):
            head += f' ({str(e["character"]).split(". ")[0].rstrip(".")})'
        out.append(head + ': ' + ('; '.join(bits) or 'no parameters'))
    out.append('- ' + ', '.join(HOSTED_FX) + ': host a plugin file on the person\'s computer; use one only with the exact plugin '
               'id or file path they give you')
    return out


def _fx_fields():
    import fx_engine
    fx_engine.spec.register_fields()
    return ['- name: lower_snake_case; character: one sentence (required)',
            '- chain: a list of effects run in order, each {"type": <one effect below>, "mix": 0..1 (dry/wet, default 1), '
            '<its parameters>}; leave a parameter out to use its default',
            '',
            'EFFECTS (type: parameter range unit (default): what it does):',
            *fx_lines(detail=True)]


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
    seen = _seen(FOLDER.get(kind, kind), depth=3)
    if seen:
        out += ['KEYS AND VALUES AS THE APP\'S OWN PRESETS OF THIS KIND USE THEM (a span is what was used, not a limit):']
        out += ['- ' + _no_files(line) for _g, line in seen]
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
    lines = list(STANDALONE) + ['']
    if kind in ('model', 'hybrid'):                               # one instrument guide, the same one its template carries
        import testbed
        lines += testbed.single_guide(kind).splitlines()
    else:
        lines += OPEN + [''] + RESEARCH + [''] + CHOOSE + ['', 'WRITE (every accepted field):']
        try:
            lines += FIELDS[kind]() if kind in FIELDS else _generic_fields(kind)
        except Exception as e:                   # the engine could not be read here: say so, never guess
            lines.append(f'- (the field list could not be read from the engine: {e})')
    lines += [''] + NAMING + ([NAMING_INSIDE[kind]] if kind in NAMING_INSIDE else [])
    lines += ['', 'RULES:', f'- unknown keys: {unknown}', f'- out of range: {rng}'] + RULES_TAIL
    own = preset_schema.project_guide(FOLDER.get(kind, kind))
    if own:
        lines += ['', 'THIS PROJECT ADDS:', *own]
    if preset is not None:
        lines += ['', f'EXAMPLE: the JSON these lines come with is "{name}", a preset the app\'s own check accepts. Copy its shape: '
                  'change it, or keep it as it is.']
    return lines
