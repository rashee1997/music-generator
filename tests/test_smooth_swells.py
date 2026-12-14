# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Tests for PR 2: Smooth dynamic swells (phase-aligned layer blending, spectral bloom, swell.phasing)."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import gate_profiles as gp_mod  # noqa: E402
import hybrid  # noqa: E402
import quality_gate as qg  # noqa: E402
import schema_check  # noqa: E402
from instrument_engine import render as inst_render  # noqa: E402
from instrument_engine import shaping  # noqa: E402


class SmoothSwellsTest(unittest.TestCase):
    def test_swell_phasing_gate_flags_cancelled_crescendo_and_passes_smooth(self):
        sr = 44100
        n = sr * 2
        t = np.arange(n, dtype=np.float64) / sr
        env = np.linspace(0.1, 1.0, n)
        # Smooth crescendo: no mid-crescendo dip
        smooth = (env * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
        smooth_st = np.column_stack([smooth, smooth])

        # Comb-filtered crescendo: deep cancellation notch at t = 1.0 s
        notch = 1.0 - 0.92 * np.exp(-((t - 1.0) / 0.12) ** 2)
        phased = (env * notch * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
        phased_st = np.column_stack([phased, phased])

        score = {
            'bpm': 120,
            'dynamics': [[0, 0.2], [4, 1.0]],
            'tracks': [{'name': 'horns', 'role': 'pad', 'instrument': 'horn', 'notes': []}],
        }
        gp = gp_mod.resolve(score)

        rows_ok = []
        qg.swell_phasing_rows(score, {'horns': smooth_st}, gp, rows_ok, sr=sr)
        self.assertEqual(rows_ok[0][0], 'PASS', rows_ok)

        rows_bad = []
        qg.swell_phasing_rows(score, {'horns': phased_st}, gp, rows_bad, sr=sr)
        self.assertEqual(rows_bad[0][0], 'FAIL', rows_bad)

    def test_hybrid_mix_polarity_and_phase_align(self):
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float32) / sr
        l0 = np.column_stack([np.sin(2 * np.pi * 220.0 * t), np.sin(2 * np.pi * 220.0 * t)])
        l1 = -l0  # 180-deg out of phase
        out = hybrid.mix([l0, l1], polarity_align=True, phase_align=True, f0_hz=220.0, sr=sr)
        rms = float(np.sqrt(np.mean(out ** 2)))
        self.assertGreater(rms, 0.4, f'expected non-cancelled RMS, got {rms}')

    def test_expression_mod_source_and_bloom_helper(self):
        self.assertIn('expression', shaping.MOD_SOURCES)
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float64) / sr
        y = np.column_stack([np.sin(2 * np.pi * 220.0 * t) + 0.3 * np.sin(2 * np.pi * 2640.0 * t)] * 2).astype(np.float32)
        out = inst_render._apply_expression_bloom(y, 0.0, sr, lambda tx: np.linspace(0.0, 1.0, len(tx)), 220.0, tilt_db=6.0)
        self.assertEqual(out.shape, y.shape)

    def test_swell_schema_validates(self):
        schema_path = os.path.join(ROOT, 'references', 'schemas', 'swell.schema.json')
        problems = schema_check.validate({'phase_align': True, 'corr_aware': True, 'expression_bloom': True, 'expression_bloom_db': 6.0}, schema_path)
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
