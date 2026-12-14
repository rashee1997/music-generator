# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Phase and mono compatibility (docs/PLUGINS.md).

Correlation over time: r = sum(L R) / sqrt(sum L^2 sum R^2) per window (windows quieter than -60 dBFS skipped). Per
octave: mix_engine/meters.py band_correlation (read on its own, without the mix engine's packages). Low end: the
correlation of both sides low-passed at low_hz. Side/mid: 20 log10(rms(L - R) / rms(L + R)).
"""
import importlib.util
import os
import sys

import numpy as np
from scipy import signal


def _engine():
    host = sys.modules.get('plugin_host')
    d = host.HERE if host else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts')
    if d not in sys.path:
        sys.path.insert(0, d)
    return d


def _meters():
    key = 'mgp_engine_meters'
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, os.path.join(_engine(), 'mix_engine', 'meters.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[key] = mod
    return sys.modules[key]


def _corr(a, b):
    den = float(np.sqrt(np.sum(a * a) * np.sum(b * b)))
    return float(np.sum(a * b) / den) if den > 1e-20 else None


def analyze(x, sr, params):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1 or x.shape[1] < 2:
        return dict(mono=True, checks=[], passed=True, note='one channel: nothing to fold')
    l, r = x[:, 0], x[:, 1]
    win = max(64, int(float(params['window_ms']) * sr / 1000.0))
    n = len(l) // win
    series = []
    if n:
        lw, rw = l[:n * win].reshape(n, win), r[:n * win].reshape(n, win)
        el, er = np.sum(lw * lw, 1), np.sum(rw * rw, 1)
        loud = 0.5 * (el + er) / win > 1e-6
        c = np.where(loud, np.sum(lw * rw, 1) / np.sqrt(np.maximum(el * er, 1e-30)), np.nan)
        series = [dict(at_s=round((i + 0.5) * win / sr, 2), correlation=round(float(v), 3))
                  for i, v in enumerate(c) if np.isfinite(v)]
    vals = np.array([s['correlation'] for s in series]) if series else np.zeros(0)
    overall = _corr(l, r)
    worst = min(series, key=lambda s: s['correlation']) if series else None
    floor = float(params['min_correlation'])
    below = float(np.mean(vals < floor)) if len(vals) else 0.0
    sos = signal.butter(4, float(params['low_hz']), btype='low', fs=sr, output='sos')
    low = _corr(signal.sosfilt(sos, l), signal.sosfilt(sos, r))
    side = float(np.sqrt(np.mean((l - r) ** 2)))
    mid = float(np.sqrt(np.mean((l + r) ** 2)))
    side_mid = round(20.0 * np.log10(max(side, 1e-12) / max(mid, 1e-12)), 2)
    bands = []
    for b in _meters().band_correlation(x[:, :2], sr):
        lo, hi = b['band_hz']
        bands.append(dict(band_hz=[round(lo), round(hi)], correlation=round(b['correlation'], 3),
                          fold_loss_db=round(b['fold_loss_db'], 2), energy_db=round(b['energy_db'], 1)))
    max_loss = float(params['max_fold_loss_db'])
    lossy = [b for b in bands if -b['fold_loss_db'] > max_loss]
    flipped = overall is not None and overall < -0.3
    checks = [
        dict(id='phase.correlation', label='Left-right correlation', value=None if overall is None else round(overall, 3),
             unit='', limit=f'>= {floor:g} in every window', passed=below == 0.0, advisory=True,
             at_s=worst['at_s'] if worst else None,
             why=(f'{below * 100:.0f}% of the windows under {floor:g}, worst {worst["correlation"]} at {worst["at_s"]} s'
                  if below else 'never out of phase')),
        dict(id='phase.low_end', label=f'Low end under {float(params["low_hz"]):g} Hz', value=None if low is None else round(low, 3),
             unit='', limit='>= 0.5', passed=low is None or low >= 0.5, advisory=True, at_s=None,
             why='the two sides agree in the low end' if low is None or low >= 0.5 else 'the low end differs between the sides, so a mono sub loses part of it'),
        dict(id='phase.fold', label='Mono fold', value=min((b['fold_loss_db'] for b in bands), default=0.0), unit='dB',
             limit=f'no band loses more than {max_loss:g}', passed=not lossy, advisory=True, at_s=None,
             why=('loses ' + ', '.join(f'{-b["fold_loss_db"]:.1f} dB at {b["band_hz"][0]}-{b["band_hz"][1]} Hz' for b in lossy))
             if lossy else 'every band folds within the mark'),
        dict(id='phase.polarity', label='Polarity', value=None if overall is None else round(overall, 3), unit='',
             limit='overall correlation above -0.3', passed=not flipped, advisory=False, at_s=None,
             why='one side looks polarity-flipped' if flipped else 'no sign of a flipped side'),
    ]
    return dict(mono=False, correlation=None if overall is None else round(overall, 3),
                correlation_series=series, worst=worst, share_below=round(below, 3),
                low_end_correlation=None if low is None else round(low, 3), side_to_mid_db=side_mid, bands=bands,
                polarity_flipped=flipped, checks=checks, passed=all(c['passed'] or c['advisory'] for c in checks))
