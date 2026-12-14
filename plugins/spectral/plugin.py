# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Spectral gate and freeze, the render's twin of src/lib.rs (docs/PLUGINS.md).

Frames of N = 1024 samples every H = 256, periodic Hann window on the way in and on the way out (their overlap sums
to 1.5, so the sum is divided by 1.5). Frame f holds input samples s .. s + N - 1 with s = (f + 1) H - N (zeros before
the start). The WebAssembly build plays each frame N samples after its input, so it is N samples late; this twin
returns the output already lined up with the input (latency_samples in plugin.json), so the render needs no shift.

A bin's level is its magnitude over N / 4 (a full-scale sine's peak bin), in dB, the loudest channel's (the gate is
linked, so the image does not move). Gate: the target is 0 dB at or over the threshold, -reduction 6 dB under it, a
straight line between; a bin opens at once and closes by reduction * H / (sr * release) dB a frame. Freeze: a frame
whose mean bin power is over the threshold is passed and its magnitudes held; under it, the held magnitudes fall by
60 dB over hold_s and are added at a random phase (a hash of frame, bin and channel, as in the WebAssembly build).
"""
import math

import numpy as np

N, H = 1024, 256
REF = N / 4.0
WIN = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(N) / N)


def _fmix(h):
    h = h ^ (h >> np.uint32(16))
    h = h * np.uint32(0x85EBCA6B)
    h = h ^ (h >> np.uint32(13))
    h = h * np.uint32(0xC2B2AE35)
    return h ^ (h >> np.uint32(16))


def _phases(f, ch, k):
    with np.errstate(over='ignore'):
        base = np.uint32((f * 0x9E3779B1 + ch * 0xC2B2AE3D + 0x01234567) & 0xFFFFFFFF)
        h = _fmix(k * np.uint32(0x85EBCA77) + base)
    return 2.0 * np.pi * (h >> np.uint32(8)).astype(np.float64) * (1.0 / 16777216.0)


CHUNK = 1024  # frames per pass, so a long part never needs its whole spectrogram in memory


def process(x, sr, params):
    xd = x.astype(np.float64)
    mono = xd.ndim == 1
    if mono:
        xd = xd[:, None]
    n, chans = xd.shape
    frames = (n + N - 1) // H  # frames whose input still reaches sample n - 1
    pad = np.zeros((N - H + frames * H, chans))
    pad[N - H:N - H + n] = xd  # padded index j holds input sample j - (N - H)
    out = np.zeros((frames + 3, H, chans))
    kk = np.arange(N // 2 + 1, dtype=np.uint32)
    thr = float(params['threshold_db'])
    gate = params['mode'] == 'gate'
    red = float(params['reduction_db'])
    step = red * H / (sr * float(params['release_ms']) / 1000.0)
    decay = 10.0 ** (-3.0 * H / (sr * float(params['hold_s'])))
    g = np.zeros(N // 2 + 1)
    held = np.zeros((chans, N // 2 + 1))
    for f0 in range(0, frames, CHUNK):
        f1 = min(frames, f0 + CHUNK)
        idx = np.arange(f0, f1)[:, None] * H + np.arange(N)[None, :]
        spec = np.stack([np.fft.rfft(pad[idx, c] * WIN, axis=1) for c in range(chans)])  # (ch, F, bins)
        mag = np.abs(spec)
        if gate:
            level = 20.0 * np.log10(np.maximum(mag.max(axis=0), 1e-30) / REF)
            target = np.clip((level - thr) / 6.0, -1.0, 0.0) * red
            gains = np.empty_like(target)
            for f in range(f1 - f0):
                g = np.maximum(target[f], g - step)
                gains[f] = g
            spec = spec * (10.0 ** (gains / 20.0))[None]
        else:
            frame_db = 10.0 * np.log10(np.maximum(((mag / REF) ** 2).mean(axis=2).max(axis=0), 1e-30))
            for f in range(f1 - f0):
                if frame_db[f] >= thr:
                    held = mag[:, f].copy()
                else:
                    held = held * decay
                    for c in range(chans):
                        spec[c, f] += held[c] * np.exp(1j * _phases(f0 + f, c, kk))
        for c in range(chans):
            y = np.fft.irfft(spec[c], N, axis=1) * WIN / 1.5  # (F, N)
            for q in range(N // H):
                # frame f's chunk q lands at padded hop f + q, i.e. input sample (f + q) H - (N - H)
                out[f0 + q:f1 + q, :, c] += y[:, q * H:(q + 1) * H]
    res = out.reshape(-1, chans)[N - H:N - H + n].astype(np.float32)
    return res[:, 0] if mono else res
