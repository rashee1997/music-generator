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

"""late.py - the late field shaped by the room's own energy decay, per band, from real to surreal.

The legacy tail is band noise under one exponential per band. Here the envelope of each band is the energy the
tracer measured arriving at the listener (`tracer.trace`), smoothed, and extrapolated along its own final slope where
the rays run thin; band-limited noise is shaped by its square root (Kuttruff's histogram-to-response method). So a
room whose decay is curved (a tunnel, a room with all its absorption on the floor, a dome) keeps its curve.

Then three physics layers act on the per-band envelopes:

    coupled     rooms joined through an aperture (`geometry.coupled`): a two-volume diffuse energy model
                (Cremer & Mueller; Kuttruff, Room Acoustics, ch. 5.8) gives the double-slope decay of a nave and its
                chapel or a hall and its stage house; a `delay_ms` on the coupling is a surreal "portal" between
                two places that are not adjacent
    dispersion  `physics.dispersion` k: the speed of sound in band b is c (f_b / 1 kHz)^k, so each band's decay is
                time-scaled and the tail chirps (k > 0: highs arrive and die first)
    shape       `physics.decay_shape`: "natural" (default), "bloom" (the field swells for `bloom_s` before it
                decays), "reverse" (the envelope runs backwards and stops dead), "gate" (held flat for `gate_s`,
                then cut over 30 ms), "freeze" (no decay for `freeze_s`)
    drift       `physics.drift_hz_per_s`: every later part of the tail is frequency-shifted further (single
                sideband, Hilbert): a room whose reflections climb or sink in pitch

All of these are written in the geometry's `physics` block, so a space that does not ask for them renders the real
room. Nothing here picks a value for a piece.
"""
import numpy as np
from scipy import signal

from . import geometry as geo
from . import tracer

SHAPES = ('natural', 'bloom', 'reverse', 'gate', 'freeze')


def _smooth(x, n):
    if n <= 1:
        return x
    k = np.ones(int(n)) / float(n)
    return np.convolve(x, k, mode='same')


def band_envelopes(rt, floor_db=-80.0, max_s=30.0, min_s=0.0):
    """(t [T], env [B, T]) energy per second of every band, smoothed and extrapolated to `floor_db` of its peak."""
    bin_s = rt.bin_s
    hist = rt.hist / bin_s
    B, T = hist.shape
    out_len = T
    tails = []
    for b in range(B):
        h = hist[b]
        edc = rt.edc_db[b]
        # where the rays run thin: the EDC's last 10 dB above its floor is statistics, not the room
        finite = np.isfinite(edc)
        floor = float(edc[finite].min()) if finite.any() else -1.0
        cut = int(np.argmax(edc <= max(floor + 10.0, -45.0))) if (edc <= max(floor + 10.0, -45.0)).any() else T
        cut = max(cut, 20)
        # smoothing grows with time: 2 ms early, 20 ms late, so early structure survives and the late noise does not
        sm = np.empty(T)
        for lo, hi, n in ((0, 80, 2), (80, 300, 8), (300, T, 20)):
            lo, hi = int(lo / (bin_s * 1000)), int(hi / (bin_s * 1000))
            if lo >= T:
                break
            hi = min(hi, T)
            sm[lo:hi] = _smooth(h, max(1, int(n / (bin_s * 1000))))[lo:hi]
        # the extrapolation follows the walk's own decay from -5 dB down to the cut (its T30, or what it reached):
        # the last few dB before the cut are carried by a handful of long-lived ray families (grazing paths between
        # specular parallel walls) that a real room's edges and furniture break up, so they do not set the slope
        sel = (edc <= -5.0) & (edc >= max(edc[max(0, cut - 1)], -35.0)) & (np.arange(T) < cut) & finite
        t = rt.t
        slope = np.polyfit(t[sel], edc[sel], 1)[0] if sel.sum() >= 4 else -60.0 / max(rt.mid_t30(), 0.05)
        slope = min(slope, -0.5)                         # dB/s: a surreal room may ring long, never grow forever
        tails.append((cut, slope, sm))
        peak_db = 10 * np.log10(max(sm.max(), 1e-300))
        rel = 10 * np.log10(max(sm[cut - 1], 1e-300)) - peak_db
        need = max(0.0, (floor_db - rel) / slope)               # seconds past the cut to reach the floor
        out_len = max(out_len, int(cut + need / bin_s))
    out_len = int(min(max(out_len, min_s / bin_s), max_s / bin_s))
    env = np.zeros((B, out_len))
    tt = (np.arange(out_len) + 0.5) * bin_s
    for b, (cut, slope, sm) in enumerate(tails):
        n = min(cut, out_len)
        env[b, :n] = sm[:n]
        if out_len > n:
            base = max(float(np.mean(sm[max(0, n - 10):n])), 1e-300)
            env[b, n:] = base * 10.0 ** (slope * (tt[n:] - tt[n - 1]) / 10.0)
    return tt, np.maximum(env, 0.0)


