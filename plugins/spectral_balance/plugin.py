# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Spectral balance against a reference curve (docs/PLUGINS.md).

Power per octave (Welch PSD of the channel mean, the same estimate reference_match._bands_db uses), in dB. The
reference for the octave centred at f is slope * log2(f / 1 kHz). deviation = band - reference - offset, where the
offset is the energy-weighted mean of (band - reference) over the judged bands, so only the shape is compared.
"""
import math

import numpy as np
from scipy import signal

CENTRES = (31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)


def bands_db(x, sr):
    mono = x.mean(axis=1) if x.ndim > 1 else x
    nper = int(min(16384, max(256, 2 ** int(math.log2(max(256, len(mono)))))))
    f, p = signal.welch(mono.astype(np.float64), fs=sr, nperseg=nper, noverlap=nper // 2, scaling='density')
    df = f[1] - f[0] if len(f) > 1 else 1.0
    out = []
    for c in CENTRES:
        lo, hi = c / math.sqrt(2.0), min(c * math.sqrt(2.0), sr / 2.0)
        if lo >= sr / 2.0:
            continue
        m = (f >= lo) & (f < hi)
        out.append((c, 10.0 * math.log10(max(float(np.sum(p[m])) * df, 1e-20))))
    return out


def analyze(x, sr, params):
    x = np.asarray(x, dtype=np.float64)
    slope, tol, quiet = float(params['slope_db_per_oct']), float(params['tolerance_db']), float(params['skip_silent_db'])
    got = bands_db(x, sr)
    if not got:
        return dict(bands=[], checks=[], passed=True)
    top = max(v for _, v in got)
    judged = [(c, v) for c, v in got if v >= top + quiet]
    ref = {c: slope * math.log2(c / 1000.0) for c, _ in got}
    w = np.array([10.0 ** (v / 10.0) for _, v in judged])
    diff = np.array([v - ref[c] for c, v in judged])
    # weight by the band's energy in dB terms only weakly, so a loud low end does not set the whole offset
    wts = np.sqrt(w / w.sum()) if len(w) else w
    offset = float(np.sum(wts * diff) / np.sum(wts)) if len(w) else 0.0
    bands, checks = [], []
    for c, v in got:
        dev = v - ref[c] - offset
        judged_here = v >= top + quiet
        name = f'{c:g} Hz' if c < 1000 else f'{c / 1000:g} kHz'
        bands.append(dict(centre_hz=c, level_db=round(v, 2), reference_db=round(ref[c] + offset, 2),
                          deviation_db=round(dev, 2), judged=judged_here))
        if judged_here:
            checks.append(dict(id=f'balance.{name.replace(" ", "")}', label=f'Balance at {name}', value=round(dev, 1),
                               unit='dB', limit=f'+-{tol:g}', passed=abs(dev) <= tol, advisory=True, at_s=None,
                               why=('within the curve' if abs(dev) <= tol else
                                    f'{abs(dev):.1f} dB {"over" if dev > 0 else "under"} the reference')))
    worst = max((b for b in bands if b['judged']), key=lambda b: abs(b['deviation_db']), default=None)
    return dict(bands=bands, slope_db_per_oct=slope, tolerance_db=tol, worst=worst, checks=checks,
                passed=all(c['passed'] for c in checks))
