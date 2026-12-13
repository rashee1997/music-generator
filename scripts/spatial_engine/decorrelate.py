# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""decorrelate.py - short all-pass decorrelation for surround and height channels.

Kendall, G. S. (1995). "The decorrelation of audio signals and its impact on spatial imagery." Computer Music
Journal 19(4), 71-87.

Two surround channels carrying the same signal collapse to a point between the speakers and comb-filter against each
other whenever the listener moves. A first-order all-pass (flat magnitude, phase only) with a different coefficient per
channel keeps the timbre while breaking the correlation. The amount and the maximum delay live in the layout preset.

`method: "cascade"` swaps the single section for a cascade of second-order all-pass sections at random centre
frequencies (log-uniform between `f_lo_hz` and `f_hi_hz`, a different draw per channel), which decorrelates across
the whole band instead of mainly at the top. A cascade smears transients, so it is ducked: a fast envelope that
rises above `duck_ratio` times the slow one pulls the wet part back at once and lets it return over 50 ms. The default
ratio of 4 leaves steady noise alone (at 2 the sample peaks of plain noise already trip it). The idea
is the one SPARTA's decorrelator uses (all-pass cascade plus a transient detector); this is our own design, built
in `spatial_core::decor` (Rust) with the same arithmetic below as the fallback.
"""
import numpy as np
from jit_compat import njit
from scipy.signal import lfilter
from spatial_hrtf import _rust_ops

METHODS = ('allpass', 'cascade')
CASCADE = {'sections': 8, 'f_lo_hz': 200.0, 'f_hi_hz': 12000.0, 'duck_ratio': 4.0}
_MASK = (1 << 64) - 1


def _coefficient(seed, max_delay_ms, sr):
    """A deterministic all-pass coefficient in the range the layout allows, from a channel seed."""
    rng = np.random.default_rng(int(seed))
    # the coefficient sets the group delay; keep it inside the layout's allowed window
    # a first-order all-pass delays DC by (1 + a) / (1 - a) samples, so N samples allow a = (N - 1) / (N + 1)
    # (not 1 - 1/N, which gave about 2N - 1); 0.95 (39 samples at DC) stays the stability cap
    n_max = max(2.0, float(max_delay_ms) * sr / 1000.0)
    max_a = float(np.clip((n_max - 1.0) / (n_max + 1.0), 0.0, 0.95))
    return float(rng.uniform(0.2, max(0.25, max_a)))


def allpass(y, seed, max_delay_ms, sr, amount=1.0):
    """Phase-only decorrelation of one channel. `amount` 0 leaves the signal untouched, 1 is the full all-pass."""
    x = np.asarray(y, dtype=np.float64)
    if amount <= 0.0:
        return x.copy()
    a = _coefficient(seed, max_delay_ms, sr)
    # y[n] = -a*x[n] + x[n-1] + a*y[n-1]
    wet = _rust_ops.allpass_1(x, a)
    if wet is None:
        wet = lfilter([-a, 1.0], [1.0, -a], x)
    return (1.0 - amount) * x + amount * wet


def _splitmix(state):
    """(next state, uniform in [0, 1)): SplitMix64, the generator `spatial_core::decor` draws its sections from."""
    state = (state + 0x9E3779B97F4A7C15) & _MASK
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
    z ^= z >> 31
    return state, (z >> 11) / float(1 << 53)


def cascade_sections(seed, sr, sections=8, f_lo_hz=200.0, f_hi_hz=12000.0):
    """[(a1, a2)] of the all-pass sections one channel gets: the same draw as the Rust core, so both paths match."""
    f_hi = max(min(float(f_hi_hz), 0.45 * sr), float(f_lo_hz) * 1.01)
    f_lo = max(float(f_lo_hz), 10.0)
    state = (int(seed) * 0x2545F4914F6CDD1D + 1) & _MASK
    out = []
    for _ in range(max(1, int(sections))):
        state, t = _splitmix(state)
        state, u = _splitmix(state)
        f = f_lo * (f_hi / f_lo) ** t
        r = np.exp(-np.pi * f * (0.3 + 0.5 * u) / sr)
        out.append((-2.0 * r * np.cos(2.0 * np.pi * f / sr), r * r))
    return out


def _coef(tau_s, sr):
    return 0.0 if tau_s <= 0.0 else float(np.exp(-1.0 / (tau_s * sr)))


@njit(fastmath=False)
def _duck_mix(dry, wet, amount, ratio, fa, fr, sa, gr):
    out = np.empty_like(dry)
    fast, slow, g = 0.0, 0.0, 1.0
    for i in range(len(dry)):
        a = abs(dry[i])
        fast = fa * fast + (1.0 - fa) * a if a > fast else fr * fast + (1.0 - fr) * a
        slow = sa * slow + (1.0 - sa) * a
        r = fast / (slow + 1e-9)
        target = ratio / r if r > ratio else 1.0
        g = target if target < g else gr * g + (1.0 - gr) * target
        out[i] = dry[i] + amount * g * (wet[i] - dry[i])
    return out


def cascade(y, seed, sr, amount=1.0, sections=8, f_lo_hz=200.0, f_hi_hz=12000.0, duck_ratio=4.0):
    """Ducked all-pass cascade decorrelation of one channel (Rust when built, the same arithmetic in Python)."""
    x = np.asarray(y, dtype=np.float64)
    if amount <= 0.0:
        return x.copy()
    got = _rust_ops.decorrelate(x.astype(np.float32)[:, None], sr, seed, sections=sections, f_lo=f_lo_hz,
                                f_hi=f_hi_hz, amount=amount, duck_ratio=duck_ratio)
    if got is not None:
        return np.asarray(got[:, 0], dtype=np.float64)
    wet = x.astype(np.float32).astype(np.float64)                  # the Rust path reads float32 samples
    for a1, a2 in cascade_sections(seed, sr, sections, f_lo_hz, f_hi_hz):
        wet = lfilter([a2, a1, 1.0], [1.0, a1, a2], wet)
    dry = x.astype(np.float32).astype(np.float64)
    if duck_ratio <= 0.0:
        return dry + amount * (wet - dry)
    return _duck_mix(dry, wet, float(amount), float(duck_ratio), _coef(0.0005, sr), _coef(0.015, sr),
                     _coef(0.08, sr), _coef(0.05, sr))


def problems(cfg):
    """What is wrong with a layout's `decorrelation` block (unknown method, cascade settings out of range)."""
    out = []
    if not isinstance(cfg, dict):
        return out
    method = cfg.get('method', 'allpass')
    if method not in METHODS:
        out.append(f'decorrelation.method "{method}" is not one of {", ".join(METHODS)}')
    for key, (lo, hi) in (('sections', (1, 32)), ('f_lo_hz', (20.0, 2000.0)), ('f_hi_hz', (1000.0, 20000.0)),
                          ('duck_ratio', (0.0, 20.0)), ('amount', (0.0, 1.0))):
        v = cfg.get(key)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= float(v) <= hi):
            out.append(f'decorrelation.{key}: {v} is outside {lo:g}..{hi:g}')
    if float(cfg.get('f_lo_hz', CASCADE['f_lo_hz'])) >= float(cfg.get('f_hi_hz', CASCADE['f_hi_hz'])):
        out.append('decorrelation.f_lo_hz must be below f_hi_hz')
    return out


def bus(channels, cfg, sr, names=None):
    """Decorate a dict {speaker name: array} of surround/height channels. `names` limits which ones (default: all but L/R/C)."""
    if not (cfg or {}).get('enabled'):
        return channels
    amount = float(cfg.get('amount', 0.0))
    max_delay = float(cfg.get('max_delay_ms', 0.0))
    keep = set(cfg.get('exempt') or ['L', 'R', 'FL', 'FR', 'FC', 'C'])
    use_cascade = cfg.get('method', 'allpass') == 'cascade'
    settings = {k: cfg.get(k, v) for k, v in CASCADE.items()}
    out = {}
    for i, (name, y) in enumerate(sorted(channels.items())):
        seed = 1009 + i * 7919
        if name in keep or name in set(names or []):
            out[name] = y
        elif use_cascade:
            out[name] = cascade(y, seed, sr, amount=amount, **settings)
        else:
            out[name] = allpass(y, seed=seed, max_delay_ms=max_delay, sr=sr, amount=amount)
    return out