def needed_s(geom, rt):
    """How long the envelope grid must run for the physics layers: a coupled room's own decay, a dispersed band's."""
    phys = (geom or {}).get('physics') or {}
    need = float(np.nanmax(np.where(np.isfinite(rt.t30), rt.t30, 0.0))) * 1.4
    k = float(phys.get('dispersion', 0.0) or 0.0)
    if k:
        need /= min((np.asarray(rt.bands, float) / 1000.0) ** k)
    c = tracer.speed_of_sound(geom)
    air = tracer.air_np_per_m(phys.get('temp_c'), phys.get('rh'))
    for link in (geom or {}).get('coupled') or []:
        g2 = dict(link.get('geometry') or {})
        r2 = geo.Room(g2)
        refl2, _ = tracer.face_tables(r2, g2)
        a2 = eyring_area(r2, refl2, air, c)
        need = max(need, float((24.0 * np.log(10.0) / c * r2.volume / a2).max()) * 1.4
                   + float(link.get('delay_ms', 0.0)) / 1000.0)
    if str(phys.get('decay_shape', '')).lower() == 'freeze':
        need += float(phys.get('freeze_s', 2.0))
    return need


def eyring_area(room, refl, air, c):
    """Equivalent absorption area per band (Eyring with air): A = -S ln(1 - a_mean) + 4 m V."""
    a_mean = np.clip(1.0 - (refl * room.areas[:, None]).sum(0) / room.surface, 1e-5, 0.9999)
    return -room.surface * np.log(1.0 - a_mean) + 4.0 * air * room.volume


