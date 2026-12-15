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
"""sound_model.py - any sound effect or ambience as data: a stack of voices, each  excitation -> resonator -> time process.

    python3 scripts/sound_model.py render model.json --out x.wav [--seconds 3] [--seed 1]
    python3 scripts/sound_model.py check  model.json          # list every problem, render nothing
    python3 scripts/sound_model.py laws                       # the parts and their parameters

A model is {"seconds": 2.0, "voices": [voice, ...]}. A voice:

    {"name": "knock", "gain_db": 0,
     "excite":    {"kind": "impact", "tau": 0.002},                         # impact | noise | friction | periodic | burst
     "resonator": {"kind": "modal", "law": "bar", "f1": 300, "n": 8, "t60": 0.6},   # modal | bandpass | formant | bubble | none
     "events":    {"kind": "poisson", "rate": 3.0},                         # single | periodic | poisson | gamma | cluster | bounce | sequence | continuous
     "vary":      {"size": {"dist": "lognormal", "sigma": 0.2}, "pitch_exp": 1.0, "amp_exp": 2.0, "level_spread_db": 3},
     "control":   {"gain_db": [{"kind": "ou", "sigma_db": 3, "tau_s": 4}]}}

Formulas and where each comes from: knowledgebase/sound-design/sfx-formulas.md (modal bank and impact pulse after van den Doel, Kry and
Pai 2001; fractal-noise scraping from the same paper; Marshall-Palmer drop sizes; Minnaert bubbles). Every random choice is seeded, so a
model and a seed always give the same samples. Unknown keys and out-of-range values are errors; a work estimate stops a runaway model.
"""
import argparse
import json
import math
import sys

import numpy as np
from scipy.signal import lfilter, sosfilt, butter

from phys_core import excite as _excite
from phys_core import resonate as _resonate
from phys_core import coupled as _coupled
from jit_compat import njit

try:            # every mode of a modal bank or formant set in one Rust call, GIL released, bit-identical to the lfilter loop
    import os as _os
    import musicgen_dsp_rs as _rs_mod
    _RS_RES = getattr(_rs_mod, 'resonator_sum_f64', None) if _os.environ.get('MUSICGEN_MODAL_RUST', '1') != '0' else None
except ImportError:
    _RS_RES = None
_RS_BOX = getattr(_rs_mod, 'boxcar_same_f64', None) if _RS_RES is not None else None


def _boxcar(x, k):
    """np.convolve(x, ones(k) / k, 'same'), in Rust in O(len) when built (to ~1e-16 relative)."""
    if _RS_BOX is not None and len(x) >= k >= 1:
        return _RS_BOX(np.ascontiguousarray(x, dtype=np.float64), int(k))
    return np.convolve(x, np.ones(k) / k, 'same')


SR = 44100
MAX_WORK = 6e8              # estimated multiply-adds for one render (about 10 s of CPU on a laptop); above this the model is refused
MAX_VOICES = 24
MAX_MODES = 96
MAX_RING_S = 8.0

# ------------------------------------------------------------------------------------------------ schema
# kind -> {parameter: (default, low, high)}; a string default means "one of" listed in CHOICES
CHOICES = {
    'law': ('string', 'tube_closed', 'bar', 'membrane', 'power', 'free'),
    'bore': ('conical', 'cylindrical'),
    'color': ('white', 'pink', 'brown'),
    'size_dist': ('none', 'lognormal', 'exp', 'marshall_palmer'),
    'control_kind': ('curve', 'lfo', 'ou', 'env'),
}
EXCITE = {
    'impact': dict(tau=(0.002, 1e-5, 0.2)),                                             # contact time, s (hard = short)
    'noise': dict(color='white', band=None, attack=0.0, tau=None, hold=0.0),             # tau: decay time constant of a burst
    'friction': dict(beta=-1.5, speed=1.0, speed_curve=None, amp_exp=1.0, slip_hz=0.0, slip_depth=0.0),
    'periodic': dict(f0=(100.0, 5.0, 12000.0), glide=None, jitter=(0.0, 0.0, 0.5), harmonics=(12, 1, 64),
                     attack=0.0, tau=None, hold=0.0, am_hz=(0.0, 0.0, 400.0), am_depth=(1.0, 0.0, 1.0), noise_mix=(0.0, 0.0, 1.0)),
    'burst': dict(tau=(0.01, 1e-4, 4.0), color='white'),
    # the mouth pressure behind a reed (phys_core.coupled.reed_bore): a held level with an attack, a little turbulence, and
    # how far a soft note's pressure falls (`vel_pressure`: 0 = every velocity blows the same, 1 = silence at velocity 0).
    # The defaults sit in the window where this reed holds its first register from 44 to 96 at every velocity: much below
    # 0.6 the low notes squeak up to a high harmonic, above 0.7 the middle overblows to the octave (measured by
    # validate_world_instruments.py --scan; a player's embouchure does the same job)
    'blow': dict(pressure=(0.64, 0.05, 1.5), attack=(0.03, 0.0, 2.0), tau=None, hold=0.0, noise_mix=(0.03, 0.0, 0.5),
                 vel_pressure=(0.05, 0.0, 1.0)),
}
RESONATOR = {
    'modal': dict(law='string', f1=(440.0, 10.0, 12000.0), n=(8, 1, MAX_MODES), t60=(0.5, 0.005, MAX_RING_S),
                  damp_exp=(0.5, -2.0, 4.0), gain_exp=(1.0, -2.0, 4.0), exponent=(1.0, 0.5, 4.0), ratios=None,
                  strike_spread=(0.0, 0.0, 2.0),
                  # a membrane struck hard is stretched tighter for a moment and falls back as it rings (phys_core.coupled.sweep_modes)
                  pitch_droop_cents=(0.0, 0.0, 1200.0), droop_tau=(0.08, 0.005, 2.0), droop_vel_floor=(0.0, 0.0, 0.95)),
    'bandpass': dict(band=(300.0, 3000.0), order=(2, 1, 8)),
    # `move`: the formants' centre over the note, {"points": [[s, ratio], ...]} and/or {"lfo_hz", "lfo_cents"} (a gourd, a mouth)
    'formant': dict(formants=None, move=None),
    'bubble': dict(radius_mm=None, f_hz=None, t60=(0.03, 0.002, 2.0), rise=(0.1, 0.0, 2.0)),
    # a course of struck strings (waveguide_course): every number below is a default the preset may override
    'waveguide': dict(f1=(440.0, 20.0, 4000.0), t60=(2.4, 0.05, MAX_RING_S), decay_scale=(1.0, 0.1, 4.0),
                      strings=(3, 1, 4), detune_cents=(1.6, 0.0, 25.0), detune_drift_cents=(0.3, 0.0, 5.0),
                      strike_ratio=(0.125, 0.02, 0.5), strike_jitter=(0.06, 0.0, 0.5),
                      stiffness=(-0.16, -0.25, 0.0), pitch_droop_cents=(7.5, 0.0, 50.0), droop_tau=(0.045, 0.005, 0.5),
                      droop_vel_floor=(0.55, 0.0, 0.95),
                      roll_min_ms=(0.25, 0.0, 5.0), roll_max_ms=(0.85, 0.0, 5.0),
                      bright_floor=(0.14, 0.02, 0.9), bright_span=(0.34, 0.0, 0.9), bright_exp=(1.2, 0.2, 4.0),
                      # a unilateral bridge or neck contact (phys_core.coupled.contact_string): how much shorter the string
                      # is at full contact, the share of the running peak where contact starts, and how fast that peak falls
                      contact=(0.0, 0.0, 0.3), contact_offset=(0.0, -1.0, 0.99), contact_env_s=(0.02, 0.001, 1.0),
                      # above `contact_at_hz` the contact falls as 1/f: a shorter (stopped) string swings less for the same
                      # pluck, so it spends less of each period on the bridge; None keeps it the same on every note
                      contact_at_hz=None),
    # a reed valve driving a bore (phys_core.coupled.reed_bore); the exciter must be `blow` (the mouth pressure)
    'reed_bore': dict(f1=(440.0, 20.0, 4000.0), bore='conical', reed_offset=(0.7, -1.0, 1.0), reed_slope=(-0.3, -1.0, 1.0),
                      loss=(0.9, 0.5, 0.999), bright=(0.35, 0.05, 1.0), position=(0.2, 0.02, 0.5), tune_cents=(0.0, -200.0, 200.0),
                      bright_harmonics=(None, 1.0, 40.0)),
    # a unilateral barrier on the signal so far (phys_core.coupled.barrier): a rattling bridge, a buzzing contact
    'contact': dict(threshold=(0.5, 0.0, 1.0), restitution=(0.6, 0.0, 1.0), env_s=(0.02, 0.001, 1.0), mix=(1.0, 0.0, 1.0)),
    # an instrument body: a measured body IR (`file`, with `source` and `licence`) or a statistical one, many resonances whose
    # count per kHz is constant, so they crowd together towards the top the way a violin or guitar body's modes do
    'body': dict(file=None, source=None, licence=None, modes_per_khz=(30.0, 1.0, 400.0), band=None, q=(25.0, 2.0, 400.0),
                 tilt_db_per_oct=(-3.0, -12.0, 6.0), seed=(0, 0, 2 ** 31 - 1), mix=(1.0, 0.0, 1.0)),
    'none': dict(),
}
EVENTS = {
    'single': dict(at=(0.0, 0.0, 600.0)),
    'periodic': dict(period=(1.0, 0.002, 600.0), jitter=(0.0, 0.0, 1.0), start=(0.0, 0.0, 600.0), end=None),
    'poisson': dict(rate=(1.0, 0.01, 4000.0), start=(0.0, 0.0, 600.0), end=None),
    'gamma': dict(rate=(1.0, 0.01, 4000.0), shape=(2.0, 0.2, 50.0), start=(0.0, 0.0, 600.0), end=None),
    'cluster': dict(rate=(0.5, 0.01, 100.0), per=(5.0, 1.0, 500.0), spread=(0.2, 0.001, 30.0), start=(0.0, 0.0, 600.0), end=None),
    'bounce': dict(at=(0.0, 0.0, 600.0), gap=(0.4, 0.005, 5.0), restitution=(0.7, 0.05, 0.99), n=(12, 1, 60)),
    'sequence': dict(times=None, levels=None),
    'continuous': dict(),
}
VOICE_KEYS = {'name', 'gain_db', 'excite', 'resonator', 'events', 'vary', 'control', 'variants', 'note'}
VARY_KEYS = {'size', 'pitch_exp', 'amp_exp', 'level_spread_db'}
SIZE_KEYS = {'dist': 'none', 'sigma': 0.2, 'rate_mm_h': 5.0, 'min': 0.3, 'max': 3.0}
CONTROL_ITEM = {'curve': {'points'}, 'lfo': {'hz', 'depth_db', 'shape', 'phase'}, 'ou': {'sigma_db', 'tau_s', 'mean_db'},
                'env': {'attack', 'hold', 'decay_tau'}}
