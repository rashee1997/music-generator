# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""The engine's data: presets, role profiles, expression profiles, tuning tables and their schema.

Every number the humanizer starts from is data: references/data/presets/engine/engine.json, block `humanize`
(scripts/engine_data.py), deep-merged with the same file in each project's presets/engine/engine.json. A preset, a
score's `humanize` block or a track's overrides name keys here; an unknown key is an error, not a silent no-op.
"""
import engine_data
import roles as rolelib

_D = engine_data.block('engine', 'humanize')

# timing_ms = short-scale (<8 beats) per-note jitter sigma; lead_ms = how early the melody sits;
# drift_ms = long-scale (>=8 beats) shared ensemble wander; short_share = how much of the short-scale timing
# variance is 1/f rather than white motor error. Sogorski, Geisel & Priesemann (2018) measured two power-law
# regimes in >100 jazz and rock/pop recordings: a short process below ~8 beats that is much larger in jazz, and a
# long process above ~8 beats (the shared tempo drift) that is similar across genres. So `timing_ms` is the
# short, genre-dependent part and `drift_ms` the long, shared one - they are not interchangeable. The values are
# in the preset file, where a piece can override any of them.
PRESETS = _D['presets']


TIMING = _D['timing']


ELASTIC_KEYS = ('amount', 'corr_beats', 'breaths', 'breath_s')


JUST = {int(k): float(v) for k, v in _D['just'].items()}


ROLE = _D['role']


FIG = rolelib.LEAD


MOODS = _D['moods']


DRUM_PUSH = {int(k): float(v) for k, v in _D['drum_push'].items()}


DRUM_LIMB = {int(k): str(v) for k, v in _D['drum_limb'].items()}


VEL_LEAD_WORDS = tuple(_D['vel_lead_words'])


CIRCLE = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 1: 7, 8: 8, 3: 9, 10: 10, 5: 11}


NOTE_PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


_SWING = _D['swing']

SWING_BUR_SLOW, SWING_BUR_FAST = float(_SWING['bur_slow']), float(_SWING['bur_fast'])

SWING_BPM_SLOW, SWING_BPM_FAST = float(_SWING['bpm_slow']), float(_SWING['bpm_fast'])

SWING_FLOOR_S = float(_SWING['floor_s'])

SWING_FIG_DEPTH = float(_SWING['fig_depth'])


CHORD_ROLES = ('chord', 'pad', 'bass', 'arp', 'texture')


# Every key a preset, a score's `humanize` block or a track override may set. A key outside this set is an
# error: a typo must not become a silent no-op (the reason `pocket` or `timing_beat_frac` could otherwise be
# written and do nothing).
HUMANIZE_KEYS = frozenset([*TIMING, *PRESETS['natural'], 'mood', 'vel_bias', 'gate_bias', 'upbeat', 'upbeats',
                           'pocket', 'anticipate_ms', 'bar_breath_ms'])


def resolve(cfg):
    """A preset name or a dict -> the full starting values of one track.

    A dict may name a base preset (`{"preset": "loose", "timing_ms": 9}`): the base is applied first and the
    explicit keys override it. Before this the `preset` key was merged in as an inert value, so 92 instrument
    presets in the example projects asked for `tight` or `loose` and silently played `natural`.
    """
    c = dict(PRESETS['natural'])
    c.update(TIMING)
    if cfg is None:
        return c
    if isinstance(cfg, str):
        if cfg not in PRESETS:
            raise ValueError(f"humanize: unknown preset {cfg!r}; known: {', '.join(sorted(PRESETS))}")
        c.update(PRESETS[cfg])
        return c
    if not isinstance(cfg, dict):
        raise TypeError(f"humanize: expected a preset name or an object, got {type(cfg).__name__}")
    base = cfg.get('preset')
    if base is not None:
        if base not in PRESETS:
            raise ValueError(f"humanize.preset: unknown preset {base!r}; known: {', '.join(sorted(PRESETS))}")
        c.update(PRESETS[base])
    unknown = sorted(k for k in cfg if k != 'preset' and k not in HUMANIZE_KEYS)
    if unknown:
        raise ValueError(f"humanize: unknown key(s) {', '.join(unknown)}; known: {', '.join(sorted(HUMANIZE_KEYS))}")
    c.update({k: v for k, v in cfg.items() if k != 'preset'})
    return c
