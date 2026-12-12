"""mic_array.py - a modelled instrument heard through microphones at stated positions.

A SoundFont bank can hold recordings of an instrument through several microphones (`performance.mics`, delivered by the bank). A model has
no recordings, but microphone *positions* are acoustics, not samples: the instrument's pressure reaches a microphone after a distance, and
what changes with the position is physics that can be computed. This module is that computation, and it is called what it is, a
**simulated** array. It does not claim to be a recording of a real instrument in a real room.

For each microphone (all numbers in `performance.mic_array`, none here):

    level        1/r from `reference_m` (the close mic is 0 dB), then the mic's `gain_db` trim on the direct sound only
    delay        arrival time r / 343 m/s. `align_to: "<mic name>"` delays every nearer mic to that mic's arrival (spot mics are time-aligned
                 to the main pair in practice); farther mics stay late
    air          ISO 9613-1 air absorption over the extra distance (airabs.apply)
    directivity  a source of radius `source_radius_m` radiates a beam: the off-axis loss at frequency f is 1.086 (k a sin az)^2 dB
                 (k = 2 pi f / c; a smooth baseline, floored at `directivity_floor_db`): negligible below ~1 kHz, large above ~4 kHz
    proximity    a pressure-gradient capsule hears extra low end close to the source: the gradient factor G = sqrt(1 + 1/(k r)^2) for a
                 figure-8, (1 + G) / 2 for a cardioid, none for an omni (`capsule` per mic). Capped at +12 dB
    room         one reverberant level for the whole array, `room_db` re the close mic's direct sound, because the reverberant field does not
                 fall with distance; a mic's `room_gain_db` only trims its share. The reflections are the space's early reflections
                 (spatial.synthesize_early_reflections)
    pan          the mic's `azimuth_deg` as a coincident (amplitude) pan, so the sum stays mono-safe (no spaced-pair comb)
"""
import math

import numpy as np

import airabs
import dsp

C = 343.0
CAPSULES = ('omni', 'cardioid', 'figure8')
MIC_KEYS = ('name', 'distance_m', 'azimuth_deg', 'gain_db', 'room_gain_db', 'capsule')
BLOCK_KEYS = ('enabled', 'setup', 'mics', 'space', 'reference_m', 'source_radius_m', 'directivity_floor_db', 'room_db', 'align_to', 'note')
SETUP_DROP = ('name', 'character', 'provenance', 'note', '_source')


def resolve(block, explicit=None):
    """A `mic_array` block with its named setup laid under it.

    `setup: "<name>"` names a preset in references/data/presets/mics/ (or the project's own). The setup REPLACES the default microphones; any
    key the piece wrote itself (`explicit`: the track's or instrument preset's own block) is laid over the setup. An unknown setup is an error."""
    import presets
    out = dict(block or {})
    name = (explicit or {}).get('setup') or out.get('setup')
    if not name:
        return out
    s = presets.exact('mics', name)
    if s is None:
        raise ValueError(f'unknown mic setup "{name}"; known: {", ".join(sorted(presets.load("mics"))) or "none"}')
    base = {k: v for k, v in s.items() if k not in SETUP_DROP}
    base.update({k: v for k, v in (explicit or {}).items() if k != 'setup'})
    base['enabled'] = out.get('enabled', True) if 'enabled' not in (explicit or {}) else explicit['enabled']
    base['setup'] = name
    return base
MAX_PROXIMITY_DB = 12.0


def _balance(x, pan):
    th = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * math.pi / 4.0
    return x * np.array([math.cos(th) * math.sqrt(2.0), math.sin(th) * math.sqrt(2.0)], dtype=np.float32)


def problems(cfg, where='mic_array'):
    """Every reason a `mic_array` block cannot be used (empty = good)."""
    out = []
    if (cfg or {}).get('setup') is not None:
        try:
            cfg = resolve(cfg, cfg)
        except ValueError as exc:
            return [f'{where}: {exc}']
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
        for k, lo, hi in (('distance_m', 0.05, 30.0), ('azimuth_deg', -90.0, 90.0), ('gain_db', -40.0, 12.0), ('room_gain_db', -30.0, 12.0)):
            v = m.get(k, 0.0 if k != 'distance_m' else None)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                out.append(f'{w}.{k}={v!r}: needs a number from {lo} to {hi}')
        if m.get('capsule', 'cardioid') not in CAPSULES:
            out.append(f'{w}.capsule "{m.get("capsule")}": use one of {", ".join(CAPSULES)}')
    for k, lo, hi in (('reference_m', 0.05, 5.0), ('source_radius_m', 0.0, 1.0), ('directivity_floor_db', -40.0, 0.0), ('room_db', -60.0, 0.0)):
        if k in cfg and (isinstance(cfg[k], bool) or not isinstance(cfg[k], (int, float)) or not lo <= cfg[k] <= hi):
            out.append(f'{where}.{k}={cfg[k]!r}: needs a number from {lo} to {hi}')
    if cfg.get('align_to') not in (None, '') and cfg['align_to'] not in names:
        out.append(f'{where}.align_to "{cfg["align_to"]}" is not the name of a microphone ({", ".join(sorted(n for n in names if n))})')
    if 'space' in cfg:
        import spatial
        if cfg['space'] not in spatial.ACOUSTIC_SPACES:
            out.append(f'{where}.space "{cfg["space"]}": use one of {", ".join(spatial.ACOUSTIC_SPACES)}')
    return out


