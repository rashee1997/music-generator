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

"""mechanisms.py - the interactions that make liquids, air, fire, blasts, thunder and engines sound like themselves.

Each one is a published physical law (or a semi-empirical one, said so) with every number it uses exposed as a scene
parameter, and every parameter may move over time (controls.py). The loops run in Rust when it is built (kernels.py).
Nothing here names a place or a sound: "rain on a tin roof" is a scene that uses `rain` with a steel object.

  bubbles   a cloud of gas bubbles in a liquid. Minnaert pitch f = sqrt(3 gamma p0 / rho) / (2 pi r); damping
            d = 0.13 / r + 0.0072 r^-1.5 (1/s, r in m) and a pitch rise f0 (1 + xi d t), xi ~ 0.1, after van den Doel,
            "Physically based models for liquid sounds", ACM TAP 2(4), 2005. Streams, pouring, boiling, surf foam.
  rain      drops from a rain rate: Marshall-Palmer sizes N(D) ~ exp(-4.1 R^-0.21 D), fall speed 3.778 D^0.67 m/s
            (Atlas & Ulbrich). On a liquid the drop's size decides its sound (Nystuen, "Listening to raindrops"):
            0.8-1.2 mm drops always entrain a small loud bubble (13-25 kHz), 1.2-2.0 mm make a weak impact only, drops
            over ~2.2 mm entrain large bubbles (2-10 kHz) about half the time. On a solid object every drop is a
            Hertzian contact into that object's modes, energy 1/2 m v^2.
  aeolian   vortex shedding from a cylinder or blade in a flow (Selfridge, Reiss et al., AES 141, 2016): a lift dipole
            at f = St u / d (St from biome.physics.strouhal(Re)), a drag dipole at 2f about 10 dB down, and the
            broadband wake; radiated pressure ~ u^3 (dipole power ~ rho u^6 A / c^3). Wires, swings, blades, whistles.
  cavity    the Rossiter modes of flow over an opening: f_m = (u / L) (m - alpha) / (M + 1 / kappa), alpha 0.25,
            kappa 0.57 (Rossiter 1964; as used by Selfridge et al., DAFx-17). Vents, bottle tops, car windows.
  fire      combustion noise as three parts (Chadwick & James, SIGGRAPH 2011; Verron & Drettakis, AES 2012): a roar
            band whose flicker follows the puffing frequency f ~ 1.5 / sqrt(D) of a flame of size D (Cetegen &
            Ahmed 1993), crackles as Poisson bursts of trapped gas with power-law sizes ringing the fuel's modes, and
            a hiss that rises with intensity.
  blast     a Friedlander pressure pulse p(t) = P (1 - t / t+) exp(-b t / t+) with cube-root (Hopkinson-Cranz)
            scaling of the positive phase t+ from the charge, a ground reflection, and the low fireball rumble.
  thunder   N-waves from a tortuous lightning channel (Few 1969; Ribner & Roy, JASA 1982): a 3-D random-walk channel
            from cloud to ground, each segment an N-wave of half-length R0 / c, R0 = sqrt(E_l / (pi p0)) the
            relaxation radius, radiated mostly broadside, arriving at r / c with 1/r spreading and the medium's air
            absorption for that distance. The rumble's length is the geometry, not a reverb.
  engine    a firing-pulse train at rpm / 60 x cylinders / 2 (four-stroke) with cycle-to-cycle jitter and uneven
            cylinders (the half orders), through the exhaust pipe's quarter-wave modes (2k - 1) c / 4L, plus
            mechanical noise with rpm (the pulse-train-resonator view of Doerfler & Wyse, arXiv 2603.09391).

Starting values are said where a constant is a choice and not a law.
"""
import math

import numpy as np

from . import calibrate, controls, excite, kernels, resonate

P0 = 101325.0
GAMMA = 1.4


def _dur(act, ctx):
    return float(act.get('for', act.get('duration_s', 0.0)) or 0.0) or ctx['sec']


def _put(out, sig, at, sr):
    i = int(round(float(at) * sr))
    if i < 0 or i >= len(out) or not len(sig):
        return
    seg = np.asarray(sig, float)[:len(out) - i]
    out[i:i + len(seg)] += seg


