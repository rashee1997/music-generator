# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""direct.py - a source rendered straight through the measured head set, without the ambisonic field.

An order-5 field is a smoothed copy of the scene: its decoder reproduces each direction's magnitude above the
crossover but blurs the fine spectral notches that tell up from down and front from back. For a few foreground
objects (a lead line, a voice) that is the cue that matters most, so those can skip the field and be convolved with
the head set itself, interpolated between its three nearest measured directions. This is SPARTA's binauraliser
idea; the implementation here is ours (`spatial_core::hrtf` in Rust, with a static-direction fallback below).

Interpolating raw HRIRs smears their onsets (two impulses at different times averaged are two half impulses), so
the set is time-aligned first: each response is shifted to start `LEAD` samples before its onset, the removed
delay is kept per ear, and the renderer adds the interpolated delay back with a fractional delay line. Directions
are interpolated with barycentric weights on the convex hull of the measured grid (VBAP-style), which stays valid
for a grid with a hole under the listener.

A track asks for it with `"spatial": {"render": "direct"}`. It applies to the direct sound on a binaural delivery;
reflections and the late field still come from the field, and on a loudspeaker or AmbiX delivery the key is ignored.
"""
import numpy as np

from . import _rust_ops

LEAD = 4               # samples kept before each detected onset
ONSET = 0.1            # onset = first sample at this fraction of the response's own peak
HOP = 256              # direction updates per this many samples on a moving source
_SETS = {}


def unit(az_deg, el_deg):
    """(n, 3) unit vectors (x front, y left, z up) for engine azimuths (clockwise, +90 = right) and elevations."""
    az, el = np.radians(np.atleast_1d(np.asarray(az_deg, float))), np.radians(np.atleast_1d(np.asarray(el_deg, float)))
    return np.stack([np.cos(el) * np.cos(az), -np.cos(el) * np.sin(az), np.sin(el)], axis=1)


def align(hrirs):
    """(aligned (Q, 2, L) float32, delays (Q, 2) float32 samples, dirs (Q, 3), tri (T, 3), inv (T, 3, 3)).

    `hrirs` is a `sig.HRIRs` (left, right (Q, L), azi/zen in radians, spaudiopy's convention: azimuth
    counter-clockwise, zenith from the top)."""
    from scipy.spatial import ConvexHull
    pair = np.stack([np.asarray(hrirs.left, float), np.asarray(hrirs.right, float)], axis=1)     # (Q, 2, L)
    q, _, taps = pair.shape
    peak = np.max(np.abs(pair), axis=2, keepdims=True)
    onset = np.argmax(np.abs(pair) >= ONSET * np.maximum(peak, 1e-12), axis=2)                  # (Q, 2)
    shift = np.maximum(onset - LEAD, 0)
    aligned = np.zeros_like(pair)
    for i in range(q):
        for e in (0, 1):
            s = int(shift[i, e])
            aligned[i, e, :taps - s] = pair[i, e, s:]
    keep = int(min(taps, np.max(taps - shift)))
    azi, zen = np.asarray(hrirs.azi, float), np.asarray(hrirs.zen, float)
    dirs = np.stack([np.sin(zen) * np.cos(azi), np.sin(zen) * np.sin(azi), np.cos(zen)], axis=1)
    tri = ConvexHull(dirs).simplices.astype(np.int64)
    inv = np.linalg.inv(dirs[tri].transpose(0, 2, 1))
    return (aligned[:, :, :keep].astype(np.float32), shift.astype(np.float32), dirs.astype(np.float32), tri,
            inv.astype(np.float32))


def head_set(sr):
    """The current head set, aligned once per (set, rate)."""
    from . import binaural
    key = (binaural._dataset['path'], binaural._dataset['name'], int(sr))
    if key not in _SETS:
        _SETS[key] = align(binaural._load_hrirs(int(sr)))
    return _SETS[key]


def weights(d, dirs, tri, inv):
    """([i, j, k], [g_i, g_j, g_k]) for unit direction `d`: the same choice `spatial_core::hrtf` makes."""
    g = inv @ np.asarray(d, float)                                                    # (T, 3)
    low = g.min(axis=1)
    t = int(np.argmax(low >= -1e-5)) if np.any(low >= -1e-5) else int(np.argmax(low))
    w = np.maximum(g[t], 0.0)
    if w.sum() <= 1e-9:
        return [int(np.argmax(dirs @ d))] * 3, np.array([1.0, 0.0, 0.0])
    return list(tri[t]), w / w.sum()


def _lagrange(y, pos):
    """y read at fractional positions with the 4-point Lagrange weights the Rust delay line uses (zero before 0)."""
    pad = np.concatenate([np.zeros(2), np.asarray(y, float), np.zeros(3)])
    p = np.asarray(pos, float) + 2.0
    i = np.floor(p).astype(np.int64)
    f = p - i
    i = np.clip(i, 1, len(pad) - 3)
    w = (-f * (f - 1.0) * (f - 2.0) / 6.0, (f + 1.0) * (f - 1.0) * (f - 2.0) / 2.0,
         -(f + 1.0) * f * (f - 2.0) / 2.0, (f + 1.0) * f * (f - 1.0) / 6.0)
    out = w[0] * pad[i - 1] + w[1] * pad[i] + w[2] * pad[i + 1] + w[3] * pad[i + 2]
    return np.where(p < 1.0, 0.0, out)


def _static(x, d, s, sr):
    """Fallback for a fixed direction: one interpolated pair, convolved, delayed by the interpolated onset."""
    import compute
    aligned, delays, dirs, tri, inv = s
    idx, w = weights(d, dirs, tri, inv)
    h = np.tensordot(w, aligned[idx].astype(float), axes=1)                         # (2, L)
    delay = w @ delays[idx].astype(float)                                           # (2,)
    n = len(x)
    t = np.arange(n, dtype=float)
    out = np.empty((n, 2), np.float32)
    for e in (0, 1):
        y = compute.conv(x, h[e])[:n]
        out[:, e] = _lagrange(y, t - delay[e])
    return out


def render(x, az_deg, el_deg, sr, hop=HOP):
    """(n, 2) ears for a mono signal at a fixed (az, el) or along per-sample arrays of them; None when the head set
    or (for a moving source) the Rust renderer is not available, in which case the caller keeps the field route."""
    x = np.asarray(x, np.float32).reshape(-1)
    n = len(x)
    try:
        s = head_set(sr)
    except Exception:
        return None
    az, el = np.atleast_1d(np.asarray(az_deg, float)), np.atleast_1d(np.asarray(el_deg, float))
    moving = len(az) > 1 or len(el) > 1
    frames = max(1, -(-n // hop))
    at = np.minimum(np.arange(frames) * hop, n - 1)
    track = unit(az[np.minimum(at, len(az) - 1)], el[np.minimum(at, len(el) - 1)])
    got = _rust_ops.hrtf_render(x, *s, track, hop)
    if got is not None:
        lat = _rust_ops.HRTF_READ_LATENCY                     # the delay line reads this far behind: take it back out
        out = np.zeros((n, 2), np.float32)
        out[:n - lat] = got[lat:]
        return out
    if moving:
        return None
    return _static(x, track[0], s, sr)