def proximity_db(f, r, capsule):
    """Low-end boost in dB of a gradient capsule at distance r metres, frequency f (array)."""
    if capsule == 'omni':
        return np.zeros_like(f)
    k = 2.0 * np.pi * np.maximum(f, 1.0) / C
    g = np.sqrt(1.0 + 1.0 / (k * r) ** 2)
    gain = g if capsule == 'figure8' else 0.5 * (1.0 + g)
    return np.minimum(20.0 * np.log10(gain), MAX_PROXIMITY_DB)


def directivity_db(f, az_deg, radius, floor_db):
    """Off-axis loss in dB (<= 0) of a source of `radius` metres at `az_deg` off its axis, frequency f (array)."""
    k = 2.0 * np.pi * f / C
    return np.maximum(-1.086 * (k * radius * math.sin(math.radians(az_deg))) ** 2, floor_db)


def _fast_len(m):
    """The smallest m' >= m with no prime factor above 5 (scipy's fast real-FFT length)."""
    import scipy.fft
    return int(scipy.fft.next_fast_len(int(m), real=True))


def _shape(x, sr, db_of_f):
    """Zero-phase magnitude shaping of a (N, 2) buffer by `db_of_f(frequencies)`."""
    n = len(x)
    # at least one second of zero padding: the filter's pre-ring wraps into the padding, not onto the end of the note.
    # Rounded up to a length whose only prime factors are 2, 3 and 5: n + sr is often a large prime times a small
    # number, and pocketfft took ~2 s per channel pass on those (four stems of jaguar_vsco: 26 s of 77 s).
    m = _fast_len(n + int(sr))
    f = np.fft.rfftfreq(m, 1.0 / sr)
    g = (10.0 ** (db_of_f(f) / 20.0)).astype(np.float32)
    return np.fft.irfft(np.fft.rfft(x, n=m, axis=0) * g[:, None], n=m, axis=0)[:n].astype(np.float32)


def apply(buf, cfg, sr, elevation_deg=0.0):
    """`buf` (N, 2) float32 as heard through the declared microphones; same dtype, length N plus the largest delay."""
    import spatial
    mics = cfg['mics']
    ref = float(cfg.get('reference_m', 0.35))
    radius = float(cfg.get('source_radius_m', 0.15))
    floor = float(cfg.get('directivity_floor_db', -12.0))
    room_db = float(cfg.get('room_db', -22.0))
    space = dict(spatial.ACOUSTIC_SPACES[str(cfg.get('space', 'hall'))])
    mono = buf.mean(axis=1).astype(np.float32)
    dist = [float(m['distance_m']) for m in mics]
    arrive = list(dist)
    if cfg.get('align_to'):
        r_ref = dist[[m['name'] for m in mics].index(cfg['align_to'])]
        arrive = [max(d, r_ref) for d in dist]          # a nearer mic waits for the aligned one; a farther one is left late
    lags = [int(round((a - min(arrive)) / C * sr)) for a in arrive]
    out = np.zeros((len(buf) + max(lags), 2), np.float32)
    rl = rr = None
    if room_db > -59.0:
        # the reverberant field is not a function of where the mic stands: reflect once, from the reference distance
        rl, rr = spatial.synthesize_early_reflections(mono, 0.0, ref, space, elevation_deg=elevation_deg, sr=sr)
        room = np.stack([rl, rr], 1).astype(np.float32) * np.float32(10.0 ** (room_db / 20.0))
    for m, lag, r in zip(mics, lags, dist):
        az = float(m.get('azimuth_deg', 0.0))
        x = buf * np.float32(min(1.0, ref / r) * 10.0 ** (float(m.get('gain_db', 0.0)) / 20.0))
        if r > ref:
            x = airabs.apply(x, r - ref, sr=sr)
        cap = m.get('capsule', 'cardioid')
        if radius > 0.0 or cap != 'omni':
            x = _shape(x, sr, lambda f: directivity_db(f, az, radius, floor) + proximity_db(f, r, cap))
        if room_db > -59.0:
            x = x + room * np.float32(10.0 ** (float(m.get('room_gain_db', 0.0)) / 20.0))
        x = _balance(x, math.sin(math.radians(az)))
        out[lag:lag + len(x)] += x[:len(out) - lag]
    return out
