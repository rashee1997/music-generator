"""preset.py - finding an instrument preset, and the voice list a given note plays.

A preset is looked up exactly as every other instrument preset is: `presets/instruments/<name>.json` in the
project first, then `references/data/presets/instruments/<name>.json`. A project file is deep-merged over the
shipped one, so a piece can change one number without copying the physics.

`voices_for` is where a preset becomes a list of voices for one note: the `registers` block is applied
(deep-merged into the named voice) before anything is rendered, so a piano's treble strings can be more
inharmonic than its bass ones without a second preset.
"""
import json
import os

import deep_merge
import presets

from instrument_engine import schema


def _json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def preset(name_or_dict):
    """A preset dict from a dict, a path or a preset name (project first, shipped second).

    `presets.load` drops the `name` key (it is the lookup key), so it is put back here: every reader of a
    preset can rely on `p['name']` being the instrument's name.
    """
    if isinstance(name_or_dict, dict):
        p = dict(name_or_dict)
        p.setdefault('name', p.get('_name', 'preset'))
        return _knobs(p)
    if isinstance(name_or_dict, str) and name_or_dict.endswith('.json'):
        p = _json(name_or_dict)
        p.setdefault('name', os.path.splitext(os.path.basename(name_or_dict))[0])
        return _knobs(p)
    name = str(name_or_dict)
    if name.startswith('synth:'):
        name = name.split(':', 1)[1]
    hit = presets.find_instrument(name)
    if not isinstance(hit, dict):
        raise ValueError(f'no virtual instrument preset called "{name}" (looked in presets/instruments and '
                         f'references/data/presets/instruments; run `instrument_synth.py list` to see them)')
    p = dict(hit)
    p.setdefault('name', name)
    if not p.get('voices') and not p.get('modes') and not p.get('analyses'):
        raise ValueError(f'"{name}" is not a virtual instrument: the file has no `voices` (and no `modes`), so it is '
                         f'a General MIDI instrument preset. A model needs `engine: instrument/2` and its voices; '
                         f'rename the GM preset or give the model its own name.')
    return _knobs(p)


def _knobs(p):
    """The preset as its `macros` set it (shaping.resolve_macros); a preset without macros is returned as it is."""
    if p.get('macros'):
        from instrument_engine import shaping
        return shaping.resolve_macros(p)
    return p


def list_presets():
    """Every virtual instrument preset visible to this project, by name."""
    out = {}
    for k, v in presets.load('instruments').items():
        if isinstance(v, dict) and v.get('engine') in schema.ENGINES:
            out[k] = v
    return out


def note_hz(midi):
    """Equal-tempered frequency of a MIDI note (A4 = 440 Hz at 69)."""
    return 440.0 * 2 ** ((float(midi) - 69.0) / 12.0)


def is_sustained(name_or_preset):
    """True when the preset holds a note until it is released, False for one that decays on its own.

    `sustain` is declared by an `instrument/2` preset. With none declared, a continuous voice (or, in
    `modal/1`, a friction or air excitation) holds the note; an event voice is its own decay.
    """
    p = preset(name_or_preset)
    if 'sustain' in p:
        return bool(p['sustain'])
    if p.get('engine') == schema.ENGINE_SPECTRAL:
        return True
    if p.get('engine') == schema.ENGINE:
        return any(((v.get('events') or {}).get('kind') == 'continuous') for v in p.get('voices') or [])
    ex = (p.get('excitation') or {}).get('kind')
    return ex in ('friction', 'noise')


def voices_for(p, midi):
    """The voices this note plays: the preset's own, with every `registers` block that covers `midi` merged in."""
    voices = [dict(v) for v in p.get('voices') or []]
    for reg in p.get('registers') or []:
        if not (float(reg['from']) <= float(midi) <= float(reg['to'])):
            continue
        for name, patch in (reg.get('voices') or {}).items():
            for i, v in enumerate(voices):
                if v.get('name') == name:
                    voices[i] = deep_merge.merge(v, patch)
    return voices


def preset_path(p):
    """Where the preset came from, for a report (the project file or the shipped one)."""
    return p.get('_source')
