# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""fx_engine genericfx: every new generic effect changes the signal it must and leaves alone what it must.

Run: python -m unittest tests.test_fx_generic
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import fx_engine  # noqa: E402

SR = 22050


def sine(freq, secs, amp=0.4):
    t = np.arange(int(secs * SR)) / SR
    return np.repeat((amp * np.sin(2 * np.pi * freq * t))[:, None], 2, axis=1).astype(np.float32)


def impulse(secs, at_s=0.2):
    x = np.zeros((int(secs * SR), 2), dtype=np.float32)
    x[int(at_s * SR), :] = 0.8
    return x


def run(x, *chain, seed=1):
    return fx_engine.apply(x, SR, list(chain), seed=seed)


def rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2)))


class Generic(unittest.TestCase):
    def test_library_still_consistent(self):
        self.assertEqual(fx_engine.library_problems(), [])
        self.assertEqual(sorted(fx_engine.EFFECTS), [n for n in fx_engine.effect_names() if not n.startswith('plugin:')])
        for name in ('reverb', 'delay', 'chorus', 'flanger', 'phaser', 'autopan',
                     'distortion', 'bitcrush', 'stereo_width', 'exciter', 'compressor', 'custom'):
            self.assertIn(name, fx_engine.EFFECTS)

    def test_reverb_adds_a_tail_after_an_impulse(self):
        y = run(impulse(2.0), {'type': 'reverb', 'decay_s': 0.8, 'wet_db': -6.0})
        before = rms(y[int(0.05 * SR):int(0.19 * SR)])      # silence before the impulse
        tail = rms(y[int(0.3 * SR):int(0.8 * SR)])          # the generated room after it
        self.assertGreater(tail, before * 20.0)

    def test_a_longer_decay_leaves_a_longer_tail(self):
        short = run(impulse(3.0), {'type': 'reverb', 'decay_s': 0.3})
        long = run(impulse(3.0), {'type': 'reverb', 'decay_s': 2.5})
        late = slice(int(1.5 * SR), int(2.5 * SR))
        self.assertGreater(rms(long[late]), rms(short[late]) * 5.0)

    def test_delay_repeats_the_impulse(self):
        y = run(impulse(2.0), {'type': 'delay', 'time_s': 0.25, 'feedback': 0.5, 'wet_db': -3.0})
        first = abs(float(y[int((0.2 + 0.25) * SR), 0]))
        self.assertGreater(first, 0.05)

    def test_chorus_and_flanger_change_the_signal(self):
        x = sine(440, 1.0)
        for kind, p in (('chorus', {}), ('flanger', {})):
            y = run(x, dict(type=kind, **p))
            self.assertEqual(y.shape, x.shape)
            self.assertFalse(np.allclose(y, x))
            self.assertTrue(np.isfinite(y).all())

    def test_phaser_and_autopan_move_the_image(self):
        x = sine(440, 1.0)
        y = run(x, {'type': 'phaser'})
        self.assertFalse(np.allclose(y, x))
        # Auto-pan: at depth 1 the two channels must separate somewhere in the walk (a full-rate comparison would
        # average the LFO cycles away, so the widest instant is the measurement).
        y = run(x, {'type': 'autopan', 'rate_hz': 0.5, 'depth': 1.0})
        diff = np.abs(y[:, 0] - y[:, 1])
        self.assertGreater(float(diff.max()), 0.2)

    def test_distortion_adds_harmonics(self):
        x = sine(220, 1.0, amp=0.3)
        y = run(x, {'type': 'distortion', 'drive': 10.0})
        # A clean sine has almost no energy at 3x; distortion must put some there.
        t = np.arange(len(y)) / SR
        harm = abs(np.mean(y[:, 0] * np.exp(-2j * np.pi * 660 * t)))
        self.assertGreater(harm, 0.01)

    def test_bitcrush_quantises(self):
        x = sine(440, 1.0, amp=0.4)
        y = run(x, {'type': 'bitcrush', 'bits': 2, 'rate_factor': 1})
        mid = y[int(0.1 * SR):int(0.9 * SR), 0]          # inside the range: the edge_ms crossfade is not quantised
        vals = np.unique(np.round(mid, 4))
        self.assertLessEqual(len(vals), 4)

    def test_stereo_width_zero_is_mono(self):
        x = sine(440, 0.5)
        y = run(x, {'type': 'stereo_width', 'width': 0.0})
        self.assertTrue(np.allclose(y[:, 0], y[:, 1]))

    def test_exciter_and_compressor_run(self):
        x = sine(440, 1.0)
        for chain in ({'type': 'exciter'}, {'type': 'compressor', 'threshold_db': -30.0, 'ratio': 4.0}):
            y = run(x, chain)
            self.assertEqual(y.shape, x.shape)
            self.assertTrue(np.isfinite(y).all())

    def test_custom_modes_build_standard_fx_from_data(self):
        x = sine(440, 1.0)
        for mode in ('modulate', 'shape', 'echo', 'space', 'pan'):
            y = run(x, {'type': 'custom', 'mode': mode})
            self.assertEqual(y.shape, x.shape)
            self.assertTrue(np.isfinite(y).all())
            self.assertFalse(np.allclose(y, x))

    def test_custom_rejects_an_unknown_mode(self):
        self.assertTrue(fx_engine.problems([{'type': 'custom', 'mode': 'nonsense'}]))

    def test_an_unknown_effect_still_says_so(self):
        problems = fx_engine.problems([{'type': 'no_such_fx'}])
        self.assertTrue(problems)
        self.assertIn('no_such_fx', problems[0])


if __name__ == '__main__':
    unittest.main()
