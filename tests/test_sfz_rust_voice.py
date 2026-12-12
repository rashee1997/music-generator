"""The Rust SFZ voice (musicgen_dsp_rs.sfz_voice_f32) against the numpy voice in sfz_py.

Without a filter the two must be bit-identical; with a region filter or the sub-fundamental high-pass the Rust voice
runs the biquad's difference equation where numpy multiplies by its response in a padded FFT, so they agree to far
below audibility rather than to the bit.
"""
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import sfz_py  # noqa: E402


def _patch(dirpath, opcodes):
    import soundfile as sf
    sr = 44100
    t = np.arange(int(0.6 * sr)) / sr
    rng = np.random.default_rng(3)
    x = (0.4 * np.sin(2 * np.pi * 220 * t) * np.exp(-3 * t) + 0.05 * rng.standard_normal(len(t))).astype(np.float32)
    sf.write(os.path.join(dirpath, 'a.wav'), np.stack([x, 0.8 * x], 1), sr)
    path = os.path.join(dirpath, 'p.sfz')
    with open(path, 'w') as f:
        f.write(f'<region> sample=a.wav lokey=40 hikey=90 pitch_keycenter=57 {opcodes}\n')
    return sfz_py.parse_patch(path).regions[0]


@unittest.skipIf(sfz_py._RS is None, 'musicgen_dsp_rs has no sfz_voice_f32 (rebuild the Rust engine)')
class RustVoice(unittest.TestCase):
    def _both(self, reg, opts, **kw):
        curve = lambda t: np.full(np.shape(t), 0.7)  # noqa: E731
        a, _ = sfz_py._render_voice(reg, 64, 96, 0.5, 1.4, 44100, curve, opts=dict(opts, python_voice=True), **kw)
        b, _ = sfz_py._render_voice(reg, 64, 96, 0.5, 1.4, 44100, curve, opts=opts, **kw)
        self.assertEqual(a.shape, b.shape)
        self.assertEqual(b.dtype, np.float32)
        return a, b

    def test_unfiltered_voice_is_bit_identical(self):
        with tempfile.TemporaryDirectory() as d:
            for ops in ('ampeg_attack=0.02 ampeg_release=0.3', 'loop_mode=loop_continuous loop_start=2000 loop_end=9000',
                        'ampeg_release=2.0', 'direction=reverse'):
                reg = _patch(d, ops)
                sfz_py._SAMPLE_CACHE.clear()
                for kw in ({}, {'glide_cents': -20.0, 'glide_s': 0.04}, {'bend_cents': 35.0}):
                    a, b = self._both(reg, dict(sfz_py.PLAY_DEFAULTS), **kw)
                    self.assertTrue(np.array_equal(a, b), f'{ops} {kw}')

    def test_filtered_voice_matches_far_below_audibility(self):
        with tempfile.TemporaryDirectory() as d:
            reg = _patch(d, 'cutoff=1500 resonance=3 fil_type=lpf_2p ampeg_release=0.5')
            a, b = self._both(reg, dict(sfz_py.PLAY_DEFAULTS, sub_hp=0.5))
            err = np.max(np.abs(a - b)) / np.max(np.abs(a))
            self.assertLess(20 * np.log10(err + 1e-30), -100.0)


if __name__ == '__main__':
    unittest.main()
