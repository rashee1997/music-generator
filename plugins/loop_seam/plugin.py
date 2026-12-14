# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Loop seam check (docs/PLUGINS.md).

Step: the jump from the last sample to the first, less the step the wave's own slope predicts (2 x[-1] - x[-2]), the
largest over channels. Level: RMS of the last window against the first, in dB. Tone: mean absolute difference of the
octave band levels (63 Hz .. 16 kHz) of the two windows, bands within 40 dB of the louder side only. Ringing: the last
window's RMS against the whole render's. Best end: within search_ms of the end, the sample after which the next window
of the wave matches the start best (least squared difference, both sides), found with an FFT cross-correlation.
"""
import numpy as np

OCTAVES = (63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)


def _db(v):
    return float(20.0 * np.log10(max(float(v), 1e-12)))


def _octaves(y, sr):
    w = np.hanning(len(y))
    p = np.abs(np.fft.rfft(y * w)) ** 2
    f = np.fft.rfftfreq(len(y), 1.0 / sr)
    out = []
    for c in OCTAVES:
        m = (f >= c / np.sqrt(2)) & (f < min(c * np.sqrt(2), sr / 2))
        out.append(10.0 * np.log10(max(float(p[m].sum()), 1e-20)) if m.any() else None)
    return out


def analyze(x, sr, params):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    win = max(16, int(float(params['window_ms']) * sr / 1000.0))
    if len(x) < 2 * win + 2:
        return dict(checks=[], passed=False, note='shorter than two windows: nothing to compare')
    pred = 2.0 * x[-1] - x[-2]
    step = float(np.max(np.abs(x[0] - pred)))
    raw_step = float(np.max(np.abs(x[0] - x[-1])))
    head, tail = x[:win], x[-win:]
    level = _db(np.sqrt(np.mean(tail ** 2))) - _db(np.sqrt(np.mean(head ** 2)))
    ringing = _db(np.sqrt(np.mean(tail ** 2))) - _db(np.sqrt(np.mean(x ** 2)))
    a, b = _octaves(tail.mean(axis=1), sr), _octaves(head.mean(axis=1), sr)
    ref = max(v for v in a + b if v is not None)
    diffs = [abs(p - q) for p, q in zip(a, b) if p is not None and q is not None and max(p, q) > ref - 40.0]
    tone = float(np.mean(diffs)) if diffs else 0.0
    # best end: candidate end e in [n - search, n]; the window x[e - win : e] should continue into x[0 : win]
    # the way x[-win:] would; compare x[e : e + win] with head, i.e. the wave after e against the start
    n = len(x)
    search = int(float(params['search_ms']) * sr / 1000.0)
    best = None
    max_step, max_level = float(params['max_step']), float(params['max_level_db'])
    if search > 0 and n - search - win > 0 and (step > max_step or abs(level) > max_level):
        seg = x[n - search - win:n].mean(axis=1)
        h = head.mean(axis=1)
        m = len(seg) - win + 1
        nfft = 1 << int(np.ceil(np.log2(len(seg) + win)))
        cross = np.fft.irfft(np.fft.rfft(seg, nfft) * np.conj(np.fft.rfft(h, nfft)), nfft)[:m]
        energy = np.convolve(seg * seg, np.ones(win), 'valid')[:m]
        err = energy - 2.0 * cross + float(np.sum(h * h))
        tol = 1e-6 * (float(np.sum(h * h)) + 1e-20)
        k = int(np.flatnonzero(err <= float(err.min()) + tol)[-1])  # the latest of the best: trim as little as it can
        end = n - search - win + k
        best = dict(end_s=round(end / sr, 4), end_sample=int(end), trim_ms=round((n - end) / sr * 1000.0, 1),
                    match=round(float(1.0 - err[k] / max(float(np.sum(h * h)) + float(energy[k]), 1e-20)), 3))
    max_tone = float(params['max_spectrum_db'])
    end_s = round(n / sr, 2)
    checks = [
        dict(id='loop.click', label='Click at the wrap', value=round(step, 4), unit='FS', limit=f'<= {max_step:g}',
             passed=step <= max_step, advisory=False, at_s=end_s,
             why=f'the wave jumps {step:.3f} past its own slope when the end runs into the start'),
        dict(id='loop.level', label='Level at the seam', value=round(level, 1), unit='dB', limit=f'+-{max_level:g}',
             passed=abs(level) <= max_level, advisory=False, at_s=end_s,
             why=f'the end is {abs(level):.1f} dB {"louder" if level > 0 else "quieter"} than the start'),
        dict(id='loop.tone', label='Tone at the seam', value=round(tone, 1), unit='dB', limit=f'<= {max_tone:g}',
             passed=tone <= max_tone, advisory=True, at_s=end_s,
             why=f'the end and the start differ by {tone:.1f} dB a band on average'),
    ]
    return dict(seconds=end_s, step=round(step, 4), raw_step=round(raw_step, 4), level_jump_db=round(level, 2),
                tone_jump_db=round(tone, 2), tail_vs_whole_db=round(ringing, 2), best_end=best, checks=checks,
                passed=all(c['passed'] or c['advisory'] for c in checks))
