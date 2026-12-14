# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Formant shifter (docs/PLUGINS.md), Python only: the render applies it, the preview plays the part dry.

Frames of N = 2048 every H = 512 with a periodic Hann window in and out (overlap sum 1.5). For each frame and channel,
E = the log magnitude spectrum's real cepstrum kept below lifter_ms (the smooth envelope: vowels, not harmonics).
E' is E read at bin k / 2^(shift / 12), so the envelope stretches up for a positive shift. The frame is multiplied by
exp(E' - E), clamped to +-max_gain_db, which moves the envelope and leaves the harmonics (the pitch) where they were.
Frames are centred on the input, so nothing is late.
"""
import math

import numpy as np

N, H = 2048, 512
WIN = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(N) / N)
CHUNK = 512


def _envelope(mag, keep):
    """Smooth log envelope of each row of mag (frames, bins) from the real cepstrum's first keep coefficients."""
    cep = np.fft.irfft(np.log(np.maximum(mag, 1e-9)), N, axis=1)
    cep[:, keep:N - keep + 1] = 0.0
    return np.fft.rfft(cep, axis=1).real


def process(x, sr, params):
    alpha = 2.0 ** (float(params['shift_st']) / 12.0)
    keep = max(2, int(round(float(params['lifter_ms']) * sr / 1000.0)))
    keep = min(keep, N // 2 - 1)
    lim = float(params['max_gain_db']) * math.log(10.0) / 20.0
    xd = x.astype(np.float64)
    mono = xd.ndim == 1
    if mono:
        xd = xd[:, None]
    n, chans = xd.shape
    frames = (n + N - 1) // H + 1
    pad = np.zeros(((frames + 4) * H + N, chans))
    pad[N:N + n] = xd  # padded index j holds input sample j - N
    out = np.zeros_like(pad)
    bins = N // 2 + 1
    src = np.arange(bins) / alpha
    i0 = np.minimum(np.floor(src).astype(int), bins - 1)
    i1 = np.minimum(i0 + 1, bins - 1)
    frac = np.clip(src - i0, 0.0, 1.0)
    for f0 in range(0, frames, CHUNK):
        f1 = min(frames, f0 + CHUNK)
        idx = np.arange(f0, f1)[:, None] * H + np.arange(N)[None, :]
        for c in range(chans):
            spec = np.fft.rfft(pad[idx, c] * WIN, axis=1)
            env = _envelope(np.abs(spec), keep)
            warped = env[:, i0] * (1.0 - frac) + env[:, i1] * frac
            gain = np.exp(np.clip(warped - env, -lim, lim))
            y = np.fft.irfft(spec * gain, N, axis=1) * WIN / 1.5
            np.add.at(out[:, c], idx, y)
    res = out[N:N + n].astype(np.float32)
    return res[:, 0] if mono else res
