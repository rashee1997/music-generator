# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Tests for sample_room.py (B1)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numpy as np
import sample_room  # noqa: E402
import soundfile as sf


class MeasureTests(unittest.TestCase):
    def test_dry_sine_burst_measures_dry(self):
        sr = 22050
        # a single-cycle sine burst: all energy in the first 2.5 ms (dry)
        period = int(sr / 440)
        x = np.zeros(int(sr * 0.3), dtype=np.float32)
        x[:period] = (0.5 * np.sin(2 * np.pi * 440 * np.arange(period) / sr)).astype(np.float32)
        drr, dry = sample_room._measure_one(x, sr)[1], None
        # recompute dryness
        drr_val = sample_room._measure_one(x, sr)[1]
        dryness = (drr_val + 5.0) / 20.0
        dryness = float(min(max(dryness, 0.0), 1.0))
        self.assertGreater(dryness, 0.8)

    def test_convolved_tail_measures_wet(self):
        sr = 22050
        t = np.arange(int(sr * 0.05)) / sr
        burst = (0.5 * np.sin(2 * np.pi * 440 * t) * np.exp(-t * 80)).astype(np.float64)
        tail = np.exp(-np.arange(int(sr * 2.0)) / (sr * 0.5))
        x = np.convolve(burst, tail, mode='full')
        x = (x / (np.max(np.abs(x)) + 1e-9)).astype(np.float32)
        drr_val = sample_room._measure_one(x, sr)[1]
        dryness = (drr_val + 5.0) / 20.0
        dryness = float(min(max(dryness, 0.0), 1.0))
        self.assertLess(dryness, 0.3)

    def test_cache_reuse(self):
        d = tempfile.mkdtemp()
        sr = 22050
        period = int(sr / 440)
        x = np.zeros(int(sr * 0.3), dtype=np.float32)
        x[:period] = (0.5 * np.sin(2 * np.pi * 440 * np.arange(period) / sr)).astype(np.float32)
        p = os.path.join(d, 'a.wav')
        sf.write(p, x, sr)
        sfz = os.path.join(d, 'a.sfz')
        with open(sfz, 'w') as f:
            f.write(f'<region> sample={os.path.basename(p)} key=60\n')
        import sfz_libs
        sfz_libs.find_patch = lambda *a, **k: __import__('pathlib').Path(sfz)
        v1 = sample_room.cached_measure('lib', 'patch', None)
        v2 = sample_room.cached_measure('lib', 'patch', None)
        self.assertEqual(v1, v2)


if __name__ == '__main__':
    unittest.main()