CONTROL_KEYS = {'gain_db', 'pitch'}


def get_path(model, path):
    """Value at a dotted path such as "voices.0.resonator.f1"."""
    cur = model
    for part in path.split('.'):
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    return cur


def set_path(model, path, value):
    parts = path.split('.')
    cur = model
    for part in parts[:-1]:
        cur = cur[int(part)] if isinstance(cur, list) else cur[part]
    last = parts[-1]
    if isinstance(cur, list):
        cur[int(last)] = value
    else:
        cur[last] = value


def _spec_default(v):
    return v[0] if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else v


def _check_params(where, given, spec, out):
    for k in given:
        if k not in spec:
            out.append(f'{where}: unknown key "{k}" (known: {", ".join(spec) or "none"})')
    for k, v in given.items():
        d = spec.get(k)
        if isinstance(d, tuple) and len(d) == 3 and all(isinstance(x, (int, float)) for x in d):
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                out.append(f'{where}.{k}: needs a number, got {v!r}')
            elif not d[1] <= v <= d[2]:
                out.append(f'{where}.{k}={v}: outside the allowed range {d[1]} to {d[2]}')
        elif k == 'law' and v not in CHOICES['law']:
            out.append(f'{where}.law "{v}": use one of {", ".join(CHOICES["law"])}')
        elif k == 'color' and v not in CHOICES['color']:
            out.append(f'{where}.color "{v}": use one of {", ".join(CHOICES["color"])}')


