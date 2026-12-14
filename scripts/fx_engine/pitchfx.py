# SPDX-License-Identifier: AGPL-3.0-or-later
"""pitchfx.py - pitch correction for a recorded sung voice or a plain audio stem.

Offline only. It tracks pitch frame by frame, pulls each frame toward the
nearest note of the chosen scale by `strength` (0-100), and remakes the
sound chunk by chunk. `natural` smooths the pull and keeps formants, so the
voice stays the same person. `robotic` pulls fast and lets formants move
with pitch, so the sound turns hard and stepped. This is not a blind shift:
a blind shift moves right notes wrong too. At strength 0 output is input.
"""
import math
import numpy as np
from . import core

SCALES = {
    'chromatic': list(range(12)),
    'major': [0, 2, 4, 5, 7, 9, 11],
    'minor': [0, 2, 3, 5, 7, 8, 10],
    'major_pent': [0, 2, 4, 7, 9],
    'minor_pent': [0, 3, 5, 7, 10],
}

def _nearest_cents(midi_float, root, scale):
    # cents from midi_float to nearest scale note (root 0=C)
    rel = (midi_float - root) % 12.0
    best = min(scale, key=lambda s: min(abs(rel - s), 12 - abs(rel - s)))
    d = rel - best
    if d > 6: d -= 12
    if d < -6: d += 12
    return d * 100.0

def _track_cents(mono, sr, root, scale, strength, robotic):
    try:
        import librosa
        f0 = librosa.yin(mono, fmin=50.0, fmax=1000.0, sr=sr, frame_length=2048, hop_length=256)
    except Exception:
        return None
    midi = 69.0 + 12.0 * np.log2(np.maximum(f0, 1.0) / 440.0)
    err = np.array([_nearest_cents(m, root, scale) for m in midi])
    # unvoiced / very quiet frames: no correction
    try:
        import librosa
        rms = librosa.feature.rms(y=mono, frame_length=2048, hop_length=256)[0]
        err = np.where(rms > 0.02, err, 0.0)
    except Exception:
        pass
    corr = -err * (strength / 100.0)
    if not robotic:
        # smooth over ~30 ms so the pull does not step
        k = max(1, int(round(0.03 * sr / 256)))
        if k > 1:
            ker = np.ones(k) / k
            corr = np.convolve(np.pad(corr, (k // 2, k - 1 - k // 2), mode='edge'), ker, mode='valid')
    return np.clip(corr, -600, 600)

def _pitch_shift_chunk(seg, sr, cents):
    if abs(cents) < 1.0:
        return seg
    try:
        import librosa
        return librosa.effects.pitch_shift(seg, sr=sr, n_steps=cents / 100.0)
    except Exception:
        # fallback: variable-rate resample (formants move; still finite)
        n = len(seg)
        rate = 2.0 ** (cents / 1200.0)
        pos = np.arange(n) * rate
        out = np.interp(pos, np.arange(n), seg)
        return out.astype(np.float32)

def _formant_warp(seg, sr, cents):
    # Move spectral envelope back by `cents` (undo resample formant move).
    # Fixed warp by the mean correction; phase kept from the resampled signal.
    if abs(cents) < 1.0:
        return seg
    try:
        import librosa
        out = np.zeros_like(seg)
        factor = 2.0 ** (-float(cents) / 1200.0)
        for ch in range(seg.shape[1]):
            D = librosa.stft(seg[:, ch].astype(np.float32), n_fft=2048, hop_length=512)
            mag, ph = np.abs(D), np.angle(D)
            bins = np.arange(mag.shape[0])
            warped = np.array([np.interp(bins, bins * factor, mag[:, t]) for t in range(mag.shape[1])]).T
            nw = librosa.istft(warped * np.exp(1j * ph), hop_length=512, length=len(seg))
            out[:, ch] = nw[:len(seg)]
        return out.astype(np.float32)
    except Exception:
        return seg

def pitch_correct(x, sr, p, rng):
    n = len(x)
    i0, i1 = core.span(p, n, sr)
    y = x.copy()
    if i1 - i0 < 2048 or float(p['strength']) <= 0:
        return y
    robotic = str(p.get('mode') or 'natural') == 'robotic'
    root = int(p.get('root') or 0) % 12
    scale = SCALES.get(str(p.get('scale') or 'major'), SCALES['major'])
    strength = float(p['strength'])
    if robotic:
        strength = max(strength, 100.0) if float(p.get('strength') or 0) >= 50 else strength
    mono = np.mean(x[i0:i1], axis=1).astype(np.float32)
    cents = _track_cents(mono, sr, root, scale, strength, robotic)
    if cents is None:
        return y
    # whole-segment variable-rate resample: phase stays continuous
    frame_t = np.arange(len(cents)) * 256.0
    sample_t = np.arange(i1 - i0, dtype=np.float64)
    cents_s = np.interp(sample_t, frame_t, cents)
    rate = 2.0 ** (cents_s / 1200.0)
    pos = np.concatenate([[0.0], np.cumsum(rate)[:-1]])
    seg = core.read_at(x[i0:i1], pos)
    fs = float(p.get('formant_shift_cents') or 0.0)
    if not robotic:
        seg = _formant_warp(seg, sr, float(np.mean(cents_s)) + fs)
    elif abs(fs) >= 1.0:
        seg = _formant_warp(seg, sr, fs)
    seg = core.match_rms(seg, core.rms(x[i0:i1]))
    y[i0:i1] = seg
    return y
