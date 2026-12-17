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

"""_fast.py - two inner loops of mixfx (the delay taps of ping_delay, the peak follower of every level detector) on the Rust
kernels of `musicgen_dsp_rs` (scripts/rust_engine/src/fxk.rs) when they are built, else numpy and Python.

Each returns exactly what the numpy / Python code it replaces returns (bit-identical: the same products in the same order and
dtype; tests/test_fx_fast.py holds them to it), so a render and an effect print made with or without the extension are the same
samples. MUSICGEN_NO_RUST=1 forces the Python path. The filters stay on scipy: its sosfilt is compiled already and a port
measured no faster.
"""
import os

import numpy as np

try:
    if os.environ.get('MUSICGEN_NO_RUST'):
        raise ImportError
    import musicgen_dsp_rs as _rs
    if not hasattr(_rs, 'delay_taps_f32'):
        raise ImportError
except ImportError:
    _rs = None


def backend():
    return 'rust' if _rs is not None else 'python'


def peak_rows(x):
    """`np.max(np.abs(x), axis=1)` for a 2-D signal, as an elementwise maximum across the columns: the same values (a maximum is
    exact and NaN propagates either way), without numpy's slow reduction along a two-wide axis."""
    x = np.asarray(x)
    if x.ndim != 2 or x.shape[1] == 0:
        return np.max(np.abs(x), axis=1)
    out = np.abs(x[:, 0])
    for c in range(1, x.shape[1]):
        np.maximum(out, np.abs(x[:, c]), out=out)
    return out


def delay_taps(ch, d, gains, swap_odd):
    """`wet` of mixfx.ping_delay: for k = 1.. len(gains), wet[k*d:] += gains[k-1] * ch[:n-k*d] (channels swapped on odd k when
    `swap_odd`), in float32 like the numpy loop."""
    ch = np.ascontiguousarray(ch, dtype=np.float32)
    g = np.asarray(gains, dtype=np.float32)
    if _rs is not None and ch.ndim == 2 and ch.shape[1] == 2 and d > 0:
        return _rs.delay_taps_f32(ch, int(d), g, bool(swap_odd))
    n = len(ch)
    wet = np.zeros_like(ch)
    for k in range(1, len(g) + 1):
        tap = ch[: n - k * d]
        if swap_odd and k % 2 == 1:
            tap = tap[:, ::-1]
        wet[k * d:] += g[k - 1] * tap
    return wet


def peak_follow(peaks, ca, cr):
    """`e = v + c * (e - v)` over `peaks` from e = 0, c = ca rising and cr falling; float64 out. Float32 peaks are followed in
    float32, as numpy does it (the constants are weak Python floats)."""
    pk = np.asarray(peaks)
    if pk.dtype not in (np.float32, np.float64):
        pk = pk.astype(np.float64)
    if _rs is not None:
        f = _rs.peak_follow_f32 if pk.dtype == np.float32 else _rs.peak_follow_f64
        return f(np.ascontiguousarray(pk), float(ca), float(cr))
    env = np.empty(len(pk))
    e = 0.0
    for i in range(len(pk)):
        v = pk[i]
        c = ca if v > e else cr
        e = v + c * (e - v)
        env[i] = e
    return env


def ctrl_env(mono_abs, hop, ca, cr):
    """`mixfx._ctrl_env` after its constants: the peak of every `hop` samples (zero-padded), followed, and
    `np.interp(arange(n), (arange(m) + 0.5) * hop, env)`; float64 of length n."""
    x = np.asarray(mono_abs)
    n = len(x)
    if _rs is not None and x.ndim == 1 and n and x.dtype in (np.float32, np.float64) and np.isfinite(x).all():
        f = _rs.ctrl_env_f32 if x.dtype == np.float32 else _rs.ctrl_env_f64
        return f(np.ascontiguousarray(x), int(hop), float(ca), float(cr))
    m = (n + hop - 1) // hop
    pad = np.pad(x, (0, m * hop - n))
    peaks = pad.reshape(m, hop).max(axis=1)
    env = peak_follow(peaks, ca, cr)
    return np.interp(np.arange(n), (np.arange(m) + 0.5) * hop, env)
