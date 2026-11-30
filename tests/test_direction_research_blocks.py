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
"""The director's research blocks: idiom, instrumentation, acoustics, predicted_gate_conflicts.

These blocks are how the research reaches the gate instead of stopping in `reports/research_*.md`. The tests hold the
contract `project_gate.research_block_problems` enforces: a block that is present must be complete, must agree with the
rest of the sheet, and a prediction must be made before the render (its score hash is what proves it).

Run: python -m unittest tests.test_direction_research_blocks
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / '..' / 'scripts'))

import project_gate             # noqa: E402
import families                 # noqa: E402

SHA = 'a' * 64


def sheet(**extra):
    base = dict(duration_s=30.0, hits_at=[], instruments=['flute', 'cello', 'environment'], space='valley',
                predicted_gate_conflicts=[])
    base.update(extra)
    return base


def idiom(**extra):
    d = dict(tradition='western art-music adagio', why='the brief asks for stillness, not a tune',
             conventions=['one idea per phrase'], avoid_conventions=['a four-on-the-floor pulse'],
             sources=['knowledgebase/cultures/western.md'])
    d.update(extra)
    return d


def problems(sheet_dict):
    return project_gate.research_block_problems(sheet_dict)


class Idiom(unittest.TestCase):
    def test_a_filled_idiom_passes(self):
        self.assertEqual(problems(sheet(idiom=idiom())), [])

    def test_an_absent_block_is_not_an_error(self):
        self.assertEqual(problems(sheet()), [])

    def test_a_tradition_with_no_rule_is_refused(self):
        self.assertTrue(any('no convention' in p for p in problems(sheet(idiom=idiom(conventions=[], avoid_conventions=[])))))
        self.assertTrue(any('idiom.why' in p for p in problems(sheet(idiom=idiom(why='')))))

    def test_an_unknown_key_is_an_error_not_a_default(self):
        self.assertTrue(any('unknown key "vibe"' in p for p in problems(sheet(idiom=idiom(vibe='warm')))))

    def test_the_anti_patterns_must_be_sentences(self):
        self.assertTrue(any('avoid_conventions' in p for p in problems(sheet(idiom=idiom(avoid_conventions=[''])))))
        self.assertTrue(any('avoid_conventions' in p for p in problems(sheet(idiom=idiom(avoid_conventions='no drums')))))


class Instrumentation(unittest.TestCase):
    def part(self, **extra):
        d = dict(part='flute', family='blown_reed', role='melody',
                 why='the one human breath in the cue: it carries the theme and rests where a player breathes')
        d.update(extra)
        return d

    def test_a_filled_block_passes(self):
        self.assertEqual(problems(sheet(instrumentation=dict(why='four parts that can each be heard alone',
                                                             parts=[self.part()]))), [])

    def test_a_part_with_no_reason_is_refused(self):
        self.assertTrue(any('.why' in p for p in problems(sheet(instrumentation=dict(why='x', parts=[self.part(why='')])))))

    def test_a_part_the_sheet_never_declared_is_refused(self):
        bad = problems(sheet(instrumentation=dict(why='x', parts=[self.part(part='sitar')])))
        self.assertTrue(any('not in the sheet' in p for p in bad))

    def test_an_environment_layer_is_allowed_beside_named_instruments(self):
        parts = [self.part(), self.part(part='env:rain', family=None, role='environment')]
        self.assertEqual(problems(sheet(instrumentation=dict(why='x', parts=parts))), [])

    def test_an_unknown_family_is_refused_against_the_family_table(self):
        bad = problems(sheet(instrumentation=dict(why='x', parts=[self.part(family='wooden')])))
        self.assertTrue(any('is not a family' in p for p in bad))
        self.assertIn('bowed', families.names())

    def test_a_part_declared_twice_is_refused(self):
        parts = [self.part(), self.part(role='counter')]
        self.assertTrue(any('twice' in p for p in problems(sheet(instrumentation=dict(why='x', parts=parts)))))


class Acoustics(unittest.TestCase):
    def block(self, **extra):
        d = dict(why='open valley air: a long, soft tail and no early slap',
                 space='valley', sources=['references/spatial/acoustic-laws.md'],
                 room={'rt60_s': [2.4, 3.2]})
        d.update(extra)
        return d

    def test_a_filled_block_passes(self):
        self.assertEqual(problems(sheet(acoustics=self.block())), [])

    def test_a_room_with_no_source_is_refused(self):
        bad = problems(sheet(acoustics=self.block(sources=[])))
        self.assertTrue(any('acoustics.sources' in p for p in bad), bad)

    def test_the_description_must_name_the_sheet_space(self):
        bad = problems(sheet(acoustics=self.block(space='cathedral')))
        self.assertTrue(any("acoustics.space" in p for p in bad), bad)

    def test_a_room_is_an_object(self):
        self.assertTrue(any('acoustics.room' in p for p in problems(sheet(acoustics=self.block(room='big')))))


class PredictedConflicts(unittest.TestCase):
    def conflict(self, **extra):
        d = dict(row='shape.contrast', why='the brief holds one unbroken mood, so the sections differ less than the floor',
                 expected='quietest-to-loudest sections differ by ~14 dB against a 12 dB floor', score_sha256=SHA)
        d.update(extra)
        return d

    def test_an_empty_list_means_none_predicted(self):
        self.assertEqual(problems(sheet()), [])

    def test_a_prediction_passes(self):
        self.assertEqual(problems(sheet(predicted_gate_conflicts=[self.conflict()])), [])

    def test_a_prediction_needs_the_score_hash_that_proves_it_came_first(self):
        bad = problems(sheet(predicted_gate_conflicts=[self.conflict(score_sha256='TODO')]))
        self.assertTrue(any('score_sha256' in p for p in bad), bad)

    def test_a_prediction_must_name_a_real_row(self):
        bad = problems(sheet(predicted_gate_conflicts=[self.conflict(row='nobody.knows')]))
        self.assertTrue(any('is not a gate row' in p for p in bad), bad)

    def test_a_tier_1_row_cannot_be_predicted_as_a_mismatch(self):
        bad = problems(sheet(predicted_gate_conflicts=[self.conflict(row='dropout')]))
        self.assertTrue(any('tier-1 invariant' in p for p in bad), bad)

    def test_a_prediction_is_a_sentence(self):
        self.assertTrue(any('.why' in p for p in problems(sheet(predicted_gate_conflicts=[self.conflict(why='it fails')]))))
        self.assertTrue(any('.expected' in p for p in problems(sheet(predicted_gate_conflicts=[self.conflict(expected='')]))))

    def test_one_row_predicted_twice_is_refused(self):
        bad = problems(sheet(predicted_gate_conflicts=[self.conflict(), self.conflict()]))
        self.assertTrue(any('twice' in p for p in bad), bad)


class TemplateCarriesTheBlocks(unittest.TestCase):
    """The shipped template is the worked example: every block is present, and only its TODO values are unfilled."""

    def setUp(self):
        self.doc = json.loads((HERE / '..' / 'templates' / 'direction_sheet.json').read_text(encoding='utf-8'))

    def test_the_template_has_all_four_blocks(self):
        for key in ('idiom', 'instrumentation', 'acoustics', 'predicted_gate_conflicts'):
            self.assertIn(key, self.doc)
        for key in ('idiom', 'instrumentation', 'acoustics'):
            self.assertTrue(self.doc[key], f'{key} is present but empty: the template is the worked example')
        self.assertEqual(self.doc['predicted_gate_conflicts'], [], 'the example piece predicts no conflict; the block still ships')

    def test_the_worked_example_passes(self):
        """The only thing the template leaves open is the preset a piece must choose for itself."""
        self.doc['instrumentation']['parts'][0]['preset'] = 'flute_breathy'
        self.assertEqual(problems(self.doc), [])

    def test_a_prediction_written_into_the_template_sheet_passes_once_hashed(self):
        self.doc['instrumentation']['parts'][0]['preset'] = 'flute_breathy'
        self.doc['predicted_gate_conflicts'] = [PredictedConflicts().conflict()]
        self.assertEqual(problems(self.doc), [])
        self.doc['predicted_gate_conflicts'][0]['score_sha256'] = 'TODO'
        self.assertTrue(any('score_sha256' in p for p in problems(self.doc)), 'an unfilled hash must be refused, not ignored')


if __name__ == '__main__':
    unittest.main()
