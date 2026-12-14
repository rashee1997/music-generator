# SPDX-License-Identifier: AGPL-3.0-or-later
"""The corrective processors of a voice, behind the voice_* plugins (plugins/voice_*/). Each takes (n, ch) float32
and returns the same shape.

    denoise    spectral subtraction (Boll 1979) with the noise spectrum taken from the quietest frames of each bin, the
               minimum-statistics idea (Martin 2001), so no separate noise print is needed. `reduction_db` is the most
               any bin is turned down; `sensitivity` scales the subtracted noise (over-subtraction, Berouti et al. 1979)
    eq         a high-pass, a low-pass, a mud cut, a presence bell and an air shelf (RBJ Audio EQ Cookbook biquads)
    de_breath  breaths (detect.breaths) turned down by `depth_db`, with short ramps so the cut is not heard
    de_plosive pops (detect.plosives) high-passed at `cutoff_hz` for their length, cross-faded in and out
    de_click   mouth clicks (detect.clicks) replaced by the signal low-passed under the click
    de_reverb  late reverberation removed by spectral subtraction (Lebart, Boucher and Denbigh 2001): the late part of
               the power spectrum is the spectrum `delay_ms` earlier, decayed at the room's T60
    level      the clip brought to a loudness target (BS.1770, the engine's own meter), then held under a true-peak
               ceiling by a look-ahead peak limiter

The values each preset uses, and their sources, are in references/data/presets/voice/ and
references/instruments-and-vocals/voice-tracks.md.
"""
import numpy as np
from scipy import signal

from . import detect

EPS = 1e-12


def _2d(x):
    x = np.asarray(x, dtype=np.float64)
    return (x[:, None], True) if x.ndim == 1 else (x, False)


def _back(y, was_1d):
    y = y[:, 0] if was_1d else y
    return np.asarray(y, dtype=np.float32)


def _ramp(mask, sr, ramp_ms=10.0):
    """A 0..1 curve over samples, 1 inside `mask`, with raised-cosine ramps of `ramp_ms` at each edge."""
    k = max(1, int(sr * ramp_ms / 1000.0))
    w = np.hanning(2 * k + 1)
    w /= w.sum()
    return np.clip(np.convolve(mask.astype(np.float64), w, mode='same'), 0.0, 1.0)


# ------------------------------------------------------------------------------------------------ STFT helpers
def _stft(x, sr, n):
    f, t, z = signal.stft(x, fs=sr, nperseg=n, noverlap=n * 3 // 4, axis=0)
    return f, t, z                                  # z: (bins, ch, frames)


def _istft(z, sr, n, length):
    _, y = signal.istft(z, fs=sr, nperseg=n, noverlap=n * 3 // 4, time_axis=-1, freq_axis=0)
    y = np.asarray(y)
    y = y.T if y.shape[0] != length and y.ndim == 2 and y.shape[1] >= length else y
    if y.ndim == 1:
        y = y[:, None]
    if y.shape[0] < length:
        y = np.pad(y, ((0, length - y.shape[0]), (0, 0)))
    return y[:length]


def _nfft(sr, ms):
    return int(2 ** np.round(np.log2(sr * ms / 1000.0)))


# ------------------------------------------------------------------------------------------------ processors
def _rust():
    """The optional Rust kernels (spatial_hrtf/_rust_ops.py): every call returns None when they are not built."""
    from spatial_hrtf import _rust_ops
    return _rust_ops


def denoise(x, sr, reduction_db=12.0, sensitivity=1.5, noise_pct=10.0, smooth=0.6):
    x, one = _2d(x)
    if len(x) < 4096:
        return _back(x, one)
    n = _nfft(sr, 43.0)
    _, _, z = _stft(x, sr, n)
    mag = np.abs(z)
    noise = np.percentile(mag, noise_pct, axis=-1, keepdims=True)
    floor = 10.0 ** (-float(reduction_db) / 20.0)
    a = float(np.clip(smooth, 0.0, 0.95))
    g = _rust().voice_subtract_gain(mag.reshape(-1, mag.shape[-1]), noise.ravel(), sensitivity, floor, a)
    if g is not None:                                 # the Rust kernel (rust_engine/src/voice.rs), same arithmetic
        g = g.reshape(mag.shape)
    else:
        g = 1.0 - float(sensitivity) * noise / (mag + EPS)
        g = np.clip(g, floor, 1.0)
        if a > 0:                                     # smooth the gain over time: less musical noise
            g = signal.lfilter([1.0 - a], [1.0, -a], g, axis=-1)
            g = np.maximum(g, floor)
    y = _istft(z * g, sr, n, len(x))
    return _back(y, one)


def _sos_peak(f0, db, q, sr):
    a = 10 ** (db / 40.0)
    w = 2 * np.pi * f0 / sr
    al = np.sin(w) / (2 * q)
    b = [1 + al * a, -2 * np.cos(w), 1 - al * a]
    aa = [1 + al / a, -2 * np.cos(w), 1 - al / a]
    return np.array([b + aa]) / aa[0]


def _sos_shelf(f0, db, sr, high=True):
    a = 10 ** (db / 40.0)
    w = 2 * np.pi * f0 / sr
    al = np.sin(w) / 2 * np.sqrt(2.0)              # shelf slope S = 1
    c = np.cos(w)
    sa = 2 * np.sqrt(a) * al
    if high:
        b = [a * ((a + 1) + (a - 1) * c + sa), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - sa)]
        aa = [(a + 1) - (a - 1) * c + sa, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - sa]
    else:
        b = [a * ((a + 1) - (a - 1) * c + sa), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - sa)]
        aa = [(a + 1) + (a - 1) * c + sa, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - sa]
    return np.array([b + aa]) / aa[0]


