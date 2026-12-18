# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>

#!/usr/bin/env python3
"""directivity.py - instrument directivity data and a static room-send EQ."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np

DATA_DIR = os.path.join(HERE, '..', 'references', 'data', 'directivity')
BANDS = [125, 250, 500, 1000, 2000, 4000, 8000]


def load(family):
    path = os.path.join(DATA_DIR, family + '.json')
    if not os.path.exists(path):
        return None
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return None


def room_send_gains(family):
    """Return (freqs, gains_db) for the room send: average of back/left/right/up (walls)."""
    d = load(family)
    if not d:
        return None
    dirs = d.get('directions') or {}
    picks = ['back', 'left', 'right', 'up']
    vals = [dirs.get(p) for p in picks if dirs.get(p)]
    if not vals:
        return None
    arr = np.array(vals, dtype=float)  # (n_dir, n_band)
    mean = arr.mean(axis=0)
    return list(d.get('bands_hz', BANDS)), [float(v) for v in mean]


def apply_room_send(signal, family, sr):
    """Apply directivity as a static FFT EQ to the room send. Returns signal array."""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    rg = room_send_gains(family)
    if rg is None:
        return np.asarray(signal)
    freqs, gains = rg
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    # build gain curve by interpolating in log freq
    gain_db = np.interp(np.log10(np.maximum(f, 1.0)), np.log10(np.maximum(freqs, 1.0)), gains)
    gain_lin = 10.0 ** (gain_db / 20.0)
    Y = X * gain_lin
    y = np.fft.irfft(Y, n)
    if np.asarray(signal).ndim > 1:
        # apply same mono eq to both channels equally
        out = np.column_stack([y, y]).astype(np.float32)
        return out
    return y.astype(np.float32)


def front_gain(family, band_index=-1):
    d = load(family)
    if not d:
        return 0.0
    dirs = d.get('directions') or {}
    f = dirs.get('front')
    if not f:
        return 0.0
    return float(f[band_index])
