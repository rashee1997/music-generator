# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numpy as np
import mix_engine.hall_match as hm  # noqa: E402


class HallMatchTests(unittest.TestCase):
    def test_shape_ir_measures_back(self):
        target = {125: 2.0, 250: 2.0, 500: 2.0, 1000: 2.0, 2000: 1.5, 4000: 1.0, 8000: 0.8}
        ir = hm.shape_ir(target, sr=16000, duration_s=2.0, seed=1)
        meas = hm._t60_of_ir(ir, 16000)
        self.assertTrue(meas)
        for fc, t in target.items():
            if fc in meas:
                self.assertAlmostEqual(meas[fc], t, delta=t * 0.3, msg=f'band {fc}')

    def test_band_error_zero_for_identical(self):
        t = {500: 1.5, 1000: 1.2}
        self.assertAlmostEqual(hm.band_error(t, t), 0.0, places=6)

    def test_match_ir_shapes_fallback(self):
        target = {500: 1.5, 1000: 1.2}
        ir, src = hm.match_ir(target, measured_dir=None)
        self.assertIn('shaped', src)
        self.assertGreater(len(ir), 100)


if __name__ == '__main__':
    unittest.main()
