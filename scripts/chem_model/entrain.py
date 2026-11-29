# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""chem_model.entrain - a bank of damped Hopf resonators on the onset edge: a time-resolved pulse, tempo and lock.

The one `pulse` scalar of features.py (the peak of an onset train's autocorrelation) says whether a piece has a pulse; it
cannot say when it is found, when it is lost, or at what tempo. This bank does, from the 56 Hz Weber onset edge the ear model
already reduces (ear_model/summary.py):

    dz_k/dt = z_k (alpha + i w_k - |z_k|^2) + gain * s(t)          w_k = 2 pi f_k, f_k log-spaced 0.5-8 Hz

stepped exactly (`z <- z e^{(alpha + i w) dt} + dt (gain s - z |z|^2)`), so it is stable at any rate. `alpha < 0` damps it:
a pulse that stops fades (at alpha = -0.2 the amplitude halves in about 3.5 s). This is the structure of Large, Herrera &
Velasco (2015) and NOT their network: there is no coupling between oscillators and alpha is not the critical value 0.
chem/model.json `entrain` carries every number and says so.

Tempo is not the strongest oscillator. A click train at 2 Hz excites 2, 4, 6 and 8 Hz, and 8 Hz is the end of the bank (the
prototype for this module picked it). The salience of a candidate f in the pulse range (<= `pulse_hi_hz`) is the harmonic sum
sum_h a(h f) / h over the first `harmonics` multiples, a(.) the amplitude read at that frequency from the bank; the tempo is the
candidate with the largest salience. `lock` is how peaked the salience is (1 - median/max), 0 when the strongest oscillator is
under `amp_floor`: a flat pad, which has no onsets, has lock 0 and no tempo, never a lock that merely looks like one.
"""
import numpy as np


def _freqs(cfg):
    e = cfg['entrain']
    return np.geomspace(float(e['f_lo_hz']), float(e['f_hi_hz']), int(e['n_osc']))


def bank(edge, rate_hz, cfg):
    """|z| of every oscillator per input sample: (len(edge), n_osc)."""
    e = cfg['entrain']
    f = _freqs(cfg)
    dt = 1.0 / float(rate_hz)
    step = np.exp((float(e['alpha']) + 1j * 2.0 * np.pi * f) * dt)
    gain = float(e['gain'])
    z = np.zeros(len(f), dtype=complex)
    out = np.empty((len(edge), len(f)))
    for i, s in enumerate(np.asarray(edge, dtype=float)):
        z = z * step + dt * (gain * s - z * np.abs(z) ** 2)
        out[i] = np.abs(z)
    return out


def analyse(edge, rate_hz, grid_s, n, cfg):
    """The bank read on the pool grid (`grid_s`, n frames): tempo_hz (NaN where there is no pulse), lock 0..1, amplitude.

    `edge` is the 56 Hz onset edge; each grid frame takes the mean amplitude over the samples that fall in it, so a fast
    input is low-passed before the 4 Hz pools see it (a 0.25 s impulse straight into the pools diverges by 0.12 between
    4 Hz and finer stepping, measured)."""
    e = cfg['entrain']
    f = _freqs(cfg)
    edge = np.asarray(edge, dtype=float)
    if len(edge) < 4:
        return None
    amp = bank(edge, rate_hz, cfg)
    per = max(1, int(round(float(grid_s) * float(rate_hz))))
    m = min(n, len(amp) // per)
    A = np.zeros((n, len(f)))
    if m:
        A[:m] = amp[:m * per].reshape(m, per, len(f)).mean(axis=1)
    cand = np.where(f <= float(e['pulse_hi_hz']) + 1e-9)[0]
    H = int(e['harmonics'])
    lf = np.log(f)
    sal = np.zeros((n, len(cand)))
    for j, k in enumerate(cand):
        for h in range(1, H + 1):
            fh = f[k] * h
            if fh > f[-1] * 1.0001:
                break
            idx = np.interp(np.log(fh), lf, np.arange(len(f)))
            lo = int(np.floor(idx))
            hi = min(lo + 1, len(f) - 1)
            w = idx - lo
            sal[:, j] += ((1.0 - w) * A[:, lo] + w * A[:, hi]) / h
    peak = sal.max(axis=1)
    best = sal.argmax(axis=1)
    tempo = np.where(A.max(axis=1) >= float(e['amp_floor']), f[cand][best], np.nan)
    with np.errstate(invalid='ignore', divide='ignore'):
        lock = np.where(peak > 1e-12, 1.0 - np.median(sal, axis=1) / np.maximum(peak, 1e-12), 0.0)
    lock = np.where(A.max(axis=1) >= float(e['amp_floor']), lock, 0.0)
    return dict(tempo_hz=tempo, lock=np.clip(lock, 0.0, 1.0), amp=A.max(axis=1), freqs=f, step_s=float(grid_s))


def pulse_loss(res, cfg, min_s=0.0):
    """[(start_s, end_s)] where a pulse that had been found is gone: amplitude under `amp_floor` after it was over it."""
    if res is None:
        return []
    floor = float(cfg['entrain']['amp_floor'])
    on = res['amp'] >= floor
    out, found, start = [], False, None
    for i, v in enumerate(list(on) + [True]):
        if v:
            if start is not None and found and (i - start) * res['step_s'] >= min_s:
                out.append((start * res['step_s'], i * res['step_s']))
            start = None
            found = True
        elif start is None and found:
            start = i
    return out
