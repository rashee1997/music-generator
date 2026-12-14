"""Tests for PR 3: Note FX chain (arp, note_echo, scala_tuning, harmonize, chance) and per-note MPE."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import note_fx  # noqa: E402
import schema_check  # noqa: E402


class NoteFxMpeTest(unittest.TestCase):
    def test_arp_echo_harmonize_scala(self):
        chord = [
            {'t': 0.0, 'd': 2.0, 'p': 60, 'v': 90},
            {'t': 0.0, 'd': 2.0, 'p': 64, 'v': 90},
            {'t': 0.0, 'd': 2.0, 'p': 67, 'v': 90},
        ]
        arped = note_fx.apply(chord, [{'type': 'arp', 'rate_beats': 0.5, 'mode': 'up'}])
        self.assertEqual([n['p'] for n in arped], [60, 64, 67, 60])

        echoed = note_fx.apply([{'t': 0.0, 'd': 0.5, 'p': 60, 'v': 100}], [{'type': 'note_echo', 'delay_beats': 0.5, 'repeats': 2, 'vel_decay': 0.5}])
        self.assertEqual(len(echoed), 3)
        self.assertEqual([n['v'] for n in echoed], [100, 50, 25])

        scl = "! Just 5-limit\n5-limit\n3\n5/4\n3/2\n2/1\n"
        tuned = note_fx.apply([{'t': 0.0, 'd': 1.0, 'p': 61, 'v': 90}], [{'type': 'scala_tuning', 'scl': scl, 'root_midi': 60}])
        # 5/4 is ~386.31 cents vs 100 cents for +1 semitone -> delta ~ +286.31 cents
        self.assertAlmostEqual(tuned[0]['c'], 286.314, places=1)

    def test_mpe_per_note_pitch_and_pressure(self):
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float32) / sr
        y = np.column_stack([np.sin(2 * np.pi * 220.0 * t), np.sin(2 * np.pi * 220.0 * t)]).astype(np.float32)
        out = note_fx.apply_mpe_note(y, {
            'pitch_cents': [[0.0, 0.0], [1.0, 100.0]],
            'pressure': [[0.0, 0.2], [1.0, 1.0]],
            'timbre': [[0.0, 0.1], [1.0, 0.9]],
        }, sr, f0_hz=220.0)
        self.assertEqual(out.shape, y.shape)
        self.assertTrue(np.isfinite(out).all())

    def test_note_fx_schema_validates(self):
        schema_path = os.path.join(ROOT, 'references', 'schemas', 'note_fx.schema.json')
        probs = schema_check.validate([{'type': 'arp', 'rate_beats': 0.25, 'mode': 'up'}, {'type': 'chance', 'prob': 0.9}], schema_path)
        self.assertEqual(probs, [])


if __name__ == '__main__':
    unittest.main()