def _c():
    from . import medium
    return medium.speed_of_sound()


def _rho_air():
    from . import medium
    m = medium.active()
    return float(getattr(m, 'rho', 1.2))


def _poisson_times(rate_series, sr, rng):
    """Event times (s) of an inhomogeneous Poisson process whose rate (1/s) is given per sample."""
    cum = np.cumsum(np.maximum(rate_series, 0.0)) / sr
    total = float(cum[-1]) if len(cum) else 0.0
    if total <= 0:
        return np.zeros(0)
    k = int(rng.poisson(total))
    u = np.sort(rng.uniform(0.0, total, k))
    return np.searchsorted(cum, u) / float(sr)


# ------------------------------------------------------------------------------------------------ liquid
def bubble_law(radius_m, liquid_density=1000.0, pressure_pa=P0, gamma=GAMMA):
    """(f0 Hz, damping 1/s) of a bubble of radius r (van den Doel 2005, Minnaert)."""
    r = np.maximum(np.asarray(radius_m, float), 1e-6)
    f0 = np.sqrt(3.0 * gamma * pressure_pa / liquid_density) / (2.0 * math.pi * r)
    d = 0.13 / r + 0.0072 * r ** -1.5
    return f0, d


def _bubble_cloud(n, sr, times, radii, amps, rise, liquid_density, pressure_pa):
    f0, d = bubble_law(radii, liquid_density, pressure_pa)
    keep = f0 < 0.45 * sr
    times, f0, d, amps = times[keep], f0[keep], d[keep], amps[keep]
    length = np.minimum((7.0 / d * sr).astype(np.int64) + 1, int(0.5 * sr))     # ~60 dB down
    start = np.round(times * sr).astype(np.int64)
    return kernels.bubble_events(n, sr, start, amps, f0, d, np.full(len(f0), float(rise)), length)


def bubbles(act, ctx, rng, out, at, n, depth):
    """A bubble cloud: rate_hz (control), radius_mm {median, sigma} lognormal, energy_j per mean bubble, rise xi."""
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    rate = controls.series(act.get('rate_hz', 60.0), m, sr, rng, 60.0)
    times = _poisson_times(rate, sr, rng)
    rad = act.get('radius_mm') or {}
    med = float(rad.get('median', 1.5)) if isinstance(rad, dict) else float(rad)
    sig = float(rad.get('sigma', 0.5)) if isinstance(rad, dict) else 0.3
    r = np.clip(med * np.exp(sig * rng.standard_normal(len(times))), 0.05, 50.0) * 1e-3
    e = float(act.get('energy_j', 1e-3))
    amps = calibrate.amplitude(e, ctx['ref_j']) * (r / (med * 1e-3)) ** float(act.get('size_exp', 1.0))
    amps = amps * 10 ** (rng.uniform(-float(act.get('level_spread_db', 6.0)), 0.0, len(times)) / 20.0)
    y = _bubble_cloud(m, sr, times, r, amps, float(act.get('rise', 0.1)),
                      float(act.get('liquid_density', 1000.0)), float(act.get('pressure_pa', P0)))
    _put(out, y, at, sr)


def drop_sizes(rate_mm_h, k, rng, d_min=0.5, d_max=6.0):
    """k Marshall-Palmer drop diameters (mm) at a rain rate, and their fall speeds (m/s)."""
    lam = 4.1 * max(float(rate_mm_h), 0.05) ** -0.21
    u = rng.uniform(0.0, 1.0, k)
    lo, hi = math.exp(-lam * d_min), math.exp(-lam * d_max)
    d = -np.log(lo - u * (lo - hi)) / lam                      # inverse CDF of the truncated exponential
    return d, 3.778 * d ** 0.67


