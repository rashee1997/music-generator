# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""bass_head.py - the low band of a headphone deliverable, kept out of the head filter.

A loudspeaker deliverable has a crossover, a low-frequency channel, a send level and a stopband guard: one
owner for the bottom octave, mono, no direction. A headphone deliverable had none of that - the whole
programme went through the order-5 head filters - so the bottom octave was carried by whatever the decoder
did with it.

Every renderer in the field keeps a low band out of the head-related filter and gives it its own gain.
US10503461B2 (Xperi/DTS "Binaural rendering for headphones using metadata processing") states it as
metadata: "a frequency cross over point can be specified to revert to stereo processing below a given
frequency" plus "low frequency gains ... to attenuate low frequency components or LFE content". The
reason is physical: a head has no acoustic shadow at 60 Hz, so a head filter adds nothing below the
crossover except the filter's own error.

What this module does, and why it cannot make a mix worse:

  * LR4 split (Linkwitz & Riley 1976, the same crossover `bass.py` uses). The low-pass and high-pass
    outputs are in phase and sum to a flat magnitude, so recombining them changes neither the level nor
    the timbre of the programme.
  * below the crossover both ears carry the shared band, `0.5 * (L + R)`. A real source is already that
    coherent down there - measured through this engine at 60 deg: 0.97 at 40 Hz, 0.93 at 60 Hz, 0.84 at
    100 Hz - so the mid is the band itself, at its own level. The change is idempotent: a second pass
    finds two identical ears and returns the same signal.
  * `gain_db` is the one number an author may want (a headphone render has no room gain): it is data in
    the mix preset, never in this file.

The band is measured by `measure()`, which the delivery report and the `imm.head_bass` gate row print.
"""
import numpy as np
from scipy.signal import butter, sosfilt

from spatial_hrtf import _rust_ops

DEFAULTS = {
    'enabled': True,
    'crossover_hz': 120.0,      # above the sub band, below the first octave a head starts to shadow
    'gain_db': 0.0,             # a headphone render has no room gain: this is the one place to add it
}


def config(block=None, over=None):
    """The block with defaults filled in, then `over` (a target preset's own values) laid over it."""
    out = dict(DEFAULTS)
    for src in (block, over):
        if isinstance(src, dict):
            out.update({k: v for k, v in src.items() if v is not None})
    if not isinstance(out.get('enabled'), bool):
        out['enabled'] = bool(out['enabled'])
    out['crossover_hz'] = float(out['crossover_hz'])
    out['gain_db'] = float(out['gain_db'])
    return out


def _lr4(y, sr, hz, kind):
    """Linkwitz-Riley 4th order: a 2nd-order Butterworth section, cascaded. `kind` is 'lowpass'/'highpass'."""
    if kind not in ('lowpass', 'highpass'):
        raise ValueError("kind must be 'lowpass' or 'highpass'")
    sos = butter(2, float(hz), btype=kind, fs=float(sr), output='sos')
    x = np.ascontiguousarray(np.asarray(y, dtype=np.float64))
    # LR4 is this section applied twice; the doubled table is one pass over two identical sections.
    got = _rust_ops.lr4_sos(x if x.ndim == 2 else x[:, None], np.ascontiguousarray(np.vstack([sos, sos])))
    if got is not None:
        return got if x.ndim == 2 else got[:, 0]
    return sosfilt(sos, sosfilt(sos, x, axis=0), axis=0)


def split(pair, sr, crossover_hz):
    """(low, high) of a two-channel programme. Their sum has the input's magnitude: LR4 is flat when summed."""
    y = np.asarray(pair, dtype=np.float64)
    if y.ndim != 2 or y.shape[1] != 2:
        raise ValueError(f'a headphone pair is (n, 2); got {y.shape}')
    hz = min(max(float(crossover_hz), 20.0), 0.45 * float(sr))
    y = np.ascontiguousarray(y)
    sos_lo = np.ascontiguousarray(butter(2, float(hz), btype='lowpass', fs=float(sr), output='sos'))
    sos_hi = np.ascontiguousarray(butter(2, float(hz), btype='highpass', fs=float(sr), output='sos'))
    got = _rust_ops.bass_head_split(y, np.ascontiguousarray(np.vstack([sos_lo, sos_lo])),
                                     np.ascontiguousarray(np.vstack([sos_hi, sos_hi])))
    if got is not None:
        return got
    return _lr4(y, sr, hz, 'lowpass'), _lr4(y, sr, hz, 'highpass')


def apply(pair, sr, block=None, over=None):
    """The pair with its low band shared by both ears. No-op when the block is off or the input is not a pair."""
    cfg = config(block, over)
    if not cfg['enabled'] or pair is None:
        return pair
    y = np.asarray(pair)
    if y.ndim != 2 or y.shape[1] != 2 or len(y) < 4:
        return pair                                # mono, a field, or nothing to split: leave it alone
    low, high = split(y, sr, cfg['crossover_hz'])
    shared = (0.5 * (low[:, 0] + low[:, 1]) * (10.0 ** (cfg['gain_db'] / 20.0))).astype(np.float64)
    out = high.astype(np.float64)
    out[:, 0] += shared
    out[:, 1] += shared
    return out.astype(np.float32, copy=False)


def measure(pair, sr, block=None, over=None):
    """What the delivered pair does below the crossover: correlation between the ears and the band's share.

    Reads the file only: `coherence` is the zero-lag correlation of the two channels inside 30 Hz..crossover
    (1.0 = one band in both ears, 0 = unrelated), `share_db` is the low band's power against the programme's.
    """
    from . import lfe_qa
    cfg = config(block, over)
    y = np.asarray(pair, dtype=np.float64)
    if y.ndim != 2 or y.shape[1] != 2 or len(y) < 64:
        return dict(enabled=cfg['enabled'], crossover_hz=cfg['crossover_hz'], coherence=None, share_db=None)
    low, _high = split(y, sr, cfg['crossover_hz'])
    coh = float(lfe_qa.coherence(low[:, 0], low[:, 1], sr, 30.0, cfg['crossover_hz']))
    share = float(10.0 * np.log10((np.mean(np.square(low)) + 1e-20) / (np.mean(np.square(y)) + 1e-20)))
    return dict(enabled=cfg['enabled'], crossover_hz=cfg['crossover_hz'], coherence=coh, share_db=share)


def problems(block):
    """Data problems in a preset's `bass_head` block: unknown keys, a crossover outside 20..300 Hz."""
    if block is None:
        return []
    if not isinstance(block, dict):
        return ['immersive.bass_head: expected an object {enabled, crossover_hz, gain_db}']
    out = [f'immersive.bass_head.{k}: unknown key (the engine would ignore it); known: '
           f'{", ".join(sorted(DEFAULTS))}' for k in block if k not in DEFAULTS]
    hz = block.get('crossover_hz')
    if hz is not None and (not isinstance(hz, (int, float)) or isinstance(hz, bool) or not 20.0 <= float(hz) <= 300.0):
        out.append(f'immersive.bass_head.crossover_hz: {hz} is outside 20..300 Hz')
    g = block.get('gain_db')
    if g is not None and (not isinstance(g, (int, float)) or isinstance(g, bool) or not -12.0 <= float(g) <= 12.0):
        out.append(f'immersive.bass_head.gain_db: {g} is outside -12..12 dB')
    return out
