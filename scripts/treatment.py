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

"""treatment.py - which corrective timbre stage a part gets, and which it must not get twice.

The engine renders from two kinds of source:

  * a **one-layer bank** - a General MIDI or SF2 patch, where velocity is gain only, so a soft note and a hard
    one are the same spectrum at different levels. Some stand-in has to put the missing layers back.
  * a **recorded library** - VSCO/SFZ with real pp..ff takes and a real room. It already holds those layers; the
    stand-ins darken and slow the very take that was recorded for them.

`scripts/treatment.py` owns that decision. It exists because the decision had two owners: `render_natural.
_bank_laws` applied a stem-wide tilt and saturator (`dsp.enhance_sf2_dynamics`), and then `family_dsp.apply`
applied a per-note brightness law and saturator, an attack law, a noise layer, snap and flare to the same stem.
Two brightness laws, two saturators and two attack shapers could run on one part, each one level-compensated, so
the measurements the gate reads (LUFS, crest, spectral tilt of the whole stem) all stayed green while the part
came out darker and flatter than either stage alone.

The rules, in one place:

  1. one brightness law per part: the family's `velocity_brightness` if the part declares that family, else the
     stem-wide `dynamic_tilt`, else nothing. Never both.
  2. one saturator per part: a family `flare` or the family law's `drive_k` is the same nonlinearity as the
     stem-wide `envelope_saturate`, so only one of them runs.
  3. a stage a family already provides does not also run stem-wide.
  4. a recorded library runs none of them.
  5. percussion keeps an attack shaper even without a family, because a sampled hit's front is the part.
  6. a plugin in the part's fx chain that declares a `corrective_law` (docs/PLUGINS.md) is that law for the part: the
     stem-wide stand-in for the same law stays out, and a family law of the same kind (or a velocity_timbre block, for
     brightness) is a conflict that `law_conflicts()` names and `preflight.fx` refuses.

The policy is data (`references/data/presets/treatment/treatment.json`): profiles, the roles that keep a snap,
and the starting numbers of the two stem-wide fallbacks. `plan()` returns the ordered decision and `describe()`
turns it into the one line a render prints, so what a part got is observable instead of inferred.

    import treatment
    y = treatment.apply(stem, role=role, inst_cfg=inst_cfg, tr=track, events=ev, sr=44100, name=track['name'])
"""
import json
import os

import numpy as np

import dsp
import families
import family_dsp

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'data', 'presets',
                    'treatment', 'treatment.json')

ORDER = ('snap', 'saturation', 'attack', 'brightness', 'air', 'noise')     # the order the stages run in

PROFILE_OF = {'one': 'one_layer', 'recorded': 'recorded'}            # layers -> the profile that governs them

_CACHE = {}


def policy():
    """The treatment policy (profiles, snap roles, fallback numbers), read once."""
    if 'doc' not in _CACHE:
        with open(DATA, encoding='utf-8') as fh:
            _CACHE['doc'] = json.load(fh)
    return _CACHE['doc']


def layers_for(part_profile=None, explicit=None):
    """`one` for a one-layer bank, `recorded` for a library that carries its own layers and room."""
    if explicit in ('one', 'recorded'):
        return explicit
    return 'recorded' if part_profile == 'recorded_wet' else 'one'


def _family_saturates(beh):
    """True when the family's own laws already put a nonlinearity on the stem."""
    if beh.get('flare'):
        return True
    return float((beh.get('velocity_brightness') or {}).get('drive_k', 0.0) or 0.0) > 0.0


def plugin_laws(inst_cfg=None, tr=None):
    """{law: [plugin ids]} for the plugins in the part's fx chain (the track's, else its preset's) that declare a
    corrective law. Empty when the chain names none, or names a plugin that is missing or switched off."""
    chain = (tr or {}).get('fx') or (inst_cfg or {}).get('fx')
    if not isinstance(chain, list):
        return {}
    import plugin_host
    return plugin_host.chain_laws(chain)


