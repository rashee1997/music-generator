# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Transient shaper (docs/PLUGINS.md): attack and sustain gain from two envelope followers.

On the channel mean of |x|: fast = follower (fast_ms attack, release_ms release), slow = follower (slow_ms attack,
release_ms release). tr = clip((fast - slow) / fast, 0, 1) is how much of now is an onset, su = clip((slow - fast) /
slow, 0, 1) how much is the body after one. gain_db = attack_db(t) tr + sustain_db(t) su, smoothed over 1 ms, applied
to every channel alike, so the image does not move. Silence (both followers under -100 dBFS) gets 0 dB.
"""
import math

import numpy as np

try:                                                    # numba when the engine has it; plain Python otherwise
    from jit_compat import njit
except ImportError:                                     # run on its own (python plugin.py is never needed, but be safe)
    def njit(*a, **k):
        return a[0] if len(a) == 1 and callable(a[0]) and not k else (lambda fn: fn)


@njit(fastmath=False)
def _follow(m, a_att, a_rel, out):
    e = 0.0
    for i in range(m.shape[0]):
        v = m[i]
        a = a_att if v > e else a_rel
        e = a * e + (1.0 - a) * v
        out[i] = e


@njit(fastmath=False)
def _onepole(x, a, out):
    y = x[0] if x.shape[0] else 0.0
    for i in range(x.shape[0]):
        y = a * y + (1.0 - a) * x[i]
        out[i] = y


def _coef(ms, sr):
    return math.exp(-1.0 / max(1.0, float(ms) * sr / 1000.0))


def process_automated(x, sr, params, curves):
    n = len(x)
    if n == 0:
        return x
    def cur(k):
        return np.asarray(curves[k], dtype=np.float64) if k in curves else np.full(n, float(params[k]))
    m = np.abs(x.astype(np.float64)).mean(axis=1)
    rel = _coef(params['release_ms'], sr)
    fast, slow = np.empty(n), np.empty(n)
    _follow(m, _coef(params['fast_ms'], sr), rel, fast)
    _follow(m, _coef(params['slow_ms'], sr), rel, slow)
    quiet = fast < 1e-5
    tr = np.where(quiet, 0.0, np.clip((fast - slow) / np.maximum(fast, 1e-12), 0.0, 1.0))
    su = np.where(quiet, 0.0, np.clip((slow - fast) / np.maximum(slow, 1e-12), 0.0, 1.0))
    gdb = cur('attack_db') * tr + cur('sustain_db') * su
    sm = np.empty(n)
    _onepole(gdb, _coef(1.0, sr), sm)
    return (x.astype(np.float64) * (10.0 ** (sm / 20.0))[:, None]).astype(np.float32)


def process(x, sr, params):
    return process_automated(x, sr, params, {})
