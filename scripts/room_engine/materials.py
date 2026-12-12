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

"""materials.py - a surface's absorption and scattering worked out from how it is built, not read from a table.

A table row says "carpet absorbs 0.57 at 500 Hz". It cannot say what 50 mm of glass wool on a 100 mm air gap does, or
a plywood panel over a cavity, or a micro-perforated sheet, or the same carpet hit at a grazing angle. Those follow
from the surface impedance Zs:

    porous     Miki (1990) characteristic impedance and wavenumber from the flow resistivity sigma, a layer of
               thickness d over an air gap or a rigid wall (transfer line):   Zs = Zc (Zb + j Zc tan kd)/(Zc + j Zb tan kd)
    panel      a limp mass m (kg/m2) with a loss resistance over a cavity: Zs = r + j w m + Zcavity     (f0 = 60/sqrt(m d))
    perforated Maa (1998) micro-perforate / perforated-sheet impedance over a cavity, optionally with porous fill
    rigid      a stated reflectance (a fixed alpha per band) for a surface no model here describes
    table      a name in the legacy materials table (presets/materials/room_materials.json): exactly its numbers

A locally reacting surface reflects a plane wave at angle theta from the normal with
R(theta) = (Zs cos theta - Z0) / (Zs cos theta + Z0), absorbs alpha(theta) = 1 - |R|^2, and in a diffuse field
alpha_rand = int_0^{pi/2} alpha(theta) sin 2theta d theta (Paris). The image-source taps use alpha(theta) for the angle
each image actually strikes the wall at; the late field and the ray tracer use alpha_rand.

Scattering follows the surface's roughness: a relief of depth h (rms h/3) reflects specularly with the Kirchhoff factor
exp(-(2 k sigma_h)^2), so the scattered share is s(f) = 1 - exp(-(2 k h/3)^2), capped by `scattering_max`. A stated
`scattering` (number or one per band) wins. Everything is e^{+j w t}.
"""
import functools
import json
import os

import numpy as np