def law_conflicts(inst_cfg=None, tr=None):
    """Sentences, one per rule-1 to rule-3 break a plugin would make on this part (empty = none): two plugins with the
    same law, or a plugin law the part's family (or velocity_timbre block) already provides."""
    laws = plugin_laws(inst_cfg, tr)
    if not laws:
        return []
    beh = families.effective(inst_cfg, tr) or {}
    legacy_bands = bool((tr or {}).get('velocity_timbre') or (inst_cfg or {}).get('velocity_timbre'))
    out = []
    for law, ids in sorted(laws.items()):
        names = ', '.join(f'plugin:{i}' for i in ids)
        is_ = 'are' if len(ids) > 1 else 'is'
        if len(ids) > 1:
            out.append(f'{names} are all {law} laws: one {law} law per part')
        if law == 'brightness':
            if legacy_bands:
                out.append(f'{names} {is_} a brightness law and the part declares a velocity_timbre block: one brightness law per part')
            if beh.get('velocity_brightness'):
                out.append(f'{names} {is_} a brightness law and the family declares velocity_brightness: one brightness law per part')
            if beh.get('air'):
                out.append(f'{names} make{"" if len(ids) > 1 else "s"} the top band and the family declares air synthesis for it: one per part')
        elif law == 'saturation' and _family_saturates(beh):
            out.append(f'{names} {is_} a saturator and the family already saturates (flare / drive_k): one saturator per part')
        elif law == 'attack' and beh.get('velocity_attack'):
            out.append(f'{names} {is_} an attack law and the family declares velocity_attack: one attack law per part')
    return out


def plan(role, inst_cfg=None, tr=None, layers='one'):
    """(stages, why): what each stage will be and why, for one part.

    `stages` maps each name in ORDER to `family`, `stem` or `off`. `why` is a list of sentences for a report.
    """
    doc = policy()
    prof = (doc.get('profiles') or {}).get(PROFILE_OF.get(layers, layers)) or {}
    beh = families.effective(inst_cfg, tr) or {}
    snap_roles = tuple((doc.get('rules') or {}).get('percussion_snap_roles') or ())
    # the older opt-in `velocity_timbre` block (note bands and zones, render_natural) is a different implementation of
    # the same idea: where a part declares it, it wins and the family brightness law stays out, so the two never stack
    legacy_bands = bool((tr or {}).get('velocity_timbre') or (inst_cfg or {}).get('velocity_timbre'))
    # a plugin law in the part's fx chain stands in for the stem-wide fallback of the same law (rule 6)
    by_plugin = plugin_laws(inst_cfg, tr)
    stages, why = {}, []

    for stage in ORDER:
        want = str(prof.get(stage, 'off'))
        if want == 'off':
            stages[stage] = 'off'
            continue
        if stage == 'brightness':
            if legacy_bands:
                stages[stage] = 'off'
                why.append('a declared velocity_timbre block wins, so no second brightness law')
            elif beh.get('velocity_brightness'):
                stages[stage], why = 'family', why + ['family velocity_brightness law']
            elif by_plugin.get('brightness'):
                stages[stage] = 'off'
                why.append(f'plugin:{by_plugin["brightness"][0]} in the fx chain is the brightness law, so no stem-wide tilt')
            else:
                stages[stage] = 'stem'
                why.append('stem-wide dynamic tilt (no family brightness law declared)')
        elif stage == 'saturation':
            if _family_saturates(beh):
                stages[stage], why = 'family', why + ['family saturation (flare / drive_k)']
            elif by_plugin.get('saturation'):
                stages[stage] = 'off'
                why.append(f'plugin:{by_plugin["saturation"][0]} in the fx chain is the saturator, so no stem-wide one')
            else:
                stages[stage] = 'stem'
                why.append('stem-wide envelope saturator (no family saturation declared)')
        elif stage == 'attack':
            stages[stage] = 'family' if beh.get('velocity_attack') else 'off'
            if stages[stage] == 'family':
                why.append('family velocity_attack law')
        elif stage == 'snap':
            if beh.get('snap'):
                stages[stage], why = 'family', why + ['family snap']
            elif role in snap_roles:
                stages[stage], why = 'stem', why + [f'percussion snap ({role} keeps its front)']
            else:
                stages[stage] = 'off'
        elif stage == 'air':
            stages[stage] = 'family' if beh.get('air') else 'off'
            if stages[stage] == 'family':
                why.append('family air synthesis (the band the samples may not hold)')
        elif stage == 'noise':
            stages[stage] = 'family' if beh.get('noise') else 'off'
            if stages[stage] == 'family':
                why.append('family noise layer')
    return stages, why


def describe(role, stages, why):
    """One line for the render log: the part, the stage sources, and the reason in a clause."""
    on = [f'{s}:{src}' for s, src in ((k, stages[k]) for k in ORDER) if src != 'off']
    if not on:
        return f'{role}: no corrective stage (its own layers carry the dynamics)'
    return f'{role}: ' + ', '.join(on) + ' — ' + '; '.join(why)


