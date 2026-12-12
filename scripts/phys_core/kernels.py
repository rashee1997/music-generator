# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""kernels.py - the loops of ambience and effects, in Rust when it is built, in numpy when it is not.

Each function has one Python reference implementation (the definition) and, when `musicgen_dsp_rs` is importable and
MUSICGEN_PROC_RUST is not "0", a Rust kernel (`rust_engine/src/procedural.rs`) that runs the same arithmetic. Nothing
here chooses a parameter: mode tables, event times, delays and coefficients come from the caller.

    sos_cascade      scipy sosfilt per channel, subnormal state flushed (the decorrelator)
    schroeder_ap     a Schroeder allpass of lag m (FDN diffusers)
    fdn8             the 8-line Hadamard FDN core of texture.fdn
    modal_events     many short contacts, each a pulse into its own modes, peak-scaled per event
    bubble_events    Minnaert bubbles (van den Doel 2005)
    tv_resonator     a two-pole resonator whose centre and bandwidth move every sample
"""
import math
import os

import numpy as np
from scipy import signal

try:
    import musicgen_dsp_rs as _rs
    if os.environ.get('MUSICGEN_PROC_RUST', '1') == '0' or not hasattr(_rs, 'modal_events_f64'):
        _rs = None
except ImportError:
    _rs = None


def backend():
    return 'rust' if _rs is not None else 'numpy'


def _c(x, dtype=np.float64):
    return np.ascontiguousarray(x, dtype=dtype)


# ------------------------------------------------------------------------------------------------ filters
def sos_cascade(x, sos_per_channel):
    """(n, channels): x filtered by each channel's sos table (k, 6)."""
    x = np.asarray(x, np.float64)
    if _rs is not None and len(x):
        k = {len(s) for s in sos_per_channel}
        if len(k) == 1:
            return _rs.sos_cascade_f64(_c(x), _c(np.concatenate(sos_per_channel)), len(sos_per_channel))
    return np.stack([signal.sosfilt(np.asarray(s, np.float64), x) for s in sos_per_channel], axis=1)


def schroeder_ap(x, m, g):
    """x (n, c): lfilter([-g, 0.., 1], [1, 0.., -g]) along axis 0, lag m."""
    x = np.asarray(x, np.float64)
    if _rs is not None and x.ndim == 2:
        return _rs.schroeder_ap_f64(_c(x), int(m), float(g))
    b = np.zeros(m + 1)
    b[0], b[-1] = -g, 1.0
    a = np.zeros(m + 1)
    a[0], a[-1] = 1.0, -g
    return signal.lfilter(b, a, x, axis=0)


def fdn8(x, delays, g, p, b_in, c_out, h):
    """Wet (n, 2) of the 8-line FDN core: per-line loss filter g (1 - p) / (1 - p z^-1), Hadamard feedback."""
    x = np.asarray(x, np.float64)
    if _rs is not None:
        return _rs.fdn8_f64(_c(x), [int(d) for d in delays], [float(v) for v in g], [float(v) for v in p],
                            _c(b_in), _c(c_out), _c(h))
    n, N, B = len(x), 8, min(delays)
    lines = [np.zeros(n + m + B) for m in delays]
    zi = np.zeros(N)
    y = np.zeros((n, 2))
    for t0 in range(0, n, B):
        L = min(B, n - t0)
        o = np.empty((N, L))
        for i in range(N):
            o[i], zf = signal.lfilter([g[i] * (1.0 - p[i])], [1.0, -p[i]], lines[i][t0:t0 + L], zi=[zi[i]])
            zi[i] = zf[0]
        y[t0:t0 + L] = o.T @ c_out
        w = h @ o + b_in @ x[t0:t0 + L].T
        for i in range(N):
            lines[i][t0 + delays[i]:t0 + delays[i] + L] += w[i]
    return y


def tv_resonator(x, f_hz, bw_hz, sr):
    """Two-pole resonator, centre f_hz[i] and bandwidth bw_hz[i] per sample, unity gain at the centre."""
    x = np.asarray(x, np.float64)
    n = len(x)
    f = np.broadcast_to(np.asarray(f_hz, np.float64), (n,))
    bw = np.broadcast_to(np.asarray(bw_hz, np.float64), (n,))
    if _rs is not None:
        return _rs.tv_resonator_f64(_c(x), _c(f), _c(bw), float(sr))
    y = np.zeros(n)
    y1 = y2 = 0.0
    for i in range(n):
        fi = min(max(f[i], 1.0), 0.49 * sr)
        r = math.exp(-math.pi * max(bw[i], 0.1) / sr)
        w = 2 * math.pi * fi / sr
        b0 = (1 - r) * math.sqrt(1 - 2 * r * math.cos(2 * w) + r * r)
        yi = b0 * x[i] + 2 * r * math.cos(w) * y1 - r * r * y2
        y2, y1 = y1, yi
        y[i] = yi
    return y


