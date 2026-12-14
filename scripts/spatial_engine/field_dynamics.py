# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""field_dynamics.py - multiband dynamics on a delivered sound field without moving anything in it.

A compressor on each ambisonic channel on its own changes the ratios between the channels, and those ratios are the
directions: a loud source on the left pulls the left-pointing harmonics down by more than the rest and the scene
leans. Here the gain of each band is computed from the omnidirectional channel (W) only and the same gain is applied
to every channel of that band, so every direction keeps its place and only the level moves. SPARTA's ambisonic
compressor works the same way; this is our own implementation (`spatial_core::ambidyn`, with the identical
arithmetic below as the Python fallback).

The engine never holds a field for a binaural or loudspeaker delivery (each block is decoded as it is written), so
the block acts on the AmbiX deliverable only: `immersive.field_dynamics` with `stereo_decode: "ambix"` or an AmbiX
target. On other deliveries it is ignored, and `HoaBus.result` says so once.

Bands are split with fourth-order Linkwitz-Riley crossovers (two Butterworth sections each side); lower bands pass
the all-passes of the crossovers above them, so the bands sum back flat in magnitude. Each band has a soft-knee
curve (Giannoulis, Massberg and Reiss, JAES 2012), attack and release smoothing in dB and a makeup gain.
"""
import numpy as np
from jit_compat import njit
from scipy.signal import sosfilt
from spatial_hrtf import _rust_ops

DEFAULTS = {
    'enabled': False,
    'crossovers_hz': [250.0, 2500.0],
    'bands': [
        {'threshold_db': -18.0, 'ratio': 2.0, 'knee_db': 6.0, 'attack_ms': 20.0, 'release_ms': 250.0, 'makeup_db': 0.0},
        {'threshold_db': -18.0, 'ratio': 2.0, 'knee_db': 6.0, 'attack_ms': 10.0, 'release_ms': 150.0, 'makeup_db': 0.0},
        {'threshold_db': -20.0, 'ratio': 2.0, 'knee_db': 6.0, 'attack_ms': 5.0, 'release_ms': 100.0, 'makeup_db': 0.0},
    ],
}
BAND_KEYS = ('threshold_db', 'ratio', 'knee_db', 'attack_ms', 'release_ms', 'makeup_db')
BAND_RANGES = {'threshold_db': (-60.0, 0.0), 'ratio': (1.0, 20.0), 'knee_db': (0.0, 24.0),
               'attack_ms': (0.1, 200.0), 'release_ms': (5.0, 2000.0), 'makeup_db': (-12.0, 12.0)}
TRACE_HOP = 1024
Q_BUTTER = 1.0 / np.sqrt(2.0)


def cfg(block=None):
    """The block with defaults filled in. A `bands` list replaces the default list; each band fills its own gaps."""
    out = {'enabled': DEFAULTS['enabled'], 'crossovers_hz': list(DEFAULTS['crossovers_hz']),
           'bands': [dict(b) for b in DEFAULTS['bands']]}
    if isinstance(block, dict):
        if 'enabled' in block:
            out['enabled'] = bool(block['enabled'])
        if block.get('crossovers_hz') is not None:
            out['crossovers_hz'] = [float(f) for f in block['crossovers_hz']]
        if block.get('bands') is not None:
            base = DEFAULTS['bands'][-1]
            out['bands'] = [dict(base, **(b or {})) for b in block['bands']]
    return out


def problems(block):
    """What is wrong with an `immersive.field_dynamics` block, as `mix.immersive.field_dynamics...` lines."""
    pre = 'mix.immersive.field_dynamics'
    if block is None:
        return []
    if not isinstance(block, dict):
        return [f'{pre}: expected an object {{enabled, crossovers_hz, bands}}']
    out = [f'{pre}.{k}: unknown key (the engine would ignore it); known: {", ".join(sorted(DEFAULTS))}'
           for k in block if k not in DEFAULTS]
    if 'enabled' in block and not isinstance(block['enabled'], bool):
        out.append(f'{pre}.enabled: expected true or false')
    xo = block.get('crossovers_hz', DEFAULTS['crossovers_hz'])
    if not isinstance(xo, list) or not all(isinstance(f, (int, float)) and not isinstance(f, bool) for f in xo):
        return out + [f'{pre}.crossovers_hz: expected a list of frequencies in Hz']
    if any(not 40.0 <= float(f) <= 16000.0 for f in xo) or any(b <= a for a, b in zip(xo, xo[1:])):
        out.append(f'{pre}.crossovers_hz: {xo} must ascend, each within 40..16000 Hz')
    if len(xo) > 5:
        out.append(f'{pre}.crossovers_hz: at most 5 crossovers (6 bands)')
    bands = block.get('bands')
    if bands is not None:
        if not isinstance(bands, list) or len(bands) != len(xo) + 1:
            return out + [f'{pre}.bands: expected {len(xo) + 1} band objects, one more than the crossovers']
        for i, b in enumerate(bands):
            if not isinstance(b, dict):
                out.append(f'{pre}.bands[{i}]: expected an object')
                continue
            for k, v in b.items():
                if k not in BAND_RANGES:
                    out.append(f'{pre}.bands[{i}].{k}: unknown key; known: {", ".join(BAND_KEYS)}')
                elif not isinstance(v, (int, float)) or isinstance(v, bool) or not (
                        BAND_RANGES[k][0] <= float(v) <= BAND_RANGES[k][1]):
                    out.append(f'{pre}.bands[{i}].{k}: {v} is outside {BAND_RANGES[k][0]:g}..{BAND_RANGES[k][1]:g}')
    return out


def _rbj(kind, fc, sr):
    """One RBJ biquad as an SOS row, the coefficients `spatial_core::biquad::Coefs` uses."""
    w0 = 2.0 * np.pi * np.clip(fc / sr, 1e-6, 0.499)
    c, al = np.cos(w0), np.sin(w0) / (2.0 * Q_BUTTER)
    b = {'lp': ((1 - c) / 2, 1 - c, (1 - c) / 2), 'hp': ((1 + c) / 2, -(1 + c), (1 + c) / 2),
         'ap': (1 - al, -2 * c, 1 + al)}[kind]
    a0 = 1.0 + al
    return np.array([b[0] / a0, b[1] / a0, b[2] / a0, 1.0, -2.0 * c / a0, (1.0 - al) / a0])


def _split(x, crossovers, sr):
    """(bands, n, K) Linkwitz-Riley bands of a field, lower bands phase-matched by the higher crossovers' all-passes."""
    out, rest = [], np.asarray(x, np.float64)
    for b, fc in enumerate(crossovers):
        lp, hp = _rbj('lp', fc, sr), _rbj('hp', fc, sr)
        low = sosfilt(np.stack([lp, lp]), rest, axis=0)
        rest = sosfilt(np.stack([hp, hp]), rest, axis=0)
        for f2 in crossovers[b + 1:]:
            low = sosfilt(_rbj('ap', f2, sr)[None, :], low, axis=0)
        out.append(low)
    out.append(rest)
    return np.stack(out)


