# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Rhythm gate (docs/PLUGINS.md): a 16-step pattern at a tempo turns a part down on its off steps.

step(t) = floor((t - offset_s) * bpm / 60 * per_beat) mod steps, per_beat = 1, 2, 4 or 8 for 1/4 .. 1/32;
target = 1 on a step whose bit is set, else 1 - depth(t); the gain follows the target through a one-pole of
smooth_ms(t). Before offset_s the gate is open.
"""
import math

import numpy as np

try:                                                    # numba when the engine has it; plain Python otherwise
    from jit_compat import njit
except ImportError:                                     # run on its own (python plugin.py is never needed, but be safe)
    def njit(*a, **k):
        return a[0] if len(a) == 1 and callable(a[0]) and not k else (lambda fn: fn)

PER_BEAT = {'1/4': 1.0, '1/8': 2.0, '1/16': 4.0, '1/32': 8.0}


@njit(fastmath=False)
def _smooth(target, coef, out):
    g = target[0] if target.shape[0] else 1.0
    for i in range(target.shape[0]):
        g = coef[i] * g + (1.0 - coef[i]) * target[i]
        out[i] = g


def process_automated(x, sr, params, curves):
    n = len(x)
    if n == 0:
        return x
    def cur(k):
        return np.asarray(curves[k], dtype=np.float64) if k in curves else np.full(n, float(params[k]))
    t = np.arange(n, dtype=np.float64) / sr - float(params['offset_s'])
    steps = int(params['length'])
    idx = np.floor(np.maximum(t, 0.0) * float(params['bpm']) / 60.0 * PER_BEAT[params['division']]).astype(np.int64) % steps
    on = ((int(params['pattern']) >> idx) & 1).astype(bool) | (t < 0)
    target = np.where(on, 1.0, 1.0 - np.clip(cur('depth'), 0.0, 1.0))
    coef = np.exp(-1.0 / np.maximum(1.0, cur('smooth_ms') * sr / 1000.0))
    gain = np.empty(n)
    _smooth(target, coef, gain)
    return (x.astype(np.float64) * gain[:, None]).astype(np.float32)


def process(x, sr, params):
    return process_automated(x, sr, params, {})
