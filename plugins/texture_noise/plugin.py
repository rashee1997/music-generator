# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Tape hiss and vinyl crackle, the render's twin of src/lib.rs (docs/PLUGINS.md).

Every random number is a hash of the sample's index from the start of the run, the channel and the seed (murmur3's
finaliser), so this file and the WebAssembly build make the same noise without sharing a generator. Hiss is unit
white noise low-passed at tone_hz (one pole). A crackle is a sample whose second hash falls under rate / sr; its size
is the third hash squared with a random sign (many small clicks, a few big ones), high-passed at 500 Hz so it ticks
rather than thumps. The noise is scaled by level * ((1 - follow) + follow * env), where env is the part's own mean
absolute level on that channel, smoothed over 50 ms.
"""
import math

import numpy as np
from scipy.signal import lfilter

_M = np.uint32(0xFFFFFFFF)


def _fmix(h):
    h = h ^ (h >> np.uint32(16))
    h = h * np.uint32(0x85EBCA6B)
    h = h ^ (h >> np.uint32(13))
    h = h * np.uint32(0xC2B2AE35)
    return h ^ (h >> np.uint32(16))


def _unit(h):
    return (h >> np.uint32(8)).astype(np.float64) * (1.0 / 16777216.0)


def _hashes(n, ch, seed):
    with np.errstate(over='ignore'):
        base = np.uint32((seed * 0x85EBCA77 + ch * 0xC2B2AE3D) & 0xFFFFFFFF)
        h1 = _fmix(np.arange(n, dtype=np.uint32) * np.uint32(0x9E3779B1) + base)
        h2 = _fmix(h1 ^ np.uint32(0x68E31DA4))
        h3 = _fmix(h2 ^ np.uint32(0xB5297A4D))
    return h1, h2, h3


def _pole(hz, sr):
    return math.exp(-2.0 * math.pi * min(hz, 0.45 * sr) / sr)


def noise(n, ch, sr, params):
    """The noise for one channel before the level and the envelope (unit-ish scale)."""
    kind = params['kind']
    h1, h2, h3 = _hashes(n, ch, int(params['variation']))
    out = np.zeros(n)
    if kind in ('hiss', 'both'):
        a = _pole(float(params['tone_hz']), sr)
        white = (2.0 * _unit(h1) - 1.0) * math.sqrt(3.0)
        out += lfilter([1.0 - a], [1.0, -a], white)
    if kind in ('crackle', 'both'):
        p = float(params['crackle_per_s']) / sr
        u3 = _unit(h3)
        size = (2.0 * u3 - 1.0) ** 2 * np.where(u3 < 0.5, -1.0, 1.0)
        imp = np.where(_unit(h2) < p, size * 4.0, 0.0)
        a = _pole(500.0, sr)
        out += imp - lfilter([1.0 - a], [1.0, -a], imp)
    return out


def process(x, sr, params):
    xd = x.astype(np.float64)
    mono = xd.ndim == 1
    if mono:
        xd = xd[:, None]
    n = xd.shape[0]
    level = 10.0 ** (float(params['level_db']) / 20.0)
    follow = float(params['follow'])
    a_env = math.exp(-1.0 / (0.05 * sr))
    out = xd.copy()
    for c in range(xd.shape[1]):
        env = lfilter([1.0 - a_env], [1.0, -a_env], np.abs(xd[:, c]))
        out[:, c] += level * ((1.0 - follow) + follow * env) * noise(n, c, sr, params)
    out = out.astype(np.float32)
    return out[:, 0] if mono else out
