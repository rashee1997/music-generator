# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the speech is, and the sounds of a voice that are not words: breaths, plosive pops, mouth clicks.

numpy only, so a clip layer (clip_layers.py) and a plugin can call it without the mix engine. Every detector works on
short frames of the mono sum and returns plain lists of (start_s, end_s) or of times, which the processors in ops.py
turn into gain curves and the measurements in measure.py turn into counts.

Speech: a frame is speech when its level is above a threshold set from the recording itself (the higher of the noise
floor + 10 dB and the loudest frames - 40 dB, starting values), held for `hold_s` so the gaps between words stay
inside the phrase, as video-mixer/video_program_mix.py's speech mask does.

Breaths (Ruinskiy and Lavner 2007; arXiv 1602.07767 for the durations): an inhalation is a run of frames that is
noise-like (high spectral flatness), unvoiced (no pitch period in the normalised autocorrelation), with little energy
below 300 Hz, quieter than the speech around it, and 0.1 to 1.5 s long (the paper's measured inhalations ran 0.5 to
1.8 s; shorter catches quick breaths between phrases).

Plosive pops (iZotope RX De-plosive: the pop sits in 20-300 Hz, mostly below about 80-150 Hz): a sudden rise of the
band below 150 Hz, at least `rise_db` over the 50 ms before it, that ends within 80 ms and is loud against the speech.

