"""strike_response.py - what a harder strike does to a per-note part, as data.

Two behaviours, both read from references/data/presets/strike/strike_response.json and overridden by a track's or an
instrument preset's own `strike_response` block (track wins):

    pitch droop   a hard strike raises the string's tension, so the note starts a few cents sharp and settles
                  droop(t) = cents * ((v - vel_floor) / (1 - vel_floor))^2 * exp(-(t - t_on) / tau_s)       (v > vel_floor)
    cutoff CC74   the brightness controller opens with velocity and eases off as the note's level falls
                  cc(t) = (floor + span * v^exp) * (1 - decay * (1 - level(t) / level_peak)), held at the start value until the level peaks

No number lives in the renderer. An unknown key or an out-of-range value is an error, never a silent default.
`pitch_droop_cents` on a track or preset is the shortcut for `strike_response.pitch_droop.cents`; 0 switches the droop off.
"""
import json
import os

import numpy as np

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(SCRIPTS)
DATA = os.path.join(ROOT, 'references', 'data', 'presets', 'strike', 'strike_response.json')
_CACHE = {}

DROOP_KEYS = {'cents', 'vel_floor', 'tau_s', 'roles', 'expressions', 'never_expressions', 'provenance'}
CC_KEYS = {'enabled', 'cc', 'floor', 'span', 'exp', 'decay', 'provenance'}
RANGES = {('pitch_droop', 'cents'): (0.0, 50.0), ('pitch_droop', 'vel_floor'): (0.0, 0.95),
          ('pitch_droop', 'tau_s'): (0.005, 0.5), ('cutoff_cc74', 'cc'): (0, 127),
          ('cutoff_cc74', 'floor'): (0, 127), ('cutoff_cc74', 'span'): (0, 127),
          ('cutoff_cc74', 'exp'): (0.2, 3.0), ('cutoff_cc74', 'decay'): (0.0, 1.0)}


def table():
    if 'doc' not in _CACHE:
        with open(DATA, encoding='utf-8') as fh:
            _CACHE['doc'] = json.load(fh)
    return _CACHE['doc']


def _check(block, where):
    out = {}
    for sect, keys in (('pitch_droop', DROOP_KEYS), ('cutoff_cc74', CC_KEYS)):
        blk = (block or {}).get(sect)
        if blk is None:
            continue
        if blk is False:
            out[sect] = False
            continue
        if not isinstance(blk, dict):
            raise ValueError(f'{where}: strike_response.{sect} must be an object (or false to switch it off)')
        bad = [k for k in blk if k not in keys]
        if bad:
            raise ValueError(f'{where}: strike_response.{sect} has unknown key(s) {", ".join(bad)} (known: {", ".join(sorted(keys))})')
        for k, v in blk.items():
            r = RANGES.get((sect, k))
            if r and (isinstance(v, bool) or not isinstance(v, (int, float)) or not r[0] <= v <= r[1]):
                raise ValueError(f'{where}: strike_response.{sect}.{k}={v!r} is outside {r[0]} to {r[1]}')
        out[sect] = blk
    unknown = [k for k in (block or {}) if k not in ('pitch_droop', 'cutoff_cc74')]
    if unknown:
        raise ValueError(f'{where}: strike_response has unknown key(s) {", ".join(unknown)} (known: pitch_droop, cutoff_cc74)')
    return out


def resolve(tr, inst_cfg, role, expr_kind, name='track'):
    """The effective settings for one part: `{"droop": {...} | None, "cc74": {...} | None}`; None = off for this part."""
    base = table()
    blocks = [_check((inst_cfg or {}).get('strike_response'), f'preset of {name}'), _check((tr or {}).get('strike_response'), name)]
    merged = {s: dict(base[s]) for s in ('pitch_droop', 'cutoff_cc74')}
    off = set()
    for blk in blocks:
        for sect, val in blk.items():
            if val is False:
                off.add(sect)
            else:
                off.discard(sect)
                merged[sect].update(val)
    shortcut = (tr or {}).get('pitch_droop_cents', (inst_cfg or {}).get('pitch_droop_cents'))
    if shortcut is not None:
        if isinstance(shortcut, bool) or not isinstance(shortcut, (int, float)) or not 0.0 <= shortcut <= 50.0:
            raise ValueError(f'{name}: pitch_droop_cents must be 0 to 50 (0 switches the droop off), got {shortcut!r}')
        merged['pitch_droop']['cents'] = float(shortcut)
    d = merged['pitch_droop']
    applies = ((role in d['roles'] and expr_kind not in d['never_expressions']) or expr_kind in d['expressions'])
    droop = None if ('pitch_droop' in off or d['cents'] <= 0.0 or not applies) else d
    cc = merged['cutoff_cc74']
    cc74 = None if ('cutoff_cc74' in off or not cc.get('enabled', True)) else cc
    return {'droop': droop, 'cc74': cc74}


def droop_amplitude(settings, velocity):
    """Peak droop in cents for a velocity (0 below the floor)."""
    d = settings['droop']
    if not d:
        return 0.0
    v = float(np.clip(velocity / 127.0, 0.0, 1.0))
    fl = float(d['vel_floor'])
    if v <= fl:
        return 0.0
    return float(d['cents']) * ((v - fl) / (1.0 - fl)) ** 2


def droop_at(amp, age_s, tau_s):
    """Droop in cents `age_s` after the strike (works on arrays)."""
    return amp * np.exp(-np.maximum(age_s, 0.0) / float(tau_s))


def cc74_start(settings, velocity):
    """The CC74 value at the note-on, as an int 1..127."""
    c = settings['cc74']
    v = float(np.clip(velocity / 127.0, 0.0, 1.0))
    return int(np.clip(c['floor'] + c['span'] * v ** c['exp'], 1, 127))


def cc74_value(settings, start_cc, level, peak):
    """CC74 as the note's level falls from its `peak`: open on the impact (before the peak it holds), warmer through the sustain."""
    c = settings['cc74']
    rel = float(np.clip(level / max(peak, 1e-6), 0.0, 1.0))
    return int(np.clip(round(start_cc * (1.0 - c['decay'] * (1.0 - rel))), 1, 127))
