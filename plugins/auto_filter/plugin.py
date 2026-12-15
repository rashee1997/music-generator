# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Auto filter (docs/PLUGINS.md): a topology-preserving state-variable filter whose cutoff moves per sample.

cutoff(t) = cutoff_hz(t) * 2 ** (lfo_depth_oct(t) * lfo(t) + env_amount_oct(t) * env(t)), clamped to 20 Hz .. 0.49 sr;
lfo is a sine whose phase integrates lfo_rate_hz(t); env is a peak follower of the channel mean (5 ms attack,
env_release_ms release) clipped to 0..1. Per sample: g = tan(pi f / sr), k = 1 / Q, the SVF of Zavalishin (2012):
v1 = (ic1 + g (x - ic2)) / (1 + g (g + k)), v2 = ic2 + g v1, low = v2, band = v1, high = x - k v1 - v2.
drive_db feeds tanh before the filter and is undone after, so 0 dB is clean.
"""
import math

import numpy as np

try:                                                    # numba when the engine has it; plain Python otherwise
    from jit_compat import njit
except ImportError:                                     # run on its own (python plugin.py is never needed, but be safe)
    def njit(*a, **k):
        return a[0] if len(a) == 1 and callable(a[0]) and not k else (lambda fn: fn)

MODES = ('lowpass', 'bandpass', 'highpass')


@njit(fastmath=False)
def _svf(x, g, k, mode, out):
    n, ch = x.shape
    for c in range(ch):
        ic1 = 0.0
        ic2 = 0.0
        for i in range(n):
            v0 = x[i, c]
            gi = g[i]
            v1 = (ic1 + gi * (v0 - ic2)) / (1.0 + gi * (gi + k[i]))
            v2 = ic2 + gi * v1
            ic1 = 2.0 * v1 - ic1
            ic2 = 2.0 * v2 - ic2
            if mode == 0:
                out[i, c] = v2
            elif mode == 1:
                out[i, c] = v1
            else:
                out[i, c] = v0 - k[i] * v1 - v2


@njit(fastmath=False)
def _follow(m, a_att, a_rel, out):
    e = 0.0
    for i in range(m.shape[0]):
        v = m[i]
        a = a_att if v > e else a_rel
        e = a * e + (1.0 - a) * v
        out[i] = e


def _const(params, n, key):
    return np.full(n, float(params[key]), dtype=np.float64)


def process_automated(x, sr, params, curves):
    n = len(x)
    if n == 0:
        return x
    cur = {k: (np.asarray(curves[k], dtype=np.float64) if k in curves else _const(params, n, k))
           for k in ('cutoff_hz', 'resonance', 'lfo_rate_hz', 'lfo_depth_oct', 'env_amount_oct', 'drive_db')}
    phase = 2.0 * math.pi * np.cumsum(cur['lfo_rate_hz']) / sr
    octs = cur['lfo_depth_oct'] * np.sin(phase)
    if np.any(cur['env_amount_oct'] != 0.0):
        env = np.empty(n)
        rel = math.exp(-1.0 / max(1.0, float(params['env_release_ms']) * sr / 1000.0))
        _follow(np.abs(x.astype(np.float64)).mean(axis=1), math.exp(-1.0 / (0.005 * sr)), rel, env)
        octs = octs + cur['env_amount_oct'] * np.clip(env * 2.0, 0.0, 1.0)
    f = np.clip(cur['cutoff_hz'] * np.exp2(octs), 20.0, 0.49 * sr)
    g = np.tan(np.pi * f / sr)
    k = 1.0 / np.maximum(cur['resonance'], 0.05)
    drive = 10.0 ** (cur['drive_db'] / 20.0)
    xin = x.astype(np.float64)
    if np.any(cur['drive_db'] > 0.0):
        xin = np.tanh(xin * drive[:, None]) / drive[:, None]
    out = np.empty_like(xin)
    _svf(np.ascontiguousarray(xin), g, k, MODES.index(params['mode']), out)
    return out.astype(np.float32)


def process(x, sr, params):
    return process_automated(x, sr, params, {})