def rain(act, ctx, rng, out, at, n, depth):
    """Rain on a target: rate_mm_h (control), area_m2, a liquid surface (`liquid`: true) or the target's modes."""
    from . import render as _r
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    rate_mm = controls.series(act.get('rate_mm_h', 5.0), m, sr, rng, 5.0)
    area = float(act.get('area_m2', 1.0))
    # drops per m2 per second at rate R: N0 = 8000 /m3/mm, integrated flux ~ 400 R^0.55 (starting value, order of
    # magnitude from the Marshall-Palmer flux; tune against a recording)
    per_s = 400.0 * np.maximum(rate_mm, 0.0) ** 0.55 * area
    per_s = np.minimum(per_s, float(act.get('max_drops_per_s', 60000.0)))
    times = _poisson_times(per_s, sr, rng)
    k = len(times)
    if not k:
        return
    r_at = np.interp(times, np.arange(m) / sr, rate_mm)
    d = np.empty(k)
    v = np.empty(k)
    for i0 in range(0, k, 4096):                               # drop sizes follow the rate at each drop's time
        sl = slice(i0, i0 + 4096)
        d[sl], v[sl] = drop_sizes(float(np.mean(r_at[sl])), len(d[sl]), rng)
    mass = 1000.0 * math.pi * (d * 1e-3) ** 3 / 6.0
    energy = 0.5 * mass * v ** 2 * float(act.get('efficiency', 0.02))
    amp = np.sqrt(energy / max(ctx['ref_j'], 1e-12))
    y = np.zeros(m)
    if act.get('liquid', True) and act.get('target') is None:
        # Nystuen's regimes: small drops ring a tiny bubble, mid drops only tap, big drops entrain big bubbles
        small = (d >= 0.8) & (d < 1.2)
        big = (d >= 2.2) & (rng.random(k) < float(act.get('big_bubble_p', 0.5)))
        rb = np.where(small, rng.uniform(0.13, 0.25, k), d * rng.uniform(0.15, 0.35, k)) * 1e-3
        has = small | big
        # a small drop's bubble is far louder than its energy suggests (Nystuen): it is scaled to a 2 mm drop's impact
        ref2 = math.sqrt(0.5 * 1000.0 * math.pi * 0.002 ** 3 / 6.0 * (3.778 * 2.0 ** 0.67) ** 2
                         * float(act.get('efficiency', 0.02)) / max(ctx['ref_j'], 1e-12))
        a_b = np.where(small, ref2 * float(act.get('small_bubble_gain', 1.0)), amp * 1.5)
        y += _bubble_cloud(m, sr, times[has], rb[has], a_b[has], 0.1,
                           float(act.get('liquid_density', 1000.0)), float(act.get('pressure_pa', P0)))
        f = 2500.0 * rng.uniform(0.7, 1.4, k)                   # the splash's own short ring (starting values)
        table = np.stack([np.stack([f, np.full(k, 3000.0), np.ones(k)], 1),
                          np.stack([f * 2.7, np.full(k, 4000.0), np.full(k, 0.4)], 1)], 1).reshape(-1, 3)
        counts = np.full(k, 2)
        tau = np.full(k, 0.0002)
        amp = amp * float(act.get('impact_share', 0.25))      # on water the impact itself is weak; the bubbles carry it
    else:
        f1, ratios, t60, mat = _r._object(ctx, act.get('target', act.get('object')), act)
        base = _r.modal_rows(f1, ratios, t60, mat, None, sr, strike_spread=0.0)
        nm = len(base)
        # every drop strikes a different spot, so each gets its own mode weights (the 0.3 spread of render._Batch)
        g = (base[:, 2][None, :] * np.exp(0.3 * rng.standard_normal((k, nm))))
        g /= np.abs(g).max(axis=1, keepdims=True) + 1e-12
        table = np.concatenate([np.repeat(base[None, :, :2], k, 0), g[:, :, None]], 2).reshape(-1, 3)
        counts = np.full(k, nm)
        stiff = float(mat['young_modulus_gpa']) * 1e9 * 0.02
        tau = np.clip(0.002 * np.maximum(mass, 1e-6) ** 0.4 * (1e7 / stiff) ** 0.4 * np.maximum(v, 0.01) ** -0.2,
                      1e-5, 0.2)                              # excite.contact_time, over every drop at once
    # each ring lasts until its slowest mode is ~60 dB down, never longer than ring_s
    slow = float(np.min(table[:, 1])) if len(table) else 1000.0
    length = np.full(k, int(min(float(act.get('ring_s', 0.06)), 7.0 / max(slow, 1.0)) * sr) + 1, np.int64)
    y += kernels.modal_events_table(m, sr, np.round(times * sr).astype(np.int64), amp, tau, length, counts, table)
    _put(out, y, at, sr)