Mouth clicks: very short (a few milliseconds) bursts of high-frequency energy, far above the frames around them.
iZotope's Mouth De-click names them by ear (middle and upper frequencies, short) and gives no numbers, so the
2-ms frame, the 3-kHz split and the 15 dB margin are starting values.
"""
import numpy as np

EPS = 1e-12


def mono(x):
    x = np.asarray(x, dtype=np.float64)
    return x.mean(axis=1) if x.ndim == 2 else x


def frames(m, n):
    k = len(m) // n
    return m[:k * n].reshape(k, n) if k else np.zeros((0, n))


def level_db(fr):
    return 10.0 * np.log10(np.mean(np.square(fr), axis=1) + EPS)


def noise_floor_db(x, sr, mask=None, frame_s=0.05, pct=10.0):
    """The level of the quiet between words: the `pct` percentile of 50 ms RMS frames outside the speech (or of every
    frame when there is no mask or no gap), dBFS RMS. ACX's noise floor is measured the same way: RMS of room tone."""
    m = mono(x)
    n = max(1, int(sr * frame_s))
    db = level_db(frames(m, n))
    if not len(db):
        return -120.0
    if mask is not None:
        idx = np.minimum((np.arange(len(db)) * n + n // 2) * len(mask) // max(1, len(m)), len(mask) - 1)
        quiet = db[~mask[idx]]
        if len(quiet) >= 3:
            db = quiet
    return float(np.percentile(db, pct))


def speech_mask(x, sr, frame_s=0.02, threshold_db=None, hold_s=0.25, min_s=0.08):
    """(mask over frames, hop seconds). True where someone is speaking or singing."""
    m = mono(x)
    n = max(1, int(sr * frame_s))
    db = level_db(frames(m, n))
    if not len(db):
        return np.zeros(0, bool), frame_s
    if threshold_db is None:
        floor = float(np.percentile(db, 10))
        top = float(np.percentile(db, 98))
        threshold_db = max(floor + 10.0, top - 40.0)
    on = db > threshold_db
    on = _drop_short(on, int(round(min_s / frame_s)))
    on = _dilate(on, int(round(hold_s / frame_s)))
    return on, n / float(sr)


def _dilate(on, k):
    if k <= 0 or not on.any():
        return on
    c = np.convolve(on.astype(np.int32), np.ones(2 * k + 1, np.int32), mode='same')
    return c > 0


def _drop_short(on, k):
    if k <= 1:
        return on
    out = on.copy()
    for a, b in runs(on):
        if b - a < k:
            out[a:b] = False
    return out


def runs(on):
    """[(start, end)] frame index ranges where `on` is True."""
    on = np.asarray(on, bool)
    if not on.any():
        return []
    d = np.diff(np.concatenate([[0], on.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def segments(x, sr, min_gap_s=0.35, **kw):
    """[(start_s, end_s)] of speech, gaps shorter than `min_gap_s` closed."""
    on, hop = speech_mask(x, sr, **kw)
    out = []
    for a, b in runs(on):
        s0, s1 = a * hop, b * hop
        if out and s0 - out[-1][1] < min_gap_s:
            out[-1] = (out[-1][0], s1)
        else:
            out.append((s0, s1))
    return [(round(a, 3), round(b, 3)) for a, b in out]


def _spectra(m, sr, n):
    fr = frames(m, n)
    if not len(fr):
        return fr, np.zeros((0, n // 2 + 1)), np.fft.rfftfreq(n, 1.0 / sr)
    win = np.hanning(n)
    return fr, np.abs(np.fft.rfft(fr * win, axis=1)) ** 2, np.fft.rfftfreq(n, 1.0 / sr)


def _voiced(fr, sr, lo_hz=70.0, hi_hz=400.0):
    """Normalised autocorrelation peak in the pitch range, per frame (0 noise .. 1 periodic)."""
    a, b = int(sr / hi_hz), int(sr / lo_hz)
    if len(fr) == 0 or b >= fr.shape[1]:
        return np.zeros(len(fr))
    f = fr - fr.mean(axis=1, keepdims=True)
    spec = np.fft.rfft(f, n=2 * fr.shape[1], axis=1)
    ac = np.fft.irfft(np.abs(spec) ** 2, axis=1)[:, :fr.shape[1]]
    return np.max(ac[:, a:b], axis=1) / (ac[:, 0] + EPS)


def breaths(x, sr, min_s=0.1, max_s=1.5, below_speech_db=10.0, flatness_min=0.25, voiced_max=0.45):
    """[(start_s, end_s)] of breaths."""
    m = mono(x)
    n = int(2 ** np.round(np.log2(sr * 0.02)))
    fr, p, f = _spectra(m, sr, n)
    if len(fr) < 3:
        return []
    db = level_db(fr)
    speech = db[db > np.percentile(db, 60)]
    speech_db = float(np.median(speech)) if len(speech) else float(np.max(db))
    floor = float(np.percentile(db, 10))
    band = (f >= 100) & (f <= 12000)
    pb = p[:, band] + EPS
    flat = np.exp(np.mean(np.log(pb), axis=1)) / np.mean(pb, axis=1)
    low = p[:, f < 300].sum(axis=1) / (p.sum(axis=1) + EPS)
    voiced = _voiced(fr, sr)
    cand = ((db < speech_db - below_speech_db) & (db > floor + 6.0) & (flat >= flatness_min)
            & (voiced <= voiced_max) & (low < 0.3))
    hop = n / float(sr)
    out = []
    for a, b in runs(cand):
        d = (b - a) * hop
        if min_s <= d <= max_s:
            out.append((round(a * hop, 3), round(b * hop, 3)))
    return out


def plosives(x, sr, cutoff_hz=150.0, rise_db=10.0, max_s=0.08, near_speech_db=12.0):
    """[(start_s, end_s)] of low-frequency pops."""
    m = mono(x)
    n = int(2 ** np.round(np.log2(sr * 0.01)))
    fr, p, f = _spectra(m, sr, n)
    if len(fr) < 8:
        return []
    low_db = 10.0 * np.log10(p[:, (f >= 20) & (f < cutoff_hz)].sum(axis=1) + EPS)
    all_db = 10.0 * np.log10(p.sum(axis=1) + EPS)
    speech_db = float(np.percentile(all_db, 90))
    k = max(1, int(round(0.05 * sr / n)))
    prev = np.array([np.max(low_db[max(0, i - k):i]) if i else low_db[0] for i in range(len(low_db))])
    share = low_db - all_db
    hot = (low_db - prev >= rise_db) & (low_db > speech_db - near_speech_db) & (share > -6.0)
    hop = n / float(sr)
    out = []
    i = 0
    idx = np.flatnonzero(hot)
    while i < len(idx):
        a = int(idx[i])
        b = a + 1
        while b < len(low_db) and low_db[b] > low_db[a] - 10.0 and (b - a) * hop < max_s * 2:
            b += 1
        if (b - a) * hop <= max_s * 2:
            out.append((round(a * hop, 3), round(b * hop, 3)))
        while i < len(idx) and idx[i] < b:
            i += 1
    return out


def clicks(x, sr, frame_s=0.002, margin_db=15.0, split_hz=3000.0, max_frames=3):
    """[time_s] of mouth clicks."""
    m = mono(x)
    hp = np.diff(m, n=2, prepend=[m[0] if len(m) else 0.0] * 2) if split_hz >= 2000 else m
    n = max(8, int(sr * frame_s))
    db = level_db(frames(hp, n))
    if len(db) < 10:
        return []
    k = max(5, int(round(0.05 / frame_s)))
    pad = np.pad(db, (k, k), mode='edge')
    win = np.lib.stride_tricks.sliding_window_view(pad, 2 * k + 1)
    local = np.median(win, axis=1)
    hot = db - local > margin_db
    out = []
    for a, b in runs(hot):
        if b - a <= max_frames:
            out.append(round((a + b) / 2.0 * n / sr, 4))
    return out


def to_samples(spans, sr, n):
    """A (n,) bool over samples from [(start_s, end_s)]."""
    out = np.zeros(n, bool)
    for a, b in spans:
        out[max(0, int(a * sr)):min(n, int(b * sr))] = True
    return out


def mask_samples(mask, hop_s, sr, n):
    """A frame mask stretched to (n,) samples."""
    if not len(mask):
        return np.zeros(n, bool)
    idx = np.minimum((np.arange(n) / (hop_s * sr)).astype(np.int64), len(mask) - 1)
    return mask[idx]
