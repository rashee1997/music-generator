# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Dynamic EQ, the render's twin of src/lib.rs (docs/PLUGINS.md).

bp = the band through an RBJ band-pass (0 dB at its centre). Every SUB samples the band's mean square (all channels)
moves a dB envelope with its attack or release; the cut is (env - threshold) * (1 - 1/ratio), at most max_cut_db.
The output is x + (g - 1) * bp, which is a peaking cut of depth g at the centre. The gain reaches each sample as a
straight line from the cut two sub-blocks back to the cut one sub-block back, exactly as the streaming build hears it.
"""
import math

import numpy as np
from scipy.signal import lfilter

SUB = 32


def bandpass(f, q, sr):
    f = min(max(float(f), 10.0), 0.45 * sr)
    w0 = 2.0 * math.pi * f / sr
    alpha = math.sin(w0) / (2.0 * float(q))
    a0 = 1.0 + alpha
    return [alpha / a0, 0.0, -alpha / a0], [1.0, -2.0 * math.cos(w0) / a0, (1.0 - alpha) / a0]


def gains(bp, sr, p):
    """The linear gain per sample, (n,)."""
    n = len(bp)
    k = n // SUB
    power = np.mean(bp[:k * SUB].reshape(k, SUB, -1) ** 2, axis=(1, 2))
    level = 10.0 * np.log10(power + 1e-20)
    att = math.exp(-SUB / (float(p['attack_ms']) * 1e-3 * sr))
    rel = math.exp(-SUB / (float(p['release_ms']) * 1e-3 * sr))
    thr, slope, most = float(p['threshold_db']), 1.0 - 1.0 / float(p['ratio']), float(p['max_cut_db'])
    env, g = -120.0, np.empty(k)
    for i in range(k):
        a = att if level[i] > env else rel
        env = a * env + (1.0 - a) * level[i]
        g[i] = 10.0 ** (-min(most, max(0.0, (env - thr) * slope)) / 20.0)
    blocks = -(-n // SUB)
    cur = np.concatenate([[1.0], g])[:blocks]            # the cut after the block before
    prev = np.concatenate([[1.0, 1.0], g])[:blocks]      # ... and after the one before that
    ramp = (np.arange(SUB) + 1.0) / SUB
    out = prev[:, None] + (cur - prev)[:, None] * ramp[None, :]
    return out.reshape(-1)[:n]


def process(x, sr, params):
    b, a = bandpass(params['freq_hz'], params['q'], sr)
    bp = lfilter(b, a, x.astype(np.float64), axis=0)
    g = gains(bp, sr, params)[:, None]
    y = g * bp if params['listen'] else x + (g - 1.0) * bp
    return y.astype(np.float32)
