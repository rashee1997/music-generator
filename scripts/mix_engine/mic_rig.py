"""mic_rig.py - the scoring stage: every part sits at a seat on one stage and is picked up by a real microphone rig.

A rig (references/data/presets/mic_rigs/) lists microphones in metres from the conductor's podium, each with a model
(references/data/presets/mic_models/) whose polar pattern is first order per band: omni share A in
sensitivity = A + (1 - A) cos(theta). For every stem and every microphone the bus computes the distance, the arrival
time (distance / 343 m/s), the level (ref_m / distance), the polar pick-up at three bands, the model's on-axis lift
and ISO 9613-1 air absorption, and sums the result into the microphone's place in the stereo image. A section spot is
added per stem from the rig's `spots` (by kind for hybrid and invented instruments; none for electronic parts), and
early reflections come from the space's geometry as in the stereo stage. A part with `mics: false` skips the stage
and is panned dry.

It has the same interface as StereoStageBus: add(name, signal, spec), add_reverb(signal), result().
"""
from __future__ import annotations

import math

import numpy as np

C_MPS = 343.0
XOVER_HZ = (1000.0, 4000.0)      # the band edges a model's `bands` list is read at
PLAYER_Z = 1.2                   # height of an instrument's sound above the floor (m)


def _load(kind, name):
    import presets
    p = presets.exact(kind, name)
    if p is None:
        raise KeyError(f'no {kind} preset "{name}"')
    return p


def rig_from_score(score, mx=None):
    """The rig a piece asks for, or None. The score's `mics` is {"rig": name, "why": ..., optional overrides
    "mics", "spots", "seating", "stage"}; `mics: false` or no `mics` means no rig (the old path)."""
    m = (score or {}).get('mics')
    if not isinstance(m, dict) or not m.get('rig') or str(m.get('rig')).upper() == 'CHOOSE':
        return None
    rig = dict(_load('mic_rigs', m['rig']))
    for k in ('mics', 'spots', 'seating', 'stage', 'ref_m', 'room_er_scale'):
        if k in m:
            rig[k] = m[k]
    return rig


def _band_centres():
    return np.array([300.0, 2000.0, 8000.0])


def _omni_at(model, f):
    """Omni share A at frequencies f, interpolated in log frequency between the model's three band centres."""
    shares = [float(b.get('omni', 1.0)) for b in model.get('bands', [])] or [1.0]
    shares = (shares + [shares[-1]] * 3)[:3]
    lf = np.log10(np.maximum(f, 20.0))
    return np.interp(lf, np.log10(_band_centres()), shares)


def _axis(mic):
    az = math.radians(float(mic.get('aim_deg', 0.0)))
    tl = math.radians(float(mic.get('tilt_deg', 0.0)))
    return np.array([math.sin(az) * math.cos(tl), math.cos(az) * math.cos(tl), -math.sin(tl)])


def mic_response(model, mic_pos, axis, src, f):
    """(distance m, complex-free magnitude response at f) of one microphone for a source at src."""
    v = np.asarray(src, float) - np.asarray(mic_pos, float)
    r = max(0.3, float(np.linalg.norm(v)))
    cos_t = float(np.dot(v / r, axis))
    a = _omni_at(model, f)
    polar = np.abs(a + (1.0 - a) * cos_t)
    sh = model.get('on_axis_shelf') or {}
    if sh.get('db'):
        lift = float(sh['db']) * max(0.0, cos_t)
        polar = polar * 10 ** (lift * (f / (f + float(sh.get('hz', 4000.0)))) / 20.0)
    return r, polar


def seat_of(spec, rig):
    """(x, y, z) of a part on the stage and whether it was seated (stage_xy or the rig's seating) or converted from
    its azimuth and distance."""
    sp = spec.get('spatial') or {}
    if isinstance(sp.get('stage_xy'), (list, tuple)) and len(sp['stage_xy']) == 2:
        x, y = sp['stage_xy']
        return (float(x), float(y), float(sp.get('stage_z', PLAYER_Z))), True
    inst = str(spec.get('inst') or '').lower().replace('-', '_')
    seats = rig.get('seating') or {}
    for key in sorted(seats, key=len, reverse=True):       # "violins_2" before "violin"
        if key in inst:
            x, y = seats[key]
            return (float(x), float(y), PLAYER_Z), True
    az = math.radians(float(sp.get('azimuth', 0.0)))
    d = max(0.5, float(sp.get('distance', 1.5))) * 3.0      # the old 1.5-3.5 m listener distances, spread to a stage
    return (d * math.sin(az), max(1.0, d * math.cos(az)), PLAYER_Z), False


