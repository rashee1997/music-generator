# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Slew limiter and soft clipper, the render's twin of src/lib.rs (docs/PLUGINS.md).

Slew: with s = slew_per_ms * 1000 / sr, y[n] = x[n] when |x[n] - y[n-1]| <= s, otherwise y[n-1] moved by s toward
x[n]. Clip: with c the ceiling and g the drive, y = c * tanh(g * x / c) / g, so a quiet signal keeps its level and a
loud one bends toward c. "both" slews, then clips.

The slew loop runs in Python only where the limiter is engaged: while y follows x, the next steep step is found with
numpy, and the sample loop runs from there until y has caught x again.
"""
import numpy as np


def _slew(x, s):
    y = x.copy()
    n = len(x)
    steep = np.flatnonzero(np.abs(np.diff(x)) > s) + 1
    i, k = 0, 0
    while k < len(steep):
        i = max(i, int(steep[k]))
        k += 1
        if i >= n:
            break
        prev = y[i - 1]
        while i < n:
            d = x[i] - prev
            if abs(d) <= s:
                y[i] = x[i]
                break
            prev = prev + (s if d > 0 else -s)
            y[i] = prev
            i += 1
        i += 1
        while k < len(steep) and steep[k] < i:
            k += 1
    return y


def _clip(x, ceiling_db, drive_db):
    c = 10.0 ** (ceiling_db / 20.0)
    g = 10.0 ** (drive_db / 20.0)
    return c * np.tanh(g * x / c) / g


def process(x, sr, params):
    mode = params['mode']
    y = x.astype(np.float64)
    if mode in ('slew', 'both'):
        s = float(params['slew_per_ms']) * 1000.0 / sr
        y = np.stack([_slew(y[:, c], s) for c in range(y.shape[1])], axis=1) if y.ndim == 2 else _slew(y, s)
    if mode in ('clip', 'both'):
        y = _clip(y, float(params['ceiling_db']), float(params['drive_db']))
    return y.astype(np.float32)
