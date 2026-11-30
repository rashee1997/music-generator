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
"""Who may relax a gate row: the tier decides, not the profile.

`scripts/gate_tiers.py` says what each row is for; `scripts/gate_profiles.py` says what a profile may do with it. These
tests hold the two together, because the failure they guard against is the quiet one: a tier-1 row (a click, a hole, a
missing part) relaxed by a profile nobody reads again.

  * a tier-1 row is `never` relaxable, unless `rows.json` marks it `"relax": "ask"`;
  * an `ask` row is a tier-1 row whose failure can be the bank, the engine or the codec, and nothing relaxes it without
    the user's recorded approval (`"waiver": true`, written by `gate_profiles.py relax --user-approved`);
  * a tier-2/tier-3 row is `measure`: the route that already existed, with the measurement in the reason;
  * no shipped or project profile relaxes a tier-1 row without a waiver, so a profile added later cannot widen the gate.

Run: python -m unittest tests.test_gate_relax_authority
"""
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '..' / 'scripts'))

import gate_profiles as gp          # noqa: E402
import gate_tiers                   # noqa: E402
import presets                      # noqa: E402

ROOT = HERE / '..'
DATA = ROOT / 'references' / 'data' / 'presets' / 'gate' / 'data'


def rows_doc():
    with open(DATA / 'rows.json', encoding='utf-8') as f:
        return json.load(f)['rows']


class AuthorityFollowsTheTier(unittest.TestCase):
    def test_a_tier_1_row_is_never_or_ask(self):
        for rid in gate_tiers.ids('1'):
            self.assertIn(gp.relax_authority(rid), (gp.RELAX_NEVER, gp.RELAX_ASK), rid)

    def test_a_tier_2_or_3_row_is_measured(self):
        for tier in ('2', '3'):
            for rid in gate_tiers.ids(tier):
                self.assertEqual(gp.relax_authority(rid), gp.RELAX_MEASURE, rid)

    def test_a_protected_row_is_never(self):
        for rid, spec in gp.ROWS.items():
            if spec.get('protected'):
                self.assertEqual(gp.relax_authority(rid), gp.RELAX_NEVER, rid)

    def test_the_waivable_set_is_the_one_rows_json_declares(self):
        """The authority is read from the tier map plus one opt-in in the row table - never a second list in Python."""
        declared = {rid for rid, spec in rows_doc().items() if spec.get('relax') == 'ask'}
        self.assertTrue(declared, 'no row is waivable: the tier-1 waiver route would be dead')
        self.assertEqual(set(gate_tiers.relax_ask()), declared)
        for rid in declared:
            self.assertIn(rid, gate_tiers.ids('1'), f'{rid}: only an invariant needs a user waiver')
            self.assertFalse(gp.ROWS[rid].get('protected'), f'{rid}: a protected row is not waivable at all')

    def test_an_engine_limit_row_is_waivable_and_a_file_fault_is_not(self):
        # a bank that has no loud layer, and a fold that loses level, are not the piece's fault
        for rid in ('stem.dead', 'channel.bars', 'natural.aliasing', 'mix.band_fold'):
            self.assertEqual(gp.relax_authority(rid), gp.RELAX_ASK, rid)
        # a hole, a click, a clipped delivery and a truncated file are the piece's (or the engine's) to fix
        for rid in ('dropout', 'clicks', 'clipping', 'silence', 'stem.duplicate', 'meta.tags', 'delivery.channels'):
            self.assertEqual(gp.relax_authority(rid), gp.RELAX_NEVER, rid)


class RowProblemsEnforceIt(unittest.TestCase):
    def test_a_tier_1_invariant_cannot_be_relaxed_or_skipped(self):
        for cfg in ({'mode': 'relax', 'reason': 'a measured exception'}, {'mode': 'skip', 'reason': 'a measured exception'}):
            bad = gp.row_problems({'dropout': cfg}, 'p')
            self.assertTrue(bad, cfg)
            self.assertIn('tier-1 invariant', ' '.join(bad))

    def test_a_waiver_is_recorded_not_assumed(self):
        self.assertTrue(gp.row_problems({'stem.dead': {'mode': 'relax', 'reason': 'the bank has one layer'}}, 'p'))
        self.assertEqual(gp.row_problems({'stem.dead': {'mode': 'relax', 'reason': 'the bank has one layer',
                                                        'under_db': 15.0, 'waiver': True}}, 'p'), [])

    def test_a_waiver_never_skips_the_row(self):
        bad = gp.row_problems({'stem.dead': {'mode': 'skip', 'reason': 'the bank has one layer', 'waiver': True}}, 'p')
        self.assertTrue(bad)
        self.assertIn('never skips', ' '.join(bad))

    def test_a_waiver_is_not_a_parameter(self):
        self.assertEqual(gp.row_problems({'stem.dead': {'waiver': True}}, 'p'), [])

    def test_a_tier_2_row_still_relaxes_with_a_measurement(self):
        self.assertEqual(gp.row_problems({'shape.contrast': {'mode': 'relax', 'reason': 'one section by design'}}, 'p'), [])
        self.assertEqual(gp.row_problems({'feel.spiral': {'mode': 'skip', 'reason': 'no harmonic motion in a drone cue'}}, 'p'), [])

    def test_the_score_route_is_held_to_the_same_rule(self):
        p = gp.resolve(dict(tracks=[], gate={'dropout': {'mode': 'relax', 'reason': 'the pad rests'}}))
        self.assertTrue(p.errors, 'a score must not relax a tier-1 invariant either')
        p = gp.resolve(dict(tracks=[], piece_type='melodic',
                            gate={'roughness': {'mode': 'relax', 'median_legacy': 0.08,
                                                'reason': 'measured 0.073 on an 18-stem orchestral cue'}}))
        self.assertEqual(p.errors, [])


class ProfilesCannotWidenTheGate(unittest.TestCase):
    def test_no_profile_relaxes_a_tier_1_row_without_a_waiver(self):
        gated = {rid for rid in gp.ROWS if gp.relax_authority(rid) == gp.RELAX_NEVER}
        for name, prof in presets.load('gate').items():
            for rid, cfg in (prof.get('rows') or {}).items():
                rid = gp.canonical(rid)
                if cfg.get('mode') not in ('relax', 'skip'):
                    continue
                self.assertNotIn(rid, gated, f'gate/{name} relaxes the tier-1 row {rid}')
                if gp.relax_authority(rid) == gp.RELAX_ASK:
                    self.assertTrue(cfg.get('waiver'), f'gate/{name} relaxes {rid} without a recorded user waiver')

    def test_every_project_profile_validates(self):
        projects = [str(p) for p in sorted((ROOT / 'projects').glob('*/presets/gate')) if p.is_dir()]
        if not projects:
            self.skipTest('no project gate profiles in this checkout')
        self.assertEqual(gp.problems(projects), [])


if __name__ == '__main__':
    unittest.main()