def eq(x, sr, hpf_hz=80.0, lpf_hz=0.0, mud_hz=300.0, mud_db=0.0, mud_q=1.0, presence_hz=4000.0, presence_db=0.0,
       presence_q=1.0, air_hz=10000.0, air_db=0.0):
    x, one = _2d(x)
    nyq = sr / 2.0
    sos = []
    if hpf_hz and 10.0 <= hpf_hz < nyq * 0.9:
        sos.append(signal.butter(4, hpf_hz, btype='highpass', fs=sr, output='sos'))
    if lpf_hz and 200.0 <= lpf_hz < nyq * 0.95:
        sos.append(signal.butter(4, lpf_hz, btype='lowpass', fs=sr, output='sos'))
    if abs(mud_db) > 0.01:
        sos.append(_sos_peak(mud_hz, mud_db, mud_q, sr))
    if abs(presence_db) > 0.01 and presence_hz < nyq * 0.9:
        sos.append(_sos_peak(presence_hz, presence_db, presence_q, sr))
    if abs(air_db) > 0.01 and air_hz < nyq * 0.9:
        sos.append(_sos_shelf(air_hz, air_db, sr, high=True))
    if not sos:
        return _back(x, one)
    y = signal.sosfilt(np.concatenate(sos), x, axis=0)
    return _back(y, one)


def de_breath(x, sr, depth_db=12.0, ramp_ms=15.0, **kw):
    x, one = _2d(x)
    spans = detect.breaths(x, sr, **kw)
    if not spans:
        return _back(x, one)
    k = _ramp(detect.to_samples(spans, sr, len(x)), sr, ramp_ms)
    g = 1.0 - k * (1.0 - 10.0 ** (-float(depth_db) / 20.0))
    return _back(x * g[:, None], one)


def de_plosive(x, sr, cutoff_hz=120.0, ramp_ms=5.0, **kw):
    x, one = _2d(x)
    spans = detect.plosives(x, sr, **kw)
    if not spans:
        return _back(x, one)
    sos = signal.butter(4, cutoff_hz, btype='highpass', fs=sr, output='sos')
    hp = signal.sosfiltfilt(sos, x, axis=0)
    k = _ramp(detect.to_samples([(a - 0.005, b + 0.01) for a, b in spans], sr, len(x)), sr, ramp_ms)[:, None]
    return _back(x * (1.0 - k) + hp * k, one)


def de_click(x, sr, margin_db=15.0, smooth_hz=3000.0, width_ms=3.0):
    x, one = _2d(x)
    at = detect.clicks(x, sr, margin_db=margin_db)
    if not at:
        return _back(x, one)
    sos = signal.butter(4, min(smooth_hz, sr * 0.45), btype='lowpass', fs=sr, output='sos')
    lp = signal.sosfiltfilt(sos, x, axis=0)
    w = width_ms / 1000.0
    k = _ramp(detect.to_samples([(t - w, t + w) for t in at], sr, len(x)), sr, 1.0)[:, None]
    return _back(x * (1.0 - k) + lp * k, one)


