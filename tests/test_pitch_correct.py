# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pitch correction: strength 0 is a no-op, a wrong note moves toward the scale, bad params are refused."""
import os, sys, unittest
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import fx_engine
from fx_engine.pitchfx import _nearest_cents, SCALES
SR = 22050

def sine(freq, secs, amp=0.4):
    t = np.arange(int(secs * SR)) / SR
    return np.repeat((amp * np.sin(2 * np.pi * freq * t))[:, None], 2, axis=1).astype(np.float32)

def freq(seg):
    s = seg[:, 0]
    up = np.flatnonzero((s[:-1] < 0) & (s[1:] >= 0))
    return 0.0 if len(up) < 2 else (len(up) - 1) * SR / float(up[-1] - up[0])

class PitchCorrect(unittest.TestCase):
    def test_nearest_cents(self):
        self.assertAlmostEqual(_nearest_cents(60.0, 0, SCALES['major']), 0.0, places=1)
        self.assertAlmostEqual(_nearest_cents(60.5, 0, SCALES['major']), 50.0, places=1)
    def test_strength_zero_is_noop(self):
        x = sine(440, 1.0)
        y = fx_engine.apply(x, SR, [{'type': 'pitch_correct', 'strength': 0, 'start_s': 0, 'end_s': 1.0}], seed=1)
        self.assertTrue(np.allclose(x, y, atol=1e-6))
    def test_wrong_note_moves_toward_scale(self):
        # 270 Hz ~ C4 + 50 cents; strength 100 should move it down toward 262 Hz
        x = sine(270, 1.5)
        y = fx_engine.apply(x, SR, [{'type': 'pitch_correct', 'strength': 100, 'scale': 'major', 'mode': 'robotic', 'start_s': 0, 'end_s': 1.5}], seed=1)
        f0, f1 = freq(x[SR//2:]), freq(y[SR//2:3*SR//2])
        self.assertGreater(f0, 265)
        self.assertLess(f1, f0 - 5, f'expected pitch to fall, {f0} -> {f1}')
        self.assertTrue(np.isfinite(y).all())
    def test_natural_mode_runs_and_is_finite(self):
        x = sine(270, 1.0)
        y = fx_engine.apply(x, SR, [{'type': 'pitch_correct', 'strength': 60, 'mode': 'natural', 'start_s': 0, 'end_s': 1.0}], seed=1)
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(np.isfinite(y).all())
    def test_bad_params_refused(self):
        self.assertTrue(fx_engine.problems([{'type': 'pitch_correct', 'strength': 200}]))
        self.assertTrue(fx_engine.problems([{'type': 'pitch_correct', 'scale': 'nope'}]))
        self.assertEqual(fx_engine.problems([{'type': 'pitch_correct', 'strength': 50, 'mode': 'robotic'}]), [])
    def test_presets_valid(self):
        for name in ('pitch_correct_natural', 'pitch_correct_robotic'):
            self.assertEqual(fx_engine.problems(name), [], name)

if __name__ == '__main__':
    unittest.main()
