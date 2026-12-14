"""The mix-check kernels and the faster chem and reflection paths give the same numbers as the code they replace.

Rust against Python (the Python path by switching the extension off with `_rust_ops.HAVE_RUST = False`, which is
what `MUSICGEN_NO_RUST=1` does at import), bit for bit:

  block_peak_f32 / block_peak_f64, interp_centres_f64   dsp.envelope (abs-max over channels, block peaks, np.interp)
  masked_attacks_f64                                     mix_diagnostics._transients (attacks under a louder bed)

And two Python changes that must not move a sample or a score:

  spatial.synthesize_early_reflections   the four paths on threads against MUSICGEN_REFLECTION_THREADS=1
  affect.mode_score(chroma, profiles)    the profiles read once against read per call
"""
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops  # noqa: E402

need = lambda name: unittest.skipUnless(_rust_ops.have(name), f'musicgen_dsp_rs has no {name}')  # noqa: E731


class _PythonPath:
    """Run the block with the extension switched off, as MUSICGEN_NO_RUST=1 would."""

    def __enter__(self):
        self._was = _rust_ops.HAVE_RUST
        _rust_ops.HAVE_RUST = False

    def __exit__(self, *exc):
        _rust_ops.HAVE_RUST = self._was


def _stereo(seconds, sr=44100, seed=3):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    env = (np.sin(2 * np.pi * 1.7 * t) > 0.3).astype(float)         # notes with silences between them
    left = env * (0.4 * np.sin(2 * np.pi * 330 * t)) + 0.01 * rng.standard_normal(len(t))
    right = env * (0.3 * np.sin(2 * np.pi * 495 * t + 0.4)) + 0.01 * rng.standard_normal(len(t))
    return np.stack([left, right], 1).astype(np.float32)


class EnvelopeKernel(unittest.TestCase):
    @need('block_peak_f32')
    def test_envelope_is_identical_to_the_python_path(self):
        import dsp
        x = _stereo(3.0)
        cases = [x, x[:, 0], x[:12345], x[:110], x[:7], x.astype(np.float64)]
        for sig in cases:
            for attack, release, hold in ((50, 400, False), (2, 60, False), (5, 80, True), (8, 150, False)):
                got = dsp.envelope(sig, 44100, attack, release, hold_tail=hold)
                with _PythonPath():
                    ref = dsp.envelope(sig, 44100, attack, release, hold_tail=hold)
                self.assertEqual(got.dtype, ref.dtype)
                self.assertTrue(np.array_equal(got, ref), (len(sig), attack, release, hold))

    @need('block_peak_f32')
    def test_a_nan_reaches_the_envelope_as_it_does_in_numpy(self):
        import dsp
        x = _stereo(1.0)
        x[5000, 1] = np.nan
        got = dsp.envelope(x, 44100, 5, 80)
        with _PythonPath():
            ref = dsp.envelope(x, 44100, 5, 80)
        self.assertTrue(np.array_equal(got, ref, equal_nan=True))

    @need('interp_centres_f64')
    def test_interp_matches_numpy_on_odd_and_even_blocks(self):
        rng = np.random.default_rng(7)
        for blk in (1, 2, 3, 110, 111):
            for n in (1, 2, 5, 40):
                fp = rng.standard_normal(n)
                length = n * blk + rng.integers(0, blk + 1)
                got = _rust_ops.interp_centres(fp, blk, length)
                ref = np.interp(np.arange(length), np.arange(n) * blk + blk / 2, fp)
                self.assertTrue(np.array_equal(got, ref), (blk, n, length))


class TransientKernel(unittest.TestCase):
    @need('masked_attacks_f64')
    def test_transient_row_is_identical_to_the_python_path(self):
        import mix_diagnostics as md
        stems = {'lead': _stereo(4.0, seed=1), 'pad': 1.6 * _stereo(4.0, seed=2), 'bed': _stereo(4.0, seed=4)}
        roles = {'lead': 'melody', 'pad': 'pad', 'bed': 'chord'}
        got = md._transients(stems, roles, 44100, {})
        with _PythonPath():
            ref = md._transients(stems, roles, 44100, {})
        self.assertTrue(got)
        self.assertEqual(got, ref)

    @need('masked_attacks_f64')
    def test_count_at_the_edges(self):
        rng = np.random.default_rng(11)
        lead, bed = rng.random(500), 1.4 * rng.random(480)
        attacks = np.array([0, 3, 250, 479, 480, 499], dtype=np.int64)
        for win in (0, 1, 5, 40):
            ref = 0
            for a in attacks:
                lo, hi = max(0, a - win), min(len(bed), a + win)
                if hi > lo and bed[lo:hi].max() > lead[a] * 1.4:
                    ref += 1
            self.assertEqual(_rust_ops.masked_attacks(lead, bed, attacks, win), ref, win)


class ReflectionThreads(unittest.TestCase):
    def test_threaded_paths_are_the_same_samples(self):
        import spatial
        x = _stereo(2.0)[:, 0].copy()
        full = dict(spatial.ACOUSTIC_SPACES['outdoor_open'])
        for az, dist, el in ((30.0, 3.0, 0.0), (-120.0, 8.0, 10.0)):
            with mock.patch.dict(os.environ, {'MUSICGEN_REFLECTION_THREADS': '4'}):
                got = spatial.synthesize_early_reflections(x, az, dist, full, elevation_deg=el)
            with mock.patch.dict(os.environ, {'MUSICGEN_REFLECTION_THREADS': '1'}):
                ref = spatial.synthesize_early_reflections(x, az, dist, full, elevation_deg=el)
            for g, r in zip(got, ref):
                self.assertEqual(g.dtype, r.dtype)
                self.assertTrue(np.array_equal(g, r), (az, dist))


class ModeProfilesOnce(unittest.TestCase):
    def test_passing_the_profiles_gives_the_same_score(self):
        import affect
        rng = np.random.default_rng(5)
        profiles = affect._profiles()
        for _ in range(20):
            c = rng.random(12)
            self.assertEqual(affect.mode_score(c, profiles), affect.mode_score(c))
        self.assertEqual(affect.mode_score(np.zeros(12), profiles), 0.0)


if __name__ == '__main__':
    unittest.main()