@njit(fastmath=False)
def _gains(w, thr, ratio, knee, att, rel, makeup):
    """(n, B) linear band gains from the W band signals `w (B, n)`: soft knee, attack/release in dB."""
    nb, n = w.shape
    lin = np.empty((n, nb))
    gr = np.empty((n, nb))
    for b in range(nb):
        g = 0.0
        slope = 1.0 / max(ratio[b], 1.0) - 1.0
        for t in range(n):
            over = 20.0 * np.log10(abs(w[b, t]) + 1e-12) - thr[b]
            k = max(knee[b], 0.0)
            if 2.0 * over < -k:
                target = 0.0
            elif k > 0.0 and 2.0 * abs(over) <= k:
                target = slope * (over + k / 2.0) ** 2 / (2.0 * k)
            else:
                target = slope * over
            a = att[b] if target < g else rel[b]
            g = a * g + (1.0 - a) * target
            gr[t, b] = g
            lin[t, b] = 10.0 ** ((g + makeup[b]) / 20.0)
    return lin, gr


def _smooth(ms, sr):
    return 0.0 if ms <= 0.0 else float(np.exp(-1.0 / (ms / 1000.0 * sr)))


def process(field, sr, block, trace_hop=TRACE_HOP):
    """(field, trace): the field with the band gains applied, and the mean gain reduction per band and hop (dB,
    `(frames, bands)`, frames = whole hops). The field is (n, K) in any normalisation whose first channel is W."""
    c = cfg(block)
    xo = [float(f) for f in c['crossovers_hz']]
    rows = np.array([[float(b[k]) for k in BAND_KEYS] for b in c['bands']], np.float64)
    rust_rows = rows.copy()
    rust_rows[:, 3:5] /= 1000.0                                 # Rust takes seconds
    got = _rust_ops.ambi_dynamics(field, sr, np.asarray(xo, np.float64), rust_rows, trace_hop)
    if got is not None:
        return got
    x = np.asarray(field, np.float32)
    bands = _split(x.astype(np.float64), xo, sr)                 # (B, n, K)
    att = np.array([_smooth(v, sr) for v in rows[:, 3]])
    rel = np.array([_smooth(v, sr) for v in rows[:, 4]])
    lin, gr = _gains(np.ascontiguousarray(bands[:, :, 0]), rows[:, 0].copy(), rows[:, 1].copy(), rows[:, 2].copy(),
                     att, rel, rows[:, 5].copy())
    y = np.einsum('bnk,nb->nk', bands, lin).astype(np.float32)
    frames = len(x) // trace_hop if trace_hop > 0 else 0
    trace = gr[:frames * trace_hop].reshape(frames, trace_hop, -1).mean(axis=1).astype(np.float32)
    return y, trace
