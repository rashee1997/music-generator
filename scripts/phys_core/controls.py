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

"""controls.py - a scene parameter that changes over time.

A real sound is never stationary: the wind rises and drops, a fire catches and settles, a car changes gear, rain
comes in bands. Any parameter of the newer interactions (mechanisms.py), and `level_db` on every interaction, may be:

    3.5                                          a constant
    {"curve": [[0, 2], [4, 14], [9, 3]]}         breakpoints [seconds from the action's start, value], linear between
    {"curve": [...], "shape": "log"}             interpolated on a log scale (speeds, rates, frequencies)
    {"ou": {"mean": 6, "sigma": 2, "tau_s": 3}}  an Ornstein-Uhlenbeck drift around a mean: gusts, flicker, crowd swell
    {"curve": [...], "ou": {"sigma": 1.5, "tau_s": 2}}   a planned shape with a drift on top
    {"value": 4}                                 the older flow-source spelling of a constant

Everything is seeded by the action's own generator, so a scene renders the same for the same seed.
"""
import math

import numpy as np

KEYS = ('curve', 'shape', 'ou', 'value', 'min', 'max')
OU_KEYS = ('mean', 'sigma', 'tau_s')


def is_control(v):
    return isinstance(v, dict) and any(k in v for k in ('curve', 'ou', 'value'))


def problems(v, where):
    if isinstance(v, bool):
        return [f'{where}: a number or a control object, not a boolean']
    if isinstance(v, (int, float)):
        return []
    if not isinstance(v, dict) or not is_control(v):
        return [f'{where}: a number, or {{"curve": [[t, v], ...]}} / {{"ou": {{"mean", "sigma", "tau_s"}}}}']
    out = [f'{where}: unknown key "{k}" (known: {", ".join(KEYS)})' for k in v if k not in KEYS]
    c = v.get('curve')
    if c is not None:
        if not isinstance(c, list) or not c or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in c):
            out.append(f'{where}.curve: a list of [seconds, value] pairs')
        elif v.get('shape') == 'log' and any(float(p[1]) <= 0 for p in c):
            out.append(f'{where}.curve: a log curve needs values above 0')
    if v.get('shape', 'linear') not in ('linear', 'log'):
        out.append(f'{where}.shape: linear or log')
    ou = v.get('ou')
    if ou is not None:
        if not isinstance(ou, dict):
            out.append(f'{where}.ou: an object {{"mean", "sigma", "tau_s"}}')
        else:
            out += [f'{where}.ou: unknown key "{k}" (known: {", ".join(OU_KEYS)})' for k in ou if k not in OU_KEYS]
            if float(ou.get('tau_s', 1.0)) <= 0:
                out.append(f'{where}.ou.tau_s: must be positive')
    return out


def _ou(n, sr, rng, sigma, tau_s, ctl_hz=200.0):
    """Stationary OU process (exact discretisation) at a control rate, interpolated to n samples."""
    m = max(2, int(math.ceil(n / sr * ctl_hz)) + 2)
    dt = 1.0 / ctl_hz
    a = math.exp(-dt / max(float(tau_s), 1e-3))
    s = float(sigma) * math.sqrt(max(1.0 - a * a, 0.0))
    z = np.empty(m)
    z[0] = float(sigma) * rng.standard_normal()
    w = rng.standard_normal(m)
    for i in range(1, m):
        z[i] = a * z[i - 1] + s * w[i]
    return np.interp(np.arange(n) / sr, np.arange(m) * dt, z)


def series(v, n, sr, rng=None, default=0.0):
    """n samples of a parameter, from the action's start."""
    n = int(n)
    if v is None:
        return np.full(n, float(default))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return np.full(n, float(v))
    if not isinstance(v, dict):
        return np.full(n, float(default))
    t = np.arange(n) / float(sr)
    if 'curve' in v:
        pts = sorted((float(a), float(b)) for a, b in v['curve'])
        xs, ys = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
        if v.get('shape') == 'log':
            y = np.exp(np.interp(t, xs, np.log(ys)))
        else:
            y = np.interp(t, xs, ys)
    elif 'value' in v:
        y = np.full(n, float(v['value']))
    else:
        y = np.full(n, float((v.get('ou') or {}).get('mean', default)))
    ou = v.get('ou')
    if isinstance(ou, dict) and float(ou.get('sigma', 0.0)) > 0:
        rng = rng if rng is not None else np.random.default_rng(0)
        y = y + _ou(n, sr, rng, float(ou['sigma']), float(ou.get('tau_s', 2.0)))
    if 'min' in v:
        y = np.maximum(y, float(v['min']))
    if 'max' in v:
        y = np.minimum(y, float(v['max']))
    return y


def scalar(v, default=0.0):
    """A representative value (the mean of a curve, the OU mean) for laws that need one number."""
    if v is None:
        return float(default)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, dict):
        if 'value' in v:
            return float(v['value'])
        if 'curve' in v:
            return float(np.mean([float(p[1]) for p in v['curve']]))
        return float((v.get('ou') or {}).get('mean', default))
    return float(default)


def at(v, times_s, rng=None, default=0.0, sr=200.0):
    """The parameter at given times (seconds from the action's start), for event-wise laws."""
    times_s = np.asarray(times_s, float)
    if not is_control(v):
        return np.full(times_s.shape, scalar(v, default))
    end = float(times_s.max()) if times_s.size else 0.0
    s = series(v, int(end * sr) + 2, sr, rng, default)
    return np.interp(times_s, np.arange(len(s)) / sr, s)