RHO0 = 1.204             # kg/m3, air at 20 C
C0 = 343.2               # m/s
Z0 = RHO0 * C0
ETA = 1.81e-5            # Pa s, dynamic viscosity of air
OCTAVES_HZ = (63.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
_HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(os.path.dirname(os.path.dirname(_HERE)), 'references', 'data', 'room_engine',
                       'physical_materials.json')
KINDS = ('porous', 'panel', 'perforated', 'rigid', 'table', 'open')


@functools.lru_cache(maxsize=4)
def _library(path=LIBRARY, mtime=None):
    with open(path) as fh:
        return json.load(fh)


def library():
    """The physical material recipes: references/data/room_engine/physical_materials.json, read once per edit."""
    return _library(LIBRARY, os.path.getmtime(LIBRARY))


def names():
    return sorted((library().get('materials') or {}))


def resolve(spec):
    """A material spec as a dict: a name in the physical library, a legacy table name ({'kind': 'table'}), or a dict.

    A dict may name a `base` material and override any of its numbers ("the library's glass wool, but 100 mm").
    """
    if isinstance(spec, dict):
        base = spec.get('base')
        if base:
            out = dict(resolve(base))
            out.update({k: v for k, v in spec.items() if k != 'base'})
            return out
        return dict(spec)
    name = str(spec or '').strip().lower().replace(' ', '_')
    lib = library().get('materials') or {}
    if name in lib:
        return dict(lib[name], name=name)
    if name == 'open':
        return dict(kind='open', name='open')
    return dict(kind='table', name=name)


def _porous_zc_k(f, sigma):
    """Miki (1990) characteristic impedance and complex wavenumber of a porous layer, e^{+jwt} (Im k < 0 decays)."""
    f = np.maximum(np.asarray(f, float), 1.0)
    x = f / max(float(sigma), 1.0)
    w = 2.0 * np.pi * f
    zc = Z0 * (1.0 + 0.0699 * x ** -0.632 - 1j * 0.1071 * x ** -0.632)
    k = (w / C0) * (1.0 + 0.1093 * x ** -0.618 - 1j * 0.1597 * x ** -0.618)
    return zc, k


def _line(zc, k, d, zb):
    """Input impedance of a layer (zc, k, thickness d) terminated by zb; zb = inf is a rigid wall."""
    t = np.tan(k * d)
    if zb is None:
        return -1j * zc / t
    return zc * (zb + 1j * zc * t) / (zc + 1j * zb * t)


def _cavity(f, gap_m, fill=None):
    """Impedance of the back cavity: an air gap over a rigid wall, or a porous fill filling it."""
    f = np.maximum(np.asarray(f, float), 1.0)
    if gap_m <= 0:
        return None
    if fill:
        zc, k = _porous_zc_k(f, float(fill.get('flow_resistivity', 10000.0)))
        return _line(zc, k, gap_m, None)
    k0 = 2.0 * np.pi * f / C0
    return -1j * Z0 / np.tan(k0 * gap_m)


def _back(m, f, gap_default):
    """What is behind the layer: a cavity over a rigid wall (default), or free air (`back: "open"`), which is how a
    window, a tent wall or a membrane in the open loses its energy: it radiates it out the other side."""
    if str(m.get('back', '')).lower() == 'open':
        return np.full(len(np.atleast_1d(f)), Z0 + 0j)
    return _cavity(f, float(m.get('air_gap_m', gap_default)), m.get('fill'))


def surface_impedance(spec, f):
    """Zs(f) of a physical spec (porous / panel / perforated). None for a kind that is not impedance-based."""
    m = resolve(spec)
    kind = m.get('kind')
    f = np.maximum(np.asarray(f, float), 1.0)
    w = 2.0 * np.pi * f
    if kind == 'porous':
        zc, k = _porous_zc_k(f, float(m.get('flow_resistivity', 10000.0)))
        zb = _back(m, f, 0.0)
        return _line(zc, k, float(m.get('thickness_m', 0.05)), zb)
    if kind == 'panel':
        zb = _back(m, f, 0.05)
        r = float(m.get('loss_rayl', 0.25 * Z0))
        zs = r + 1j * w * float(m.get('mass_kg_m2', 5.0))
        return zs + (zb if zb is not None else 1e9)
    if kind == 'perforated':
        d = float(m.get('hole_d_m', 0.5e-3))
        t = float(m.get('plate_t_m', 0.5e-3))
        eps = float(np.clip(m.get('open_ratio', 0.01), 1e-4, 0.9))
        kk = d * np.sqrt(w * RHO0 / (4.0 * ETA))
        r = 32.0 * ETA * t / (eps * d * d) * (np.sqrt(1.0 + kk * kk / 32.0) + np.sqrt(2.0) / 32.0 * kk * d / t)
        x = w * RHO0 * t / eps * (1.0 + 1.0 / np.sqrt(9.0 + kk * kk / 2.0) + 0.85 * d / t)
        zb = _back(m, f, 0.05)
        return r + 1j * x + (zb if zb is not None else 1e9)
    return None


def alpha_angle(spec, f, theta):
    """Absorption at incidence angle theta (rad from the normal), locally reacting surface. Shape (len f, len theta)."""
    m = resolve(spec)
    f = np.atleast_1d(np.asarray(f, float))
    th = np.atleast_1d(np.asarray(theta, float))
    zs = surface_impedance(m, f)
    if zs is None:
        a = alpha_random(m, f)
        return np.repeat(a[:, None], len(th), axis=1)
    c = np.cos(th)[None, :]
    z = zs[:, None] * c
    r = (z - Z0) / (z + Z0)
    return np.clip(1.0 - np.abs(r) ** 2, 0.0, 1.0)


_TH = np.linspace(0.0, np.pi / 2.0, 91)[1:-1]
_TH_W = np.sin(2.0 * _TH)
_TH_W = _TH_W / _TH_W.sum()


def _table_alpha(name, f):
    """A legacy table surface interpolated in log frequency (scripts/spatial_hrtf/room.py's library)."""
    import sys
    scripts = os.path.dirname(_HERE)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from spatial_hrtf import room as rm
    table = rm.material_table(None)
    bands = np.asarray(table.get('bands_hz') or rm.BANDS_HZ, float)
    surfaces = {k.lower(): v for k, v in (table.get('surfaces') or {}).items()}
    if name not in surfaces:
        raise KeyError(f'material "{name}" is in neither the physical library ({names()}) nor the table '
                       f'({sorted(surfaces)})')
    a = np.asarray(surfaces[name], float)
    return np.interp(np.log(f), np.log(bands), a)


def alpha_random(spec, f):
    """Random-incidence (diffuse field) absorption per frequency, 0..1."""
    m = resolve(spec)
    f = np.atleast_1d(np.asarray(f, float))
    kind = m.get('kind')
    if kind == 'open':
        return np.ones(len(f))
    if kind == 'table':
        return np.clip(_table_alpha(m['name'], f), 0.0, 1.0)
    if kind == 'rigid':
        a = m.get('alpha', 0.02)
        if isinstance(a, (int, float)):
            return np.full(len(f), float(a))
        bands = np.asarray(m.get('bands_hz') or OCTAVES_HZ, float)
        return np.clip(np.interp(np.log(f), np.log(bands), np.asarray(a, float)), 0.0, 1.0)
    a = alpha_angle(m, f, _TH) @ _TH_W
    # a real surface also loses a little to its own structure: the stated floor (default 0.01) keeps a "perfect"
    # porous fit from reading as a mirror below its resonance
    return np.clip(np.maximum(a, float(m.get('alpha_floor', 0.01))), 0.0, 1.0)


def alpha_bands(spec, bands=OCTAVES_HZ, width_oct=1.0):
    """Random-incidence absorption averaged over each band (12 points per octave), not sampled at its centre.

    A panel or a perforate resonates in a band a third of an octave wide: read at the octave centre it can be missed
    entirely, which is what a measurement in octave bands never does."""
    b = np.atleast_1d(np.asarray(bands, float))
    off = np.linspace(-0.5, 0.5, 13) * float(width_oct)
    f = b[:, None] * 2.0 ** off[None, :]
    return alpha_random(spec, f.ravel()).reshape(f.shape).mean(axis=1)


def scattering(spec, f):
    """Scattering coefficient per frequency (ISO 17497-1 sense): stated, or from the relief depth (Kirchhoff)."""
    m = resolve(spec)
    f = np.atleast_1d(np.asarray(f, float))
    s = m.get('scattering')
    if s is not None:
        if isinstance(s, (int, float)):
            return np.full(len(f), float(np.clip(s, 0.0, 1.0)))
        bands = np.asarray(m.get('bands_hz') or OCTAVES_HZ, float)
        return np.clip(np.interp(np.log(f), np.log(bands), np.asarray(s, float)), 0.0, 1.0)
    if m.get('kind') == 'table':
        import sys
        scripts = os.path.dirname(_HERE)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from spatial_hrtf import room as rm
        table = rm.material_table(None)
        tb = np.asarray(table.get('bands_hz') or rm.BANDS_HZ, float)
        sv = rm.scattering_coefficient(table, m['name'])
        return np.clip(np.interp(np.log(f), np.log(tb), sv), 0.0, 1.0)
    h = float(m.get('relief_m', 0.0))
    smin = float(m.get('scattering_min', 0.02))
    if h <= 0:
        return np.full(len(f), smin)
    k = 2.0 * np.pi * f / C0
    s = 1.0 - np.exp(-(2.0 * k * h / 3.0) ** 2)
    return np.clip(np.maximum(s, smin), 0.0, float(m.get('scattering_max', 0.95)))


def transmission_db(spec, f):
    """Field-incidence mass law of the surface (for coupled spaces and portals): TL = 20 log10(m f) - 47 dB."""
    m = resolve(spec)
    mass = float(m.get('mass_kg_m2', m.get('surface_mass_kg_m2', 0.0)) or 0.0)
    f = np.atleast_1d(np.asarray(f, float))
    if mass <= 0:
        return np.zeros(len(f)) if m.get('kind') == 'open' else np.full(len(f), 60.0)
    return np.maximum(0.0, 20.0 * np.log10(mass * f) - 47.0)


def describe(spec, bands=OCTAVES_HZ):
    """{'alpha': [...], 'scattering': [...]} at `bands`, rounded: what a report or a test prints."""
    b = np.asarray(bands, float)
    return dict(bands_hz=[float(x) for x in b], alpha=[round(float(x), 3) for x in alpha_bands(spec, b)],
                scattering=[round(float(x), 3) for x in scattering(spec, b)])
