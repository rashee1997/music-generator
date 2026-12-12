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

"""tracer.py - the energy a room returns, per band, per millisecond and per direction: stochastic rays with diffuse rain.

Eyring's formula gives one exponential per band for a room whose sound field is diffuse. Real rooms are not: a long
tunnel, a room with all its absorption on the floor, a dome that focuses, a hall with a deep stage all decay along a
curve, and the curve is what the ear hears as the room. The tracer measures that curve on the room itself:

    rt = tracer.trace(room_geom)                  # cached on the geometry
    rt.hist      [bands, bins]   energy arriving per bin (1 ms by default), relative to the source's total
    rt.edc_db    Schroeder backward integral, dB
    rt.t30       per-band reverberation time from the -5..-35 dB slope (T20 when the range is short)
    rt.directional  [dirs, bands] where the late energy arrives from (14 directions, listener frame)

The walk runs in Rust (`musicgen_dsp_rs.room_raytrace_f64`, rayon over rays) with a numpy fallback that gives the
same statistics (not the same rays). Physics knobs, all optional in `geometry` or its `physics` block:
    c_m_s, temp_c, rh       speed of sound and the air (ISO 9613-1 via airabs)
    reflection_gain         multiplies every face's reflectance (surreal: > 1 gives energy back; capped)
    rays, max_time_s, bin_ms, receiver_m, seed
"""
import collections
import hashlib
import json
import os
import sys
import threading

import numpy as np

from . import geometry as geo
from . import materials as mat

BANDS = mat.OCTAVES_HZ
_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.dirname(_HERE)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
try:
    from spatial_hrtf._rust_ops import _ext as _RUST, HAVE_RUST
    if not hasattr(_RUST, 'room_raytrace_f64'):
        HAVE_RUST = False
except Exception:                     # pragma: no cover
    _RUST, HAVE_RUST = None, False

_CACHE = collections.OrderedDict()
_LOCK = threading.Lock()
MAX_REFLECTANCE = 0.9995             # per bounce, after any surreal gain: a room may ring for minutes, never blow up


def directions():
    """14 arrival directions in the listener frame (x right, y ahead, z up): six axes and eight diagonals."""
    d = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]
    d += [[sx, sy, sz] for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)]
    d = np.asarray(d, float)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def dir_angles(d):
    """(azimuth, elevation) in degrees of unit vectors, the convention of spatial_hrtf.room (azimuth = atan2(x, y))."""
    d = np.atleast_2d(d)
    return np.degrees(np.arctan2(d[:, 0], d[:, 1])), np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))


def air_np_per_m(temp_c=None, rh=None, bands=BANDS):
    import airabs
    return airabs.alpha_db_per_m(np.asarray(bands, float), temp_c, rh) / (10.0 / np.log(10.0))


def speed_of_sound(geom):
    phys = (geom or {}).get('physics') or {}
    c = phys.get('c_m_s', (geom or {}).get('c_m_s'))
    if c:
        return float(c)
    t = phys.get('temp_c')
    if t is not None:
        return 331.3 * float(np.sqrt(1.0 + float(t) / 273.15))
    from spatial_hrtf import room as rm
    return float(rm._c())


def face_tables(room, geom, bands=BANDS):
    """(reflectance [F, B], scattering [F, B]) of every face, from its material spec, with any surreal gain applied."""
    phys = (geom or {}).get('physics') or {}
    gain = phys.get('reflection_gain', 1.0)
    gain = np.broadcast_to(np.asarray(gain, float), (len(bands),)) if not isinstance(gain, (int, float)) \
        else np.full(len(bands), float(gain))
    alpha, scat = [], []
    for spec in room.face_materials():
        alpha.append(mat.alpha_bands(spec, bands))
        scat.append(mat.scattering(spec, bands))
    alpha, scat = np.asarray(alpha, float), np.asarray(scat, float)
    for i, share, a, s in room.absorber_blend(bands, lambda m: mat.alpha_bands(m, bands),
                                              lambda m: mat.scattering(m, bands)):
        alpha[i] = (1.0 - share) * alpha[i] + share * a
        scat[i] = (1.0 - share) * scat[i] + share * s
    refl = np.clip((1.0 - alpha) * gain, 0.0, MAX_REFLECTANCE)
    return np.ascontiguousarray(refl, float), np.ascontiguousarray(scat, float)