# ------------------------------------------------------------------------------------------------ air
def _flow_noise(m, sr, rng):
    return rng.standard_normal(m)


def _unit(x):
    """Scale a band of noise to unit rms: a narrow resonator passes a fraction of white noise's power that depends on
    its bandwidth, and the level of a tone must come from the flow (the dipole law), not from the filter's width."""
    r = float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0
    return x / r if r > 1e-20 else x


def aeolian(act, ctx, rng, out, at, n, depth):
    """Vortex shedding: speed_m_s (control), diameter_m, length_m, count (spread elements), shape cylinder|blade."""
    from biome import physics
    from . import medium
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    u = np.maximum(controls.series(act.get('speed_m_s', 10.0), m, sr, rng, 10.0), 0.0)
    d0 = float(act.get('diameter_m', 0.004))
    length = float(act.get('length_m', 0.5))
    count = max(1, int(act.get('count', 1)))
    spread = float(act.get('spread', 0.15))
    med = medium.active()
    rho, c = _rho_air(), _c()
    nu = float(getattr(med, 'viscosity', 1.8e-5) or 1.8e-5)
    y = np.zeros(m)
    for k in range(count):
        d = d0 * (math.exp(spread * rng.standard_normal()) if count > 1 else 1.0)
        um = float(np.mean(u)) or 1.0
        re = rho * um * d / nu
        st = float(act.get('strouhal') or physics.strouhal(min(max(re, 50.0), 2e5)) or 0.2)
        if act.get('shape') == 'blade':
            st = float(act.get('strouhal') or 0.18)
        f = st * u / d * (1.0 + 0.01 * controls.series({'ou': {'sigma': 1.0, 'tau_s': 0.3}}, m, sr, rng))
        # dipole: p ~ sqrt(k rho u^6 A / c^3); A = d L; the shedding correlation length sets the line width (~f/Q)
        p = np.sqrt(physics.dipole_power(1e-3, rho, 1.0, d * length, c)) * u ** 3
        bw = np.maximum(f * float(act.get('bandwidth', 0.06)), 2.0)
        src = _flow_noise(m, sr, rng)
        lift = _unit(kernels.tv_resonator(src, f, bw, sr))
        drag = _unit(kernels.tv_resonator(_flow_noise(m, sr, rng), 2.0 * f, 2.0 * bw, sr))
        # the turbulent wake is broadband but centred on the shedding: a wide resonance at f (Q ~ 0.7)
        wake = _unit(kernels.tv_resonator(_flow_noise(m, sr, rng), f, np.maximum(1.4 * f, 20.0), sr))
        alive = (f > 20.0) & (f < 0.45 * sr)
        y += p * (lift * alive + 0.3 * drag * ((2 * f) < 0.45 * sr)
                  + float(act.get('wake', 0.35)) * wake * (u / max(um, 1e-6)) ** 0.5)
    _put(out, y * float(act.get('gain', 1.0)) / math.sqrt(count), at, sr)


def cavity(act, ctx, rng, out, at, n, depth):
    """Rossiter modes over an opening: speed_m_s (control), length_m L, modes (1..4), bandwidth (fraction)."""
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    u = np.maximum(controls.series(act.get('speed_m_s', 15.0), m, sr, rng, 15.0), 0.0)
    L = float(act.get('length_m', 0.03))
    c = _c()
    mach = u / c
    y = np.zeros(m)
    for k in range(1, int(act.get('modes', 3)) + 1):
        f = u / L * (k - 0.25) / (mach + 1.0 / 0.57)
        bw = np.maximum(f * float(act.get('bandwidth', 0.03)), 1.0)
        tone = _unit(kernels.tv_resonator(rng.standard_normal(m), f, bw, sr))
        y += tone * (u / 10.0) ** 3 * 0.5 ** (k - 1) * ((f > 20) & (f < 0.45 * sr))
    f1 = u / L * 0.75 / (mach + 1.0 / 0.57)
    y += float(act.get('wake', 0.3)) * _unit(kernels.tv_resonator(rng.standard_normal(m), f1, np.maximum(2.0 * f1, 20.0), sr)) * (u / 10.0) ** 3
    _put(out, y * 1e-3 * float(act.get('gain', 1.0)), at, sr)