def coupled_ratio(geom, t, bands=tracer.BANDS, rt=None, env=None):
    """[B, T] factor turning room 1's closed-room envelope into the coupled one, or None when nothing is coupled.

    `geometry.coupled`: [{geometry: {...}, aperture_m2, delay_ms (0), listener_in: "this" | "other"}]. The source is
    in this room. Two diffuse fields exchange energy through the aperture S at rate c S / 4 (Kuttruff 5.8):
        V1 dE1/dt = -c/4 (A1 + S) E1 + c/4 S E2(t - delay)
        V2 dE2/dt = -c/4 (A2 + S) E2 + c/4 S E1(t - delay)
    Integrated with an exponential step of 0.25 ms; the factor is E_listener(t) / E1_closed(t).
    """
    links = (geom or {}).get('coupled') or []
    if not links:
        return None
    phys = (geom or {}).get('physics') or {}
    c = tracer.speed_of_sound(geom)
    air = tracer.air_np_per_m(phys.get('temp_c'), phys.get('rh'), bands)
    r1 = geo.Room(geom)
    if env is not None:
        # room 1's decay rate as its own envelope runs late (the extrapolated slope), so the ratio and the envelope
        # it multiplies describe one room: a reference that decays faster than the envelope would let the product grow
        k1 = []
        for b in range(len(bands)):
            half = slice(len(t) // 2, None)
            sl = np.polyfit(t[half], 10.0 * np.log10(np.maximum(env[b, half], 1e-300)), 1)[0]
            k1.append(max(1e-3, -sl * np.log(10.0) / 10.0))
        A1 = 4.0 * r1.volume * np.asarray(k1) / c
    else:
        t30 = np.asarray((rt or tracer.trace(late_geometry(geom))).t30, float)
        t30 = np.where(np.isfinite(t30) & (t30 > 0), t30, 1.0)
        A1 = 24.0 * np.log(10.0) / c * r1.volume / t30
    dt = 0.00025
    n = int(np.ceil(t[-1] / dt)) + 2
    ratio = np.ones((len(bands), len(t)))
    for link in links:
        g2 = dict(link.get('geometry') or {})
        r2 = geo.Room(g2)
        refl2, _ = tracer.face_tables(r2, g2, bands)
        A2 = eyring_area(r2, refl2, air, c)
        S = float(link.get('aperture_m2', 4.0))
        lag = int(round(float(link.get('delay_ms', 0.0)) / 1000.0 / dt))
        k11 = c / 4.0 * (A1 + S) / r1.volume
        k22 = c / 4.0 * (A2 + S) / r2.volume
        k12 = c / 4.0 * S / r1.volume
        k21 = c / 4.0 * S / r2.volume
        e1 = np.zeros((n, len(bands)))
        e2 = np.zeros((n, len(bands)))
        e1[0] = 1.0
        d11, d22 = np.exp(-k11 * dt), np.exp(-k22 * dt)
        for i in range(1, n):
            j = i - 1 - lag
            in1 = k12 * e2[j] if j >= 0 else 0.0
            in2 = k21 * e1[j] if j >= 0 else 0.0
            e1[i] = e1[i - 1] * d11 + in1 * dt
            e2[i] = e2[i - 1] * d22 + in2 * dt
        ts = np.arange(n) * dt
        closed = np.exp(-(c / 4.0 * A1 / r1.volume)[None, :] * ts[:, None])
        who = e2 if str(link.get('listener_in', 'this')).lower() == 'other' else e1
        r = who / np.maximum(closed, 1e-300)
        for b in range(len(bands)):
            ratio[b] *= np.interp(t, ts, r[:, b])
    return ratio


def apply_physics(t, env, geom, bands=tracer.BANDS, rt=None):
    """The coupled, dispersion and shape layers on [B, T] envelopes (see the module note)."""
    phys = (geom or {}).get('physics') or {}
    env = env.copy()
    ratio = coupled_ratio(geom, t, bands, rt, env)
    if ratio is not None:
        env *= ratio
    k = float(phys.get('dispersion', 0.0) or 0.0)
    if k:
        for b, f in enumerate(bands):
            scale = (float(f) / 1000.0) ** k                  # c_b / c: a faster band decays sooner
            env[b] = np.interp(t * scale, t, env[b], right=0.0)
    shape = str(phys.get('decay_shape', 'natural')).lower()
    if shape not in SHAPES:
        raise ValueError(f'physics.decay_shape "{shape}" is not one of {SHAPES}')
    if shape == 'bloom':
        tau = max(0.02, float(phys.get('bloom_s', 0.6)))
        env *= (1.0 - np.exp(-t / tau))[None, :] ** 2 * np.exp(np.minimum(t, 3 * tau) / tau)[None, :]
    elif shape == 'reverse':
        n = int(np.argmax(env.sum(0) < env.sum(0).max() * 1e-4)) or env.shape[1]
        env[:, :n] = env[:, :n][:, ::-1]
        env[:, n:] = 0.0
    elif shape == 'gate':
        g = float(phys.get('gate_s', 0.4))
        hold = env[:, int(np.argmax(t >= min(0.03, g)))][:, None]
        env = np.where(t[None, :] < g, np.maximum(env, hold * 0.5), env * np.exp(-(t - g)[None, :] / 0.006))
    elif shape == 'freeze':
        fz = float(phys.get('freeze_s', 2.0))
        i = int(np.argmax(t >= 0.05))
        level = env[:, i:i + 1]
        j = int(np.searchsorted(t, fz))
        env[:, i:j] = level
        if j < env.shape[1]:
            env[:, j:] = level * env[:, i:i + env.shape[1] - j] / np.maximum(env[:, i:i + 1], 1e-300)
    return env


def _bandpass(sr, bands):
    edges = np.sqrt(np.asarray(bands[:-1], float) * np.asarray(bands[1:], float))
    lo = np.concatenate([[20.0], edges])
    hi = np.concatenate([edges, [sr * 0.48]])
    out = []
    for a, b in zip(lo, hi):
        b = min(b, sr * 0.48)
        if b - a < 20.0:
            out.append(None)
            continue
        out.append(signal.butter(3, [a, b], 'band', fs=sr, output='sos'))
    return out


def drift(ir, sr, hz_per_s, start_s=0.0):
    """Single-sideband shift whose amount grows with time: f_shift(t) = hz_per_s * (t - start)."""
    if not hz_per_s:
        return ir
    t = np.arange(len(ir)) / sr
    tt = np.maximum(t - start_s, 0.0)
    phase = 2.0 * np.pi * 0.5 * float(hz_per_s) * tt ** 2
    # zero-padded: the FFT Hilbert transform is circular, and the loud start of a tail would leak into its end
    a = signal.hilbert(np.concatenate([ir, np.zeros(len(ir))]))[:len(ir)]
    return np.real(a * np.exp(1j * phase)).astype(ir.dtype)


def late_ir(cfg, sr=44100):
    """Drop-in for `spatial_hrtf.room.late_ir` when the geometry uses the physical engine. Unit RMS, float32."""
    cfg = cfg if isinstance(cfg, dict) else {}
    geom = cfg.get('geometry') or {}
    phys = geom.get('physics') or {}
    rt = tracer.trace(late_geometry(geom))
    t, env = band_envelopes(rt, max_s=float(phys.get('max_tail_s', 30.0)), min_s=needed_s(geom, rt))
    env = apply_physics(t, env, geom, rt=rt)
    # trim what the physics left below -80 dB of the peak
    tot = env.sum(0)
    live = np.where(tot > tot.max() * 1e-8)[0]
    if len(live):
        env, t = env[:, :live[-1] + 1], t[:live[-1] + 1]
    n = int(len(t) * rt.bin_s * sr)
    ta = np.arange(n) / sr
    rng = np.random.default_rng(int(cfg.get('seed', 7)))
    ir = np.zeros(n)
    for b, sos in enumerate(_bandpass(sr, rt.bands)):
        if sos is None:
            continue
        noise = signal.sosfilt(sos, rng.standard_normal(n))
        noise /= np.sqrt(np.mean(noise ** 2)) + 1e-12
        amp = np.sqrt(np.interp(ta, t, env[b], left=env[b, 0], right=0.0))
        ir += noise * amp
    ir = drift(ir, sr, float(phys.get('drift_hz_per_s', 0.0) or 0.0))
    rise = max(0.0, float(cfg.get('rise_s', 0.0)))
    if rise > 0:
        ir *= np.clip(ta / rise, 0.0, 1.0) ** 0.5
    ir /= np.sqrt(np.mean(ir ** 2)) + 1e-12
    gap = int(max(0.0, float(cfg.get('pre_delay_ms') or 0.0)) / 1000.0 * sr)
    if gap:
        ir = np.concatenate([np.zeros(gap), ir])
    return ir.astype(np.float32)


def late_geometry(geom):
    """The room the late field is traced in: the geometry itself, or scaled by `physics.inner_scale` (a room that is
    larger inside than outside: its early reflections come from the walls you see, its tail from a volume that is
    `inner_scale` times bigger in every dimension)."""
    phys = (geom or {}).get('physics') or {}
    s = float(phys.get('inner_scale', 1.0) or 1.0)
    if s == 1.0:
        return geom
    g = dict(geom)
    for k in ('width_m', 'depth_m', 'height_m', 'radius_m', 'wall_h_m', 'ridge_h_m'):
        if k in g:
            g[k] = float(g[k]) * s
    if 'vertices' in g:
        g['vertices'] = (np.asarray(g['vertices'], float) * s).tolist()
    lis = dict(g.get('listener') or {})
    for k in ('x', 'y'):
        if k in lis:
            lis[k] = float(lis[k]) * s
    g['listener'] = lis
    return g


def rt60(geom, bands=None):
    """(bands, RT per band) of the physical room: the tracer's T30, with the coupled / dispersion / shape layers.

    For a coupled room it is the late slope (the second slope of a double decay), which is what the ear calls the
    room's reverberation; for a "reverse" or "gate" room the number is the natural room's (the shape is not a decay).
    """
    rt = tracer.trace(late_geometry(geom))
    t30 = np.asarray(rt.t30, float)
    phys = (geom or {}).get('physics') or {}
    if (geom or {}).get('coupled'):
        t, env = band_envelopes(rt, min_s=needed_s(geom, rt))
        env = apply_physics(t, env, dict(geom, physics=dict(phys, decay_shape='natural', dispersion=0)), rt=rt)
        for b in range(len(t30)):
            e = np.cumsum(env[b, ::-1])[::-1]
            edc = 10 * np.log10(np.maximum(e, 1e-300) / e[0])
            sel = (edc <= -35.0) & (edc >= -60.0)            # the late (second) slope
            if sel.sum() > 4:
                sl = np.polyfit(t[sel], edc[sel], 1)[0]
                if sl < 0:
                    t30[b] = -60.0 / sl
    k = float(phys.get('dispersion', 0.0) or 0.0)
    if k:
        t30 = t30 / (np.asarray(rt.bands, float) / 1000.0) ** k
    t30 = np.where(np.isfinite(t30), t30, np.nanmax(np.where(np.isfinite(t30), t30, np.nan)))
    if bands is None:
        return list(rt.bands), t30
    b = np.asarray(bands, float)
    return list(b), np.interp(np.log(b), np.log(np.asarray(rt.bands, float)), t30)