def apply(stem, role='chord', inst_cfg=None, tr=None, events=None, sr=44100, seed=0, velocity=None,
          layers='one', preset_attack_ms=0.0, name=None, match_level=True):
    """The stem after this part's planned stages, in order. Returns a float32 array.

    Every stage is level-compensated by its own primitive, and `match_level` restores the stem's own RMS at the
    end (clipped to 1 dB), so the whole treatment changes colour and front, never where the part sits in the mix.
    The family attack law intentionally removes energy from soft onsets; without the final match that loss moved
    a part's balance by ~0.8 dB, which is audible in an orchestral balance. `name` is only for the log line.
    """
    ref = float(np.sqrt(np.mean(np.asarray(stem, dtype=np.float64) ** 2) + 1e-20))
    doc = policy()
    numbers = doc.get('numbers') or {}
    beh = families.effective(inst_cfg, tr) or {}
    stages, why = plan(role, inst_cfg=inst_cfg, tr=tr, layers=layers)
    y = dsp.to_2d(stem).astype(np.float32)
    if len(y) == 0:
        return y

    if stages['snap'] == 'family':
        s = beh['snap']
        y = dsp.transient_shaper(y, sr=sr, attack=float(s['attack']), sustain=float(s['sustain']))
    elif stages['snap'] == 'stem':
        s = numbers.get('percussion_snap') or {}
        y = dsp.transient_shaper(y, sr=sr, attack=float(s.get('attack', 3.0)),
                                 sustain=float(s.get('sustain', -0.8)),
                                 fast_ms=float(s.get('fast_ms', 2.5)), slow_ms=float(s.get('slow_ms', 45.0)))

    if stages['saturation'] == 'family' and beh.get('flare'):
        f = beh['flare']
        y = family_dsp.brass_flare(y, sr, f['onset_velocity'], f['gain_db_per_unit'], f['corner_hz'])
    elif stages['saturation'] == 'stem':
        s = numbers.get('stem_saturation') or {}
        y = dsp.envelope_saturate(y, sr=sr, drive=float(s.get('drive', 0.45)),
                                  start=float(s.get('start', 0.60)), curve=float(s.get('curve', 2.0)))

    if stages['attack'] == 'family' and events:
        a = beh['velocity_attack']
        y = family_dsp.velocity_attack(y, sr, events, a['ms_soft'], a.get('ms_hard', 3.0), a.get('power', 1.5))

    if stages['brightness'] == 'family' and events:
        t = beh['velocity_brightness']
        y = family_dsp.velocity_brightness(y, sr, events, t['h_lo'], t['h_hi'], t.get('gamma', 1.0),
                                           t.get('jitter_oct', 0.0), t.get('fc_min', 400.0),
                                           t.get('fc_max', 12000.0), t.get('drive_k', 0.0),
                                           seed=seed, envelope_decay_s=t.get('envelope_decay_s'),
                                           sustain_frac=t.get('sustain_frac', 1.0),
                                           transient_db=t.get('transient_db', 0.0))
    elif stages['brightness'] == 'stem':
        s = numbers.get('stem_tilt') or {}
        y = dsp.dynamic_tilt(y, sr=sr, velocity=velocity, low_hz=float(s.get('low_hz', 1500.0)),
                             span_hz=float(s.get('span_hz', 2600.0)), floor=float(s.get('floor', 0.72)),
                             curve=float(s.get('curve', 1.6)))

    if stages['air'] == 'family' and beh.get('air'):
        a = beh['air']
        y = family_dsp.air_synthesis(y, sr, a.get('hz', 9000.0), a.get('max_lift_db', 1.5), a.get('window_db', 6.0))

    if stages['noise'] == 'family':
        n = beh['noise']
        y = family_dsp.noise_layer(y, sr, n['kind'], n['level_db'], seed)

    if float(preset_attack_ms or 0.0) > 0.0 and events:
        times = [float(e.get('t', 0.0)) for e in events if e.get('t') is not None]
        if times:
            _skip = tr.get('skip_sounding', role not in ('drum', 'percussion')) if tr else (role not in ('drum', 'percussion'))
        y = dsp.soften_onsets(y, sr=sr, times=times, ms=float(preset_attack_ms), skip_sounding=bool(_skip))

    if match_level and ref > 1e-9:
        got = float(np.sqrt(np.mean(y.astype(np.float64) ** 2) + 1e-20))
        if got > 1e-9:
            db = float(np.clip(20.0 * np.log10(ref / got), -1.0, 1.0))
            if abs(db) > 0.01:
                y = (y * np.float32(10.0 ** (db / 20.0))).astype(np.float32)

    if name:
        print(f'  [treatment] {describe(name, stages, why)}')
    return y.astype(np.float32)
