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

"""ism.py - image sources for any convex room, each bounce absorbed at the angle it actually strikes the wall.

Borish (1984) for arbitrary polyhedra: the source is mirrored in every face, each image in every other face, up to
`max_order`; an image is kept only if the path back from the listener really crosses each face in turn inside that
face's polygon (for a convex room: the crossing point satisfies every other face's plane). Each kept image carries the
faces it bounced off and the incidence angle of every bounce, so a porous wall hit at grazing incidence absorbs what
Miki's impedance says it absorbs at that angle, not its diffuse-field average.

The output is `spatial_hrtf.room.taps`'s format, with one change of meaning that fixes the legacy path: `coeffs` is
the path's *absorption-equivalent* per band (1 - |amplitude|^2, scattering included), which is what
`room.absorption_fir` expects (it applies sqrt(1 - coeffs)); `level` is the spreading (direct / path) times the
band-mean amplitude, for ranking.
"""
import numpy as np

from . import geometry as geo
from . import materials as mat
from . import tracer

_TH = np.linspace(0.0, np.pi / 2.0, 46)


def _reflect(planes, i, p):
    """Mirror points p [N, 3] in plane i (inward unit normal n, offset d)."""
    n, d = planes[i, :3], planes[i, 3]
    s = p @ n + d
    return p - 2.0 * s[:, None] * n[None, :]


def _angle_tables(room, bands):
    """Per face: amplitude reflection |R| per band on a grid of incidence angles [F, len(_TH), B], and scattering."""
    amp, scat = [], []
    phys = (room.geom.get('physics') or {})
    gain = float(phys.get('reflection_gain', 1.0)) if isinstance(phys.get('reflection_gain', 1.0), (int, float)) else 1.0
    off = np.linspace(-0.5, 0.5, 7)
    for spec in room.face_materials():
        m = mat.resolve(spec)
        if mat.surface_impedance(m, [1000.0]) is not None:
            f = (np.asarray(bands, float)[:, None] * 2.0 ** off[None, :]).ravel()
            a = mat.alpha_angle(m, f, _TH).reshape(len(bands), len(off), len(_TH)).mean(axis=1).T     # [TH, B]
        else:
            a = np.repeat(mat.alpha_bands(m, bands)[None, :], len(_TH), axis=0)
        amp.append(a)
        scat.append(mat.scattering(m, bands))
    alpha, scat = np.asarray(amp), np.asarray(scat)
    for i, share, a, s in room.absorber_blend(bands, lambda m: mat.alpha_bands(m, bands),
                                              lambda m: mat.scattering(m, bands)):
        alpha[i] = (1.0 - share) * alpha[i] + share * a[None, :]
        scat[i] = (1.0 - share) * scat[i] + share * s
    return np.sqrt(np.clip((1.0 - alpha) * gain, 0.0, tracer.MAX_REFLECTANCE)), scat


def images(room, src, lis, max_order=2):
    """Valid image sources: list of (position [3], faces tuple, (M [3x3], t [3]) affine map from source to image)."""
    planes = room.planes
    nf = len(planes)
    out = []
    # level k: arrays of image positions, their face sequences, affine maps
    pos = np.asarray(src, float)[None, :]
    seqs = [()]
    maps = [(np.eye(3), np.zeros(3))]
    for order in range(1, int(max_order) + 1):
        npos, nseq, nmap = [], [], []
        for idx, (p, sq, (M, t)) in enumerate(zip(pos, seqs, maps)):
            for f in range(nf):
                if sq and sq[-1] == f:
                    continue
                n, d = planes[f, :3], planes[f, 3]
                if p @ n + d >= 0:          # the image must be behind the face it is mirrored in (seen from inside)
                    q = p - 2.0 * (p @ n + d) * n
                else:
                    continue
                R = np.eye(3) - 2.0 * np.outer(n, n)
                npos.append(q)
                nseq.append(sq + (f,))
                nmap.append((R @ M, R @ t - 2.0 * d * n))
        if not npos:
            break
        pos = np.asarray(npos)
        seqs, maps = nseq, nmap
        for p, sq, mp in zip(pos, seqs, maps):
            if _valid(planes, lis, p, sq):
                out.append((p, sq, mp))
    return out


def _valid(planes, lis, img, seq, tol=1e-7):
    """Backtrace from the listener: the path must cross each face of `seq` (last first) inside its polygon."""
    a = np.asarray(lis, float)
    target = np.asarray(img, float)
    for f in reversed(seq):
        n, d = planes[f, :3], planes[f, 3]
        v = target - a
        dn = v @ n
        if dn >= -1e-12:
            return False
        t = -(a @ n + d) / dn
        if not (1e-9 < t < 1.0 + 1e-9):
            return False
        hit = a + t * v
        s = planes[:, :3] @ hit + planes[:, 3]
        s[f] = 0.0
        if (s < -tol * max(1.0, float(np.abs(planes[:, 3]).max()))).any():
            return False
        a = hit
        target = target - 2.0 * (target @ n + d) * n     # unmirror: continue toward the previous image
    return True


def _incidences(planes, lis, img, seq):
    """cos(incidence) at every bounce along the path (listener-side first)."""
    a = np.asarray(lis, float)
    target = np.asarray(img, float)
    cos = []
    for f in reversed(seq):
        n, d = planes[f, :3], planes[f, 3]
        v = target - a
        L = np.linalg.norm(v)
        cos.append(abs(float(v @ n)) / max(L, 1e-12))
        dn = v @ n
        t = -(a @ n + d) / dn
        a = a + t * v
        target = target - 2.0 * (target @ n + d) * n
    return cos


