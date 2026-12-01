"""legacy.py - `modal/1`, frozen.

One exciter into one mode bank, a fixed body resonance added to the bank's output and a short noise bed on the
attack. This is the path `handpan` and `glass_harmonica` were rendered with, and its arithmetic is kept
identical: a project that already sounds a certain way must not change because the engine grew a new format.
Write new instruments in `instrument/2`.
"""
import math

import numpy as np

import sound_model
from instrument_engine import preset, schema

SR = schema.SR


def _excitation_spec(p, vel):
    """The `sound_model.excitation` block for one note. A harder hit shortens the contact, which brightens it."""
    ex = dict(p['excitation'])
    kind = ex['kind']
    v = float(np.clip(vel / 127.0, 0.0, 1.0))
    if kind == 'impact':
        short = float((p.get('velocity') or {}).get('attack_shorten', 0.45))
        ex['tau'] = float(ex['tau']) * (1.0 - short * v)
    if kind == 'friction':
        ex.setdefault('speed', 1.0)
        ex.setdefault('speed_curve', None)
        ex.setdefault('amp_exp', 1.0)
        ex.setdefault('slip_hz', 0.0)
        ex.setdefault('slip_depth', 0.0)
    if kind in ('burst', 'noise'):
        ex.setdefault('color', 'pink')
        ex.setdefault('tau', 0.05)
        ex.setdefault('attack', 0.001)
        ex.setdefault('hold', 0.0)
    return ex


def _mode_spec(p, f0):
    m = p['modes']
    return dict(n=len(m['ratios']), law='custom', ratios=list(m['ratios']), f1=float(f0),
                t60=float(m['t60']), damp_exp=float(m.get('damp_exp', 0.0)),
                gain_exp=float(m.get('gain_exp', 0.0)), strike_spread=float(m.get('strike_spread', 0.0)))


def _noise_bed(p, n, sr, rng, peak):
    """The contact/air noise that sits on the attack, band-limited and decaying."""
    cfg = p.get('noise')
    if not cfg:
        return np.zeros(n)
    ex = dict(kind='burst', color=cfg.get('color', 'pink'), tau=float(cfg.get('tau', 0.03)))
    x = sound_model.excitation(ex, n / sr, sr, rng)
    band = cfg.get('band')
    if band:
        x = sound_model.resonate(x, dict(kind='bandpass', band=[float(band[0]), float(band[1])], order=2),
                                 sr, rng, pitch=1.0)
    level = 10 ** (float(cfg.get('level_db', -34)) / 20.0) * peak
    return x / (np.abs(x).max() + 1e-12) * level


def render_note(p, midi, dur=1.5, vel=100, sr=SR, seed=0, pan=0.0):
    """One `modal/1` note as a stereo float32 array (the preset is validated and range-checked by the caller)."""
    rng = np.random.default_rng(seed)
    f0 = 440.0 * 2 ** ((float(midi) - 69.0) / 12.0)
    m = p['modes']
    sustain = preset.is_sustained(p)
    # a struck note's sound is its decay: the buffer must outlast 1.6 x T60 even when `dur` is short. A sustained
    # preset is gated at `dur`, so its buffer is exactly the held note plus a short release.
    ring = (float(dur) + 0.06) if sustain else (max(float(dur), 1.6 * float(m['t60'])) + 0.05)
    n = max(1, int(round(ring * sr)))

    ex = _excitation_spec(p, vel)
    ex_dur = n / sr if sustain else max(0.02, 4.0 * float(ex.get('tau', 0.006)))
    x = sound_model.excitation(ex, ex_dur, sr, rng)
    if len(x) < n:
        x = np.concatenate([x, np.zeros(n - len(x))])
    x = x[:n]

    y = sound_model.modal_bank(x, _mode_spec(p, f0), sr, rng, pitch=1.0)

    body = p.get('body')
    if body:
        rs = dict(kind='modal', law='custom', f1=float(body.get('f1', 120.0)), n=len(body.get('ratios', [1.0])),
                  ratios=list(body.get('ratios', [1.0])), t60=float(body.get('t60', 0.4)),
                  damp_exp=float(body.get('damp_exp', 0.5)), gain_exp=0.0, strike_spread=0.0)
        y = y + 0.35 * sound_model.resonate(y, rs, sr, rng, pitch=1.0)

    peak = float(np.abs(y).max())
    if peak > 0:
        y = y * (0.5 / peak) + _noise_bed(p, n, sr, rng, 0.5)

    # amplitude: a linear system scales with the exciter, so this is the only level stage
    amp = (float(np.clip(vel / 127.0, 0.0, 1.0)) ** float((p.get('velocity') or {}).get('level_exp', 1.4)))
    y = y * amp
    peak = float(np.abs(y).max())
    if peak > 0.98:
        y = y * (0.95 / peak)

    if sustain:
        gate = int(round(float(dur) * sr))
        rel = max(1, int(0.03 * sr))
        if gate < len(y):
            y[gate:] = 0.0
            a = max(0, gate - rel)
            y[a:gate] *= np.linspace(1.0, 0.0, gate - a) ** 2
    # a struck note ends in its own decay; a click at the buffer edge would still be audible, and the friction
    # exciter can start on a step, so both ends get a short ramp.
    ramp = min(len(y), max(1, int(0.003 * sr)))
    y[:ramp] *= np.linspace(0.0, 1.0, ramp)
    fade = min(len(y), max(1, int(0.02 * sr)))
    y[-fade:] *= np.linspace(1.0, 0.0, fade)

    th = (float(pan) + 1.0) * math.pi / 4.0
    return np.stack([y * math.cos(th), y * math.sin(th)], 1).astype(np.float32)
