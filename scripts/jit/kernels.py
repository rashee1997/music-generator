# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
"""The kernels. Public functions return None when the compiler is absent: the caller keeps its original code as the
fallback. The `_k_*` functions are the compiled bodies; each is also the plain-Python specification of what it does."""
import math

import numpy as np

from . import available, njit

SH_MAX_ORDER = 32


# ---- real spherical harmonics, N3D-ACN: what spatial_hrtf.sph.sh_matrix(.., 'real') computes ------------------------
@njit
def _k_sh_real(N, azi, zen, out):
    P = np.zeros((N + 1, N + 1))
    for q in range(azi.shape[0]):
        x = math.cos(zen[q])
        s = abs(math.sin(zen[q]))
        P[0, 0] = math.sqrt(1.0 / (4.0 * math.pi))
        for m in range(1, N + 1):
            P[m, m] = math.sqrt((2.0 * m + 1.0) / (2.0 * m)) * s * P[m - 1, m - 1]
        for m in range(N):
            P[m + 1, m] = math.sqrt(2.0 * m + 3.0) * x * P[m, m]
        for m in range(N + 1):
            for n in range(m + 2, N + 1):
                a = math.sqrt((4.0 * n * n - 1.0) / (n * n - m * m))
                b = math.sqrt(((n - 1.0) * (n - 1.0) - m * m) / (4.0 * (n - 1.0) * (n - 1.0) - 1.0))
                P[n, m] = a * (x * P[n - 1, m] - b * P[n - 2, m])
        for n in range(N + 1):
            base = n * n + n
            out[q, base] = P[n, 0]
            for m in range(1, n + 1):
                c = math.sqrt(2.0) * P[n, m]
                out[q, base + m] = c * math.cos(m * azi[q])
                out[q, base - m] = c * math.sin(m * azi[q])


def sh_real(N, azi, zen):
    """(Q, (N+1)^2) float64 or None."""
    if not available() or not 0 <= int(N) <= SH_MAX_ORDER:
        return None
    azi = np.ascontiguousarray(np.atleast_1d(azi), np.float64)
    zen = np.ascontiguousarray(np.atleast_1d(zen), np.float64)
    out = np.empty((len(azi), (int(N) + 1) ** 2))
    _k_sh_real(int(N), azi, zen, out)
    return out


# ---- HOA encode: signal x per-sample gains interpolated linearly between control points ---------------------------
@njit
def _k_lerp_encode(s, g, hop, start, out):
    m, K = g.shape
    for t in range(s.shape[0]):
        at = (start + t) / hop
        i = int(at)
        if i > m - 2:
            i = m - 2
        fr = at - i
        if fr < 0.0:
            fr = 0.0
        elif fr > 1.0:
            fr = 1.0
        f = np.float32(fr)
        one = np.float32(1.0) - f
        st = s[t]
        for k in range(K):
            out[t, k] = st * (g[i, k] * one + g[i + 1, k] * f)


def lerp_encode(s, g, hop, start=0):
    """(len(s), K) float32 = s[:, None] * lerp(g, at=(start+t)/hop), float32 arithmetic exactly as hoa.encode wrote it."""
    if not available() or g.ndim != 2 or len(g) < 2:
        return None
    s = np.ascontiguousarray(s, np.float32)
    g = np.ascontiguousarray(g, np.float32)
    out = np.empty((len(s), g.shape[1]), np.float32)
    _k_lerp_encode(s, g, float(hop), int(start), out)
    return out


# ---- overlap-add of frame rows at start offsets (STFT placement) ---------------------------------------------------
@njit
def _k_ola_rows(rows, starts, out):
    L = rows.shape[1]
    n = out.shape[0]
    for f in range(rows.shape[0]):
        a = starts[f]
        for j in range(L):
            if 0 <= a + j < n:
                out[a + j] += rows[f, j]


@njit
def _k_ola_vec(w, starts, out):
    n = out.shape[0]
    for f in range(starts.shape[0]):
        a = starts[f]
        for j in range(w.shape[0]):
            if 0 <= a + j < n:
                out[a + j] += w[j]


def ola_rows(rows, starts, out):
    """out[starts[f] + j] += rows[f, j], in place; `out` may be a strided column. True when done."""
    if not available() or out.ndim != 1 or rows.dtype != np.float64 or out.dtype != np.float64:
        return False
    _k_ola_rows(np.ascontiguousarray(rows), np.ascontiguousarray(starts, np.int64), out)
    return True


