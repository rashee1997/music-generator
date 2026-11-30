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
"""A prediction made before the render is the only thing that can turn a fault into `mismatch`.

The `mismatch` verdict is where a bounded relaxation becomes legitimate, so it must not be available once the result is
known. `predicted_gate_conflicts` holds the row, the reason and the sha256 of the score as written; `rca.apply_predictions`
converts a finding only while that hash still matches, and never for a tier-1 invariant.

Run: python -m unittest tests.test_rca_predictions
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import rca                      # noqa: E402


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


class Ctx:
    def __init__(self, project, score_path):
        self.project = project
        self.case = type('Case', (), {'sources': {'score': score_path}})()


def finding(row, verdict=rca.FAULT):
    return dict(row=row, stem=None, verdict=verdict, cause='measured', evidence=[], where=['fix the notes'], tolerance=None)


class Predictions(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'direction'))
        self.score = os.path.join(self.d, 'scores', 'x_score.json')
        os.makedirs(os.path.dirname(self.score))
        with open(self.score, 'w', encoding='utf-8') as f:
            json.dump(dict(tracks=[], piece_type='mine'), f, indent=1)
        self.ctx = Ctx(self.d, self.score)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def sheet(self, conflicts):
        with open(os.path.join(self.d, 'direction', 'sheet.json'), 'w', encoding='utf-8') as f:
            json.dump(dict(predicted_gate_conflicts=conflicts), f)

    def prediction(self, row='shape.contrast', **extra):
        d = dict(row=row, why='the brief holds one unbroken mood on purpose',
                 expected='sections differ by ~14 dB against a 12 dB floor', score_sha256=sha(self.score))
        d.update(extra)
        return d

    def test_no_prediction_changes_nothing(self):
        f = finding('shape.contrast')
        self.assertEqual(rca.apply_predictions([f], self.ctx)[0]['verdict'], rca.FAULT)

    def test_a_matching_prediction_turns_a_fault_into_a_mismatch(self):
        self.sheet([self.prediction()])
        f = rca.apply_predictions([finding('shape.contrast')], self.ctx)[0]
        self.assertEqual(f['verdict'], rca.MISMATCH)
        self.assertIn('predicted before the render', f['cause'])
        self.assertTrue(f['predicted'])
        self.assertIn('gate_profiles.py relax', f['where'][0])

    def test_a_prediction_added_after_the_score_changed_is_refused(self):
        self.sheet([self.prediction()])
        with open(self.score, 'w', encoding='utf-8') as f:
            json.dump(dict(tracks=[], piece_type='mine', extra=1), f, indent=1)      # the score moved after the prediction
        f = rca.apply_predictions([finding('shape.contrast')], self.ctx)[0]
        self.assertEqual(f['verdict'], rca.FAULT)
        self.assertTrue(any('score_sha256 does not match' in e for e in f['evidence']))

    def test_a_tier_1_row_is_never_a_mismatch(self):
        self.sheet([self.prediction(row='dropout')])
        f = rca.apply_predictions([finding('dropout')], self.ctx)[0]
        self.assertEqual(f['verdict'], rca.FAULT)
        self.assertTrue(any('tier-1 invariant' in e for e in f['evidence']))

    def test_a_reported_alias_matches_the_row_it_owns(self):
        self.sheet([self.prediction(row='roughness')])
        f = rca.apply_predictions([finding('cochlear_roughness')], self.ctx)[0]
        self.assertEqual(f['verdict'], rca.MISMATCH)

    def test_an_already_unknown_finding_still_needs_the_hash(self):
        self.sheet([self.prediction()])
        f = rca.apply_predictions([finding('shape.contrast', rca.UNKNOWN)], self.ctx)[0]
        self.assertEqual(f['verdict'], rca.MISMATCH)

    def test_a_sheet_with_no_block_is_harmless(self):
        with open(os.path.join(self.d, 'direction', 'sheet.json'), 'w', encoding='utf-8') as f:
            json.dump(dict(title='x'), f)
        f = finding('shape.contrast')
        self.assertEqual(rca.apply_predictions([f], self.ctx)[0]['verdict'], rca.FAULT)


if __name__ == '__main__':
    unittest.main()