def de_reverb(x, sr, t60_s=0.5, delay_ms=50.0, floor_db=-15.0, n_ms=21.0):
    """Lebart et al. 2001: late PSD(m) = exp(-2 * D * Td) * PSD(m - Td), D = 3 ln10 / T60, and the late part is taken
    off the magnitude, never below `floor_db`."""
    x, one = _2d(x)
    if len(x) < 4096 or t60_s <= 0:
        return _back(x, one)
    n = _nfft(sr, n_ms)
    hop = n // 4
    _, _, z = _stft(x, sr, n)
    p = np.abs(z) ** 2
    lag = max(1, int(round(delay_ms / 1000.0 * sr / hop)))
    td = lag * hop / float(sr)
    decay = np.exp(-2.0 * (3.0 * np.log(10.0) / float(t60_s)) * td)
    fp = 10.0 ** (float(floor_db) / 10.0)
    g = _rust().voice_late_gain(p.reshape(-1, p.shape[-1]), lag, decay, fp)
    if g is not None:
        g = g.reshape(p.shape)
    else:
        late = np.zeros_like(p)
        late[..., lag:] = decay * p[..., :-lag]
        g = np.sqrt(np.clip(1.0 - late / (p + EPS), fp, 1.0))
    y = _istft(z * g, sr, n, len(x))
    return _back(y, one)


def limit(x, sr, ceiling_db=-1.0, lookahead_ms=5.0, release_ms=40.0, over=4):
    """A look-ahead peak limiter on the oversampled peak, so the true peak stays under `ceiling_db` (within about
    0.1 dB; the gate measures it)."""
    x, one = _2d(x)
    c = 10.0 ** (float(ceiling_db) / 20.0)
    up = signal.resample_poly(x, over, 1, axis=0)
    pk = np.max(np.abs(up), axis=1).reshape(-1, over).max(axis=1) if len(up) >= over * len(x) else np.max(np.abs(x), axis=1)
    pk = pk[:len(x)]
    need = np.minimum(1.0, c / np.maximum(pk, EPS))
    if need.min() >= 1.0:
        return _back(x, one)
    from scipy.ndimage import minimum_filter1d
    r = max(1, int(sr * max(lookahead_ms, release_ms) / 1000.0))
    # a centred minimum over +-r, then a raised-cosine average over +-r: every sample's gain is the mean of minima
    # that each cover it, so the smoothed gain never rises above what that sample needs (no overshoot), and it falls
    # and recovers over r samples on each side (the look-ahead and the release)
    m = minimum_filter1d(need, size=2 * r + 1, mode='nearest')
    win = np.hanning(2 * r + 3)[1:-1]
    win /= win.sum()
    out = np.convolve(np.pad(m, r, mode='edge'), win, mode='valid')
    return _back(x * out[:, None] * 0.995, one)


def level(x, sr, target_lufs=-16.0, ceiling_db=-1.0, gate='speech'):
    """The voice brought to `target_lufs` (integrated, or over the speech only when gate is "speech"), then limited
    under `ceiling_db`. Returns (audio, gain_db applied)."""
    import loudness
    x, one = _2d(x)
    now = measured_lufs(x, sr, gate)
    if now <= loudness.SILENCE + 1:
        return _back(x, one), 0.0
    gain = float(target_lufs) - now
    y = limit(x * 10.0 ** (gain / 20.0), sr, ceiling_db)
    short = float(target_lufs) - measured_lufs(y, sr, gate)     # what the limiter took back: one more pass
    if 0.1 < short < 6.0:
        gain += short
        y = limit(x * 10.0 ** (gain / 20.0), sr, ceiling_db)
    return np.asarray(y, np.float32)[:, 0] if one else y, round(gain, 2)


def measured_lufs(x, sr, gate='speech'):
    import loudness
    x, _ = _2d(x)
    if gate == 'speech':
        sp = speech_only(x, sr)
        if len(sp) >= int(0.4 * sr):
            return loudness.integrated(sp, sr)
    return loudness.integrated(x, sr)


def speech_only(x, sr):
    """The frames detect.speech_mask calls speech, joined (what a speech-gated loudness reads)."""
    x, _ = _2d(x)
    on, hop = detect.speech_mask(x, sr)
    keep = detect.mask_samples(on, hop, sr, len(x))
    return x[keep]


PROCESSORS = dict(denoise=denoise, eq=eq, de_breath=de_breath, de_plosive=de_plosive, de_click=de_click,
                  de_reverb=de_reverb)