# ------------------------------------------------------------------------------------------------ fire
def fire(act, ctx, rng, out, at, n, depth):
    """Combustion: intensity (control, 0..2), size_m (flame base), crackle_hz, roar, hiss, and a fuel target."""
    from . import render as _r
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    inten = np.maximum(controls.series(act.get('intensity', 1.0), m, sr, rng, 1.0), 0.0)
    D = float(act.get('size_m', 0.5))
    puff = 1.5 / math.sqrt(max(D, 0.01))                      # Cetegen & Ahmed: puffing frequency of a pool flame
    flick = excite.kaimal(m, sr, rng, corner_hz=puff, intensity=0.45)
    roar = _unit(resonate.bandpass(rng.standard_normal(m), 25.0, float(act.get('roar_hz', 120.0 / math.sqrt(max(D, 0.05)))), sr))
    # a campfire is heard mostly as its crackles; the roar sits at about their rms, so the bed doesn't read as noise
    roar = roar * flick * inten * float(act.get('roar', 0.004)) * D
    hiss = _unit(resonate.bandpass(rng.standard_normal(m), 2500.0, 0.45 * sr, sr)) * flick * inten ** 1.5 * float(act.get('hiss', 0.004)) * D
    rate = controls.series(act.get('crackle_hz', 6.0), m, sr, rng, 6.0) * inten
    times = _poisson_times(rate, sr, rng)
    k = len(times)
    y = roar + hiss
    if k:
        alpha = float(act.get('crackle_alpha', 1.6))           # power-law gas-pocket sizes: many ticks, few pops
        size = np.minimum((1.0 - rng.random(k)) ** (-1.0 / alpha), 40.0)
        tgt = act.get('target', act.get('object'))
        if tgt is not None:
            f1, ratios, t60, mat = _r._object(ctx, tgt, act)
            rows = [_r.modal_rows(f1, ratios, t60 * 0.3, mat, rng, sr, pitch=float(np.clip(s ** -0.4, 0.3, 2.0)),
                                  strike_spread=0.4) for s in size]
        else:
            rows = [np.array([[f, 900.0, 1.0], [f * 1.9, 1400.0, 0.5], [f * 3.1, 2000.0, 0.25]])
                    for f in rng.uniform(1200.0, 5200.0, k) * np.clip(size ** -0.3, 0.3, 1.0)]
        e = float(act.get('crackle_j', 2e-4)) * size
        amp = np.sqrt(e / ctx['ref_j'])
        tau = 0.00008 * size ** 0.4
        y = y + kernels.modal_events(m, sr, np.round(times * sr).astype(np.int64), amp, tau,
                                     np.full(k, int(0.08 * sr), np.int64), rows)
    _put(out, y * float(act.get('gain', 1.0)), at, sr)


# ------------------------------------------------------------------------------------------------ blast, thunder
def friedlander(t_pos, sr, b=1.8, length_s=None):
    """A unit Friedlander pulse of positive phase t_pos (s): (1 - t/t+) exp(-b t/t+)."""
    L = int((length_s or 6.0 * t_pos) * sr) + 2
    t = np.arange(L) / sr
    return (1.0 - t / t_pos) * np.exp(-b * t / t_pos)


