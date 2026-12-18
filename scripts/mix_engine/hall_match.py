# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

#!/usr/bin/env python3
"""hall_match.py - match a VSCO part into an SSO-like hall.

Given target octave-band T60s (from sample_room for an SSO library), pick the
measured IR whose band T60s are closest, or shape a band-filtered exponential
noise tail to the target T60s.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

import numpy as np
from scipy.signal import butter, sosfilt


BANDS = [125, 250, 500, 1000, 2000, 4000, 8000]


def _t60_of_ir(ir, sr):
    """Octave-band T60 of an IR."""
    out = {}
    for fc in BANDS:
        lo = fc / np.sqrt(2)
        hi = fc * np.sqrt(2)
        hi = min(hi, sr / 2 - 100)
        if lo >= hi:
            continue
        try:
            sos = butter(4, [lo, hi], btype='band', fs=sr, output='sos')
            y = sosfilt(sos, ir)
        except Exception:
            continue
        sq = y ** 2
        sch = np.cumsum(sq[::-1])[::-1]
        if sch[0] <= 0:
            continue
        sch_db = 10.0 * np.log10(sch / (sch[0] + 1e-12) + 1e-12)
        i5 = np.where(sch_db <= -5)[0]
        i25 = np.where(sch_db <= -25)[0]
        if i5.size == 0 or i25.size == 0:
            continue
        t5, t25 = i5[0] / sr, i25[0] / sr
        if t25 <= t5:
            continue
        slope = -20.0 / (t25 - t5)
        if slope >= 0:
            continue
        t60 = -60.0 / slope
        if 0.05 <= t60 <= 20.0:
            out[fc] = float(t60)
    return out


def band_error(target, candidate):
    """Least-squares error on log T60 across shared bands."""
    keys = [k for k in target if k in candidate]
    if not keys:
        return float('inf')
    err = 0.0
    for k in keys:
        err += (np.log(candidate[k] + 1e-9) - np.log(target[k] + 1e-9)) ** 2
    return float(np.sqrt(err / len(keys)))


def shape_ir(target_t60s, sr=48000, duration_s=2.0, seed=0):
    """Shape a decaying exponential-noise IR per octave band to target T60s."""
    rng = np.random.default_rng(seed)
    n = int(sr * duration_s)
    ir = np.zeros(n, dtype=np.float64)
    for fc in BANDS:
        t60 = target_t60s.get(fc)
        if t60 is None or t60 <= 0:
            continue
        lo = fc / np.sqrt(2)
        hi = min(fc * np.sqrt(2), sr / 2 - 100)
        if lo >= hi:
            continue
        # white noise
        noise = rng.standard_normal(n)
        try:
            sos = butter(4, [lo, hi], btype='band', fs=sr, output='sos')
            band = sosfilt(sos, noise)
        except Exception:
            continue
        # exponential decay with the target T60
        t = np.arange(n) / sr
        decay = 10.0 ** (-3.0 * t / t60)  # -60 dB at t60
        ir += band * decay
    # normalize
    peak = np.max(np.abs(ir)) + 1e-12
    ir = ir / peak
    # pre-delay ~ 20 ms
    pre = int(0.020 * sr)
    out = np.zeros(n + pre)
    out[pre:pre + n] = ir
    return out


def match_ir(target_t60s, measured_dir=None, sr=48000):
    """Return (ir_array, source_label). Picks closest measured IR or shapes fallback."""
    # try measured IRs
    if measured_dir and os.path.isdir(measured_dir):
        best = None; best_err = float('inf'); best_path = None
        for root, _, files in os.walk(measured_dir):
            for fn in files:
                if not fn.lower().endswith(('.wav', '.flac')):
                    continue
                path = os.path.join(root, fn)
                try:
                    import soundfile as sf
                    ir, fs = sf.read(path)
                    if ir.ndim > 1:
                        ir = ir.mean(axis=1)
                    if fs != sr:
                        # resample roughly via scipy
                        from scipy.signal import resample
                        ir = resample(ir, int(len(ir) * sr / fs))
                    bands = _t60_of_ir(ir, sr)
                    err = band_error(target_t60s, bands)
                    if err < best_err:
                        best_err = err; best = ir; best_path = path
                except Exception:
                    continue
        if best is not None and best_err < 0.5:
            return best, f'measured:{os.path.basename(best_path)} (err {best_err:.3f})'
    # fallback: shape
    ir = shape_ir(target_t60s, sr=sr)
    return ir, 'shaped'


if __name__ == '__main__':
    import argparse, json
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', required=True, help='JSON file with band T60s')
    ap.add_argument('--measured-dir', default=None)
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    target = json.load(open(args.target))
    ir, src = match_ir(target, args.measured_dir)
    print('source:', src)
    if args.out:
        import soundfile as sf
        sf.write(args.out, ir, 48000)
        print('wrote', args.out)
