"""The Rust block energies behind `loudness.Blocks` against the Python path, and the lead-to-programme row.

The Rust kernel (`rust_engine/src/loudness.rs`) does only the arithmetic: K-weighting with the same filter stages,
weighted power and the 400 ms block means. Gating, short-term loudness and loudness range stay in Python, so a
match on the block energies is a match on every number the meter reports."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import loudness  # noqa: E402
from spatial_hrtf import _rust_ops  # noqa: E402

SR = 48000


def _programme(seconds, channels, seed):
    """Noise with a loud and a quiet half, so both gates and the loudness range have something to do."""
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((int(seconds * SR), channels)) * 0.1
    x[len(x) // 2:] *= 0.05
    return x


@unittest.skipUnless(_rust_ops.have('loudness_blocks'), 'the Rust extension is not built')
class RustBlockEnergies(unittest.TestCase):
    def _both(self, x, w):
        n_block, hop = int(round(loudness.BLOCK_S * SR)), int(round(loudness.BLOCK_S * (1 - loudness.OVERLAP) * SR))
        return (loudness._rust_blocks(x, SR, w, n_block, hop), loudness.block_energies(x, SR, w, n_block, hop))

    def test_block_energies_match(self):
        for ch, w in ((1, [1.0]), (2, [1.0, 1.0]), (6, [1.0, 1.0, 1.0, 0.0, 1.41, 1.41])):
            rs, py = self._both(_programme(12, ch, ch), np.asarray(w))
            self.assertEqual(rs.shape, py.shape)
            self.assertLess(float(np.max(np.abs(rs - py) / np.maximum(py, 1e-30))), 1e-10, f'{ch} channels')

    def test_meter_numbers_match(self):
        x = _programme(20, 2, 7)
        rs = loudness.Blocks(x, SR)
        old = _rust_ops.HAVE_RUST
        try:
            _rust_ops.HAVE_RUST = False
            py = loudness.Blocks(x, SR)
        finally:
            _rust_ops.HAVE_RUST = old
        self.assertAlmostEqual(rs.integrated(), py.integrated(), places=9)
        self.assertAlmostEqual(rs.lra(), py.lra(), places=9)
        np.testing.assert_allclose(rs.short_term(), py.short_term(), atol=1e-9)

    def test_one_block_input_matches(self):
        rs, py = self._both(_programme(0.4, 2, 3), np.ones(2))
        np.testing.assert_allclose(rs, py, rtol=1e-10)

    def test_bad_input_falls_back(self):
        self.assertIsNone(_rust_ops.loudness_blocks(np.zeros((10, 2)), np.zeros((1, 3)), np.ones((1, 3)),
                                                    np.ones(1), np.ones(3), 4, 2))


class NoRustSwitch(unittest.TestCase):
    def test_no_rust_env_gives_the_same_loudness(self):
        code = ('import sys, numpy as np; sys.path.insert(0, %r); import loudness; '
                'x = np.random.default_rng(5).standard_normal((48000 * 6, 2)) * 0.1; '
                'print(repr(loudness.integrated(x, 48000)))' % str(SCRIPTS))
        got = []
        for off in (False, True):
            env = {k: v for k, v in os.environ.items() if k != 'MUSICGEN_NO_RUST'}
            if off:
                env['MUSICGEN_NO_RUST'] = '1'
            got.append(float(subprocess.check_output([sys.executable, '-c', code], env=env, text=True).strip()))
        self.assertAlmostEqual(got[0], got[1], places=9)


class AnchorRatio(unittest.TestCase):
    def test_ratio_is_programme_minus_anchor(self):
        lead = _programme(10, 2, 1)
        self.assertAlmostEqual(loudness.anchor_ratio(lead, lead, SR), 0.0, places=9)
        bed = lead * 10 ** (12 / 20)                     # the bed alone plays 12 dB above the lead
        self.assertGreater(loudness.anchor_ratio(lead + bed, lead, SR), 10.0)

    def test_silent_anchor_is_none(self):
        self.assertIsNone(loudness.anchor_ratio(_programme(5, 2, 1), np.zeros((5 * SR, 2)), SR))

    def test_gate_row(self):
        import mixer
        import quality_gate as qg
        score = {'tracks': [{'name': 'lead', 'role': 'melody'}, {'name': 'pad', 'role': 'pad'}]}
        lead = _programme(10, 2, 2)
        old = mixer.STATE.get('processed')
        mixer.STATE['processed'] = None
        try:
            quiet = qg.anchor_ratio_rows(score, {'lead': lead, 'pad': lead * 0.5}, sr=SR)
            loud = qg.anchor_ratio_rows(score, {'lead': lead, 'pad': lead * 10.0}, sr=SR)
            none = qg.anchor_ratio_rows({'tracks': [{'name': 'pad', 'role': 'pad'}]}, {'pad': lead}, sr=SR)
        finally:
            mixer.STATE['processed'] = old
        self.assertEqual([r[0] for r in quiet], ['PASS'])
        self.assertEqual([r[0] for r in loud], ['WARN'])
        self.assertEqual([r[0] for r in none], ['INFO'])
        self.assertTrue(all(r[1] == 'loud.anchor_ratio' for r in quiet + loud + none))


if __name__ == '__main__':
    unittest.main()
