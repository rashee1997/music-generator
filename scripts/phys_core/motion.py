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

"""motion.py - a source that moves past the listener: Doppler, spreading, air absorption and direction, all from its path.

A scene's `motion` block gives the path in metres around a listener at the origin (x right, y ahead, z up):

    {"path": [[0, -60, 8, 0], [6, 60, 8, 0]]}                  [seconds, x, y, z] breakpoints, linear between
    {"pass_by": {"speed_m_s": 25, "closest_m": 8, "at_s": 3}}  a straight pass, closest at `at_s`

What is heard at time t left the source at the emission time te with t = te + r(te) / c. The renderer reads the dry
source at te (4-point Lagrange, the same kernel the HOA mover uses), so the pitch shift is the Doppler factor
c / (c + v_r) by construction, not a pitch-shift effect. Level falls as 1 / r from `ref_m`, and air absorption for the
current distance is a crossfade between the medium's absorption at a few distances (phys_core/propagate.air). The
azimuth over time is returned so the stereo placement can follow the source.
"""
import math

import numpy as np

KEYS = ('path', 'pass_by', 'ref_m', 'air', 'air_bins')
PASS_KEYS = ('speed_m_s', 'closest_m', 'at_s', 'height_m', 'side')


def problems(cfg):
    if not isinstance(cfg, dict):
        return ['motion: an object {"path": [[t, x, y, z], ...]} or {"pass_by": {...}}']
    out = [f'motion: unknown key "{k}" (known: {", ".join(KEYS)})' for k in cfg if k not in KEYS]
    if 'path' in cfg:
        p = cfg['path']
        if not isinstance(p, list) or len(p) < 2 or not all(isinstance(q, (list, tuple)) and len(q) == 4 for q in p):
            out.append('motion.path: at least two [seconds, x, y, z] points')
    elif 'pass_by' in cfg:
        pb = cfg['pass_by']
        if not isinstance(pb, dict):
            out.append('motion.pass_by: an object {"speed_m_s", "closest_m", "at_s"}')
        else:
            out += [f'motion.pass_by: unknown key "{k}" (known: {", ".join(PASS_KEYS)})' for k in pb if k not in PASS_KEYS]
            if float(pb.get('speed_m_s', 20.0)) <= 0 or float(pb.get('closest_m', 10.0)) <= 0:
                out.append('motion.pass_by: speed_m_s and closest_m must be positive')
    else:
        out.append('motion: needs "path" or "pass_by"')
    return out


def positions(cfg, n, sr):
    """(n, 3) source position per sample."""
    t = np.arange(n) / float(sr)
    if 'path' in cfg:
        pts = sorted(cfg['path'], key=lambda q: float(q[0]))
        ts = np.array([float(q[0]) for q in pts])
        return np.stack([np.interp(t, ts, [float(q[i]) for q in pts]) for i in (1, 2, 3)], axis=1)
    pb = cfg['pass_by']
    v = float(pb.get('speed_m_s', 20.0)) * (-1.0 if pb.get('side') == 'right_to_left' else 1.0)
    x = v * (t - float(pb.get('at_s', n / sr / 2.0)))
    return np.stack([x, np.full(n, float(pb.get('closest_m', 10.0))), np.full(n, float(pb.get('height_m', 0.0)))], axis=1)


def _read(x, pos):
    try:
        import musicgen_dsp_rs as rs
        if hasattr(rs, 'lagrange4_pos_f64'):
            return rs.lagrange4_pos_f64(np.ascontiguousarray(x, np.float64), np.ascontiguousarray(pos, np.float64))
    except ImportError:
        pass
    return np.interp(pos, np.arange(len(x)), x, left=0.0, right=0.0)


def apply(x, sr, cfg, c=None):
    """(mono heard at the listener, azimuth in degrees per sample)."""
    from . import medium, propagate
    x = np.asarray(x, np.float64)
    n = len(x)
    c = float(c or medium.speed_of_sound())
    p = positions(cfg, n, sr)
    r = np.maximum(np.linalg.norm(p, axis=1), 0.25)
    # heard at t, emitted at te = t - r(te) / c: two fixed-point steps from r(t) are exact to well under a sample at
    # road speeds (|v| / c < 0.3)
    te = np.arange(n) / sr - r / c
    for _ in range(2):
        idx = np.clip(te * sr, 0, n - 1)
        r_e = np.interp(idx, np.arange(n), r)
        te = np.arange(n) / sr - r_e / c
    pos = te * sr
    y = _read(x, pos)
    y[pos < 0] = 0.0
    ref = float(cfg.get('ref_m', 1.0))
    y = y * ref / np.maximum(r, ref * 0.5)
    if cfg.get('air', True) and r.max() > 2.0:
        bins = np.geomspace(max(1.0, r.min()), r.max(), int(cfg.get('air_bins', 5)))
        wet = [propagate.air(y, sr, float(b)) for b in bins]
        lr = np.log(np.clip(r, bins[0], bins[-1]))
        lb = np.log(bins)
        j = np.clip(np.searchsorted(lb, lr) - 1, 0, len(bins) - 2)
        w = (lr - lb[j]) / np.maximum(lb[j + 1] - lb[j], 1e-9)
        stack = np.stack(wet)
        y = stack[j, np.arange(n)] * (1.0 - w) + stack[j + 1, np.arange(n)] * w
    az = np.degrees(np.arctan2(p[:, 0], p[:, 1]))
    el = np.degrees(np.arcsin(np.clip(p[:, 2] / np.maximum(r, 1e-9), -1.0, 1.0)))
    return y, az, el


def pan(mono, azimuth_deg, elevation_deg=0.0):
    """Constant-power stereo placement that follows an azimuth per sample (propagate.pan's law).

    Elevation is carried in the pan law's projection; it defaults to 0 so
    existing callers are unchanged.
    """
    a = np.radians(np.clip(np.asarray(azimuth_deg, float), -180.0, 180.0))
    el = float(np.clip(float(elevation_deg), -90.0, 90.0)) if np.ndim(elevation_deg) == 0 else np.clip(np.asarray(elevation_deg, float), -90.0, 90.0)
    p = np.clip(np.sin(a) * np.cos(np.radians(el * 0.5)), -1.0, 1.0)
    ang = (p + 1.0) * (math.pi / 4.0)
    m = np.asarray(mono, float)
    return np.stack([m * np.cos(ang), m * np.sin(ang)], axis=1)