def blast(act, ctx, rng, out, at, n, depth):
    """charge_kg (TNT equivalent), height_m of the burst, listener height_m, distance_m, rumble (fireball share)."""
    from . import propagate
    sr = ctx['sr']
    W = max(float(act.get('charge_kg', 1.0)), 1e-4)
    R = max(float(act.get('distance_m', 50.0)), 1.0)
    # positive phase ~ 1.3 ms W^(1/3) (Z / 1 m/kg^(1/3))^0.3: cube-root scaling (Hopkinson-Cranz); the 1.3 ms and the
    # 0.3 exponent are starting values for the far field, not a design curve
    Z = R / W ** (1.0 / 3.0)
    t_pos = 0.0013 * W ** (1.0 / 3.0) * Z ** 0.3
    p = friedlander(t_pos, sr, float(act.get('decay_b', 1.8)))
    peak = W ** (1.0 / 3.0) / R                              # pressure ~ W^(1/3) / R in the far field
    hs, hr = float(act.get('height_m', 1.0)), float(act.get('listener_height_m', 1.7))
    c = _c()
    direct = math.hypot(R, hs - hr)
    refl = math.hypot(R, hs + hr)
    dt = (refl - direct) / c
    y = np.zeros(int((dt + 8 * t_pos + float(act.get('rumble_s', 2.5))) * sr) + 8)
    y[:len(p)] += p
    j = int(dt * sr)
    y[j:j + len(p)] += float(act.get('ground_gain', 0.8)) * p[:len(y) - j]
    rumble = resonate.bandpass(rng.standard_normal(len(y)), 18.0, 140.0, sr)
    tt = np.arange(len(y)) / sr
    rumble *= np.exp(-tt / max(float(act.get('rumble_s', 2.5)) / 3.0, 0.05)) * (1 - np.exp(-tt / 0.03))
    y = y + float(act.get('rumble', 0.15)) * rumble * float(np.abs(p).max())
    y = propagate.air(y, sr, R)
    _put(out, y * peak * float(act.get('gain', 1.0)), at, sr)


def lightning_channel(rng, height_m, step_m=8.0, tortuosity_deg=16.0, cloud_run_m=4000.0, ground_xy=(0.0, 0.0)):
    """A tortuous channel from the ground to cloud base, then along inside the cloud, (k, 3) points: a random walk
    whose turns are drawn around `tortuosity_deg` (Few's mesotortuosity, ~16 deg between segments, is the starting
    value). The in-cloud run (`cloud_run_m`) is what makes a strike rumble for ten or twenty seconds: its far end is
    kilometres further away than the stroke's foot."""
    pts = [np.array([ground_xy[0], ground_xy[1], 0.0])]
    tor = math.tan(math.radians(float(tortuosity_deg)))
    # each segment deviates from a mean heading by ~tortuosity (mesotortuosity); the heading itself wanders slowly
    # (macrotortuosity), so the channel meanders but still gets somewhere
    base = np.array([0.0, 0.0, 1.0])
    while pts[-1][2] < height_m and len(pts) < 20000:
        base = base + 0.15 * tor * rng.standard_normal(3)
        base[2] = max(base[2], 0.6)
        base /= np.linalg.norm(base)
        d = base + tor * rng.standard_normal(3)
        d[2] = abs(d[2])
        pts.append(pts[-1] + step_m * d / np.linalg.norm(d))
    head = rng.uniform(0.0, 2.0 * math.pi)
    base = np.array([math.cos(head), math.sin(head), 0.0])
    run = 0.0
    while run < float(cloud_run_m) and len(pts) < 40000:
        base = base + 0.15 * tor * rng.standard_normal(3)
        base[2] = -0.002 * (pts[-1][2] - height_m)          # stays near the cloud base
        base /= np.linalg.norm(base)
        d = base + tor * rng.standard_normal(3)
        pts.append(pts[-1] + step_m * d / np.linalg.norm(d))
        run += step_m
    return np.array(pts)