def ola_vec(w, starts, out):
    if not available() or out.ndim != 1 or out.dtype != np.float64:
        return False
    _k_ola_vec(np.ascontiguousarray(w, np.float64), np.ascontiguousarray(starts, np.int64), out)
    return True


# ---- pseudo-intensity: windowed W*X, W*Y, W*Z ------------------------------------------------------------------------
@njit
def _k_intensity(W, X, Y, Z, win, out):
    wl = win.shape[0]
    for i in range(W.shape[0] - wl):
        a = 0.0
        b = 0.0
        c = 0.0
        for j in range(wl):
            w = win[j] * W[i + j]
            a += w * X[i + j]
            b += w * Y[i + j]
            c += w * Z[i + j]
        out[i + wl // 2, 0] = a
        out[i + wl // 2, 1] = b
        out[i + wl // 2, 2] = c


def intensity(W, X, Y, Z, win):
    if not available():
        return None
    a = [np.ascontiguousarray(v, np.float64) for v in (W, X, Y, Z, win)]
    out = np.zeros((len(a[0]), 3))
    _k_intensity(*a, out)
    return out


# ---- fractional-octave smoothing (hamming-weighted mean over [idx / f, idx * f)) ---------------------------------
@njit
def _k_frac_octave(a, f, weighted, out):
    n = a.shape[0]
    for idx in range(n):
        lo = int(math.floor(idx / f))
        hi = int(math.ceil(idx * f))
        if hi < 1:
            hi = 1
        if hi > n:
            hi = n
        M = hi - lo
        num = 0.0
        den = 0.0
        for j in range(M):
            if weighted:
                w = 1.0 if M == 1 else 0.54 - 0.46 * math.cos(2.0 * math.pi * j / (M - 1))
            else:
                w = 1.0
            num += w * a[lo + j]
            den += w
        out[idx] = num / den


def frac_octave(a, smoothing_n, weighted=True):
    if not available():
        return None
    a = np.ascontiguousarray(a, np.float64)
    out = np.zeros_like(a)
    _k_frac_octave(a, 2.0 ** (1.0 / (2.0 * smoothing_n)), bool(weighted), out)
    return out


# ---- gate: frames that hold resolved partials (peaks over a local median floor) --------------------------------------
@njit
def _k_tonal(mag, floor_bins, prom, min_frac, res):
    nb, nf = mag.shape
    h = floor_bins // 2
    col = np.empty(nb)
    buf = np.empty(floor_bins)
    for f in range(nf):
        tot = 0.0
        for i in range(nb):
            col[i] = mag[i, f]
            tot += col[i] * col[i]
        tot += 1e-30
        te = 0.0
        for i in range(1, nb - 1):
            v = col[i]
            if v > col[i - 1] and v > col[i + 1]:
                for j in range(floor_bins):
                    k = i - h + j
                    buf[j] = col[0 if k < 0 else (nb - 1 if k >= nb else k)]
                buf.sort()
                if v >= buf[h] * prom:
                    te += v * v
        res[f] = (te / tot) >= min_frac


def tonal_frames(mag, floor_bins, prom, min_frac):
    """bool per frame for a (bins, frames) magnitude array, or None. The floor is a median taken only at local maxima."""
    if not available() or floor_bins % 2 == 0:
        return None
    res = np.zeros(mag.shape[1], np.bool_)
    _k_tonal(np.asarray(mag, np.float64), int(floor_bins), float(prom), float(min_frac), res)
    return res


def warm():
    """Compile every kernel on tiny input (fills the disk cache)."""
    if not available():
        return False
    r = np.random.default_rng(0)
    sh_real(2, [0.1], [1.0])
    lerp_encode(np.ones(8, np.float32), np.ones((3, 4), np.float32), 4)
    ola_rows(np.ones((2, 4)), np.array([0, 2]), np.zeros(8))
    ola_vec(np.ones(4), np.array([0, 2]), np.zeros(8))
    intensity(*[r.standard_normal(16) for _ in range(4)], np.ones(5))
    frac_octave(r.standard_normal(32) ** 2, 3)
    tonal_frames(np.abs(r.standard_normal((64, 3))), 7, 2.0, 0.4)
    return True
