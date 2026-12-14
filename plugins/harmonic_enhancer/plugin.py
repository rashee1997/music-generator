# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Harmonic enhancer, the render's twin of src/lib.rs (docs/PLUGINS.md).

h = x high-passed twice (two one-poles at the corner). With k = drive and b = 0.5 * even / k (the bias that makes even
harmonics; divided by the drive, so a high drive does not push the curve into saturation and silence it), the curve is
s = tanh(k (h + b)) - tanh(k b); its straight part, k (1 - tanh(k b)^2) h, is taken away so only the new harmonics are
left, divided by k, high-passed twice again, and added at amount_db.
"""
import math

import numpy as np
from scipy.signal import lfilter


def _hp2(x, a):
    for _ in range(2):
        x = x - lfilter([1.0 - a], [1.0, -a], x, axis=0)
    return x


def process(x, sr, params):
    f = min(max(float(params['freq_hz']), 10.0), 0.45 * sr)
    a = math.exp(-2.0 * math.pi * f / sr)
    k = float(params['drive'])
    bias = 0.5 * float(params['even']) / k
    xd = x.astype(np.float64)
    h = _hp2(xd, a)
    t0 = math.tanh(k * bias)
    new = (np.tanh(k * (h + bias)) - t0 - k * (1.0 - t0 * t0) * h) / k
    return (xd + 10.0 ** (float(params['amount_db']) / 20.0) * _hp2(new, a)).astype(np.float32)