class Trace:
    def __init__(self, hist, dirh, bin_s, bands, room, c):
        self.hist = hist
        self.directional = dirh
        self.bin_s = bin_s
        self.bands = list(bands)
        self.room = room
        self.c = c
        self.t = (np.arange(hist.shape[1]) + 0.5) * bin_s
        e = np.cumsum(hist[:, ::-1], axis=1)[:, ::-1]
        self.edc_db = 10.0 * np.log10(np.maximum(e, 1e-300) / np.maximum(e[:, :1], 1e-300))
        self.t30 = np.array([self._rt(b) for b in range(len(bands))])

    def _rt(self, b, hi=-5.0, lo=-35.0):
        edc = self.edc_db[b]
        floor = float(edc[np.isfinite(edc)].min()) if np.isfinite(edc).any() else 0.0
        if floor > lo + 5.0:
            lo = max(-25.0, floor + 5.0)                       # T20, or what the walk reached
        sel = (edc <= hi) & (edc >= lo)
        if sel.sum() < 4:
            return float('nan')
        slope = np.polyfit(self.t[sel], edc[sel], 1)[0]
        return float(-60.0 / slope) if slope < 0 else float('inf')

    def mid_t30(self):
        m = [v for f, v in zip(self.bands, self.t30) if 400.0 <= f <= 1250.0 and np.isfinite(v)]
        return float(np.mean(m)) if m else float(np.nanmean(self.t30))

    def late_directions(self, count=8):
        """The `count` arrival directions carrying the most late energy, with their energy share (sums to 1)."""
        e = self.directional.sum(axis=1)
        d = directions()
        order = np.argsort(e)[::-1][:max(1, int(count))]
        w = e[order] / max(float(e[order].sum()), 1e-30)
        az, el = dir_angles(d[order])
        return [(float(a), float(b), float(x)) for a, b, x in zip(az, el, w)]