def problems(model):
    """Every problem of a model (empty = good). Unknown keys, bad ranges, missing parts, and a work estimate over the limit."""
    out = []
    if not isinstance(model, dict):
        return ['a model is an object {"seconds": ..., "voices": [...]}']
    for k in model:
        if k not in ('seconds', 'voices', 'note', 'free', 'allow_heavy'):
            out.append(f'model: unknown key "{k}" (known: seconds, voices, note, free, allow_heavy)')
    voices = model.get('voices')
    if not isinstance(voices, list) or not voices:
        return out + ['model: "voices" must be a non-empty list']
    if len(voices) > MAX_VOICES:
        out.append(f'model: {len(voices)} voices, the limit is {MAX_VOICES}')
    sec = model.get('seconds', 1.0)
    if not isinstance(sec, (int, float)) or not 0.02 <= sec <= 3600:
        out.append(f'model.seconds={sec!r}: use a number from 0.02 to 3600')
    for i, v in enumerate(voices):
        w = f'voice {i}' + (f' "{v.get("name")}"' if isinstance(v, dict) and v.get('name') else '')
        if not isinstance(v, dict):
            out.append(f'{w}: must be an object')
            continue
        out += [f'{w}: unknown key "{k}" (known: {", ".join(sorted(VOICE_KEYS))})' for k in v if k not in VOICE_KEYS]
        ex, rs, ev = v.get('excite'), v.get('resonator', {'kind': 'none'}), v.get('events', {'kind': 'single'})
        for label, part, table in (('excite', ex, EXCITE), ('resonator', rs, RESONATOR), ('events', ev, EVENTS)):
            if not isinstance(part, dict) or part.get('kind') not in table:
                out.append(f'{w}.{label}: needs "kind" one of {", ".join(table)}' + (' (excite is required)' if part is None else ''))
                continue
            _check_params(f'{w}.{label}', {k: x for k, x in part.items() if k != 'kind'}, table[part['kind']], out)
        if isinstance(rs, dict) and rs.get('kind') == 'modal':
            law = rs.get('law', 'string')
            if law == 'free' and not rs.get('ratios'):
                out.append(f'{w}.resonator: law "free" needs "ratios": [1, 2.3, ...]')
            if rs.get('ratios') and (not isinstance(rs['ratios'], list) or not all(isinstance(x, (int, float)) and x > 0 for x in rs['ratios'])):
                out.append(f'{w}.resonator.ratios: a list of positive numbers')
        if isinstance(rs, dict) and rs.get('kind') == 'formant':
            fm = rs.get('formants')
            if not (isinstance(fm, list) and fm and all(isinstance(f, list) and len(f) in (2, 3) and f[0] > 20 and f[1] > 1 for f in fm)):
                out.append(f'{w}.resonator.formants: [[freq_hz, bandwidth_hz, gain(optional)], ...]')
        if isinstance(rs, dict) and rs.get('kind') == 'bubble' and rs.get('radius_mm') is None and rs.get('f_hz') is None:
            out.append(f'{w}.resonator: bubble needs "radius_mm" or "f_hz"')
        if isinstance(ev, dict) and ev.get('kind') == 'sequence' and not (isinstance(ev.get('times'), list) and ev['times']):
            out.append(f'{w}.events: sequence needs "times": [seconds, ...]')
        if isinstance(ex, dict) and ex.get('kind') in ('impact', 'burst') and isinstance(ev, dict) and ev.get('kind') == 'continuous':
            out.append(f'{w}: an {ex["kind"]} excitation is an event; use events.kind other than "continuous"')
        if isinstance(ex, dict) and ex.get('kind') == 'friction' and isinstance(ev, dict) and ev.get('kind') != 'continuous':
            out.append(f'{w}: friction runs for the whole voice; use events.kind "continuous"')
        va = v.get('vary', {})
        if isinstance(va, dict):
            out += [f'{w}.vary: unknown key "{k}" (known: {", ".join(sorted(VARY_KEYS))})' for k in va if k not in VARY_KEYS]
            sz = va.get('size') or {}
            out += [f'{w}.vary.size: unknown key "{k}"' for k in sz if k not in SIZE_KEYS]
            if sz.get('dist', 'none') not in CHOICES['size_dist']:
                out.append(f'{w}.vary.size.dist "{sz.get("dist")}": use one of {", ".join(CHOICES["size_dist"])}')
            for k in ('pitch_exp', 'amp_exp', 'level_spread_db'):
                if k in va and not isinstance(va[k], (int, float)):
                    out.append(f'{w}.vary.{k}: needs a number')
        ctl = v.get('control', {})
        if isinstance(ctl, dict):
            out += [f'{w}.control: unknown key "{k}" (known: {", ".join(sorted(CONTROL_KEYS))})' for k in ctl if k not in CONTROL_KEYS]
            for key in CONTROL_KEYS & set(ctl):
                if key == 'pitch':
                    if not (isinstance(ev, dict) and ev.get('kind') == 'continuous' and isinstance(ex, dict) and ex.get('kind') == 'periodic'):
                        out.append(f'{w}.control.pitch: only for a continuous voice with a periodic excitation (an engine, a siren)')
                    if not (isinstance(ctl['pitch'], list) and all(isinstance(i, dict) and i.get('kind') == 'curve' for i in ctl['pitch'])):
                        out.append(f'{w}.control.pitch: a list of curve items; values are frequency multipliers (1 = unchanged)')
                for j, item in enumerate(ctl[key] if isinstance(ctl[key], list) else [ctl[key]]):
                    kind = item.get('kind') if isinstance(item, dict) else None
                    if kind not in CONTROL_ITEM:
                        out.append(f'{w}.control.{key}[{j}]: "kind" one of {", ".join(CONTROL_ITEM)}')
                    else:
                        out += [f'{w}.control.{key}[{j}]: unknown key "{k}"' for k in item if k != 'kind' and k not in CONTROL_ITEM[kind]]
                        if kind == 'curve' and not (isinstance(item.get('points'), list) and len(item['points']) >= 2):
                            out.append(f'{w}.control.{key}[{j}]: curve needs "points": [[seconds, value], ...] (two or more)')
    for path, rng_ in (model.get('free') or {}).items():
        try:
            val = get_path(model, path)
        except (KeyError, IndexError, TypeError):
            out.append(f'model.free "{path}": no such parameter')
            continue
        if not (isinstance(rng_, list) and len(rng_) == 2 and rng_[0] < rng_[1]):
            out.append(f'model.free "{path}": needs [min, max] with min < max')
        elif not isinstance(val, (int, float)):
            out.append(f'model.free "{path}": value {val!r} is not a number')
        elif not rng_[0] <= val <= rng_[1]:
            out.append(f'model.free "{path}": value {val} is outside its range {rng_}')
    if not out:
        work = work_estimate(model)
        if work > MAX_WORK and not model.get('allow_heavy'):
            out.append(f'model: estimated work {work:.2e} is above the limit {MAX_WORK:.0e}; lower rate, n, t60 or seconds, use fewer voices, or set "allow_heavy": true to render it anyway')
    return out


DEFAULT_VOICES = [dict(name='bed', excite=dict(kind='noise', color='pink'), resonator=dict(kind='bandpass', band=[200.0, 4000.0]),
                       events=dict(kind='continuous'))]      # what a model layer with no voices plays: a plain pink-noise bed


# ------------------------------------------------------------------------------------------------ helpers
def _rng(seed, i, j=0):
    return np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, i, j]))


def _d(part, table):
    """Parameters of a part with defaults filled in."""
    base = {k: _spec_default(v) for k, v in table[part['kind']].items()}
    base.update({k: v for k, v in part.items() if k != 'kind'})
    return base


def _expected_events(ev, sec):
    k = ev['kind']
    if k in ('single', 'continuous'):
        return 1
    if k == 'periodic':
        return max(1.0, (sec - ev.get('start', 0.0)) / ev['period'])
    if k in ('poisson', 'gamma'):
        return max(1.0, ev['rate'] * sec)
    if k == 'cluster':
        return max(1.0, ev['rate'] * ev['per'] * sec)
    if k == 'bounce':
        return ev['n']
    return len(ev.get('times') or [1])


def _ring_s(rs):
    if rs['kind'] == 'modal':
        return min(MAX_RING_S, rs['t60'] * 1.2)
    if rs['kind'] == 'bubble':
        return min(1.0, rs['t60'] * 1.2)
    if rs['kind'] == 'waveguide':
        return min(MAX_RING_S, rs['t60'] * rs['decay_scale'] * 1.2)
    return 0.15


def work_estimate(model):
    """Rough multiply-adds: variants x modes x samples to build, plus events x ring samples to place."""
    sec = float(model.get('seconds', 1.0))
    total = 0.0
    for v in model['voices']:
        ex = _d(v['excite'], EXCITE)
        rs = _d(v.get('resonator', {'kind': 'none'}), RESONATOR) | {'kind': v.get('resonator', {'kind': 'none'})['kind']}
        ev = _d(v.get('events', {'kind': 'single'}), EVENTS) | {'kind': v.get('events', {'kind': 'single'})['kind']}
        modes = rs['n'] if rs['kind'] == 'modal' else (3 * int(rs['strings']) if rs['kind'] == 'waveguide' else 2)
        if ev['kind'] == 'continuous':
            total += modes * sec * SR * 4
            continue
        ring = _ring_s(rs) + (ex.get('tau') or 0.05) * 3 + float(ex.get('hold', 0) or 0)
        length = ring * SR
        total += v.get('variants', 16) * modes * length * 4 + _expected_events(ev, sec) * length
    return total


def _colored_noise(rng, n, color):
    if color == 'white' or n < 16:
        return rng.standard_normal(n)
    # Shaped over a fast FFT length (2-3-5 smooth) and cut to n: a note's own length often has a large prime factor,
    # where pocketfft spent ~35 ms per note. The noise is the same process (stationary, same colour, unit variance);
    # its samples differ from a render shaped over exactly n.
    m = _fast_len(n)
    x = rng.standard_normal(m)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(m)
    f[0] = f[1]
    X *= f ** (-0.5 if color == 'pink' else -1.0)
    y = np.fft.irfft(X, m)[:n]
    return y / (np.std(y) + 1e-12)


def _fast_len(n):
    import scipy.fft
    return int(scipy.fft.next_fast_len(int(n), real=True))


def _band(x, band, sr, order=2):
    if not band:
        return x
    return _resonate.bandpass(x, band[0], band[1], sr, order)


def _interp_curve(points, t, default=0.0):
    pts = sorted((float(a), float(b)) for a, b in points)
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts]) if pts else np.full_like(t, default)


