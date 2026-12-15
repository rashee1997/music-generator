# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Auto pan (docs/PLUGINS.md): an equal-power balance that an LFO or a lane moves.

pos(t) = clip(center(t) + depth(t) * lfo(t), -1, 1); the LFO's phase integrates rate_hz(t) (or bpm / 60 / beats when
beats > 0) from phase_deg. Left gain = sqrt(2) cos((pos + 1) pi / 4), right = sqrt(2) sin((pos + 1) pi / 4): unity on
both sides at the centre. Square is a tanh of the sine steep enough to switch in about 5 ms. One channel passes.
"""
import math

import numpy as np


def process_automated(x, sr, params, curves):
    n = len(x)
    if n == 0 or x.shape[1] < 2:
        return x
    def cur(k):
        return np.asarray(curves[k], dtype=np.float64) if k in curves else np.full(n, float(params[k]))
    beats = float(params['beats'])
    rate = np.full(n, float(params['bpm']) / 60.0 / beats) if beats > 0 else cur('rate_hz')
    phase = math.radians(float(params['phase_deg'])) + 2.0 * math.pi * np.cumsum(rate) / sr
    s = np.sin(phase)
    shape = params['shape']
    if shape == 'triangle':
        lfo = (2.0 / math.pi) * np.arcsin(s)
    elif shape == 'square':
        steep = max(1.0, sr * 0.005 * 2.0 * math.pi * max(float(rate.max()), 0.01) / 4.0)
        lfo = np.tanh(s * steep * 4.0) / math.tanh(steep * 4.0)
    else:
        lfo = s
    pos = np.clip(cur('center') + cur('depth') * lfo, -1.0, 1.0)
    ang = (pos + 1.0) * math.pi / 4.0
    y = x.astype(np.float64)
    y[:, 0] *= math.sqrt(2.0) * np.cos(ang)
    y[:, 1] *= math.sqrt(2.0) * np.sin(ang)
    return y.astype(np.float32)


def process(x, sr, params):
    return process_automated(x, sr, params, {})
