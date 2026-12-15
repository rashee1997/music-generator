# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""The session and comp docs and gates: the schema, the three new rows, and the reference text that names them.

The schema (`references/schemas/session_comp.schema.json`) describes scenes with follow actions and comp regions. The
gate rows (`fx.container_balance`, `grid.stability`, `comp.seam`) are measured by `quality_gate.modular_and_comp_rows`.
The reference files that document them must pass `tests/check_references.py`.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / '..'
sys.path.insert(0, str(ROOT / 'scripts'))

import gate_profiles            # noqa: E402
import quality_gate             # noqa: E402
import schema_check             # noqa: E402

SCHEMA = ROOT / 'references' / 'schemas' / 'session_comp.schema.json'
SR = 1000


def nparray(seq):
    import numpy as np
    return np.asarray(seq, dtype=np.float64)


def run_rows(score, stems, sr=SR):
    gp = gate_profiles.resolve(score)
    out = []
    quality_gate.modular_and_comp_rows(score, stems, gp, out, sr=sr)
    return {row: (status, detail) for status, row, detail in out}


class Schema(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(SCHEMA.read_text(encoding='utf-8'))

    def test_the_schema_is_a_loadable_json_schema(self):
        self.assertEqual(self.schema.get('type'), 'object')
        self.assertIn('scenes', self.schema['properties'])

    def test_a_scene_with_a_follow_action_validates(self):
        doc = {
            'scenes': [{'name': 'Verse', 'beats': 16.0, 'follow_action': 'next',
                        'clips': {'Drums': {'take': 1}}}],
            'comp_regions': [[0.0, 8.0, 0], [8.0, 16.0, 1]],
        }
        self.assertEqual(schema_check.messages(schema_check.validate(doc, self.schema)), [])

    def test_an_unknown_follow_action_is_rejected(self):
        doc = {'scenes': [{'name': 'Verse', 'beats': 4.0, 'follow_action': 'repeat', 'clips': {}}]}
        self.assertNotEqual(schema_check.messages(schema_check.validate(doc, self.schema)), [])

    def test_a_scene_without_a_name_is_rejected(self):
        doc = {'scenes': [{'beats': 4.0, 'clips': {}}]}
        self.assertNotEqual(schema_check.messages(schema_check.validate(doc, self.schema)), [])


class ContainerBalance(unittest.TestCase):
    def test_a_steady_container_stem_passes(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Pad', 'fx': [{'type': 'multiband'}]}]}
        stems = {'Pad': nparray([0.1] * SR + [0.2] * SR)}
        rows = run_rows(score, stems)
        self.assertEqual(rows['fx.container_balance'][0], 'PASS')

    def test_a_gain_spike_fails(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Pad', 'fx': [{'type': 'mid_side'}]}]}
        stems = {'Pad': nparray([0.01] * SR + [0.9] * SR)}   # ~39 dB jump per second
        rows = run_rows(score, stems)
        self.assertEqual(rows['fx.container_balance'][0], 'FAIL')
        self.assertIn('Pad', rows['fx.container_balance'][1])

    def test_a_stem_without_a_container_is_not_judged(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Pad'}]}
        rows = run_rows(score, {'Pad': nparray([0.01] * SR + [0.9] * SR)})
        self.assertNotIn('fx.container_balance', rows)


class GridStability(unittest.TestCase):
    def test_a_grid_stem_with_no_dc_passes(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Grid', 'instrument': 'grid:modular'}]}
        wave = [0.2, -0.2] * (SR // 2)
        rows = run_rows(score, {'Grid': nparray(wave)})
        self.assertEqual(rows['grid.stability'][0], 'PASS')

    def test_a_grid_stem_with_dc_runaway_fails(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Grid', 'grid': {'modules': []}}]}
        rows = run_rows(score, {'Grid': nparray([0.5] * SR)})
        self.assertEqual(rows['grid.stability'][0], 'FAIL')
        self.assertIn('dc=', rows['grid.stability'][1])

    def test_a_track_without_a_grid_is_not_judged(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Pad'}]}
        rows = run_rows(score, {'Pad': nparray([0.5] * SR)})
        self.assertNotIn('grid.stability', rows)


class CompSeam(unittest.TestCase):
    def test_a_comp_that_joins_smoothly_passes(self):
        # bpm 60 -> one beat is SR samples; the second region starts at beat 1
        score = {'bpm': 60, 'tracks': [{'name': 'Gtr', 'comp_regions': [[0, 1, 0], [1, 2, 1]]}]}
        rows = run_rows(score, {'Gtr': nparray([0.1] * (2 * SR))})
        self.assertEqual(rows['comp.seam'][0], 'PASS')

    def test_a_step_at_the_seam_fails(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Gtr', 'comp_regions': [[0, 1, 0], [1, 2, 1]]}]}
        rows = run_rows(score, {'Gtr': nparray([0.1] * SR + [-0.9] * SR)})
        self.assertEqual(rows['comp.seam'][0], 'FAIL')
        self.assertIn('Gtr', rows['comp.seam'][1])

    def test_a_track_without_comp_regions_is_not_judged(self):
        score = {'bpm': 60, 'tracks': [{'name': 'Gtr'}]}
        rows = run_rows(score, {'Gtr': nparray([0.1] * SR + [-0.9] * SR)})
        self.assertNotIn('comp.seam', rows)


class References(unittest.TestCase):
    DOCS = ('sound-design/fx-engine.md', 'mixing/automation.md', 'instruments-and-vocals/virtual-instruments.md')

    def test_the_docs_that_name_the_new_rows_pass_the_reference_check(self):
        proc = subprocess.run([sys.executable, str(HERE / 'check_references.py')],
                              cwd=str(ROOT), capture_output=True, text=True, timeout=300)
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip().startswith('FAIL')]
        bad = [ln for ln in lines if any(d in ln or d.replace('/', os.sep) in ln for d in self.DOCS)]
        self.assertEqual(bad, [], '\n'.join(bad))

    def test_the_schema_file_exists_where_the_docs_point(self):
        self.assertTrue(SCHEMA.is_file(), 'references/schemas/session_comp.schema.json is missing')


if __name__ == '__main__':
    unittest.main()