# ------------------------------------------------------------------------------------------------ event banks
def _modal_event_py(tau, length, sr, modes):
    tau = max(float(tau), 1e-6)
    pn = min(max(2, int(round(tau * 6.0 * sr))), max(2, length))
    t = np.arange(pn) / sr
    pulse = (t / tau) * np.exp(1.0 - t / tau)
    pulse /= max(pulse.sum(), 1e-12)
    exc = np.zeros(length)
    exc[:min(pn, length)] = pulse[:length]
    y = np.zeros(length)
    for f, d, gain in modes:
        if not (0 < f < sr / 2 - 100) or gain == 0:
            continue
        rad = math.exp(-d / sr)
        th = 2 * math.pi * f / sr
        y += gain * signal.lfilter([0.0, rad * math.sin(th)], [1.0, -2 * rad * math.cos(th), rad * rad], exc)
    peak = float(np.abs(y).max())
    return y / peak if peak > 1e-12 else np.zeros(length)


def modal_events(n, sr, start, amp, tau, length, modes_per_event):
    """n-sample sum of events. modes_per_event: one (k, 3) array [f_hz, decay_per_s, gain] per event."""
    start = np.asarray(start, np.int64)
    if not len(start):
        return np.zeros(int(n))
    counts = np.array([len(m) for m in modes_per_event], np.int64)
    if _rs is not None:
        ms = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
        table = np.concatenate([np.asarray(m, np.float64).reshape(-1, 3) for m in modes_per_event])
        return _rs.modal_events_f64(int(n), float(sr), _c(start, np.int64), _c(amp), _c(tau),
                                    _c(length, np.int64), _c(ms, np.int64), _c(table))
    out = np.zeros(int(n))
    for s, a, t, L, m in zip(start, amp, tau, length, modes_per_event):
        if s < 0 or s >= n:
            continue
        y = _modal_event_py(t, int(max(1, L)), sr, m)
        seg = y[:n - s]
        out[s:s + len(seg)] += a * seg
    return out


def modal_events_table(n, sr, start, amp, tau, length, counts, table):
    """modal_events with the modes already stacked: `table` (sum(counts), 3), event k owning `counts[k]` rows."""
    counts = np.asarray(counts, np.int64)
    if _rs is not None:
        ms = np.concatenate([[0], np.cumsum(counts)]).astype(np.int64)
        return _rs.modal_events_f64(int(n), float(sr), _c(start, np.int64), _c(amp), _c(tau), _c(length, np.int64),
                                    _c(ms, np.int64), _c(np.asarray(table, np.float64).reshape(-1, 3)))
    offs = np.concatenate([[0], np.cumsum(counts)])
    return modal_events(n, sr, start, amp, tau, length, [table[offs[k]:offs[k + 1]] for k in range(len(counts))])


def bubble_events(n, sr, start, amp, f0, damping, rise, length):
    """n-sample sum of Minnaert bubbles: amp exp(-d t) sin(2 pi f0 (t + rise d t^2 / 2)), 0.5 ms onset ramp."""
    start = np.asarray(start, np.int64)
    if _rs is not None:
        return _rs.bubble_events_f64(int(n), float(sr), _c(start, np.int64), _c(amp), _c(f0), _c(damping), _c(rise),
                                     _c(length, np.int64))
    out = np.zeros(int(n))
    ramp = max(1, int(0.0005 * sr))
    for s, a, f, d, r, L in zip(start, amp, f0, damping, rise, length):
        if s < 0 or s >= n:
            continue
        m = min(int(max(1, L)), n - s)
        t = np.arange(m) / sr
        y = a * np.exp(-d * t) * np.sin(2 * np.pi * min(f, 0.45 * sr) * (t + 0.5 * r * d * t * t))
        j = np.arange(min(ramp, m))
        y[:len(j)] *= 0.5 - 0.5 * np.cos(np.pi * j / ramp)
        out[s:s + m] += y
    return out