def _pan_gains(p):
    p = float(np.clip(p, -1.0, 1.0))
    a = (p + 1.0) * math.pi / 4.0
    return math.cos(a), math.sin(a)


class MicRigBus:
    def __init__(self, mx, space_cfg, sr, rig):
        self.rig = rig
        self.space = space_cfg or {}
        self.sr = int(sr)
        self.ref = float(rig.get('ref_m', 5.0))
        self.models = {}
        self.out = None
        self.reverb = None
        self.unseated = []
        self.n_in = 0
        mains = [m for m in rig.get('mics', []) if m.get('role') in ('main', 'outrigger')] or rig.get('mics', [])
        self.mains = mains
        st = rig.get('stage') or {}
        centre = (0.0, float(st.get('depth_m', 19.0)) * 0.35, PLAYER_Z)
        f = np.array([1000.0])
        lsum = rsum = 0.0
        for m in mains:
            r, pol = mic_response(self._model(m['model']), (m['x'], m['y'], m['z']), _axis(m), centre, f)
            g = 10 ** (float(m.get('gain_db', 0.0)) / 20.0) * min(4.0, self.ref / r) * float(pol[0])
            gl, gr = _pan_gains(m.get('pan', 0.0))
            lsum += g * gl
            rsum += g * gr
        self.norm = 1.0 / max(1e-6, lsum, rsum)

    def _model(self, name):
        if name not in self.models:
            self.models[name] = _load('mic_models', name)
        return self.models[name]

    def _acc(self, y):
        n = len(y)
        if self.out is None:
            self.out = np.zeros((n, 2), np.float32)
        elif len(self.out) < n:
            self.out = np.vstack([self.out, np.zeros((n - len(self.out), 2), np.float32)])
        self.out[:n] += y

    def _spot(self, spec):
        sp = self.rig.get('spots') or {}
        kind = spec.get('mic_kind')
        by = sp.get('by_kind') or {}
        if kind in by:
            return None if by[kind] is None else {**{k: v for k, v in sp.items() if k != 'by_kind'}, **by[kind]}
        return {k: v for k, v in sp.items() if k != 'by_kind'} if sp else None

    def add(self, name, signal, spec):
        x = np.asarray(signal, dtype=np.float32)
        if x.size == 0:
            return
        if x.ndim == 1:
            x = np.column_stack([x, x])
        self.n_in = max(self.n_in, len(x))
        if spec.get('mics') is False:                       # off the stage on purpose: panned dry
            if np.allclose(x[:, 0], x[:, 1]):
                gl, gr = _pan_gains(spec.get('pan', 0.0))
                x = np.column_stack([x[:, 0] * gl * 1.4142, x[:, 0] * gr * 1.4142]).astype(np.float32)
            self._acc(x)
            return
        src, seated = seat_of(spec, self.rig)
        if not seated:
            self.unseated.append(name)
        mono = x.mean(axis=1).astype(np.float64)
        entries = [(m, m.get('pan', 0.0), 10 ** (float(m.get('gain_db', 0.0)) / 20.0), 0.0) for m in self.rig.get('mics', [])]
        main_delay = np.mean([math.dist(src, (m['x'], m['y'], m['z'])) for m in self.mains]) / C_MPS if self.mains else 0.0
        spot = self._spot(spec)
        if spot:
            d = float(spot.get('distance_m', 1.5))
            sm = {'model': spot.get('model', 'cardioid_sdc'), 'x': src[0], 'y': src[1] - d,
                  'z': float(spot.get('height_m', 2.2))}
            dz = src[2] - sm['z']
            sm['aim_deg'] = 0.0
            sm['tilt_deg'] = -math.degrees(math.atan2(dz, d))
            half = float((self.rig.get('stage') or {}).get('width_m', 26.0)) / 2.0
            extra = max(0.0, main_delay - math.dist(src, (sm['x'], sm['y'], sm['z'])) / C_MPS) if spot.get('align', True) else 0.0
            entries.append((sm, src[0] / half, 10 ** (float(spot.get('gain_db', -12.0)) / 20.0), extra))
        max_d = max(math.dist(src, (m['x'], m['y'], m['z'])) for m, *_ in entries) / C_MPS + max(e[3] for e in entries)
        pad = int(math.ceil(max_d * self.sr)) + 16
        n = len(mono) + pad
        nfft = 1 << (n - 1).bit_length()
        X = np.fft.rfft(mono, nfft)
        f = np.fft.rfftfreq(nfft, 1.0 / self.sr)
        import airabs
        alpha = np.asarray(airabs.alpha_db_per_m(np.maximum(f, 1.0)), float)
        HL = np.zeros_like(X)
        HR = np.zeros_like(X)
        for m, pan, g, extra in entries:
            pos = (m['x'], m['y'], m['z'])
            r, pol = mic_response(self._model(m['model']), pos, _axis(m), src, f)
            mag = g * min(4.0, self.ref / r) * pol * 10 ** (-alpha * r / 20.0)
            H = mag * np.exp(-2j * np.pi * f * (r / C_MPS + extra))
            gl, gr = _pan_gains(pan)
            HL += H * gl
            HR += H * gr
        yl = np.fft.irfft(X * HL, nfft)[:n] * self.norm
        yr = np.fft.irfft(X * HR, nfft)[:n] * self.norm
        self._acc(np.column_stack([yl, yr]).astype(np.float32))
        self._early(mono, src, spec, n)

    def _early(self, mono, src, spec, n):
        geom = (self.space.get('reflections') or {}).get('geometry')
        # B3 directivity: shape the room send (early reflections) by the instrument's radiation
        fam = None
        dv = spec.get('directivity', None)
        if dv not in (False, None, 'false', '0'):
            if isinstance(dv, str) and dv not in ('true', 'True'):
                fam = dv
            else:
                fam = spec.get('family') or spec.get('inst')
            if fam:
                try:
                    import directivity as _dir
                    out = _dir.apply_room_send(mono, str(fam).lower().split('/')[-1], self.sr)
                    out = np.asarray(out, dtype=np.float64)
                    if out.ndim > 1:
                        out = out.mean(axis=1)
                    mono = out[:len(mono)]
                except Exception:
                    pass
        if not geom:
            return
        from .dsp_utils import wet_dryness
        scale = float(self.rig.get('room_er_scale', 0.45)) * (1.0 - wet_dryness(spec))
        if scale <= 1e-3:
            return
        try:
            from spatial_hrtf import room as hroom
            tree = np.mean([(m['x'], m['y'], m['z']) for m in self.mains], axis=0)
            v = np.asarray(src) - tree
            dist = float(np.linalg.norm(v))
            az = math.degrees(math.atan2(v[0], v[1]))
            el = math.degrees(math.asin(np.clip(v[2] / max(dist, 1e-6), -1, 1)))
            y = np.zeros((n, 2), np.float32)
            for tap in (hroom.taps(geom, az, el, dist, sr=self.sr) or [])[:6]:
                d = int(round(float(tap.get('delay_ms', 0.0)) / 1000.0 * self.sr))
                g = float(tap.get('level', 0.0)) * scale
                if d <= 0 or g <= 1e-4 or d >= n:
                    continue
                gl, gr = _pan_gains(math.sin(math.radians(float(tap.get('azimuth', az)))))
                seg = mono[:n - d].astype(np.float32) * np.float32(g)
                k = min(len(seg), n - d)
                y[d:d + k, 0] += seg[:k] * gl
                y[d:d + k, 1] += seg[:k] * gr
            self._acc(y)
        except Exception:
            pass

    def add_reverb(self, signal):
        rv = np.asarray(signal, dtype=np.float32)
        if rv.size == 0:
            return
        if self.reverb is None:
            self.reverb = rv.copy()
        else:
            n = max(len(self.reverb), len(rv))
            out = np.zeros((n, 2), np.float32)
            out[:len(self.reverb)] += self.reverb
            out[:len(rv)] += rv
            self.reverb = out

    def result(self):
        if self.unseated:
            print(f'  [mix] mic rig: no seat for {", ".join(sorted(set(self.unseated)))}; placed from azimuth and distance')
        st = self.out[:self.n_in] if self.out is not None else np.zeros((0, 2), np.float32)   # same length as the stems
        if self.reverb is not None:
            n = max(len(st), len(self.reverb))
            out = np.zeros((n, 2), np.float32)
            out[:len(st)] += st
            out[:len(self.reverb)] += self.reverb
            return out
        return st