def thunder(act, ctx, rng, out, at, n, depth):
    """distance_m to the strike, cloud_height_m, energy_j_per_m, tortuosity_deg, step_m, strokes (return strokes)."""
    from . import propagate
    sr = ctx['sr']
    c = _c()
    dist = max(float(act.get('distance_m', 2000.0)), 10.0)
    H = float(act.get('cloud_height_m', 3000.0))
    El = float(act.get('energy_j_per_m', 1e5))
    R0 = math.sqrt(El / (math.pi * P0))                     # relaxation radius (Few 1969): ~0.56 m at 1e5 J/m
    T = 2.0 * R0 / c * 3.0                                  # N-wave length a few R0 out (starting value 3x)
    obs = np.array([dist, 0.0, 1.7])
    total = np.zeros(int(_dur(act, ctx) * sr))
    strokes = max(1, int(act.get('strokes', 3)))
    chan = lightning_channel(rng, H, float(act.get('step_m', 8.0)), float(act.get('tortuosity_deg', 16.0)),
                             float(act.get('cloud_run_m', 4000.0)))
    seg_mid = 0.5 * (chan[1:] + chan[:-1])
    seg_dir = chan[1:] - chan[:-1]
    seg_len = np.linalg.norm(seg_dir, axis=1)
    to_obs = obs[None, :] - seg_mid
    r = np.linalg.norm(to_obs, axis=1)
    cosang = np.abs(np.sum(seg_dir * to_obs, axis=1)) / (seg_len * r + 1e-12)
    directivity = np.sqrt(np.maximum(1.0 - cosang ** 2, 0.0)) ** float(act.get('directivity', 2.0)) + 0.05
    arrive = r / c
    t0 = float(arrive.min())
    tl = np.arange(int(4 * T * sr) + 4) / sr
    nwave = np.where(tl < T, 1.0 - 2.0 * tl / T, 0.0)
    nwave = resonate.bandpass(nwave, 8.0, 0.45 * sr, sr, order=1)
    bins = np.geomspace(r.min(), r.max() + 1.0, 9)
    from scipy.signal import fftconvolve
    imp_bins = [np.zeros(len(total)) for _ in bins[:-1]]
    for s in range(strokes):
        t_s = float(act.get('stroke_gap_s', 0.06)) * s * (1.0 + 0.5 * rng.random())
        g_s = 0.6 ** s
        for bi, (b0, b1) in enumerate(zip(bins[:-1], bins[1:])):
            sel = (r >= b0) & (r < b1)
            idx = np.round((arrive[sel] - t0 + t_s) * sr).astype(np.int64)
            ok = idx < len(total) - len(nwave)
            np.add.at(imp_bins[bi], idx[ok], (seg_len[sel] * directivity[sel] / r[sel])[ok] * g_s)
    for bi, (b0, b1) in enumerate(zip(bins[:-1], bins[1:])):
        nz = np.flatnonzero(imp_bins[bi])
        if not len(nz):
            continue
        lo, hi = int(nz[0]), int(nz[-1]) + 1                 # convolve only the span this distance band occupies
        y = fftconvolve(imp_bins[bi][lo:hi], nwave)
        y = propagate.air(y, sr, float(math.sqrt(b0 * b1)))
        e = min(len(total), lo + len(y))
        total[lo:e] += y[:e - lo]
    total *= R0 * float(act.get('gain', 1.0)) * 50.0
    _put(out, total, at, sr)


# ------------------------------------------------------------------------------------------------ engine
def engine(act, ctx, rng, out, at, n, depth):
    """rpm (control), load (control 0..1), cylinders, strokes (2|4), exhaust_length_m, jitter, uneven, mech."""
    sr = ctx['sr']
    dur = _dur(act, ctx)
    m = int(dur * sr)
    rpm = np.maximum(controls.series(act.get('rpm', 900.0), m, sr, rng, 900.0), 60.0)
    load = np.clip(controls.series(act.get('load', 0.4), m, sr, rng, 0.4), 0.0, 1.5)
    cyl = max(1, int(act.get('cylinders', 4)))
    strokes = int(act.get('strokes', 4))
    fire_hz = rpm / 60.0 * cyl / (strokes / 2.0)
    jitter = float(act.get('jitter', 0.02))
    uneven = rng.normal(1.0, float(act.get('uneven', 0.08)), cyl)
    phase = np.cumsum(fire_hz) / sr
    k_events = int(phase[-1])
    if k_events < 1:
        return
    targets = np.arange(1, k_events + 1) + jitter * rng.standard_normal(k_events) * 0.25
    times = np.searchsorted(phase, targets) / float(sr)
    times = times[times < dur]
    k = len(times)
    li = np.interp(times, np.arange(m) / sr, load)
    amp = (0.3 + li) * uneven[np.arange(k) % cyl] * (1.0 + jitter * rng.standard_normal(k))
    # a firing pulse is short and bright at high load (a harder combustion), longer at idle (starting values)
    tau = 0.0012 / (0.5 + li)
    c = _c() * math.sqrt(float(act.get('exhaust_temp_k', 600.0)) / 293.0)   # hot gas in the pipe
    L = float(act.get('exhaust_length_m', 1.8))
    modes = [((2 * j - 1) * c / (4.0 * L), 40.0 + 25.0 * j, 1.0 / j) for j in range(1, 13)]
    modes = np.array([mm for mm in modes if mm[0] < 0.45 * sr])
    rows = [modes] * k
    y = kernels.modal_events(m, sr, np.round(times * sr).astype(np.int64), amp, tau,
                             np.full(k, int(0.25 * sr), np.int64), rows)
    mech = resonate.bandpass(rng.standard_normal(m), 600.0, 7000.0, sr) * (rpm / 3000.0) ** 2 * float(act.get('mech', 0.05))
    intake = resonate.bandpass(rng.standard_normal(m), 150.0, 1500.0, sr) * load * (rpm / 3000.0) * float(act.get('intake', 0.05))
    lp_hz = float(act.get('muffler_hz', 2500.0))
    y = resonate.bandpass(y, 20.0, lp_hz, sr) + mech + intake
    _put(out, y * float(act.get('gain', 1.0)), at, sr)


