"""Every compiled kernel (scripts/jit) against the code it replaces. Skipped without Numba."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import jit  # noqa: E402
from jit import kernels as K  # noqa: E402

pytestmark = pytest.mark.skipif(not jit.available(), reason='numba not installed')
R = np.random.default_rng(7)


@pytest.mark.parametrize('N', [1, 3, 5, 7])
def test_sh_real_matches_scipy_path(N):
    from spatial_hrtf import sph
    azi = R.uniform(-np.pi, np.pi, 500)
    zen = np.concatenate([R.uniform(0, np.pi, 496), [0.0, np.pi, 1e-9, np.pi - 1e-9]])
    ref = np.zeros((len(azi), (N + 1) ** 2))
    jit_off = sph._JIT
    sph._JIT = False
    try:
        ref = sph.sh_matrix(N, azi, zen, 'real')
    finally:
        sph._JIT = jit_off
    got = K.sh_real(N, azi, zen)
    assert np.allclose(got, ref, atol=1e-11, rtol=1e-10)


def test_lerp_encode_is_bit_exact():
    hop = 64
    n, Kc = 5000, 36
    s = R.standard_normal(n).astype(np.float32)
    g = R.standard_normal((n // hop + 3, Kc)).astype(np.float32)
    for a in (0, 1000, 4096):
        at = np.arange(a, a + n) / hop
        i = np.minimum(at.astype(np.int64), len(g) - 2)
        fr = np.clip(at - i, 0.0, 1.0).astype(np.float32)[:, None]
        ref = s[:, None] * (g[i] * (1.0 - fr) + g[i + 1] * fr)
        assert np.array_equal(K.lerp_encode(s, g, hop, a), ref)


def test_ola_matches_slicing():
    rows = R.standard_normal((20, 64))
    starts = np.arange(20) * 17
    ref = np.zeros((20 * 17 + 64, 2))
    for i0, row in zip(starts, rows):
        ref[i0:i0 + 64, 1] += row
    got = np.zeros_like(ref)
    assert K.ola_rows(rows, starts, got[:, 1])
    assert np.array_equal(got, ref)
    w = np.hanning(64)
    ref = np.zeros(len(ref))
    for i0 in starts:
        ref[i0:i0 + 64] += w
    got = np.zeros(len(ref))
    assert K.ola_vec(w, starts, got)
    assert np.array_equal(got, ref)


def test_intensity_matches_original_loop():
    n, wl = 600, 41
    W, X, Y, Z = (R.standard_normal(n) for _ in range(4))
    win = np.hanning(wl)
    ref = np.zeros((n, 3))
    for i in range(n - wl):
        ref[i + wl // 2] = [np.sum(win * W[i:i + wl] * V[i:i + wl]) for V in (X, Y, Z)]
    assert np.allclose(K.intensity(W, X, Y, Z, win), ref, atol=1e-12, rtol=1e-11)


@pytest.mark.parametrize('weighted', [True, False])
def test_frac_octave_matches_original(weighted):
    from spatial_hrtf import process
    a = R.standard_normal(700) ** 2
    ref = process._frac_octave_smoothing_py(a, 3, weighted)
    assert np.allclose(K.frac_octave(a, 3, weighted), ref, atol=1e-12, rtol=1e-11)


def test_tonal_frames_matches_median_filter():
    from scipy import ndimage
    mag = 1.0 + 0.2 * R.random((513, 40))                       # flat noise floor: no partial stands out
    mag[60::40, :20] += 40.0                                    # the first 20 frames hold clear partials
    floor_bins, prom, frac = 51, 10 ** (9.0 / 20.0), 0.4
    pk = np.zeros(mag.shape, bool)
    pk[1:-1] = (mag[1:-1] > mag[:-2]) & (mag[1:-1] > mag[2:])
    fl = ndimage.median_filter(mag, size=(floor_bins, 1), mode='nearest')
    pk &= mag >= fl * prom
    ref = (np.sum(np.where(pk, mag ** 2, 0.0), axis=0) / (np.sum(mag ** 2, axis=0) + 1e-30)) >= frac
    got = K.tonal_frames(mag, floor_bins, prom, frac)
    assert ref.any() and not ref.all()
    assert np.array_equal(got, ref)
