# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""Masking check (docs/PLUGINS.md), an analyzer of the stems ("input": "stems").

Each stem's channel mean is cut into frames of frame_ms (Hann window), and the power of each third-octave band from
50 Hz to 16 kHz is taken from the frame's FFT, in dBFS. In a band and a frame, stems over floor_db and within top_db of
the band's loudest stem are candidates; two candidates within close_db of each other clash there. A pair's score is the
number of band-frames it clashes in; its share is the clashed frames over the frames where both play.
"""
import math

import numpy as np

CENTRES = [50.0 * 2.0 ** (k / 3.0) for k in range(25)]  # 50 Hz .. 12.7 kHz, then 16 kHz
CENTRES.append(16000.0)


def _name(c):
    return f'{c:.0f} Hz' if c < 1000 else f'{c / 1000:.1f} kHz'


def band_levels(y, sr, frame):
    """(frames, bands) dBFS of one mono signal."""
    n = len(y) // frame
    if n == 0:
        return np.full((0, len(CENTRES)), -200.0)
    w = np.hanning(frame)
    spec = np.abs(np.fft.rfft(y[:n * frame].reshape(n, frame) * w, axis=1)) ** 2
    spec *= 2.0 / (np.sum(w) ** 2)  # a full-scale sine's bin reads about 1 (0 dBFS peak, -3 dBFS power)
    f = np.fft.rfftfreq(frame, 1.0 / sr)
    out = np.full((n, len(CENTRES)), -200.0)
    for k, c in enumerate(CENTRES):
        lo, hi = c * 2 ** (-1 / 6), min(c * 2 ** (1 / 6), sr / 2)
        m = (f >= lo) & (f < hi)
        if m.any():
            out[:, k] = 10.0 * np.log10(np.maximum(spec[:, m].sum(axis=1), 1e-20))
    return out


def analyze(stems, sr, params):
    frame = max(256, int(float(params['frame_ms']) * sr / 1000.0))
    close, top, floor = float(params['close_db']), float(params['top_db']), float(params['floor_db'])
    names = sorted(stems)
    longest = max(len(v) for v in stems.values())
    levels = []
    for nme in names:
        y = np.asarray(stems[nme], dtype=np.float64).mean(axis=1)
        y = np.pad(y, (0, longest - len(y)))
        levels.append(band_levels(y, sr, frame))
    L = np.stack(levels)  # (stems, frames, bands)
    if L.shape[1] == 0 or len(names) < 2:
        return dict(stems=names, pairs=[], checks=[], passed=True, note='needs two stems of at least one frame')
    loud = L > floor
    cand = loud & (L >= L.max(axis=0, keepdims=True) - top)
    playing = loud.any(axis=2)  # (stems, frames)
    pairs = []
    sec = frame / sr
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            clash = cand[i] & cand[j] & (np.abs(L[i] - L[j]) <= close)  # (frames, bands)
            score = int(clash.sum())
            if not score:
                continue
            both = int((playing[i] & playing[j]).sum())
            frames_hit = clash.any(axis=1)
            share = float(frames_hit.sum()) / both if both else 0.0
            per_band = clash.sum(axis=0)
            top_bands = [int(b) for b in np.argsort(per_band)[::-1][:3] if per_band[b] > 0]
            when = np.flatnonzero(frames_hit)
            spans, start = [], None
            for a, b in zip(when, list(when[1:]) + [None]):
                start = a if start is None else start
                if b is None or b != a + 1:
                    spans.append([round(start * sec, 2), round((a + 1) * sec, 2)])
                    start = None
            spans.sort(key=lambda s: s[0] - s[1])
            pairs.append(dict(a=names[i], b=names[j], score=score, clash_s=round(float(frames_hit.sum()) * sec, 2),
                              share=round(share, 3), bands=[_name(CENTRES[b]) for b in top_bands],
                              band_hz=[round(CENTRES[b], 1) for b in top_bands], spans=spans[:5],
                              at_s=spans[0][0] if spans else None))
    pairs.sort(key=lambda p: -p['score'])
    named = [p for p in pairs if p['share'] >= float(params['min_share'])][:int(params['max_pairs'])]
    checks = [dict(id=f'masking.{p["a"]}.{p["b"]}', label=f'{p["a"]} and {p["b"]}', value=p['clash_s'], unit='s',
                   limit=f'under {float(params["min_share"]) * 100:.0f}% of the time both play', passed=False,
                   advisory=True, at_s=p['at_s'],
                   why=f'clash in {", ".join(p["bands"])} for {p["clash_s"]} s ({p["share"] * 100:.0f}% of the time both play)')
              for p in named]
    return dict(stems=names, frame_s=round(sec, 3), pairs=named, checks=checks, passed=not named,
                note='a clash is where a carve or a move could help; deciding it stays with the mix')
