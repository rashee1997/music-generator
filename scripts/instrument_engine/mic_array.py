"""mic_array.py - a modelled instrument heard through microphones at stated positions.

A SoundFont bank can hold recordings of an instrument through several microphones (`performance.mics`, delivered by the bank). A model has
no recordings, but microphone *positions* are acoustics, not samples: the instrument's pressure reaches a microphone after a distance, and
what changes with the position is physics that can be computed. This module is that computation, and it is called what it is, a
**simulated** array. It does not claim to be a recording of a real instrument in a real room.

For each microphone (all numbers in `performance.mic_array`, none here):

    level        1/r from `reference_m` (the close mic is 0 dB, a mic at four times the distance is 12 dB down), then the mic's `gain_db` trim
    delay        (r - r_nearest) / 343 m/s: the mics are not time-aligned, so the sum is a real multi-mic sum (set `align: true` to remove it)
    air          ISO 9613-1 air absorption over the distance (airabs.apply)
    directivity  an instrument radiates its highs in a narrower beam: a low-pass at `directivity_hz / (1 + off_axis_rolloff * |sin az|)`
    proximity    a mic closer than `reference_m` hears extra low end (`proximity_db` at 150 Hz and below)
    room         the early reflections of the space (spatial.synthesize_early_reflections) at `room_db` re the close mic's direct sound: the
                 reverberant field does not fall with distance the way the direct sound does, so a far mic is mostly room
    pan          the mic's `azimuth_deg` as a coincident (amplitude) pan, so the sum stays mono-safe (no spaced-pair comb)

The mics are summed, then the buffer is left to the caller's peak guard.
"""
import math

import numpy as np

import airabs
import dsp

C = 343.0
MIC_KEYS = ('name', 'distance_m', 'azimuth_deg', 'gain_db', 'room_db', 'proximity_db')
BLOCK_KEYS = ('enabled', 'mics', 'space', 'reference_m', 'directivity_hz', 'off_axis_rolloff', 'align', 'note')


def _balance(x, pan):
    th = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * math.pi / 4.0
    return x * np.array([math.cos(th) * math.sqrt(2.0), math.sin(th) * math.sqrt(2.0)], dtype=np.float32)


def problems(cfg, where='mic_array'):
    """Every reason a `mic_array` block cannot be used (empty = good)."""
    out = []
    mics = (cfg or {}).get('mics')
    if not isinstance(mics, list) or not mics:
        return [f'{where}.mics must be a non-empty list of microphones']
    if len(mics) > 6:
        out.append(f'{where}.mics: {len(mics)} microphones; the limit is 6')
    names = set()
    for i, m in enumerate(mics):
        w = f'{where}.mics[{i}]'
        if not isinstance(m, dict):
            out.append(f'{w} must be an object')
            continue
        bad = sorted(set(m) - set(MIC_KEYS))
        if bad:
            out.append(f'{w}: unknown key(s) {", ".join(bad)}; known: {", ".join(MIC_KEYS)}')
        if not isinstance(m.get('name'), str) or not m.get('name') or m['name'] in names:
            out.append(f'{w}.name must be a unique, non-empty string')
        names.add(m.get('name'))
        for k, lo, hi in (('distance_m', 0.05, 30.0), ('azimuth_deg', -90.0, 90.0), ('gain_db', -40.0, 12.0),
                          ('room_db', -60.0, 0.0), ('proximity_db', 0.0, 9.0)):
            v = m.get(k, 0.0 if k != 'distance_m' else None)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                out.append(f'{w}.{k}={v!r}: needs a number from {lo} to {hi}')
    for k, lo, hi in (('reference_m', 0.05, 5.0), ('directivity_hz', 1000.0, 20000.0), ('off_axis_rolloff', 0.0, 6.0)):
        if k in cfg and (isinstance(cfg[k], bool) or not isinstance(cfg[k], (int, float)) or not lo <= cfg[k] <= hi):
            out.append(f'{where}.{k}={cfg[k]!r}: needs a number from {lo} to {hi}')
    if 'align' in cfg and not isinstance(cfg['align'], bool):
        out.append(f'{where}.align must be true or false')
    if 'space' in cfg:
        import spatial
        if cfg['space'] not in spatial.ACOUSTIC_SPACES:
            out.append(f'{where}.space "{cfg["space"]}": use one of {", ".join(spatial.ACOUSTIC_SPACES)}')
    return out


def apply(buf, cfg, sr, elevation_deg=0.0):
    """`buf` (N, 2) float32 as heard through the declared microphones; same dtype, length N plus the largest delay."""
    import spatial
    mics = cfg['mics']
    ref = float(cfg.get('reference_m', 0.35))
    d_hz = float(cfg.get('directivity_hz', 12000.0))
    roll = float(cfg.get('off_axis_rolloff', 1.5))
    near = min(float(m['distance_m']) for m in mics)
    space = dict(spatial.ACOUSTIC_SPACES[str(cfg.get('space', 'hall'))])
    mono = buf.mean(axis=1).astype(np.float32)
    delays = [0 if cfg.get('align') else int(round((float(m['distance_m']) - near) / C * sr)) for m in mics]
    out = np.zeros((len(buf) + max(delays), 2), np.float32)
    for m, lag in zip(mics, delays):
        r, az = float(m['distance_m']), float(m.get('azimuth_deg', 0.0))
        x = buf * np.float32(min(1.0, ref / r) * 10.0 ** (float(m.get('gain_db', 0.0)) / 20.0))
        if r > ref:
            x = airabs.apply(x, r - ref, sr=sr)
        fc = d_hz / (1.0 + roll * abs(math.sin(math.radians(az))))
        if fc < sr / 2.0 - 500.0:
            x = dsp.slope_filter(x, sr=sr, f=fc, kind='lp', order=2)
        prox = float(m.get('proximity_db', 0.0))
        if prox > 0.0 and r < ref * 1.5:
            low = dsp.slope_filter(x, sr=sr, f=150.0, kind='lp', order=1)
            x = x + low * np.float32(10.0 ** (prox / 20.0) - 1.0)
        room_db = float(m.get('room_db', -60.0))
        if room_db > -59.0:
            # the reverberant field is not a function of where the mic stands: reflect from the reference distance, so `room_db` is
            # the room's level at every mic and only the direct sound falls with distance
            rl, rr = spatial.synthesize_early_reflections(mono, az, ref, space, elevation_deg=elevation_deg, sr=sr)
            g = np.float32(10.0 ** (room_db / 20.0) * 10.0 ** (float(m.get('gain_db', 0.0)) / 20.0))
            x = x + g * np.stack([rl, rr], 1).astype(np.float32)
        x = _balance(x, math.sin(math.radians(az)))
        out[lag:lag + len(x)] += x[:len(out) - lag]
    return out