MECHANISMS = {'bubbles': bubbles, 'rain': rain, 'aeolian': aeolian, 'cavity': cavity, 'fire': fire, 'blast': blast,
              'thunder': thunder, 'engine': engine}
CONTINUOUS = ('bubbles', 'rain', 'aeolian', 'cavity', 'fire', 'engine')
KEYS = ('rate_hz', 'radius_mm', 'energy_j', 'size_exp', 'level_spread_db', 'rise', 'liquid_density', 'pressure_pa',
        'rate_mm_h', 'area_m2', 'max_drops_per_s', 'liquid', 'big_bubble_p', 'ring_s', 'diameter_m', 'length_m',
        'shape', 'strouhal', 'bandwidth', 'wake', 'spread', 'size_m', 'roar_hz', 'roar', 'hiss',
        'crackle_hz', 'crackle_alpha', 'crackle_j', 'charge_kg', 'distance_m', 'height_m', 'listener_height_m',
        'decay_b', 'ground_gain', 'rumble', 'rumble_s', 'cloud_height_m', 'energy_j_per_m', 'tortuosity_deg',
        'step_m', 'strokes', 'impact_share', 'cloud_run_m', 'small_bubble_gain', 'stroke_gap_s', 'directivity', 'rpm', 'load', 'cylinders', 'exhaust_length_m',
        'exhaust_temp_k', 'jitter', 'uneven', 'mech', 'intake', 'muffler_hz', 'level_db')
CONTROLLED = ('rate_hz', 'rate_mm_h', 'speed_m_s', 'intensity', 'crackle_hz', 'rpm', 'load', 'level_db')

# A starting event per mechanism, for the designers' "add" menus and `physical.py laws`: every number is a starting
# value to tune by ear and from research, never a measured answer.
DEFAULTS = {
    'bubbles': dict(rate_hz=60.0, radius_mm={'median': 1.5, 'sigma': 0.5}, energy_j=1e-3, rise=0.1),
    'rain': dict(rate_mm_h=5.0, area_m2=1.0),
    'aeolian': dict(speed_m_s=10.0, diameter_m=0.004, length_m=0.5, count=1, shape='cylinder'),
    'cavity': dict(speed_m_s=15.0, length_m=0.03),
    'fire': dict(intensity=1.0, size_m=0.5, crackle_hz=6.0),
    'blast': dict(charge_kg=1.0, distance_m=50.0),
    'thunder': dict(distance_m=2000.0, cloud_height_m=3000.0, cloud_run_m=4000.0, strokes=3),
    'engine': dict(rpm=900.0, load=0.4, cylinders=4, exhaust_length_m=1.8),
}
# Which mechanisms ring an object: `rain` and `fire` may name a target (a roof, the fuel), the rest need none
TARGET = {'rain': 'optional', 'fire': 'optional'}


def catalog():
    """What the designers show: per mechanism its one-line law, its starting event, which keys may move over time,
    and whether it takes a target object."""
    out = {}
    for k, fn in MECHANISMS.items():
        doc = (fn.__doc__ or '').strip().split('\n')[0]
        out[k] = dict(doc=doc, defaults=DEFAULTS.get(k, {}), target=TARGET.get(k, 'none'),
                      controlled=[c for c in CONTROLLED + ('speed_m_s',) if c in DEFAULTS.get(k, {}) or c == 'level_db'],
                      continuous=k in CONTINUOUS)
    return out
