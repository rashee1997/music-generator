# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Tilt, the render's twin of src/lib.rs: the same one-pole split and the same gains (docs/PLUGINS.md)."""
import math

import numpy as np
from scipy.signal import lfilter


def process(x, sr, params):
    tilt = float(params['tilt_db'])
    f = min(max(float(params['pivot_hz']), 10.0), 0.45 * sr)
    a = math.exp(-2.0 * math.pi * f / sr)
    low = lfilter([1.0 - a], [1.0, -a], x.astype(np.float64), axis=0)
    return (10 ** (-tilt / 40.0) * low + 10 ** (tilt / 40.0) * (x - low)).astype(np.float32)