def _affine(planes, seq):
    """(M, t) with image = M s + t: the composition of the mirrors in `seq` (source-first)."""
    M, t = np.eye(3), np.zeros(3)
    for f in seq:
        n, d = planes[f, :3], planes[f, 3]
        R = np.eye(3) - 2.0 * np.outer(n, n)
        M, t = R @ M, R @ t - 2.0 * d * n
    return M, t


def _all_images(room, src, lis, order):
    """[(image, faces source-first, cos per bounce listener-first)]: Rust when built, else the Python walk."""
    if order <= 0:
        return []
    if tracer.HAVE_RUST and hasattr(tracer._RUST, 'room_ism_f64'):
        tol = 1e-7 * max(1.0, float(np.abs(room.planes[:, 3]).max()))
        p, f, c = tracer._RUST.room_ism_f64(np.ascontiguousarray(room.planes), np.ascontiguousarray(src, float),
                                            np.ascontiguousarray(lis, float), int(order), tol)
        out = []
        for pi, fi, ci in zip(p, f, c):
            k = int((fi >= 0).sum())
            out.append((pi, tuple(int(x) for x in fi[:k]), list(ci[:k][::-1])))
        return out
    return [(img, seq, _incidences(room.planes, lis, img, seq)) for img, seq, _ in images(room, src, lis, order)]


def source_point(room, lis, azimuth_deg, elevation_deg, distance_m):
    az, el = np.radians(float(azimuth_deg)), np.radians(float(elevation_deg))
    dist = max(0.2, float(distance_m))
    p = lis + dist * np.array([np.cos(el) * np.sin(az), np.cos(el) * np.cos(az), np.sin(el)])
    return room.clamp(p, 0.05)


def taps(geom, azimuth_deg=0.0, elevation_deg=0.0, distance_m=2.0, sr=44100, bands=None):
    """The image taps of a convex room, in `spatial_hrtf.room.taps`'s format (see the module note on `coeffs`)."""
    from spatial_hrtf import room as rm
    bands = list(bands or rm.BANDS_HZ)
    room = geo.Room(geom)
    lis = room.listener()
    src = source_point(room, lis, azimuth_deg, elevation_deg, distance_m)
    c = tracer.speed_of_sound(geom)
    order = max(0, int(geom.get('max_order', 2)))
    amp_tab, scat_tab = _angle_tables(room, bands)
    direct = float(np.linalg.norm(src - lis))
    out = []
    for img, seq, cos in _all_images(room, src, lis, order):
        path = float(np.linalg.norm(img - lis))
        if path <= direct + 1e-6:
            continue
        mp = _affine(room.planes, seq)
        amp = np.ones(len(bands))
        keep = np.ones(len(bands))
        for f, cth in zip(reversed(seq), cos):
            th = np.arccos(np.clip(cth, 0.0, 1.0))
            k = np.searchsorted(_TH, th)
            k = int(np.clip(k, 1, len(_TH) - 1))
            w = (th - _TH[k - 1]) / (_TH[k] - _TH[k - 1])
            amp *= (1 - w) * amp_tab[f, k - 1] + w * amp_tab[f, k]
            keep *= 1.0 - np.clip(scat_tab[f], 0.0, 1.0)
        amp_total = amp * np.sqrt(keep)
        v = img - lis
        level = direct / path * float(np.sqrt(np.mean(amp_total ** 2)))
        out.append(dict(delay_ms=(path - direct) / c * 1000.0, distance_m=path, direct_m=direct,
                        azimuth=float(np.degrees(np.arctan2(v[0], v[1]))),
                        elevation=float(np.degrees(np.arcsin(np.clip(v[2] / path, -1, 1)))),
                        coeffs=np.clip(1.0 - amp_total ** 2, 0.0, 1.0), level=level, spread=direct / path, scatter=1.0 - keep,
                        image=tuple(seq), affine=mp, amplitude=amp_total, physical=True))
    if not out:
        return []
    floor_db = float(geom.get('min_level_db', -30.0))
    out.sort(key=lambda t: t['level'], reverse=True)
    kept = [t for t in out if 20 * np.log10(max(t['level'], 1e-9)) >= floor_db]
    return kept[:max(1, int(geom.get('max_taps', 8)))]


def image_tracks(geom, azimuth_deg, elevation_deg, distance_m, sr=44100):
    """`spatial_hrtf.room.image_tracks` for a physical room: the kept images followed along the source path."""
    az = np.atleast_1d(np.asarray(azimuth_deg, float))
    el = np.atleast_1d(np.asarray(elevation_deg, float))
    dist = np.maximum(0.2, np.atleast_1d(np.asarray(distance_m, float)))
    kept = taps(geom, float(np.mean(az)), float(np.mean(el)), float(np.mean(dist)), sr=sr)
    room = geo.Room(geom)
    lis = room.listener()
    a, e = np.radians(az), np.radians(el)
    pts = lis[None, :] + dist[:, None] * np.stack([np.cos(e) * np.sin(a), np.cos(e) * np.cos(a), np.sin(e)], axis=1)
    pts = np.array([room.clamp(p, 0.05) for p in pts])
    direct = np.linalg.norm(pts - lis[None, :], axis=1)
    out = []
    for t in kept:
        M, tt = t['affine']
        img = pts @ M.T + tt[None, :]
        v = img - lis[None, :]
        path = np.linalg.norm(v, axis=1)
        out.append(dict(path_m=path, azimuth=np.degrees(np.arctan2(v[:, 0], v[:, 1])),
                        elevation=np.degrees(np.arcsin(np.clip(v[:, 2] / path, -1, 1))), coeffs=t['coeffs']))
    return direct, out
