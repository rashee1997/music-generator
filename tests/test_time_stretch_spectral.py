"""Tests for PR 2: Time-stretch, pitch-shift, spectral_split container, and cliplayers.js."""
import os
import subprocess
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import clip_layers  # noqa: E402
import fx_engine  # noqa: E402


class TimeStretchSpectralTest(unittest.TestCase):
    def test_clip_layers_stretch_changes_length(self):
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float32) / sr
        x = np.column_stack([np.sin(2 * np.pi * 220.0 * t), np.sin(2 * np.pi * 220.0 * t)]).astype(np.float32)
        y = clip_layers.render(x, 0, n, [{'type': 'stretch', 'ratio': 1.5, 'pitch_st': 3.0, 'sr': sr}])
        self.assertEqual(y.shape[1], 2)
        self.assertAlmostEqual(len(y), int(round(n * 1.5)), delta=8)
        self.assertTrue(np.isfinite(y).all())

    def test_spectral_split_container(self):
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float32) / sr
        x = np.column_stack([np.sin(2 * np.pi * 330.0 * t), np.sin(2 * np.pi * 330.0 * t)]).astype(np.float32)
        y = fx_engine.apply(x, sr, [{'type': 'spectral_split', 'transient': [{'type': 'saturator', 'drive_db': 3.0}], 'tonal': []}], seed=1)
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(np.isfinite(y).all())

    def test_cliplayers_js_syntax(self):
        p = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'cliplayers.js')
        r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