def _key(geom, src, rcv, kw):
    blob = json.dumps(dict(g=geom, s=[round(float(x), 4) for x in src], r=[round(float(x), 4) for x in rcv], kw=kw),
                      sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()


def default_source(room):
    """The canonical source of a room's late field: 2 m ahead of the listener, at its height, inside the room."""
    lis = room.listener()
    return room.clamp(lis + np.array([0.0, 2.0, 0.0]), 0.2)


def trace(geom, src=None, rcv=None, rays=None, max_time_s=None, bin_ms=None, seed=None, force_python=False):
    """Run (or reuse) the tracer for a geometry block. Returns a `Trace`."""
    geom = dict(geom or {})
    phys = geom.get('physics') or {}
    room = geo.Room(geom)
    rcv = room.listener() if rcv is None else room.clamp(np.asarray(rcv, float), 0.1)
    src = default_source(room) if src is None else room.clamp(np.asarray(src, float), 0.1)
    c = speed_of_sound(geom)
    refl, scat = face_tables(room, geom)
    air = air_np_per_m(phys.get('temp_c'), phys.get('rh'))
    # a decay estimate sets how long to walk: Eyring on the face table, at least 0.5 s, at most 30 s
    a_mean = float(np.clip(1.0 - (refl * room.areas[:, None]).sum(0).mean() / room.surface, 1e-4, 0.999))
    t_ey = 24.0 * np.log(10.0) / c * room.volume / (-room.surface * np.log(1.0 - a_mean) + 4.0 * float(air[4]) * room.volume)
    max_time_s = float(max_time_s or phys.get('max_time_s') or np.clip(1.3 * t_ey, 0.5, 30.0))
    bin_s = float(bin_ms or phys.get('bin_ms') or 1.0) / 1000.0
    rays = int(rays or phys.get('rays') or 20000)
    seed = int(seed if seed is not None else phys.get('seed', 1))
    radius = float(phys.get('receiver_m') or np.clip(0.15 * room.mean_free_path() ** 0.5, 0.3, 1.5))
    kw = dict(rays=rays, max_time_s=max_time_s, bin_s=bin_s, seed=seed, radius=radius, c=c,
              py=bool(force_python or not HAVE_RUST))
    key = _key(geom, src, rcv, kw)
    with _LOCK:
        got = _CACHE.get(key)
        if got is not None:
            _CACHE.move_to_end(key)
            return got
    dirs = np.ascontiguousarray(directions())
    mix_s = (20.0 * room.volume / room.surface + 12.0) / 1000.0
    args = (np.ascontiguousarray(room.planes), refl, scat, np.ascontiguousarray(air), dirs,
            np.ascontiguousarray(src, float), np.ascontiguousarray(rcv, float), radius, c, rays, max_time_s, bin_s,
            mix_s, seed)
    if HAVE_RUST and not force_python:
        hist, dirh = _RUST.room_raytrace_f64(*args)
    else:
        hist, dirh = _py_trace(*args)
    out = Trace(np.asarray(hist), np.asarray(dirh), bin_s, BANDS, room, c)
    # Eyring's guess at the walk length is wrong exactly when the tracer is needed (a non-diffuse room decays slower):
    # if the mid bands have not fallen 45 dB by the end, walk again for 1.2 of the decay the first walk measured
    mid = out.mid_t30()
    k = max(1, int(0.05 / bin_s))
    h = out.hist[3:6]
    end_db = (10.0 * np.log10(max(float(h[:, -k:].sum()), 1e-300) / max(float(h[:, :k].sum()), 1e-300))
              if h.shape[1] > 4 * k else -99.0)                  # the last 50 ms against the first, mid bands
    if not phys.get('max_time_s') and np.isfinite(mid) and 1.2 * mid > max_time_s * 1.05:
        longer = float(min(30.0, 1.2 * mid * 1.3))
        args = args[:10] + (longer,) + args[11:]
        if HAVE_RUST and not force_python:
            hist, dirh = _RUST.room_raytrace_f64(*args)
        else:
            hist, dirh = _py_trace(*args)
        out = Trace(np.asarray(hist), np.asarray(dirh), bin_s, BANDS, room, c)
    with _LOCK:
        _CACHE[key] = out
        while len(_CACHE) > 32:
            _CACHE.popitem(last=False)
    return out


def _py_trace(planes, refl, scat, air, dirs, src, rcv, radius, c, n_rays, max_time_s, bin_s, dir_from_s, seed):
    """The same walk as room.rs, vectorised over rays in numpy (statistically equal, not ray-for-ray)."""
    rng = np.random.default_rng(seed)
    nb = len(air)
    nbins = int(np.ceil(max_time_s / bin_s)) + 1
    hist = np.zeros((nb, nbins))
    dirh = np.zeros((len(dirs), nb))
    z = 2.0 * rng.random(n_rays) - 1.0
    phi = 2.0 * np.pi * rng.random(n_rays)
    s = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    d = np.stack([s * np.cos(phi), s * np.sin(phi), z], axis=1)
    p = np.repeat(src[None, :], n_rays, axis=0)
    e = np.ones((n_rays, nb))
    w = np.zeros((n_rays, nb))
    trav = np.zeros(n_rays)
    alive = np.ones(n_rays, bool)
    n_pl, d_pl = planes[:, :3], planes[:, 3]
    r2 = radius * radius
    max_d = max_time_s * c

    def add(idx, dist, en, arrive):
        t = dist / c
        b = (t / bin_s).astype(int)
        ok = b < nbins
        idx, dist, en, arrive, b, t = idx[ok], dist[ok], en[ok], arrive[ok], b[ok], t[ok]
        en = en * np.exp(-np.outer(dist, air))
        for k in range(nb):
            np.add.at(hist[k], b, en[:, k])
        late = t >= dir_from_s
        if late.any():
            best = np.argmax(arrive[late] @ dirs.T, axis=1)
            for k in range(nb):
                np.add.at(dirh[:, k], best, en[late, k])

    for _ in range(5000):
        idx = np.where(alive)[0]
        if len(idx) == 0:
            break
        pp, dd = p[idx], d[idx]
        dn = dd @ n_pl.T
        dist = pp @ n_pl.T + d_pl
        with np.errstate(divide='ignore', invalid='ignore'):
            t = np.where(dn < -1e-12, np.maximum(dist, 0.0) / -dn, np.inf)
        face = np.argmin(t, axis=1)
        tmin = t[np.arange(len(idx)), face]
        bad = ~np.isfinite(tmin)
        # specular arrivals through the receiver sphere
        oc = rcv[None, :] - pp
        tc = np.einsum('ij,ij->i', oc, dd)
        d2 = np.einsum('ij,ij->i', oc, oc) - tc * tc
        hitr = (tc > 0) & (tc < tmin) & (d2 < r2) & (w[idx].max(axis=1) > 0) & ~bad
        if hitr.any():
            j = idx[hitr]
            add(j, trav[j] + tc[hitr], e[j] * w[j], -dd[hitr])
        trav[idx] += np.where(bad, 0.0, tmin)
        alive[idx[bad]] = False
        hit = pp + dd * np.where(bad, 0.0, tmin)[:, None]
        nrm = n_pl[face]
        e[idx] *= refl[face]
        sc = scat[face]
        smean = sc.mean(axis=1)
        emax = (e[idx] * np.exp(-np.outer(trav[idx], air))).max(axis=1)
        dead = (emax < 1e-12) | (trav[idx] > max_d) | bad
        to = rcv[None, :] - hit
        r = np.maximum(np.linalg.norm(to, axis=1), radius)
        cos_out = np.einsum('ij,ij->i', nrm, to) / r
        rain = (cos_out > 0) & (smean > 0) & ~dead
        if rain.any():
            frac = np.minimum(cos_out[rain] * r2 / r[rain] ** 2, 1.0)
            j = idx[rain]
            add(j, trav[j] + r[rain], e[j] * sc[rain] * frac[:, None], -(to[rain] / r[rain][:, None]))
        alive[idx[dead]] = False
        diff = rng.random(len(idx)) < smean
        # mirror
        k = 2.0 * np.einsum('ij,ij->i', dd, nrm)
        nd = dd - k[:, None] * nrm
        if diff.any():
            u1, u2 = rng.random(diff.sum()), rng.random(diff.sum())
            rad, ph = np.sqrt(u1), 2 * np.pi * u2
            loc = np.stack([rad * np.cos(ph), rad * np.sin(ph), np.sqrt(np.maximum(0, 1 - u1))], axis=1)
            n_ = nrm[diff]
            a = np.where(np.abs(n_[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
            tt = np.cross(n_, a)
            tt /= np.linalg.norm(tt, axis=1, keepdims=True)
            bb = np.cross(n_, tt)
            nd[diff] = loc[:, :1] * tt + loc[:, 1:2] * bb + loc[:, 2:3] * n_
        wnew = np.where(diff[:, None], 0.0, np.maximum(0.0, 1.0 - sc) / np.maximum(1e-9, 1.0 - smean)[:, None])
        w[idx] = wnew
        d[idx] = nd
        p[idx] = hit + nrm * 1e-9
    return hist / n_rays, dirh / n_rays
