"""device_dynamics - one master, rendered for the device it plays on (see scripts/mix_engine/__init__.py).

A cinema and a phone on a train want different loudness ranges from the same mix. Squeezing one master for every
device costs the big room its range; carrying one master per device costs nothing but a file. An output preset that
names a `dynamics` block gets its own copy of the certified master, with a gain curve designed for that device:

  * `lra_max_lu` is the loudness range (EBU Tech 3342) the device can carry. The curve is a slow compressor on the
    3 s short-term loudness around the programme's own integrated loudness: loud passages come down, quiet ones up,
    by the smallest ratio whose range fits. It never boosts what the range gate leaves out (silence, a fade),
    and `max_boost_db` / `max_cut_db` cap it. The file keeps the master's integrated loudness.
  * `virtual_bass` (small speakers) adds the harmonics of the band below `cutoff_hz` that the speaker cannot play,
    so the ear rebuilds the missing fundamental. A half-wave rectifier is the nonlinear device: it is homogeneous,
    so the added harmonics follow the bass level without a level-dependent colour (Oo and Gan; Mu and Gan).

A preset without a `dynamics` block (the cinema and home masters) is untouched. Every number in a block is a
starting value until step 9 of the immersive plan calibrates it by listening.
"""
from __future__ import annotations

import numpy as np
from scipy import signal

import loudness

HOP_S = 0.5


def _design(st, ratio, integrated, gate, max_boost, max_cut):
    """Gain in dB per short-term value for one ratio around the integrated loudness."""
    gain = (1.0 / ratio - 1.0) * (st - integrated)
    gain = np.clip(gain, -max_cut, max_boost)
    return np.where(st > gate, gain, np.minimum(gain, 0.0))


def _range(values):
    st = loudness.Blocks.lra_gate(values)
    if len(st) < 5:
        return 0.0
    lo, hi = np.percentile(st, loudness.LRA_PCT)
    return float(hi - lo)


def gain_curve(x, sr, cfg, aim=None):
    """(gain per sample, report): the device's range curve for programme `x` (n or n x channels). `aim` is the
    range the design solves for (default `lra_max_lu`); `render` lowers it when the measured result lands over."""
    b = loudness.Blocks(x, sr)
    st = b.short_term(HOP_S)
    integ = b.integrated()
    n = len(x)
    lra_in = _range(st)
    target = float(cfg.get('lra_max_lu', 20.0))
    report = dict(lra_in=round(lra_in, 2), lra_target=target, ratio=1.0)
    if integ <= loudness.SILENCE or lra_in <= target or len(st) < 5:
        return np.ones(n, np.float32), report
    target = target if aim is None else float(aim)
    if lra_in <= target:
        return np.ones(n, np.float32), report
    gated = loudness.Blocks.lra_gate(st)
    gate = float(gated.min()) if len(gated) else loudness.ABS_GATE
    boost, cut = float(cfg.get('max_boost_db', 6.0)), float(cfg.get('max_cut_db', 12.0))
    lo, hi = 1.0, float(cfg.get('max_ratio', 8.0))
    for _ in range(24):                      # the smallest ratio whose predicted range fits
        mid = 0.5 * (lo + hi)
        if _range(st + _design(st, mid, integ, gate, boost, cut)) > target:
            lo = mid
        else:
            hi = mid
    g_db = _design(st, hi, integ, gate, boost, cut)
    centres = np.arange(len(st)) * HOP_S + 0.5 * loudness.SHORT_S     # each 3 s window's middle
    g = 10.0 ** (np.interp(np.arange(n) / float(sr), centres, g_db) / 20.0)
    report['ratio'] = round(hi, 3)
    return g.astype(np.float32), report


def virtual_bass(x, sr, cfg):
    """`x` with the harmonics of its band below `cutoff_hz` added, equal in both channels."""
    y = np.asarray(x, np.float32)
    two = y if y.ndim == 2 else y[:, None]
    fc = float(cfg.get('cutoff_hz', 150.0))
    top = min(sr * 0.45, fc * float(cfg.get('harmonics', 4.0)))
    low = signal.sosfilt(signal.butter(4, fc, btype='low', fs=sr, output='sos'), two.mean(axis=1))
    harm = signal.sosfilt(signal.butter(2, [fc, top], btype='band', fs=sr, output='sos'), np.maximum(low, 0.0))
    ref, got = float(np.sqrt(np.mean(low ** 2))), float(np.sqrt(np.mean(harm ** 2)))
    if ref <= 0.0 or got <= 0.0:
        return y
    harm *= ref / got * 10.0 ** (float(cfg.get('level_db', -3.0)) / 20.0)
    out = two + harm.astype(np.float32)[:, None]
    return out if y.ndim == 2 else out[:, 0]


def render(x, sr, cfg):
    """(the device copy of master `x`, report). Integrated loudness is put back to the master's."""
    y = np.asarray(x, np.float32)
    integ = loudness.integrated(y, sr)
    vb = cfg.get('virtual_bass')
    if isinstance(vb, dict) and vb.get('enabled', True):
        y = virtual_bass(y, sr, vb)
    target = float(cfg.get('lra_max_lu', 20.0))
    aim, src = target, y
    for _ in range(4):                       # the 3 s design is a prediction: measure, and aim lower by what it missed
        g, report = gain_curve(src, sr, cfg, aim)
        y = (src * (g[:, None] if src.ndim == 2 else g)).astype(np.float32)
        over = loudness.Blocks(y, sr).lra(HOP_S) - target
        if over <= 0.0 or report['ratio'] >= float(cfg.get('max_ratio', 8.0)) - 1e-3:
            break
        aim -= over + 0.05
    now = loudness.integrated(y, sr)
    if integ > loudness.SILENCE and now > loudness.SILENCE:
        y = (y * np.float32(10.0 ** ((integ - now) / 20.0))).astype(np.float32)
    report['lra_out'] = round(loudness.Blocks(y, sr).lra(HOP_S), 2)
    report['profile'] = cfg.get('profile')
    return y, report