def _interp_curve_frac(points, t, dur_s):
    """A curve whose x is a fraction of the note length (0..1), interpolated in real seconds.

    A fixed absolute curve is wrong for a voice that must swell and release inside each written note: a 5 s
    note is cut mid-release and a 22 s note holds at full level for 12 s then falls. Fraction points let the
    shape fit notes of any length. Points may also carry a negative x (seconds before the end), resolved
    against dur_s: [[0, -18], [0.25, -3], [0.85, 0], [-1.2, -55]] reads as attack to a quarter, hold, then
    release over the last 1.2 s."""
    if dur_s <= 0:
        return _interp_curve(points, t)
    secs = [(float(a) * dur_s if a >= 0 else dur_s + float(a), float(b)) for a, b in points]
    return _interp_curve(secs, t)


# ------------------------------------------------------------------------------------------------ excitation
def _envelope(n, sr, attack, tau, hold):
    t = np.arange(n) / sr
    e = np.ones(n)
    if attack and attack > 0:
        e *= np.clip(t / attack, 0, 1)
    if tau:
        e *= np.where(t < hold, 1.0, np.exp(-(t - hold) / tau))
    return e


def excitation(ex, dur, sr, rng, pitch=1.0, speed_scale=1.0):
    """The raw excitation signal for `dur` seconds (an impact is a short pulse then zeros)."""
    n = max(1, int(round(dur * sr)))
    k = ex['kind']
    if k == 'impact':
        # (t/tau) exp(1 - t/tau), peak 1 at t = tau, spectral maximum at 1/tau: a damped contact force without the
        # nulls the one-cycle 1 - cos carries at every multiple of 1/tau (FoleyAutomatic, impact force, shape changed)
        return _excite.impact_pulse(ex['tau'], sr, n)
    if k == 'burst':
        x = _colored_noise(rng, n, ex['color']) * np.exp(-np.arange(n) / sr / ex['tau'])
        return x / (np.abs(x).max() + 1e-12) * 0.2
    if k == 'noise':
        x = _band(_colored_noise(rng, n, ex['color']), ex['band'], sr)
        return x * _envelope(n, sr, ex['attack'], ex['tau'], ex['hold'])
    if k == 'periodic':
        f0 = ex['f0'] * pitch
        if ex['glide']:
            g0, g1 = ex['glide']
            f = g0 * (g1 / g0) ** (np.arange(n) / max(n - 1, 1)) * pitch
        else:
            # `pitch` may be a multiplier array (a vibrato, a siren curve): a periodic source has to follow it
            # sample by sample, so the frequency is an array here whenever one was given.
            f = np.asarray(f0, dtype=float)
            f = np.full(n, float(f)) if f.ndim == 0 else np.resize(f, n)
        if ex['jitter']:
            f = f * (1 + ex['jitter'] * _boxcar(rng.standard_normal(n), max(1, sr // 200)))
        ph = np.cumsum(2 * np.pi * f / sr)
        nh = int(min(ex['harmonics'], max(1, (sr / 2 - 200) / max(f.max(), 1.0))))
        # 1/n^rolloff, not 1/n: `rolloff` above 1 steepens the source's spectrum (a reed at a soft dynamic, a bow
        # barely moving), below 1 flattens it. excite.build_exciter raises it at low velocity when the preset declares
        # `velocity.brightness`, which is the only way a hard note gets measurably brighter instead of only louder.
        ro = float(ex.get('rolloff', 1.0))
        x = sum(np.sin(h * ph) / (h ** ro) for h in range(1, nh + 1))
        x = x / (np.std(x) + 1e-12)
        if ex['noise_mix'] > 0:                                   # a rough, breathy source: harmonic part and noise in this ratio
            x = (1 - ex['noise_mix']) * x + ex['noise_mix'] * rng.standard_normal(n)
        if ex['am_hz'] > 0:                                       # a pulse train: amplitude gated at am_hz (calls of frogs, insects, rattles)
            gate = 0.5 * (1 + np.sin(2 * np.pi * ex['am_hz'] * np.arange(n) / sr - np.pi / 2))
            x = x * ((1 - ex['am_depth']) + ex['am_depth'] * gate ** 2)
        return x * _envelope(n, sr, ex['attack'], ex['tau'], ex['hold'])
    if k == 'friction':
        # surface profile = noise with power spectrum ~ omega^beta; read at the contact speed (the needle model of the paper)
        beta = ex['beta']
        L = max(n * 2, sr)
        X = np.fft.rfft(rng.standard_normal(L))
        f = np.fft.rfftfreq(L)
        f[0] = f[1]
        X *= np.abs(f) ** (beta / 2.0)
        prof = np.fft.irfft(X, L)
        prof /= np.std(prof) + 1e-12
        t = np.arange(n) / sr
        v = _interp_curve(ex['speed_curve'], t) if ex['speed_curve'] else np.full(n, float(ex['speed']))
        v = np.clip(v, 0.0, 8.0) * speed_scale
        pos = np.cumsum(v)
        x = np.interp(pos % L, np.arange(L), prof)
        x *= np.clip(v, 0, None) ** ex['amp_exp']
        if ex['slip_hz'] > 0 and ex['slip_depth'] > 0:
            saw = (t * ex['slip_hz']) % 1.0
            x *= 1 - ex['slip_depth'] * saw
        return x
    if k == 'blow':
        env = _envelope(n, sr, ex['attack'], ex['tau'], ex['hold'])
        x = np.full(n, float(ex['pressure']))
        if ex['noise_mix'] > 0:                                   # turbulence at the lips: a share of the pressure, not added hiss
            x = x * (1.0 + ex['noise_mix'] * _band(rng.standard_normal(n), [200.0, 6000.0], sr))
        return x * env
    raise ValueError(f'unknown excitation {k}')


# ------------------------------------------------------------------------------------------------ resonators
def mode_ratios(rs):
    n = int(rs['n'])
    law = rs['law']
    if rs.get('ratios'):
        r = np.asarray(rs['ratios'], float)
        return r[:n] if len(r) >= n else np.concatenate([r, r[-1] * (1 + np.arange(1, n - len(r) + 1) * 0.5)])
    if law == 'string':
        return np.arange(1, n + 1, dtype=float)
    if law == 'tube_closed':
        return np.arange(1, 2 * n, 2, dtype=float)
    if law == 'bar':                                     # free-free bar: measured first five, then ((2m+1)/3)^2 for mode m
        first = [1.0, 2.757, 5.404, 8.933, 13.34]
        # k counts from zero, the law counts modes from one: mode 6 is (13/3)^2, not (11/3)^2 (which is mode 5 again)
        return np.array(first[:n] + [((2 * (k + 1) + 1) / 3.0) ** 2 for k in range(len(first), n)], float)
    if law == 'membrane':                                # circular membrane: first six zeros of J_mn over the first, then spaced by .35
        first = [1.0, 1.594, 2.136, 2.296, 2.653, 2.918]
        return np.array(first[:n] + [2.918 + 0.35 * (k - 5) for k in range(len(first), n)], float)
    if law == 'power':
        return np.arange(1, n + 1, dtype=float) ** rs['exponent']
    raise ValueError(f'unknown mode law {law}')


def modal_bank(x, rs, sr, rng, pitch=1.0, vel_norm=0.7):
    """Drive a bank of damped resonators with x. An impulse in gives sum a_n exp(-d_n t) sin(2 pi f_n t)  (FoleyAutomatic eq. 1)."""
    ratios = mode_ratios(rs)
    f = rs['f1'] * pitch * ratios
    keep = f < sr / 2 - 200
    f, ratios = f[keep], ratios[keep]
    if len(f) == 0:
        return x * 0.0
    t60 = np.maximum(rs['t60'] * (ratios ** (-rs['damp_exp'])), 0.002)
    d = 6.907755 / t60
    gains = ratios ** (-rs['gain_exp'])
    if rs['strike_spread'] > 0:
        gains = gains * np.exp(rng.standard_normal(len(f)) * rs['strike_spread'])
    gains = gains / (gains.max() + 1e-12)
    droop = float(rs.get('pitch_droop_cents') or 0.0)
    if droop:
        # the head's tension falls back as it rings: every mode starts `droop` cents sharp (scaled by how hard it was struck,
        # the waveguide's law) and settles with `droop_tau`. A fixed bank cannot move, so this is its own recursion.
        floor = float(rs.get('droop_vel_floor', 0.0))
        v = float(np.clip(vel_norm, 0.0, 1.0))
        cents = droop * (max(v - floor, 0.0) / max(1.0 - floor, 1e-6)) ** 2
        t = np.arange(len(x)) / float(sr)
        mult = 2.0 ** (cents * np.exp(-t / float(rs.get('droop_tau', 0.08))) / 1200.0)
        return _coupled.sweep_modes(np.ascontiguousarray(x, dtype=np.float64), float(rs['f1'] * pitch),
                                    np.ascontiguousarray(ratios, dtype=np.float64), np.ascontiguousarray(d, dtype=np.float64),
                                    np.ascontiguousarray(gains, dtype=np.float64), mult, float(sr))
    if _RS_RES is not None and getattr(x, 'dtype', None) == np.float64 and np.ndim(x) == 1:
        co = []
        for fn, dn, an in zip(f, d, gains):
            r = math.exp(-dn / sr)
            th = 2 * math.pi * fn / sr
            co.append([0.0, r * math.sin(th), 0.0, -2 * r * math.cos(th), r * r, float(an)])
        return _RS_RES(np.ascontiguousarray(x), np.asarray(co, dtype=np.float64))
    y = np.zeros(len(x))
    for fn, dn, an in zip(f, d, gains):
        r = math.exp(-dn / sr)
        th = 2 * math.pi * fn / sr
        y += an * lfilter([0.0, r * math.sin(th)], [1.0, -2 * r * math.cos(th), r * r], x)
    return y



# ------------------------------------------------------------------------------------------------ waveguide strings
@njit(fastmath=True)
def _waveguide_string_jit(x, f0, sr, comp, stiffness, brightness, loop_gain, droop_cents, droop_tau, n_out):
    """One struck string as a digital waveguide (Smith 1992, Karplus-Strong family), `n_out` samples.

    The loop is: a delay line of N samples, a first-order Thiran all-pass for the fractional part, a first-order
    dispersion all-pass (string stiffness), a one-pole low-pass (the string's frequency-dependent loss) and a gain
    that sets the fundamental's T60. `x` is injected into the loop every sample.

      Thiran:      H(z) = (c + z^-1) / (1 + c z^-1),   c = (1 - d) / (1 + d)   -> a delay of d samples at DC
      dispersion:  the same section with the stiffness coefficient a < 0; high partials arrive early (sharp, metallic)
      loss:        y[n] = b y_in[n] + (1 - b) y[n-1]  with b = brightness, a harder strike is brighter
      pitch:       the loop delay is sr/f(t) - `comp`, where `comp` is the phase delay the two filters add at f0 and
                   f(t) = f0 * 2^(droop_cents * exp(-t/droop_tau) / 1200): the tension of a hard strike, easing off
    """
    out = np.zeros(n_out)
    nbuf = int(sr / max(f0, 1.0)) + 16
    buf = np.zeros(nbuf)
    wp = 0
    ln2_1200 = 0.5776226504666211e-3          # ln(2)/1200
    th_x1 = 0.0
    th_y1 = 0.0
    ds_x1 = 0.0
    ds_y1 = 0.0
    lp_y1 = 0.0
    for n in range(n_out):
        t = n / sr
        cents = droop_cents * np.exp(-t / droop_tau) if droop_cents != 0.0 else 0.0
        f = f0 * np.exp(cents * ln2_1200)
        dt = sr / f - comp
        if dt < 1.6:
            dt = 1.6
        if dt > nbuf - 3:
            dt = nbuf - 3
        ni = int(dt - 0.5)
        d = dt - ni                           # in [0.5, 1.5): the range where a first-order Thiran section is well behaved
        c = (1.0 - d) / (1.0 + d)
        u = buf[(wp - ni) % nbuf]
        v = c * u + th_x1 - c * th_y1         # Thiran all-pass
        th_x1 = u
        th_y1 = v
        w = stiffness * v + ds_x1 - stiffness * ds_y1   # dispersion all-pass
        ds_x1 = v
        ds_y1 = w
        lp_y1 = brightness * w + (1.0 - brightness) * lp_y1   # loop loss
        s = x[n] + loop_gain * lp_y1 if n < x.shape[0] else loop_gain * lp_y1
        buf[wp] = s
        wp = (wp + 1) % nbuf
        out[n] = s
    return out


def _phase_delay(num, den, w):
    """Phase delay in samples of the first-order section (num, den) at radian frequency w."""
    z = np.exp(-1j * w)
    h = (num[0] + num[1] * z) / (den[0] + den[1] * z)
    return float(-np.angle(h) / w)


def _loop_budget(f0, sr, stiffness, brightness, t60):
    """(comp, loop_gain): the phase delay the loop filters add at f0, and the loop gain that gives the fundamental `t60`."""
    w0 = 2.0 * math.pi * f0 / sr
    comp = (_phase_delay([brightness, 0.0], [1.0, -(1.0 - brightness)], w0)
            + _phase_delay([stiffness, 1.0], [1.0, stiffness], w0))
    z = np.exp(-1j * w0)
    lp_mag = abs(brightness / (1.0 - (1.0 - brightness) * z))
    want = 10.0 ** (-3.0 / (max(t60, 1e-3) * f0))           # -60 dB over t60, one trip round the loop per period
    return comp, float(min(want / max(lp_mag, 1e-6), _LOOP_GAIN_MAX))


def _open_loss(f0, sr, brightness, t60):
    """The loop's low-pass coefficient for this note: `brightness`, unless that filter alone would take more from the
    fundamental per period than the declared T60 allows.

    A one-pole loss filter with a fixed coefficient is a fixed corner in Hz, so the higher the note, the closer its own
    fundamental sits to the corner: at 1.2 kHz a coefficient of 0.3 already takes 10 % per trip round the loop, the gain
    that would restore the T60 is above 1 and is capped, and the string dies in a few dozen periods while the body voice
    rings on with the wrong pitch (the render check of 2026-12-13). A short string loses its upper partials fast, but not
    its fundamental, so the filter opens until the fundamental can keep the declared T60; a note whose budget fits is
    rendered with exactly the declared brightness."""
    want = 10.0 ** (-3.0 / (max(t60, 1e-3) * f0))
    w0 = 2.0 * math.pi * f0 / sr
    c = math.cos(w0)
    b = float(brightness)

    def mag(bb):
        a = 1.0 - bb
        return bb / math.sqrt(max(1.0 - 2.0 * a * c + a * a, 1e-18))
    if want / max(mag(b), 1e-6) <= _LOOP_GAIN_MAX:
        return b
    lo, hi = b, 0.999
    for _ in range(40):                                       # |H(w0)| rises monotonically with the coefficient
        mid = 0.5 * (lo + hi)
        if want / mag(mid) <= _LOOP_GAIN_MAX:
            hi = mid
        else:
            lo = mid
    return hi


_LOOP_GAIN_MAX = 0.99995


def waveguide_course(x, rs, sr, rng, pitch=1.0, vel_norm=0.7):
    """A course of `strings` unison strings struck together by the exciter `x`; returns len(x) samples.

    - strike position: the exciter is combed, x[n] - x[n - beta T], which is the (1 - z^-beta T) of a string plucked at the
      fraction beta of its length: modes with a node there are not excited. `strike_jitter` moves beta a little per hit.
    - unison: each string sits `detune_cents` apart (symmetric about the written pitch) plus a slow random drift, so the
      course beats and shimmers instead of summing to one sine.
    - mallet roll: a hammer does not strike the strings at one instant; string k is struck `roll_min_ms`-`roll_max_ms`
      after string k-1.
    - hard strike: sharper (pitch droop, `pitch_droop_cents` x ((v - floor)/(1 - floor))^2) and brighter (loss b) and,
      through `stiffness`, a little more inharmonic.
    """
    n = len(x)
    f1 = float(rs['f1']) * float(pitch)
    if n == 0 or f1 <= 0 or f1 >= sr / 4:
        return np.zeros(n)
    v = float(np.clip(vel_norm, 0.0, 1.0))
    ns = int(rs['strings'])
    bright = float(np.clip(rs['bright_floor'] + rs['bright_span'] * v ** rs['bright_exp'], 0.05, 0.65))
    stiff = float(np.clip(rs['stiffness'] * (0.6 + 0.4 * v), -0.25, 0.0))
    floor = float(rs['droop_vel_floor'])
    droop = float(rs['pitch_droop_cents']) * (max(v - floor, 0.0) / max(1.0 - floor, 1e-6)) ** 2
    t60 = float(rs['t60']) * float(rs['decay_scale'])
    beta = float(np.clip(rs['strike_ratio'] * (1.0 + rs['strike_jitter'] * rng.standard_normal()), 0.02, 0.5))
    comb = max(1, int(round(beta * sr / f1)))
    xc = x.astype(float).copy()
    xc[comb:] -= x[:-comb] if comb < n else 0.0
    offs = np.linspace(-1.0, 1.0, ns) if ns > 1 else np.zeros(1)
    lo, hi = sorted((float(rs['roll_min_ms']), float(rs['roll_max_ms'])))
    gaps = rng.uniform(lo, hi, max(ns - 1, 0)) * 1e-3
    start = np.concatenate([[0.0], np.cumsum(gaps)])
    # A roll that spreads the course over more than a quarter of the period strikes the last string against the first:
    # at 1.1 kHz a 0.5 ms gap is half a cycle and the two fundamentals cancel for as long as their detuning takes to beat
    # back (about a second for 1.5 cents). The hand cannot be faster, but the strings are coupled at the bridge and pull
    # towards the in-phase motion (Weinreich 1977), so above that frequency the course is struck within a quarter period.
    # Below it (the roll shorter than T/4) nothing changes.
    span, quarter = float(start[-1]), 0.25 / f1
    if span > quarter:
        start = start * (quarter / span)
    y = np.zeros(n)
    for k in range(ns):
        cents = offs[k] * float(rs['detune_cents']) + float(rs['detune_drift_cents']) * rng.standard_normal()
        fk = f1 * 2.0 ** (cents / 1200.0)
        bk = _open_loss(fk, sr, bright, t60)
        comp, lg = _loop_budget(fk, sr, stiff, bk, t60)
        lag = int(round(start[k] * sr))
        xk = np.concatenate([np.zeros(lag), xc])[:n] if lag else xc
        xk_c = np.ascontiguousarray(xk, dtype=np.float64)
        if float(rs.get('contact', 0.0)) > 0.0:
            depth = float(rs['contact'])
            if rs.get('contact_at_hz'):
                depth *= min(1.0, float(rs['contact_at_hz']) / fk)
            y += _coupled.contact_string(xk_c, fk, float(sr), comp, stiff, bk, lg, droop, float(rs['droop_tau']),
                                         depth, float(rs.get('contact_offset', 0.0)),
                                         float(rs.get('contact_env_s', 0.02)), n)
            continue
        from spatial_hrtf import _rust_ops
        got = _rust_ops.wg_string_f64(xk_c, fk, float(sr), comp, stiff, bk, lg,
                                      droop, float(rs['droop_tau']), n)
        y += (got if got is not None else _waveguide_string_jit(xk_c, fk, float(sr), comp, stiff, bk, lg,
                                                                 droop, float(rs['droop_tau']), n))
    return y / ns


def bubble_event(rs, dur, sr, pitch=1.0):
    """Minnaert bubble: f = 3.26 / r (r in metres), a decaying sine whose pitch rises a little (the bubble shrinks as it rings)."""
    f_hz = rs['f_hz'] if rs.get('f_hz') else 3.26 / (float(rs['radius_mm']) * 1e-3)
    return _resonate.bubble(f_hz, rs['t60'], dur, sr, rs['rise'], pitch)


_BODY_CACHE = {}


def body_ir(rs, sr):
    """The impulse response of a `body` stage, unit energy, cached per parameter set.

    Measured: a WAV (mono or summed to mono, resampled), refused without `source` and `licence`. Statistical: N =
    modes_per_khz x bandwidth resonances, frequencies uniform in Hz (so their density per octave doubles every octave, as
    in a real body), Rayleigh-distributed gains with random sign under a `tilt_db_per_oct` slope, each decaying with its
    own Q. Starting values, not a measurement of any instrument: a project that has a body IR should declare the file."""
    if rs.get('file') and (not str(rs.get('source') or '').strip() or not str(rs.get('licence') or '').strip()):
        raise ValueError('a body IR file needs "source" and "licence" (a recording with no stated licence is not used)')
    key = (rs.get('file'), rs.get('modes_per_khz'), tuple(rs.get('band') or ()), rs.get('q'), rs.get('tilt_db_per_oct'),
           rs.get('seed'), int(sr))
    hit = _BODY_CACHE.get(key)
    if hit is not None:
        return hit
    if rs.get('file'):
        import soundfile as sf
        ir, fsr = sf.read(str(rs['file']), dtype='float64', always_2d=True)
        ir = ir.mean(axis=1)
        if int(fsr) != int(sr):
            from math import gcd
            from scipy.signal import resample_poly
            g = gcd(int(sr), int(fsr))
            ir = resample_poly(ir, int(sr) // g, int(fsr) // g)
    else:
        rng = np.random.default_rng(int(rs.get('seed') or 0))
        lo, hi = (rs.get('band') or (150.0, 8000.0))
        hi = min(float(hi), sr / 2 - 500.0)
        n = int(min(2000, max(1, float(rs.get('modes_per_khz', 30.0)) * (hi - float(lo)) / 1000.0)))
        f = np.sort(rng.uniform(float(lo), hi, n))
        q = float(rs.get('q', 25.0))
        g = rng.rayleigh(1.0, n) * rng.choice([-1.0, 1.0], n) * 10 ** (float(rs.get('tilt_db_per_oct', -3.0)) * np.log2(f / float(lo)) / 20.0)
        dur = min(0.6, 6.9 * q / (np.pi * f[0]))
        t = np.arange(int(dur * sr)) / sr
        ir = np.zeros(len(t))
        for fi, gi in zip(f, g):
            ir += gi * np.exp(-np.pi * fi / q * t) * np.sin(2 * np.pi * fi * t)
    ir = ir / (np.sqrt(np.sum(ir ** 2)) + 1e-12)
    _BODY_CACHE[key] = ir
    return ir


def reed_bore_comp(bright, f0, sr, conical):
    """Samples the loop's own filter and the write-then-read order add to the bore, at f0: the delay to take off the length."""
    w0 = 2.0 * math.pi * f0 / sr
    lp = _phase_delay([bright, 0.0], [1.0, -(1.0 - bright)], w0)
    # each line is read before it is written and read by linear interpolation; the rest is measured: the residual that
    # leaves every note of a 44-96 scan within 10 cents (validate_world_instruments.py --scan) is 1.5 samples a period
    return (0.5 * lp + 1.5) if not conical else (lp + 1.5)


def reed_bore(x, rs, sr, pitch=1.0):
    """A reed and its bore driven by the mouth pressure `x`; `pitch` (a number or a per-sample array) moves the bore length,
    which is how a vibrato or a glide reaches a reed instrument."""
    n = len(x)
    if n == 0:
        return np.zeros(0)
    conical = 1 if rs.get('bore', 'conical') == 'conical' else 0
    f0 = float(rs['f1']) * 2.0 ** (float(rs.get('tune_cents', 0.0)) / 1200.0)
    pa = np.asarray(pitch, dtype=np.float64)
    f = np.full(n, f0) * (np.resize(pa, n) if pa.ndim else float(pa))
    bright = float(rs['bright'])
    k = rs.get('bright_harmonics')
    if k:
        # the bore's loss as a cutoff `k` harmonics above the note: a longer bore loses more of its top on every round trip
        # (wall losses grow with length), and the second register then needs more gain than the first, which is what
        # keeps a reed on its written note at every pressure instead of jumping to the octave
        bright = 1.0 - math.exp(-2.0 * math.pi * float(k) * f0 / sr)
    comp = reed_bore_comp(bright, f0, sr, conical)
    return _coupled.reed_bore(np.ascontiguousarray(x, dtype=np.float64), np.ascontiguousarray(f), float(sr), conical,
                              float(rs['reed_offset']), float(rs['reed_slope']), float(rs['loss']), bright,
                              float(rs['position']), float(comp))


def resonate(x, rs, sr, rng, pitch=1.0, vel_norm=0.7):
    """One resonator stage. `vel_norm` (0..1) is the note's velocity: only a stage whose physics depends on how hard it is
    struck (a waveguide string) reads it."""
    k = rs['kind']
    if k == 'none':
        return x
    if k == 'modal':
        return modal_bank(x, rs, sr, rng, pitch, vel_norm)
    if k == 'waveguide':
        return waveguide_course(x, rs, sr, rng, pitch, vel_norm)
    if k == 'reed_bore':
        return reed_bore(x, rs, sr, pitch)
    if k == 'contact':
        mix = float(rs.get('mix', 1.0))
        y = _coupled.barrier(np.ascontiguousarray(x, dtype=np.float64), float(rs['threshold']), float(rs['restitution']),
                             float(rs['env_s']), float(sr))
        return (1.0 - mix) * x + mix * y
    if k == 'formant' and rs.get('move'):
        mv = rs['move']
        n = len(x)
        mult = _coupled.curve(mv.get('points'), n, sr) if mv.get('points') else np.ones(n)
        if mv.get('lfo_hz'):
            mult = mult * _coupled.lfo(mv['lfo_hz'], mv.get('lfo_cents', 0.0), n, sr, float(mv.get('lfo_phase', 0.0)))
        xc = np.ascontiguousarray(x, dtype=np.float64)
        y = np.zeros(n)
        for fm in rs['formants']:
            y += _coupled.sweep_formant(xc, float(fm[0]) * float(np.mean(pitch)), float(fm[1]),
                                        float(fm[2]) if len(fm) > 2 else 1.0, mult, float(sr))
        return y
    if k == 'body':
        mix = float(rs.get('mix', 1.0))
        if mix <= 0.0:
            return x
        from scipy.signal import fftconvolve
        y = fftconvolve(x, body_ir(rs, sr))[:len(x)]
        return (1.0 - mix) * x + mix * y
    if k == 'bandpass':
        lo, hi = rs['band']
        return _band(x, [lo * pitch, hi * pitch], sr, int(rs['order']))
    if k == 'formant':
        if _RS_RES is not None and getattr(x, 'dtype', None) == np.float64 and np.ndim(x) == 1 and rs['formants']:
            co = []
            for fm in rs['formants']:
                fc, bw = float(fm[0]) * pitch, float(fm[1])
                g = float(fm[2]) if len(fm) > 2 else 1.0
                r = math.exp(-math.pi * bw / sr)
                th = 2 * math.pi * min(fc, sr / 2 - 200) / sr
                co.append([1 - r, 0.0, 0.0, -2 * r * math.cos(th), r * r, g])
            return _RS_RES(np.ascontiguousarray(x), np.asarray(co, dtype=np.float64))
        y = np.zeros(len(x))
        for fm in rs['formants']:
            fc, bw = float(fm[0]) * pitch, float(fm[1])
            g = float(fm[2]) if len(fm) > 2 else 1.0
            r = math.exp(-math.pi * bw / sr)
            th = 2 * math.pi * min(fc, sr / 2 - 200) / sr
            y += g * lfilter([1 - r], [1.0, -2 * r * math.cos(th), r * r], x)
        return y
    raise ValueError(k)


# ------------------------------------------------------------------------------------------------ time processes
def event_times(ev, sec, rng):
    k = ev['kind']
    end = min(sec, ev.get('end') if ev.get('end') is not None else sec)
    if k == 'single':
        return np.array([ev['at']]), np.ones(1)
    if k == 'sequence':
        t = np.asarray(ev['times'], float)
        lv = np.asarray(ev['levels'], float) if ev.get('levels') else np.ones(len(t))
        if len(lv) != len(t):
            raise ValueError('sequence: "levels" needs one value per time')
        return t, lv
    if k == 'bounce':
        gaps = ev['gap'] * ev['restitution'] ** np.arange(ev['n'])
        times = ev['at'] + np.concatenate([[0.0], np.cumsum(gaps[:-1])])
        return times, ev['restitution'] ** np.arange(ev['n'])
    start = ev.get('start', 0.0)
    if k == 'periodic':
        t = np.arange(start, end, ev['period'])
        t = t + ev['jitter'] * ev['period'] * rng.standard_normal(len(t))
        return t, np.ones(len(t))
    if k in ('poisson', 'gamma'):
        shape = 1.0 if k == 'poisson' else ev['shape']
        mean_gap = 1.0 / ev['rate']
        n_est = int((end - start) * ev['rate'] * 1.5) + 20
        gaps = rng.gamma(shape, mean_gap / shape, n_est)
        t = start + np.cumsum(gaps)
        while t.size and t[-1] < end:
            t = np.concatenate([t, t[-1] + np.cumsum(rng.gamma(shape, mean_gap / shape, n_est))])
        t = t[t < end]
        return t, np.ones(len(t))
    if k == 'cluster':
        centres = start + np.cumsum(rng.exponential(1.0 / ev['rate'], int((end - start) * ev['rate'] * 1.5) + 10))
        centres = centres[centres < end]
        t = np.concatenate([c + ev['spread'] * np.abs(rng.standard_normal(max(1, rng.poisson(ev['per'])))) for c in centres]) if len(centres) else np.zeros(0)
        t = t[t < end]
        return np.sort(t), np.ones(len(t))
    raise ValueError(k)


def sample_sizes(vary, n, rng):
    """Relative sizes (mean about 1) for n events or variants. size ~ drop diameter, bubble radius, object scale."""
    sz = {**SIZE_KEYS, **(vary.get('size') or {})}
    dist = sz['dist']
    if dist == 'none':
        return np.ones(n)
    if dist == 'lognormal':
        s = np.exp(sz['sigma'] * rng.standard_normal(n))
    elif dist == 'exp':
        s = rng.exponential(1.0, n)
    else:                                                # Marshall-Palmer: N(D) ~ exp(-Lambda D), Lambda = 4.1 R^-0.21 per mm
        lam = 4.1 * max(sz['rate_mm_h'], 0.05) ** -0.21
        s = rng.exponential(1.0 / lam, n)
        s = np.clip(s, 0.05, 6.0)
    s = np.clip(s, sz['min'] * s.mean(), sz['max'] * s.mean()) if dist != 'marshall_palmer' else s
    return s / s.mean()


# ------------------------------------------------------------------------------------------------ control
def control_db(items, n, sr, rng, dur_s=None):
    """Sum of control items in dB over n samples (curve, lfo, ou, env).

    dur_s: the note length in seconds, for curves declared in fractions of it (`frac`): without it a
    fractional curve is read as absolute seconds, as before."""
    t = np.arange(n) / sr
    db = np.zeros(n)
    for it in (items if isinstance(items, list) else [items]):
        k = it['kind']
        if k == 'curve':
            db += _interp_curve_frac(it['points'], t, dur_s) if it.get('frac') else _interp_curve(it['points'], t)
        elif k == 'lfo':
            ph = it['phase'] * 2 * np.pi if 'phase' in it else rng.uniform(0, 2 * np.pi)
            wave = np.sin(2 * np.pi * it.get('hz', 0.2) * t + ph)
            if it.get('shape') == 'square':
                wave = np.sign(wave)
            db += it.get('depth_db', 3.0) * wave
        elif k == 'ou':                                  # Ornstein-Uhlenbeck: bounded random walk
            step = max(1, sr // 100)
            m = n // step + 2
            dt = step / sr
            th = 1.0 / max(it.get('tau_s', 3.0), 1e-3)
            sg = it.get('sigma_db', 3.0)
            x = np.zeros(m)
            z = rng.standard_normal(m)
            a = math.exp(-th * dt)
            s = sg * math.sqrt(1 - a * a)
            for i in range(1, m):
                x[i] = a * x[i - 1] + s * z[i]
            db += it.get('mean_db', 0.0) + np.interp(np.arange(n) / step, np.arange(m), x)
        elif k == 'env':
            e = _envelope(n, sr, it.get('attack', 0.0), it.get('decay_tau'), it.get('hold', 0.0))
            db += 20 * np.log10(np.maximum(e, 1e-5))
    return db


# ------------------------------------------------------------------------------------------------ rendering
def _prep_voice(v):
    ex = _d(v['excite'], EXCITE) | {'kind': v['excite']['kind']}
    rs0 = v.get('resonator', {'kind': 'none'})
    rs = _d(rs0, RESONATOR) | {'kind': rs0['kind']}
    ev0 = v.get('events', {'kind': 'single'})
    ev = _d(ev0, EVENTS) | {'kind': ev0['kind']}
    return ex, rs, ev, v.get('vary', {}) or {}, v.get('control', {}) or {}


def _event_buffer(ex, rs, sr, rng, size, vary):
    pitch = size ** -float(vary.get('pitch_exp', 1.0)) if size != 1 else 1.0
    ring = _ring_s(rs)
    if rs['kind'] == 'bubble':
        y = bubble_event(rs, ring, sr, pitch)
        return y / (np.abs(y).max() + 1e-12)
    dur = ring + (ex.get('tau') if ex['kind'] in ('noise', 'periodic') and ex.get('tau') else 0) * 3 + float(ex.get('hold', 0) or 0)
    if ex['kind'] in ('noise', 'periodic') and not ex.get('tau'):
        dur += 0.1
    if ex['kind'] == 'burst':
        dur += ex['tau'] * 3
    x = excitation(ex, dur, sr, rng, pitch)
    y = resonate(x, rs, sr, rng, pitch)
    return y / (np.abs(y).max() + 1e-12)


def render_voice(v, sec, sr, seed, index):
    ex, rs, ev, vary, ctl = _prep_voice(v)
    rng = _rng(seed, index)
    n = int(round(sec * sr))
    if ev['kind'] == 'continuous':
        pitch = 1.0
        if ctl.get('pitch'):
            pitch = np.ones(n)
            for it in ctl['pitch']:
                pitch = pitch * _interp_curve(it['points'], np.arange(n) / sr, 1.0)
        x = excitation(ex, sec, sr, rng, pitch)
        y = resonate(x, rs, sr, rng, 1.0)
        y = y / (np.sqrt(np.mean(y ** 2)) + 1e-12) * 0.25                # continuous voices start at RMS 0.25
    else:
        times, levels = event_times(ev, sec, rng)
        nv = int(v.get('variants', 16))
        if ev['kind'] in ('single', 'bounce', 'sequence'):
            nv = min(nv, max(1, len(times)))
        sizes = sample_sizes(vary, nv, rng)
        bufs = [_event_buffer(ex, rs, sr, _rng(seed, index, 1 + j), float(s), vary) for j, s in enumerate(sizes)]
        y = np.zeros(n)
        pick = rng.integers(0, nv, len(times))
        spread = float(vary.get('level_spread_db', 0.0))
        amp_exp = float(vary.get('amp_exp', 0.0))
        jit = 10 ** (spread * rng.standard_normal(len(times)) / 20) if spread else np.ones(len(times))
        for t0, lv, p, jj in zip(times, levels, pick, jit):
            i = int(round(t0 * sr))
            if i >= n or i < 0:
                continue
            b = bufs[p]
            a = lv * jj * (float(sizes[p]) ** amp_exp)
            seg = b[: n - i]
            y[i:i + len(seg)] += a * seg
        peak = np.abs(y).max()
        if peak > 0:
            y /= peak                                                   # event voices start at peak 1
    if ctl.get('gain_db'):
        y = y * 10 ** (control_db(ctl['gain_db'], n, sr, _rng(seed, index, 999), dur_s=sec) / 20)
    return y * 10 ** (float(v.get('gain_db', 0.0)) / 20)


def render(model, sr=SR, seed=1, seconds=None):
    """Mono float64 array of a model. `seconds` overrides the model's own length."""
    bad = problems(model)
    if bad:
        raise ValueError('sound model: ' + '; '.join(bad))
    sec = float(seconds if seconds is not None else model.get('seconds', 1.0))
    out = np.zeros(int(round(sec * sr)))
    for i, v in enumerate(model['voices']):
        out += render_voice(v, sec, sr, seed, i)
    return out


def describe():
    lines = []
    for title, table in (('excite', EXCITE), ('resonator', RESONATOR), ('events', EVENTS)):
        lines.append(f'{title}:')
        for kind, params in table.items():
            ps = ', '.join(f'{k}={_spec_default(v)!r}' + (f' [{v[1]}..{v[2]}]' if isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) else '')
                           for k, v in params.items())
            lines.append(f'  {kind:11s} {ps}')
    lines.append('mode laws: ' + ', '.join(CHOICES['law']))
    lines.append('vary: size{dist,sigma,rate_mm_h,min,max}, pitch_exp, amp_exp, level_spread_db   control: gain_db [curve|lfo|ou|env]')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['render', 'check', 'laws'])
    ap.add_argument('model', nargs='?')
    ap.add_argument('--out', default=None)
    ap.add_argument('--seconds', type=float, default=None)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    if a.cmd == 'laws':
        print(describe())
        return
    if not a.model:
        sys.exit('give a model JSON file')
    model = json.load(open(a.model, encoding='utf-8'))
    model = model.get('model', model)
    bad = problems(model)
    if a.cmd == 'check':
        print('\n'.join(bad) if bad else 'ok: no problems')
        sys.exit(1 if bad else 0)
    if bad:
        sys.exit('\n'.join(bad))
    import soundfile as sf
    x = render(model, SR, a.seed, a.seconds)
    x = x / (np.abs(x).max() + 1e-12) * 0.9
    out = a.out or a.model.rsplit('.', 1)[0] + '.wav'
    sf.write(out, x.astype(np.float32), SR)
    print(f'wrote {out}')


if __name__ == '__main__':
    main()
