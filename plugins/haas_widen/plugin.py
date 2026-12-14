# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Haas widener, the render's twin of src/lib.rs (docs/PLUGINS.md).

On the delayed side: low = one-pole low-pass at low_hz, high = the rest; out = low + (1 - amount) * high +
amount * high delayed by round(delay_ms * sr / 1000) samples. The other side is untouched. One channel passes as it is.
"""
import math

import numpy as np
from scipy.signal import lfilter


def process(x, sr, params):
    if x.shape[1] < 2:
        return x
    y = x.copy()
    c = 1 if params['side'] == 'right' else 0
    d = int(round(float(params['delay_ms']) * sr / 1000.0))
    f = min(max(float(params['low_hz']), 10.0), 0.45 * sr)
    a = math.exp(-2.0 * math.pi * f / sr)
    s = x[:, c].astype(np.float64)
    low = lfilter([1.0 - a], [1.0, -a], s)
    high = s - low
    late = np.concatenate([np.zeros(min(d, len(s))), high[:len(s) - d]]) if d else high
    amt = float(params['amount'])
    y[:, c] = (low + (1.0 - amt) * high + amt * late).astype(np.float32)
    return y
