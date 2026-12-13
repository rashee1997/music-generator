# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Meter, the example MGP analyzer (docs/PLUGINS.md): a JSON report on a file."""
import numpy as np


def _db(v):
    return round(float(20.0 * np.log10(max(float(v), 1e-12))), 2)


def analyze(x, sr, params):
    x = x.astype(np.float64)
    win = max(1, int(0.1 * sr))
    n = len(x) // win * win
    floor = 10 ** (float(params['silence_db']) / 20.0)
    channels = []
    for c in range(x.shape[1]):
        s = x[:, c]
        peak = float(np.max(np.abs(s))) if len(s) else 0.0
        frames = np.sqrt(np.mean(s[:n].reshape(-1, win) ** 2, axis=1)) if n else np.zeros(0)
        loud = frames[frames > floor]
        rms = float(np.sqrt(np.mean(loud ** 2))) if len(loud) else 0.0
        channels.append(dict(peak_dbfs=_db(peak), rms_dbfs=_db(rms), crest_db=round(_db(peak) - _db(rms), 2) if rms else None,
                             dc=round(float(np.mean(s)) if len(s) else 0.0, 6)))
    rep = dict(channels=channels, seconds=round(len(x) / sr, 3), silent_share=None)
    if n:
        allf = np.sqrt(np.mean(x[:n].reshape(-1, win, x.shape[1]) ** 2, axis=(1, 2)))
        rep['silent_share'] = round(float(np.mean(allf <= floor)), 3)
    if x.shape[1] >= 2:
        a, b = x[:, 0], x[:, 1]
        den = float(np.sqrt(np.sum(a * a) * np.sum(b * b)))
        rep['correlation_1_2'] = round(float(np.sum(a * b) / den), 4) if den > 0 else None
    return rep
