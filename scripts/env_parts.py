# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""env_parts.py - the sounds an ambience, a biome or an effects track is made of, kept as stems of their own.

An environment track used to be one stereo bed: its wind, its birds and its stream existed only as samples added
together at render time, and a biome's emitters existed only inside the mixer, rendered a second time to be placed
in 3-D. Nothing could be edited later, because there was nothing to edit.

Now every environment track registers its parts as it renders (`environment.render_environment_parts`), and stage 4
writes them beside the mix:

    stems/<track>.wav                       the bed: still the stem the mixer uses
    stems/components/<track>__<part>.wav    each layer, scene or biome source, on its own
    stems/components.json                   which track and place each part belongs to

The parts are not mixed on their own: a project replaces one, or re-mixes from the components when it wants the
edit to be heard. Keeping them out of `stems/`'s top level is deliberate — `pipeline.load_stems_from_dir` reads every
wav there as a track, and a component is not a track.

`placed` says whether the audio already carries its pan and width (a layer, a scene, a biome source: yes, they are
rendered in place). `spatial` is where it sits, recorded from the engine, for a later re-stage.

An effects track (`sfx:<preset>`) registers each hit the same way (`kind: "sfx_hit"`): `stems/components/<track>__hit01.wav`
is the first hit alone, dry and unplaced (`placed: false` - the mixer places the track), with `start_s` where it lands
in the piece, `note_index` the score note that triggered it and `sfx` the preset that made it. A hit's audio is held
from its own start (`offset_s`), not padded to the whole piece.
"""
import json
import os

import numpy as np

REGISTRY = {}          # track name -> dict(parts=[...], sr, t0_s, span_s, env)
SEP = '__'


def clear():
    REGISTRY.clear()


def part_name(track, part):
    """The file stem of one part: `<track>__<part>`, both made safe for a file name."""
    def safe(s):
        return ''.join(ch if (ch.isalnum() or ch in '-_.') else '_' for ch in str(s)).strip('_') or 'part'
    return f'{safe(track)}{SEP}{safe(part)}'


def register(track, parts, sr=44100, t0_s=0.0, span_s=None, env=''):
    """Remember one environment track's parts (the audio stays in memory until stage 4 writes it)."""
    if not parts:
        return
    # `render_environment_parts` returns {name: meta}: keep the name inside each part, so the file stem and the
    # manifest do not depend on the order the dict happened to have
    got = ([dict(v, name=str(k)) for k, v in parts.items()] if isinstance(parts, dict)
           else [dict(p, name=str(p.get('name') or i + 1)) for i, p in enumerate(parts)])
    REGISTRY[str(track)] = dict(parts=list(got), sr=int(sr), t0_s=float(t0_s),
                                span_s=float(span_s if span_s is not None else 0.0), env=str(env))


def get(track):
    return REGISTRY.get(str(track))


def summary():
    """[(track, part names)] for the report line stage 4 prints."""
    return [(track, [p['name'] for p in rec['parts']]) for track, rec in REGISTRY.items()]


def write_components(stems_dir, full=False, sr=44100):
    """Write every registered part under `<stems_dir>/components/` and a `components.json` beside them.

    A part keeps the bed's own placement in time: the same trimmed span and `start_s` the bed's stem has, so a
    component can be lined up with the master. Returns the manifest.
    """
    if not REGISTRY:
        return {}
    out_dir = os.path.join(stems_dir, 'components')
    os.makedirs(out_dir, exist_ok=True)
    manifest = {}
    for track, rec in REGISTRY.items():
        for part in rec['parts']:
            x = np.asarray(part['audio'], dtype=np.float32)
            if x.ndim == 1:
                x = np.stack([x, x], axis=1)
            psr = int(rec.get('sr') or sr)
            off = float(part.get('offset_s') or 0.0)          # a hit is held from where it lands, not from 0
            total = len(x) + int(round(off * psr))
            stem = part_name(track, part['name'])
            if full and off:                                  # a full-length export starts every file at 0
                x, off = np.concatenate([np.zeros((total - len(x), x.shape[1]), np.float32), x]), 0.0
            seg, start = (x, 0.0) if full else _trim(x, psr)
            start += off
            import soundfile as sf
            sf.write(os.path.join(out_dir, stem + '.wav'), np.asarray(seg, np.float32),
                     int(rec.get('sr') or sr), subtype='FLOAT')
            manifest[stem] = dict(track=track, part=str(part['name']), env=str(rec.get('env') or ''),
                                  start_s=round(float(start) + float(rec.get('t0_s') or 0.0), 4),
                                  length_s=round(len(seg) / float(rec.get('sr') or sr), 4),
                                  timeline_s=round(total / float(rec.get('sr') or sr), 4),
                                  placed=bool(part.get('placed', True)),
                                  kind=str(part.get('kind') or ''),
                                  spatial=dict(part.get('spatial') or {}),
                                  **{k: part[k] for k in ('note_index', 'sfx', 'label') if part.get(k) not in (None, '')})
    with open(os.path.join(stems_dir, 'components.json'), 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, indent=2)
    return manifest


def _trim(x, sr, pre_s=0.004, floor_db=-60.0):
    """(the part where it sounds, start_s): the same rule `pipeline.trim_stem` uses, without importing the pipeline."""
    env = np.abs(np.asarray(x, np.float64)).max(axis=1)
    if not len(env):
        return np.zeros((1,) + x.shape[1:], np.float32), 0.0
    peak = float(env.max())
    if peak <= 0.0:
        return np.zeros((1,) + x.shape[1:], np.float32), 0.0
    idx = np.flatnonzero(env >= peak * 10.0 ** (floor_db / 20.0))
    if not len(idx):
        return np.zeros((1,) + x.shape[1:], np.float32), 0.0
    i0 = max(0, int(idx[0]) - int(pre_s * sr))
    return np.asarray(x[i0:int(idx[-1]) + 1], np.float32), i0 / float(sr)
