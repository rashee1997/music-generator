# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""presets.py - every tunable value of the skill, read from preset files. Nothing musical is hard-coded in the scripts.

Layers (later wins, merged key by key, so a project only writes what it changes):
  1. the skill's presets:    references/data/presets/<kind>/*.json
  2. the user's library:     ~/.config/music-generator/presets/<kind>/*.json   (MUSICGEN_USER_PRESETS moves it;
                             presets saved once and read by every project; it never overrides a shipped name)
  3. each project's presets: <project>/presets/<kind>/*.json   (added with use_project)

Kinds (each file is one named preset; the file's "name" or its filename is the key):
  cultures     scales, bpm, meter, pattern, roles, avoid_scales, avoid_instruments, soul, note
  styles       roles_add, note, sources
  soul         feel, breath_beats, groove, call_response, ornament, cadence, tempo, avoid_instruments
  mix          lead_band_hz, carve_db, max_boost_db, active_db, lead_db_margin, inst_eq, seating, level_by_role
  instruments  any instrument: gm (the General MIDI name it plays with), expression, vibrato, sustained, bowed, plucked
  sfx          one-hit effect: character, model (voices; sound_model.py) or generator + params or spec, seconds, sources
  gate         piece type for the quality gate: character, extends, flags, detect, rows {row: mode/reason/params}
  chem         the inferred-chemistry gate presets (read from gate/chem/, not chem/)

    python3 scripts/presets.py list                      # every preset, its origin (shipped / library / project) and file
    python3 scripts/presets.py to-project fx warm_tape --project <project>   # copy a library preset into the project
    python3 scripts/presets.py to-library fx warm_tape --project <project>   # copy a project preset into the library
    python3 scripts/presets.py show cultures tamil       # the merged values
    python3 scripts/presets.py validate                  # check the required keys
    python3 scripts/presets.py scaffold cultures mine --project <project>   # a template with every key, documented
    python3 scripts/presets.py ingest my_style.json --project <project>     # copy a preset in by its "kind" key
"""
import argparse
import copy
import datetime
import shutil
import glob
import json
import os
import sys

import deep_merge

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_PRESETS = os.path.abspath(os.path.join(HERE, '..', 'references', 'data', 'presets'))
KIND_DIRS = {'chem': os.path.join('gate', 'chem')}   # the chem presets are gate presets: presets/gate/chem/
PROJECT_ROOTS = []                       # the latest project added wins, over the library and the skill


def user_dir():
    """The user's preset library: presets saved once and read by every project, between the shipped ones and a
    project's own. MUSICGEN_USER_PRESETS moves it (the same style as MUSICGEN_PLUGIN_STATE in plugin_host.py)."""
    return os.path.abspath(os.environ.get('MUSICGEN_USER_PRESETS') or
                           os.path.join(os.path.expanduser('~'), '.config', 'music-generator', 'presets'))


def roots():
    """Every presets root in merge order: shipped, the user's library (when it exists), then the projects."""
    lib = user_dir()
    return [SKILL_PRESETS] + ([lib] if os.path.isdir(lib) and lib not in PROJECT_ROOTS else []) + PROJECT_ROOTS


def origin(path, pdir=None):
    """Where a preset file comes from: 'library' (the user's library), 'project' (inside `pdir`, or any project when
    `pdir` is not given) or 'shipped'."""
    a = os.path.abspath(str(path or ''))
    if a.startswith(user_dir() + os.sep):
        return 'library'
    if a.startswith(SKILL_PRESETS + os.sep):
        return 'shipped'
    if pdir is None or a.startswith(os.path.abspath(pdir) + os.sep):
        return 'project'
    return 'shipped'

KINDS = {
    'cultures': dict(required=['scales', 'bpm', 'meter', 'roles']),
    'styles': dict(required=['roles_add']),
    'soul': dict(required=['feel', 'breath_beats', 'tempo']),
    'mix': dict(required=['carve_db', 'max_boost_db']),
    'instruments': dict(required=[]),
    'vocals': dict(required=[]),
    'voice': dict(required=['character', 'use', 'chain', 'target']),   # how a recorded voice is treated and judged (scripts/voice_engine)
    'environments': dict(required=[]),
    'spaces': dict(required=['room', 'distance']),
    'materials': dict(required=['bands_hz', 'surfaces']),   # surface absorption library a space's geometry names
    'calls': dict(required=['character', 'elements']),   # one animal's call or song as data (scripts/env_engine/calls.py)
    'sfx': dict(required=['character']),       # a one-hit effect; ambience (rain, wind, ...) is an environments preset
    'gate': dict(required=['character']),      # a piece type for the quality gate (scripts/gate_profiles.py)
    'outputs': dict(required=[]),              # one deliverable format: channels, order, file, ceiling (scripts/render_targets.py)
    'layouts': dict(required=['channels', 'speakers']),   # where the loudspeakers of a multichannel format sit
    'sfzlib': dict(required=['character', 'licence', 'type']),   # a downloadable SFZ library or engine (scripts/sfz_libs.py)
    'performance': dict(required=['character']),   # what a bank or a model does beyond one note per key (scripts/bank_performance.py)
    'video': dict(required=['character', 'probe', 'direction_map', 'staging', 'mix_preset', 'mix', 'master', 'mux']),   # scoring to picture (scripts/video_score.py)
    'film': dict(required=['character']),      # one concern of film scoring: analysis, mapping, hits, dialogue, delivery
    'ear': dict(required=['character', 'rate_hz', 'channels']),     # parameters of the peripheral auditory model (scripts/ear_model)
    'humanize': dict(required=['character']),      # one groove pocket: per-instrument timing and velocity offsets (scripts/humanize_engine/pocket.py)
    'intent': dict(required=['character']),    # the vocabulary a brief is resolved in: emotions, registers, scenes, tensions, synonyms
    'fx': dict(required=['character']),        # the effect library and the named effect chains (scripts/fx_engine)
    'mic_models': dict(required=['character', 'bands']),   # a real microphone's polar pattern per band (scripts/mix_engine/mic_rig.py)
    'mic_rigs': dict(required=['character', 'stage', 'mics']),   # the microphones over a scoring stage, in metres (scripts/mix_engine/mic_rig.py)
    'mics': dict(required=['character', 'mics']),         # a named microphone setup for a modelled instrument (scripts/instrument_engine/mic_array.py)
    'hybrids': dict(required=['character', 'layers']),   # an instrument of model and SoundFont layers heard as one (scripts/hybrid.py)
    'chem': dict(required=['character']),      # the inferred-neurochemistry model, its mood targets and its genre families (scripts/chem_model)
}


def _deep_merge(base, over):
    """Kept as the public name; the rule itself lives in deep_merge.py."""
    return deep_merge.merge(base, over)


def add_project(project_dir):
    root = os.path.abspath(os.path.join(project_dir, 'presets'))
    if root not in PROJECT_ROOTS:
        PROJECT_ROOTS.append(root)
    return root


def reset_projects():
    """Forget every project added so far: one piece must not inherit another project's presets."""
    PROJECT_ROOTS[:] = []


def _files(kind, only=None):
    """(name, path, root) for every preset file of a kind, skill first, then the library, then projects."""
    out = []
    for root in (only if only is not None else roots()):
        d = os.path.join(root, KIND_DIRS.get(kind, kind))
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.endswith('.json'):
                    out.append((os.path.splitext(fn)[0], os.path.join(d, fn), root))
    return out


def signature(kind):
    """(path, mtime, size) of every file `load(kind)` would read: a cache key that follows an edited preset.

    A module that reads one kind over and over (the room's material library, once per `taps()` call) keys its cache
    on this, so editing a preset invalidates it and switching projects changes it, without re-parsing the JSONs.
    """
    out = []
    for _name, path, _root in _files(kind):
        try:
            st = os.stat(path)
            out.append((path, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((path, 0, 0))
    return tuple(out)


def load(kind, only=None):
    """All presets of a kind, merged across the layers. Returns {name: dict}; the source of each is in '_source'.
    `only`: read just these roots (is_shipped reads the skill's alone)."""
    out = {}
    for fname, path, root in _files(kind, only):
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        name = data.get('name', fname)
        merged = _deep_merge(out.get(name, {}), {k: v for k, v in data.items() if k != 'name'})
        merged['_source'] = path
        out[name] = merged
    return out


def is_shipped(kind, name):
    """Is `name` a shipped preset of this kind? A library or a UI save never takes a shipped name."""
    return _norm(name) in load(kind, only=[SKILL_PRESETS])


def _backup(path):
    """Copy a file about to be replaced into <its root>/.backups/<time>/... and return the copy's path."""
    if not os.path.exists(path):
        return None
    kind_dir = os.path.dirname(path)
    root = os.path.dirname(kind_dir)
    dst = os.path.join(root, '.backups', datetime.datetime.now().strftime('%Y%m%d-%H%M%S'),
                       os.path.basename(kind_dir), os.path.basename(path))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(path, dst)
    return dst


def copy_preset(kind, name, to, project_dir, force=False):
    """Copy one preset's own file between the user's library and a project. `to`: 'project' (a render then needs
    nothing outside the project folder and the skill) or 'library' (every project can play it).
    Returns (written path, backup path or None)."""
    if kind not in KINDS:
        raise ValueError(f'no preset kind {kind!r}: one of {sorted(KINDS)}')
    if to not in ('project', 'library'):
        raise ValueError('to: "project" or "library"')
    proj = os.path.abspath(os.path.join(project_dir, 'presets'))
    src_root, dst_root = (user_dir(), proj) if to == 'project' else (proj, user_dir())
    if to == 'library' and is_shipped(kind, name):
        raise ValueError(f'"{name}" is a shipped {kind} preset: the library never overrides a shipped name; copy it under a new name')
    hits = [p for n, p, _r in _files(kind, only=[src_root]) if _norm(n) == _norm(name)]
    if not hits:
        where = 'the library' if to == 'project' else 'the project'
        raise KeyError(f'no {kind} preset "{name}" in {where} ({os.path.join(src_root, KIND_DIRS.get(kind, kind))})')
    dst = os.path.join(dst_root, KIND_DIRS.get(kind, kind), os.path.basename(hits[-1]))
    if os.path.exists(dst) and not force:
        raise FileExistsError(f'{dst} exists: add --force to replace it (the old file is backed up)')
    bak = _backup(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(hits[-1], dst)
    return dst, bak


def get(kind, name):
    presets = load(kind)
    if name not in presets:
        raise KeyError(f'no {kind} preset "{name}". Known: {sorted(presets)}. Add one with: presets.py scaffold {kind} {name}')
    return presets[name]


def mix():
    """The one mix preset (the 'default' of the mix kind, with any project overrides merged in)."""
    return get('mix', 'default')


STRICT = False        # project mode: a name must match a preset exactly, no substring guessing


def _norm(name):
    return str(name).lower().strip().replace(' ', '_').replace('-', '_')


def exact(kind, name):
    """The preset called exactly `name` (file stem or "name" key), or None. Never guesses."""
    return load(kind).get(_norm(name))


def _find(kind, name):
    hit = exact(kind, name)
    if hit is not None or STRICT:
        return hit
    name_clean = _norm(name)
    for k, v in load(kind).items():
        if k in name_clean or name_clean in k:
            return v
    return None


def find_instrument(name):
    """The instrument preset for a track's `instrument`, which may be `synth:<preset>`: a modelled instrument's
    preset is `presets/instruments/<preset>.json`, so the prefix is stripped here and every reader (the mixer's
    placement, the gate's staging and masking rows, preflight, the realism report) finds the same file. In project
    mode `_find` guesses nothing, so without this a `synth:` part mixed as a plain pan with no preset of its own."""
    s = str(name)
    if s.lower().startswith('hybrid:'):               # a hybrid is its own preset kind, but readers ask for it as an instrument
        return exact('hybrids', s.split(':', 1)[1])
    if s.lower().startswith(('synth:', 'audio:', 'voice:')):     # audio:<preset> is a recorded file declared by its preset (audio_clip.py)
        s = s.split(':', 1)[1]
    return _find('instruments', s)


def find_voice(name):
    """The voice preset called exactly `name` (scripts/voice_engine/preset.py), or None."""
    return exact('voice', name)


def find_vocal(name):
    return _find('vocals', name)


def find_environment(name):
    return _find('environments', name)


def find_sfx(name):
    """The one-hit effect preset called exactly `name` (project first, shipped default as fallback), or None."""
    return exact('sfx', name)


def find_space(name):
    """The space preset called exactly `name` (project first, shipped as fallback), or None."""
    return exact('spaces', name)


def preset_problems(kind, name, p):
    """The problems of one preset of a kind (its merged values, as load() returns them): missing required keys and the
    kind's own check. validate() runs it on every preset; the mixer's preset editor runs it on the one being edited."""
    spec = KINDS[kind]
    out = []
    for key in spec['required']:
        if key not in p:
            out.append(f'{kind}/{name}: missing "{key}" ({p.get("_source")})')
    if kind == 'vocals':                      # numbers out of range, unknown style / register / expression / vowel
        from vocal_engine import config as vcfg
        out += [f'vocals/{name}: {w} ({p.get("_source")})' for w in vcfg.validate(p)]
    if kind == 'voice':                       # chain, loudness target, ducking and check limits, each with a source
        from voice_engine import preset as voice_preset
        out += [f'voice/{name}: {w} ({p.get("_source")})' for w in voice_preset.problems(p)]
    if kind == 'mics':                        # a named mic array: positions, capsules, the room level
        from instrument_engine import mic_array
        out += [f'mics/{name}: {w} ({p.get("_source")})' for w in mic_array.problems(p)]
    if kind == 'hybrids':                     # layers: a model and a SoundFont program, in range, each with a reason
        import hybrid
        out += [f'hybrids/{name}: {w} ({p.get("_source")})' for w in hybrid.problems(p)]
    if kind == 'instruments':                 # which SoundFont plays it, and where in a non-GM bank
        out += [f'instruments/{name}: {w} ({p.get("_source")})' for w in soundfont_problems(p)]
        import audio_clip                     # a recorded part (audio:<preset>): its file, source and licence
        out += [f'instruments/{name}: {w} ({p.get("_source")})' for w in audio_clip.problems(p)]
    if kind == 'sfx':                         # how it is made (recorded, scene, model, spec, generator) and its keys
        import sfx
        out += [f'sfx/{name}: {w} ({p.get("_source")})' for w in sfx.preset_problems(p)]
    if kind == 'mix':                         # unknown key, bad range, malformed EQ band, unknown profile
        import mix_schema
        out += [f'mix/{name}: {w} ({p.get("_source")})' for w in mix_schema.validate(p)]
    if kind == 'humanize':                    # a groove pocket: unknown limb, bad offset, bad tempo power
        out += [f'humanize/{name}: {w} ({p.get("_source")})' for w in humanize_problems(p)]
    if kind == 'performance':                 # round robin / release / legato / mics: unknown key, bad range, unknown role
        import bank_performance
        out += [f'performance/{name}: {w} ({p.get("_source")})' for w in bank_performance.problems(p)]
    if kind == 'fx':                          # the library is self-consistent; a chain names real effects and in-range values
        import fx_engine
        if name == 'effects':
            out += [f'fx/effects: {w}' for w in fx_engine.library_problems()]
        elif 'chain' in p and p.get('relative'):   # a recipe: fractions of a span, placed in 0..10 s to check it
            out += [f'fx/{name}: {w} ({p.get("_source")})' for w in fx_engine.problems([{'chain': name, 'start_s': 0.0, 'end_s': 10.0}])]
            if not p.get('intent') or not p.get('provenance'):
                out.append(f'fx/{name}: a recipe needs "intent" (a list) and "provenance" ({p.get("_source")})')
        elif 'chain' in p:
            out += [f'fx/{name}: {w} ({p.get("_source")})' for w in fx_engine.problems(name)]   # by name: a chain inside a chain is refused
        else:
            out.append(f'fx/{name}: a chain preset needs a "chain" list ({p.get("_source")})')
    return out


def validate():
    """Missing required keys, for every preset of every kind. Returns a list of problems (empty = good)."""
    problems = []
    for kind, spec in KINDS.items():
        for name, p in load(kind).items():
            problems += preset_problems(kind, name, p)
        if kind == 'outputs':                         # a target names a real layout, renderer, ceiling; files are unique
            import render_targets
            problems += [f'outputs: {w}' for w in render_targets.manifest_problems()]
    try:                                              # the chem presets: kinetics, mood targets, genre families
        import chem_model.config as chem_config
        problems += [f'chem: {w}' for w in chem_config.problems()]
    except Exception as exc:                           # a missing preset is reported, never silently skipped
        problems.append(f'chem: the presets could not be validated ({type(exc).__name__}: {exc})')
    return problems


HUMANIZE_LIMBS = ('kick', 'snare', 'clap', 'hat', 'ride', 'crash', 'stick', 'tom_low', 'tom_mid', 'tom_high')


def humanize_problems(p):
    """Problems with a groove pocket: unknown limb, out-of-range offset or level, bad tempo power."""
    out = []
    if 'families' in p:                       # the ensemble asynchrony preset, not a pocket
        families = p.get('families')
        if not isinstance(families, dict) or not families:
            return ['"families" must be a non-empty object']
        for fam, weight in families.items():
            try:
                val = float(weight)
            except (TypeError, ValueError):
                out.append(f'families.{fam}: not a number')
                continue
            if not -1.0 <= val <= 1.0:
                out.append(f'families.{fam}: {val} outside -1..1')
        return out
    if not isinstance(p.get('instruments'), dict) or not p.get('instruments'):
        return ['missing "instruments" (the per-limb table)']
    for limb, spec in p['instruments'].items():
        if limb not in HUMANIZE_LIMBS:
            out.append(f'unknown limb "{limb}" (known: {", ".join(HUMANIZE_LIMBS)})')
            continue
        if not isinstance(spec, dict):
            out.append(f'{limb}: expected an object with ms and vel')
            continue
        unknown = sorted(set(spec) - {'ms', 'vel'})
        if unknown:
            out.append(f'{limb}: unknown key(s) {", ".join(unknown)}')
        for key, lo, hi in (('ms', -60.0, 60.0), ('vel', -20.0, 20.0)):
            if key in spec:
                try:
                    val = float(spec[key])
                except (TypeError, ValueError):
                    out.append(f'{limb}.{key}: not a number')
                    continue
                if not lo <= val <= hi:
                    out.append(f'{limb}.{key}: {val} outside {lo}..{hi}')
    if 'tempo_power' in p:
        try:
            tp = float(p['tempo_power'])
        except (TypeError, ValueError):
            out.append('tempo_power: not a number')
        else:
            if not 0.0 <= tp <= 1.0:
                out.append(f'tempo_power: {tp} outside 0..1')
    return out


def soundfont_problems(p):
    """Problems with an instrument preset's optional `soundfont` and `program_map` (assets/soundfonts/MANIFEST.json).
    `soundfont` names a bank of the manifest; `program_map` is {bank key: {"bank": int, "program": int[, "drums": bool]}}
    for banks whose preset order is not General MIDI. Neither key is required: a preset without them plays the default bank."""
    out = []
    if 'soundfont' not in p and 'program_map' not in p:
        return out
    import soundbank
    known = soundbank.catalog()
    if 'soundfont' in p and p['soundfont'] not in known:
        out.append(f'soundfont "{p["soundfont"]}" is not a bank of assets/soundfonts/MANIFEST.json ({", ".join(known)})')
    pm = p.get('program_map')
    if pm is not None and not isinstance(pm, dict):
        out.append('program_map must be an object {bank key: {"bank": n, "program": n}}')
    for key, e in (pm or {}).items() if isinstance(pm, dict) else []:
        if key not in known:
            out.append(f'program_map names "{key}", which is not a bank of the manifest ({", ".join(known)})')
        if not (isinstance(e, dict) and all(isinstance(e.get(k), int) and not isinstance(e.get(k), bool) for k in ('bank', 'program'))):
            out.append(f'program_map.{key} needs integer "bank" and "program"')
        elif not (0 <= e['bank'] <= 16383 and 0 <= e['program'] <= 127):
            out.append(f'program_map.{key}: bank must be 0..16383 and program 0..127')
    return out


def scaffold(kind, name, project_dir, from_name=None, full=False):
    """Write a template preset with every key of the kind, so the user can see and change each value."""
    if not name:
        if kind != 'mix':
            raise SystemExit(f'scaffold {kind} needs a name: presets.py scaffold {kind} <name> --project <dir>')
        name = 'default'              # a project's own mix preset is its override of the default one
    templates = {
        'cultures': dict(name=name, note='what the music is and does', scales=['major'], bpm=[90, 120], meter=4,
                         pattern=None, roles=dict(lead=['flute'], pluck=['piano'], pad=['slow_strings'], bass=['cello'],
                                                  lift=['violin'], chorus=['choir_aahs']),
                         avoid_scales=[], avoid_instruments=[], soul=dict(feel=['a feeling in words'])),
        'styles': dict(name=name, note='what the production sounds like', roles_add=dict(pad=['slow_strings']), sources=[]),
        'soul': dict(name=name, feel=['a feeling in words'], breath_beats=0.5, groove=None, call_response=False,
                     ornament=True, cadence=True, tempo=[80, 120], avoid_instruments=[]),
        'mix': dict(name=name, character='ONE SENTENCE: what this music is (genre, mood, density) and why the mix below suits it', lead_band_hz=2000, carve_db=-4.0, max_boost_db=12.0, active_db=-55.0,
                    lead_db_margin=3.0, inst_eq={}, seating={}, level_by_role={},
                    note='write only what this piece changes: a key left out is the shipped default (references/data/mix_defaults.json), so nothing has to be restated. '
                         '`presets.py scaffold mix --full` writes every section and role chain out as a starting point.',
                    # The strategy blocks (gain_staging, dynamics, spectral, space, sidechain, automation, mastering,
                    # immersive, sympathetic_resonance) are deliberately NOT restated here: `scaffold --full` copies the
                    # shipped values out of references/data/mix_defaults.json. This template used to freeze its own copy,
                    # and the copy drifted: it still wrote `gain_staging.strategy: legacy` (one reference loudness for
                    # every part, no crest guard) and `spectral.max_auto_cut_db: 0.0` (the carve cap silently off) long
                    # after the defaults had been fixed, so a piece scaffolded with --full had its written dynamics
                    # flattened and its beds carved without a limit. A template that duplicates a default can only
                    # disagree with it, so it no longer does.
                    ),
        # "gm" is the General MIDI sound the instrument is built on (see soundbank.py --list); the rest is the staging
        # the SoundFont renderer's performance features: what a played part gets beyond one sample per key. The shipped
        # defaults are references/data/presets/performance/performance.json; a project writes only what its own parts need.
        'performance': dict(name=name,
                      character='ONE SENTENCE: what this piece needs from the bank and why (a repeated line that needs '
                                'round robin, a sustaining part that needs key-off samples, a section recorded with two mics)',
                      note='write only what this piece changes, block by block (round_robin, release, legato, mics): a key '
                           'left out is the shipped default of references/data/presets/performance/performance.json'),
        'instruments': dict(name=name, description='what it is and how it is played', gm='acoustic_guitar',
                            role='melody', humanize=dict(preset='natural', timing_ms=6.0, drift_ms=6.0, vel_sigma=4.0),
                            spatial=dict(azimuth=0.0, distance=1.5),   # overwritten below with a free spot
                            eq=[dict(type='hp', f=120.0), dict(type='lp', f=11000.0)], gain_db=-2.0, reverb=0.25,
                            # articulation: how this instrument joins notes (bowed overlaps, wind leaves a breath,
                            # plucked does not overlap); mechanics_class: which table row of the mix preset's
                            # `render.mechanics` supplies the key/bow/breath noise
                            articulation=dict(overlap_ms=30.0, gate=1.0, release_ms=180.0), mechanics_class='keys'),
        # Every key is optional (defaults: references/data/vocal-engine-data/defaults.json; all ranges in its "ranges"). The old flat keys
        # (voices, attack/release in seconds, vib_*, breath, formants, bandwidths, style) still work next to the sections.
        # expression: gentle reflective melancholic hopeful ethereal cinematic devotional powerful intimate mysterious
        # style: tuvan_kargyraa tuvan_sygyt bulgarian_chant nordic_kulning qawwali_devotional gregorian_monastic ...
        'vocals': dict(name=name, character='ONE SENTENCE: who sings, how, and why this voice for this piece',
                       description='the voice and its character', synthesis='formant', vowel='a', hum=False,
                       expression='gentle', expression_intensity=1.0,
                       formants=[800, 1150, 2900], bandwidths=[80.0, 90.0, 120.0],
                       source=dict(register='modal', breathiness=0.03),
                       humming=dict(brightness=0.5, antiformant_hz=1000.0, oral_coupling=0.25, airflow=0.02),
                       vibrato=dict(depth_cents=14.0, rate_hz=5.0, delay_s=0.4),
                       articulation=dict(mode='legato', attack_ms=300.0, release_ms=400.0),
                       performance=dict(portamento_ms=90.0, pitch_stability=1.0),
                       breathing=dict(capacity_s=7.0, inhale_gain=0.5),
                       ensemble=dict(voices=3, cohesion=0.4, pitch_spread_cents=12.0, timing_spread_ms=22.0, pan_width=0.45, diversity=1.0),
                       spatial=dict(azimuth=0.0, distance=1.5)),
        # a place = at least one BED (steady, wide, nothing recognisable) + SPOTS (events with a position). Run
        # `python environment.py --primitives` for every primitive and its parameters. atmosphere switches distance
        # filtering to ISO 9613-1. per layer: kind, gain_db, gain_curve [[s, dB], ...], decorrelate (0-1 width), spatial
        'calls': dict(name=name, character='ONE SENTENCE: the animal, the call and where its numbers come from',
                      # every element is one sound: a pitch contour [[position 0..1, Hz], ...], a length, a source quality
                      elements=dict(
                          rise=dict(f0_hz=[[0.0, 600.0], [1.0, 900.0]], ms=[250.0, 350.0], harmonics=6, rolloff=1.2,
                                    noise=0.0, subharmonic=0.0, biphonation=0.0, vibrato_hz=0.0, vibrato_cents=30.0,
                                    attack=0.15, release=0.3, level_db=0.0),
                          rattle=dict(f0_hz=700.0, ms=[400.0, 600.0], harmonics=8, pulse_hz=25.0, pulse_duty=0.5)),
                      sequence=['rise', ['rattle', 1, 2]], gap_ms=[60.0, 140.0], bouts_per_min=4.0, individuals=1,
                      individual_spread=0.06, tract_cm=0.0, formants_hz=[], formant_q=6.0, formant_mix=0.7,
                      temp_ref_c=20.0, rate_per_c=0.0,
                      sources=['the recording or paper each number was read from; write ESTIMATE where none was found']),
        'environments': dict(name=name, character='ONE SENTENCE: the place, the time, and why these layers make it',
                             description='the place and what is audible in it',
                             atmosphere=dict(temp_c=20.0, rh=50.0), layers=[
            dict(name='air_bed', primitive='noise_bed', kind='bed', color='pink', low_hz=100.0, high_hz=2400.0,
                 gain_db=-22.0, decorrelate=0.8),
            dict(name='call_1', primitive='fm_chirp_cluster', kind='spot', f0_low=2000.0, f0_high=3200.0, event_rate=0.25,
                 gain_db=-18.0, trajectory=dict(start_azimuth=-60.0, end_azimuth=50.0, start_distance=7.0, end_distance=6.0))]),
        # a one-hit effect: either "generator" (a built-in code recipe, `sfx.py list`) with "params", or a "spec" of
        # layers (kinds noise, glide, tone, click; see sfx.py). "sources" names the research sections it rests on.
        # "model": voices of excitation -> resonator -> events (python scripts/sound_model.py laws). Any one-hit sound is data.
        'sfx': dict(name=name, character='ONE SENTENCE: what the sound is, what makes it that sound, and where it is heard',
                    seconds=1.0, sources=[], role='fx', gain_db=-8.0, reverb=0.15,
                    spatial=dict(azimuth=0.0, distance=2.0),      # where it sits and how far: the mixer applies these like an instrument's
                    model=dict(seconds=1.0, voices=[dict(name='body',
                        excite=dict(kind='impact', tau=0.003),
                        resonator=dict(kind='modal', law='bar', f1=400.0, n=6, t60=0.4),
                        events=dict(kind='single', at=0.0), gain_db=0.0)])),
        # a piece type for the quality gate: which rows are applied, relaxed (with new numbers) or skipped, each with a reason.
        # `python scripts/gate_profiles.py rows` lists every row and its parameter limits. "extends" inherits; "detect" infers the type.
        # a surface-absorption library a space preset's geometry names (references/data/presets/materials/room_materials.json)
        'materials': dict(name=name, character='ONE SENTENCE: which surfaces this library describes and where the coefficients come from',
                          bands_hz=[125, 250, 500, 1000, 2000, 4000, 8000],
                          surfaces=dict(wood=[0.15, 0.11, 0.10, 0.07, 0.06, 0.07, 0.09],
                                        plaster=[0.02, 0.02, 0.03, 0.04, 0.05, 0.05, 0.05]),
                          # ISO 17497-1 static scattering: the share of a reflection that leaves as diffuse sound instead of
                          # the mirror image. The room engine keeps (1 - s) in the image tap and gives the rest to the late
                          # field; a library with no `scattering` scatters nothing. One number per surface, or one per band.
                          scattering=dict(wood=0.10, plaster=0.05),
                          sources=[]),
        'gate': dict(name=name, character='ONE SENTENCE: the type of music and why these rules suit it', extends='melodic',
                     flags=[], detect=dict(keywords=[], pulse=[], traits={}),
                     rows={'pattern.loop_short': dict(mode='relax', max_period_bars=2, max_distinct=2, reason='say why this music repeats on purpose')}),
        # scoring to picture: every number the video path uses. A project preset of the same name deep-merges over this one,
        # so an override can be five lines (references/scoring/video-scoring.md).
        'video': dict(name=name, character='ONE SENTENCE: what the video is and why these numbers suit it',
                      probe=dict(analysis_fps=12, analysis_width=320, analysis_height=180,
                                 scene_cut=dict(threshold=10.0, min_gap_s=0.25),      # scdet: 0-100 scale, 8-14 for film
                                 motion_hit=dict(percentile=92, min_gap_s=0.5), keyframe_probe=True),
                      direction_map=dict(energy_curve_bins=8, default_key='D',
                                         tempo_from_cuts=dict(min_bpm=60, max_bpm=168, quantise_bpm=1, prefer_frame_lock=True),
                                         luminance_to_mode=[dict(below=0.35, mode='minor'), dict(below=1.01, mode='major')],
                                         centre_of_motion_to_pan=dict(range=[-0.7, 0.7], max_azimuth_deg=45.0),
                                         warmth_to_timbre=dict(cold='bright', warm='dark')),
                      staging=dict(space=dict(name='video_room',
                                              character='ONE SENTENCE: the place the cue is heard in, and why its tail and distance law suit the picture',
                                              room=dict(rt60=2.2, pre_delay_ms=20, hf_decay=0.6, early_level=0.4),
                                              reflections=dict(ground_delay_ms=6.5, ground_gain=0.45, ground_cutoff_hz=4500,
                                                               lateral_delay_ms=14.0, lateral_gain=0.45, lateral_cutoff_hz=3600,
                                                               reverb_decay_s=2.2, ceiling_delay_ms=15.0, ceiling_gain=0.4,
                                                               rear_delay_ms=24.0, rear_gain=0.35),
                                              distance=dict(ref_m=1.5, falloff=0.18, air_damping=0.4, min_cutoff_hz=3200,
                                                            reverb_exponent=0.65,
                                                            pre_delay_law=dict(base_ms=32.0, per_m=3.5, max_ms=30.0)),
                                              binaural=dict(bed=False, spot=True)),
                                   lead=dict(elevation=4.0, distance=1.4),
                                   pad=dict(elevation=12.0, distance=2.6),
                                   bass=dict(elevation=-6.0, distance=1.2),
                                   drum=dict(elevation=0.0, distance=1.8)),
                      mix_preset=dict(name='video_bed',
                                      character='ONE SENTENCE: what this music is and why this balance suits a cue under picture',
                                      lead_band_hz=2500, carve_db=-3.0, max_boost_db=9.0, active_db=-55.0,
                                      lead_db_margin=3.0, inst_eq={}, seating={},
                                      level_by_role=dict(lead=-2.0, pad=-15.0, chord=-13.0, arp=-16.0,
                                                         bass=-9.0, drum=-11.0, sfx=-9.0),
                                      immersive=dict(enabled=False)),
                      hits=dict(cut_sound='sfx:impact', motion_sound='sfx:whoosh', max_hits_per_minute=24,
                                min_gap_beats=1.0, duration_s=1.0, cut_velocity=0.9, motion_velocity=0.7),
                      mix=dict(voice_lufs=-16.0, bed_db=-10.0, duck_db=-9.0, music_bed_lufs=-20.0, tail_s=1.5,
                               speech_band_hz=[250, 3800], duck_depth_db=-6.0, attack_ms=25, release_ms=300,
                               lookahead_ms=60, low_end_protect_below_hz=200, sfx_headroom_db=-8.0,
                               voice_hp_hz=80.0, voice_mud_hz=500.0, voice_mud_db=-2.0, voice_presence_hz=3500.0,
                               voice_presence_db=2.5, voice_sibilance_hz=7000.0, voice_sibilance_db=-2.0,
                               voice_comp_threshold_db=-24.0, voice_comp_ratio=3.0, voice_comp_attack_ms=3.0,
                               voice_comp_release_ms=40.0, voice_makeup_db=3.0,
                               speech_envelope_attack_ms=5.0, speech_envelope_release_ms=60.0, speech_threshold_db=-38.0,
                               speech_hold_s=0.35, speech_hold_frac=0.02, duck_threshold=0.02, duck_floor_db=-1.0,
                               duck_smooth_s=0.03, music_carve_hz=3000.0, music_carve_db=-3.0, music_hp_hz=60.0,
                               fade_in_s=0.3, fade_out_s=1.2, loop_crossfade_max_s=2.0, sfx_short_gain=0.3,
                               swell=dict(enabled=True, rise_s=1.2, pre_hit_db=2.0, release_s=2.0)),
                      master=dict(profile='streaming', sample_rate=48000, bit_depth=24),
                      master_profiles=dict(streaming=dict(loudness_mode='full_program', lufs=-14.0, true_peak_db=-1.5, tolerance_lu=1.0),
                                           broadcast=dict(loudness_mode='dialogue_gated', lufs=-24.0, true_peak_db=-2.0, tolerance_lu=2.0),
                                           cinema=dict(loudness_mode='dialogue_gated', lufs=-27.0, true_peak_db=-2.0, tolerance_lu=2.0)),
                      mux=dict(video_copy=True, container='mp4',
                               audio_codec=dict(mp4='aac', mov='pcm_s24le', mkv='aac', webm='libopus'),
                               audio_bitrate='320k', faststart=True, shortest=True),
                      gate=dict(duration_tolerance_ms=50, cut_sync=dict(early_ms=45, late_ms=125, aim_ms=40),
                                dialogue_snr_min_db=15.0, loudness_tolerance_lu=1.0),
                      sources=[]),
        # one deliverable format. `renderer` names the engine route that builds it; a null renderer is a format the
        # engine describes but cannot build yet (asking for it by name blocks the render rather than downgrading it).
        'outputs': dict(name=name, character='ONE SENTENCE: the format, who listens to it and why its ceiling suits it',
                        label=name, order=99, channels=2, channel_order=['L', 'R'], file=name + '.wav',
                        renderer=None, true_peak_dbtp=-1.5, layout=None, lfe=None, sources=[],
                        unavailable_reason='the engine has no renderer for this target yet'),
        # a multichannel loudspeaker layout: one entry per channel, in the delivered channel order. `azimuth` is degrees
        # clockwise from front centre, `elevation` degrees above the listener's ear level.
        'layouts': dict(name=name, character='ONE SENTENCE: which standard layout this is and what it is used for',
                        channels=2, speakers=[dict(name='L', azimuth=-30.0, elevation=0.0),
                                              dict(name='R', azimuth=30.0, elevation=0.0)],
                        lfe=dict(channel=None, lowpass_hz=80.0, stopband_hz=120.0, stopband_db=-45.0, send_db=-10.0),
                        downmix=dict(L=[1.0, 0.0], R=[0.0, 1.0]),
                        sources=[]),
        # a space is one place: how long its tail is, where its reflections come from, how distance changes a sound in it
        'spaces': dict(name=name, character='ONE SENTENCE: the place and why its tail, walls and distance law suit this piece',
                       room=dict(rt60=1.8, pre_delay_ms=18.0, hf_decay=0.55, early_level=0.35),
                       reflections=dict(ground_delay_ms=8.0, ground_gain=0.3, ground_cutoff_hz=3000, lateral_delay_ms=20.0,
                                        lateral_gain=0.2, lateral_cutoff_hz=2400, reverb_decay_s=1.8, ceiling_delay_ms=25.0,
                                        ceiling_gain=0.15, rear_delay_ms=30.0, rear_gain=0.1, path_physics=True, ref_m=1.5,
                                        # a shoebox room instead of the four fixed taps: real path lengths, one absorption
                                        # filter per surface (references/data/presets/materials/room_materials.json). Remove the
                                        # block to go back to the four keys above.
                                        geometry=dict(width_m=10.0, depth_m=14.0, height_m=6.0,
                                                      listener=dict(x=5.0, y=4.0, z=1.5),
                                                      materials=dict(floor='wood', ceiling='plaster', walls='plaster'),
                                                      material_set='room_materials', max_order=2, max_taps=8,
                                                      min_level_db=-30.0,
                                                      # absorbing area that is not a wall: an audience, a carpeted block, a
                                                      # full stage. A 1400-seat hall is mostly audience: without it the
                                                      # box decays ten seconds. Each entry is a materials surface + area.
                                                      absorbers=[dict(surface='audience', area_m2=0.0)]),
                                        # the late field: decorrelated tails from spread directions, not one tail in both ears
                                        # "auto" works the tail out of the geometry above: Eyring's reverberation time per
                                        # band from the box, its materials, its absorbers and the air, and a start at the
                                        # room's mixing time. Write numbers instead to set them by hand. `level_db: "auto"`
                                        # sets the tail from the room's critical distance (so the direct-to-reverb ratio
                                        # follows the box); `offset_db` moves the whole field either way.
                                        late=dict(enabled=False, rt60_s='auto', pre_delay_ms='auto', hf_decay=0.55,
                                                  level_db='auto', offset_db=0.0, count=6, spread_deg=60.0,
                                                  rise_s=0.02, seed=7,
                                                  bands_hz=[125, 250, 500, 1000, 2000, 4000, 8000])),
                       distance=dict(ref_m=1.5, falloff=0.18, air_damping=0.40, min_cutoff_hz=3200, reverb_exponent=0.65,
                                     pre_delay_law=dict(base_ms=32.0, per_m=3.5, max_ms=30.0),
                                     # below one metre the ears are different distances from the source; strength 0 turns the cue off
                                     # model "dvf" is the rigid-sphere distance variation function (the level difference
                                     # grows towards low frequencies, as it does at a real head); "geometric" is the
                                     # older 1/r-per-ear rule with the lf_boost shelf
                                     near_field=dict(enabled=True, model='dvf', max_m=1.0, head_radius_m=0.0875, strength=1.0,
                                                     lf_boost=2.0, lf_hz=700.0, min_gain=0.35, max_gain=3.0)),
                       air=dict(temp_c=20.0, rh=50.0), binaural=dict(bed=False, spot=True)),
    }
    d = os.path.join(project_dir, 'presets', kind)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, name + '.json')
    if kind in ('instruments', 'vocals'):     # give each new preset its own spot on the stage, spread left/right and near/far
        taken = [f for k in ('instruments', 'vocals') for f in glob.glob(os.path.join(project_dir, 'presets', k, '*.json'))
                 if os.path.abspath(f) != os.path.abspath(path)]
        i = len(taken)
        spots = [0, -35, 35, -60, 60, -15, 15, -80, 80]
        templates[kind]['spatial'] = dict(azimuth=float(spots[i % 9]), distance=1.5 + 0.5 * (i % 3) + 0.25 * (i // 9))
    body = templates[kind]
    if from_name:             # start from an existing preset (shipped or another project's); its text is a starting point, not the answer
        src = get(kind, _norm(from_name))
        body = dict(copy.deepcopy({k: v for k, v in src.items() if k not in ('_source', 'kind')}), name=name)
        if 'character' in templates[kind]:
            body['character'] = templates[kind]['character']
        if kind == 'gate':        # inherit rather than copy: the new type writes only what differs
            body = dict(name=name, character=body['character'], extends=_norm(from_name), flags=[], detect=dict(keywords=[]), rows={})
    if kind == 'mix' and not full:   # a project states what it changes: every section the shipped defaults already hold is left out
        import mix_schema
        body = {k: v for k, v in body.items() if k not in mix_schema.DEFAULTS}
    if kind == 'mix' and full:   # `--full`: the whole starting set written out, every role chain and spectral profile visible and editable
        import mix_schema
        # The shipped defaults are the starting set: copy them, then lay the project's own keys over them. Never a
        # second hand-written copy (a frozen copy is how this scaffold kept writing the pre-fix `legacy` gain staging
        # and the disabled carve cap after the defaults had been fixed).
        decided = {k: v for k, v in body.items() if k not in mix_schema.DEFAULTS}
        body = copy.deepcopy({k: v for k, v in mix_schema.DEFAULTS.items() if not k.startswith('_')})
        body.update(decided)
        body['role_chains'] = copy.deepcopy(mix_schema.ROLE_CHAINS)
        body['spectral'] = dict(body.get('spectral') or {})
        body['spectral']['profiles'] = copy.deepcopy(mix_schema.SPECTRAL_PROFILES)
        (body.get('mastering') or {}).pop('profiles', None)   # the loudness profiles are references/data/master_targets.json, not a preset key
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(body, fh, indent=2)
    return path


def ingest(src, project_dir):
    """Copy a preset file into a project, into the folder of its kind. The file must name its kind in "kind"."""
    data = json.load(open(src, encoding='utf-8'))
    kind = data.pop('kind', None)
    if kind not in KINDS:
        raise ValueError(f'the file needs "kind": one of {sorted(KINDS)}')
    name = data.get('name', os.path.splitext(os.path.basename(src))[0])
    d = os.path.join(project_dir, 'presets', kind)
    os.makedirs(d, exist_ok=True)
    dst = os.path.join(d, name + '.json')
    json.dump(dict(data, name=name), open(dst, 'w', encoding='utf-8'), indent=2)
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['list', 'show', 'validate', 'scaffold', 'ingest', 'to-project', 'to-library'])
    ap.add_argument('kind', nargs='?')
    ap.add_argument('name', nargs='?')
    ap.add_argument('--project', default=None)
    ap.add_argument('--from', dest='from_name', default=None, help='scaffold: start from this existing preset of the same kind')
    ap.add_argument('--force', action='store_true', help='to-project / to-library: replace a file of that name (backed up first)')
    ap.add_argument('--full', action='store_true', help='scaffold mix: write every role chain and spectral profile out (default: only what the project changes; the rest is references/data/mix_defaults.json)')
    a = ap.parse_args()
    if a.project:
        add_project(a.project)
        # run as a script this file is `__main__`, and every module that does `import presets` (the hybrid and instrument
        # checks) gets a second copy with no project roots: hand the project to that copy too, or a hybrid's model layer
        # in the project is reported as an unknown preset
        canon = sys.modules.get('presets')
        if canon is None and __name__ == '__main__':
            import presets as canon
        if canon is not None and canon is not sys.modules.get(__name__):
            canon.add_project(a.project)
    if a.cmd == 'list':
        for kind in KINDS:
            for name, p in load(kind).items():
                print(f'{kind:12s} {name:18s} {origin(p.get("_source")):8s} {p.get("_source")}')
    elif a.cmd == 'show':
        p = get(a.kind, a.name)
        if a.kind == 'mix':               # every key with its shipped value, role chains and spectral profiles included
            import mix_schema
            p = mix_schema.with_defaults(p)
        print(json.dumps(p, indent=2, ensure_ascii=False))
    elif a.cmd == 'validate':
        probs = validate()
        print('\n'.join(probs) if probs else 'all presets have their required keys')
        sys.exit(1 if probs else 0)
    elif a.cmd == 'scaffold':
        print('wrote', scaffold(a.kind, a.name, a.project or '.', a.from_name, full=a.full))
    elif a.cmd == 'ingest':
        print('ingested', ingest(a.kind, a.project or '.'))
    elif a.cmd in ('to-project', 'to-library'):
        if not (a.kind and a.name and a.project):
            sys.exit(f'{a.cmd} needs <kind> <name> --project <project>')
        try:
            dst, bak = copy_preset(a.kind, a.name, a.cmd[3:], a.project, force=a.force)
        except (KeyError, ValueError, FileExistsError) as exc:
            sys.exit(exc.args[0] if exc.args else str(exc))
        print('copied to', dst + (f' (old file backed up to {bak})' if bak else ''))


if __name__ == '__main__':
    main()
