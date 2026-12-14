# SPDX-License-Identifier: AGPL-3.0-or-later
"""Music under a voice: turned down while the voice speaks, by what it takes to keep the voice a set number of LU over it.

A fixed duck (the film dialogue preset's -9 dB) is too much under a quiet bed and too little under a loud one. Here the
depth follows the music: every 100 ms the K-weighted loudness of the voice and of the music over the last 400 ms are
compared, and the music is turned down by `target_lu - (voice - music)`, never more than `max_depth_db` and never up.
The speech-band share (`band_hz`, the 250-3800 Hz band the film dialogue preset protects) takes `band_extra_db` more,
so the music keeps its low end and air while the words come through.

The gain moves with `attack_ms` and `release_ms` and starts `lookahead_ms` before the voice (the film dialogue preset
and references/mixing/mix-rules.md: 25 ms attack, 250-350 ms release, a little look-ahead), and stays down across gaps
shorter than `hold_s`, so the bed does not pump between words.

The target difference is the preset's: AES e-Library 20711 measured at least 7 LU and typically 16-23 LU between
speech and the music under it in broadcast; the voice presets ship 10 to 15 LU (references/data/presets/voice/).
"""
import numpy as np
from scipy import signal

from . import detect

DEFAULTS = dict(target_lu=12.0, max_depth_db=15.0, band_hz=[250.0, 3800.0], band_extra_db=3.0, attack_ms=25.0,
                release_ms=300.0, lookahead_ms=60.0, hold_s=0.35)


def _k_power(x, sr):
    import loudness
    k = loudness.k_weight(x, sr)
    return np.sum(k * k, axis=1)


def gain_db(voice, music, sr, params=None):
    """(n,) dB the music is turned down by (<= 0), and a summary."""
    p = dict(DEFAULTS, **(params or {}))
    v = np.asarray(voice, dtype=np.float64)
    m = np.asarray(music, dtype=np.float64)
    v = v[:, None] if v.ndim == 1 else v
    m = m[:, None] if m.ndim == 1 else m
    n = min(len(v), len(m))
    if n < sr // 2:
        return np.zeros(len(m)), dict(mean_db=0.0, max_db=0.0, speech_s=0.0)
    v, mm = v[:n], m[:n]
    on, hop = detect.speech_mask(v, sr, hold_s=float(p['hold_s']))
    talk = detect.mask_samples(on, hop, sr, n)
    step = int(0.1 * sr)
    win = int(0.4 * sr)
    pv, pm = _k_power(v, sr), _k_power(mm, sr)
    cv = np.concatenate([[0.0], np.cumsum(pv)])
    cm = np.concatenate([[0.0], np.cumsum(pm)])
    centers = np.arange(0, n, step)
    lo = np.maximum(centers - win, 0)
    hi = np.maximum(centers, lo + 1)
    lv = 10 * np.log10((cv[hi] - cv[lo]) / (hi - lo) + 1e-20)
    lm = 10 * np.log10((cm[hi] - cm[lo]) / (hi - lo) + 1e-20)
    # a block counts once the voice spoke in it; its depth is what the target asks for, within the limit
    need = np.clip(float(p['target_lu']) - (lv - lm), 0.0, float(p['max_depth_db']))
    need[~talk[np.minimum(centers, n - 1)]] = 0.0
    # hold the block's depth over the 400 ms window it measured, so a word's onset is already covered
    k = max(1, win // step)
    need = np.array([need[i:i + k].max() for i in range(len(need))])
    curve = -np.repeat(need, step)[:n]
    la = int(float(p['lookahead_ms']) / 1000.0 * sr)
    if la > 0:
        curve = np.concatenate([curve[la:], np.full(la, curve[-1])])
    curve = _smooth(curve, sr, float(p['attack_ms']), float(p['release_ms']))
    if len(m) > n:
        curve = np.concatenate([curve, np.zeros(len(m) - n)])
    sel = talk[:n]
    return curve, dict(mean_db=round(float(curve[:n][sel].mean()) if sel.any() else 0.0, 2),
                       max_db=round(float(curve.min()), 2), speech_s=round(float(sel.sum()) / sr, 2))


def _smooth(curve_db, sr, attack_ms, release_ms):
    """A one-pole follower in dB: going down at the attack time, coming back at the release time. Runs on a 1 ms grid
    (the curve moves in 100 ms steps) and is stretched back, so a long piece costs little."""
    g = max(1, sr // 1000)
    c = curve_db[::g]
    a_att = np.exp(-1.0 / max(1.0, attack_ms))
    a_rel = np.exp(-1.0 / max(1.0, release_ms))
    from spatial_hrtf import _rust_ops
    depth = _rust_ops.follow_rows_f64(-np.asarray(c, dtype=np.float64)[:, None], a_att, a_rel)
    if depth is not None:                             # the shared Rust follower (rust_engine/src/dynamics.rs)
        out = -depth[:, 0]
    else:
        out = np.empty_like(c)
        cur = 0.0
        for i, t in enumerate(c):
            a = a_att if t < cur else a_rel
            cur = a * cur + (1.0 - a) * t
            out[i] = cur
    return np.interp(np.arange(len(curve_db)) / g, np.arange(len(out)), out)


def apply(voice, music, sr, params=None):
    """The music, ducked under the voice: (ducked music float32, summary)."""
    p = dict(DEFAULTS, **(params or {}))
    m = np.asarray(music, dtype=np.float32)
    one = m.ndim == 1
    m2 = m[:, None] if one else m
    curve, info = gain_db(voice, m2, sr, p)
    if info['max_db'] >= -0.01:
        return m, info
    g = (10.0 ** (curve / 20.0)).astype(np.float32)
    extra = float(p.get('band_extra_db') or 0.0)
    if extra > 0:
        lo, hi = (float(v) for v in p['band_hz'])
        sos = signal.butter(2, [lo, min(hi, sr * 0.45)], btype='band', fs=sr, output='sos')
        mid = signal.sosfiltfilt(sos, m2, axis=0).astype(np.float32)
        depth = np.clip(-curve / max(float(p['max_depth_db']), 1e-6), 0.0, 1.0)      # 0..1 of the full duck
        g_mid = (10.0 ** (-extra * depth / 20.0)).astype(np.float32)
        y = m2 * g[:, None] + mid * (g * (g_mid - 1.0))[:, None]
    else:
        y = m2 * g[:, None]
    info['band_extra_db'] = extra
    return (y[:, 0] if one else y).astype(np.float32), info
