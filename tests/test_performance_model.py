# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The performance declaration on a modelled instrument (`synth:<name>`).

A model has no recordings, so round robin is a second strike of the same physics and legato is a note joined to the one
still sounding; a recorded key-off and a microphone set have nothing to play and are reported, not faked.

Run: python -m pytest tests/test_performance_model.py -q
"""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import bank_performance as bp  # noqa: E402
import instrument_synth as isyn  # noqa: E402
import preflight_lint  # noqa: E402
import presets  # noqa: E402

MODEL = isyn.preset('marimba')            # an instrument/2 model: it has takes and joined notes
# The older `modal/1` engine has one strike and one attack, so a piece cannot ask it for round-robin takes. No shipped
# preset uses that engine any more, so the case builds one: the engine is still supported and still has to say no.
LEGACY = dict(kind='instrument', name='legacy_probe', engine='modal/1', range=[48, 84], sustain=False,
              excitation=dict(kind='impact', tau=0.004),
              modes=dict(ratios=[1.0, 2.0, 3.0, 4.7], t60=1.6, damp_exp=0.7, gain_exp=1.0),
              body=dict(f1=110.0, ratios=[1.0, 1.9], t60=0.4, damp_exp=0.7),
              velocity=dict(attack_shorten=0.4, level_exp=1.3),
              sources=['a test preset'])


class _Project(unittest.TestCase):
    """A project whose own performance preset is written by the test, and no other project root left behind."""

    def setUp(self):
        self.roots = list(presets.PROJECT_ROOTS)
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, 'presets', 'performance'))
        presets.add_project(self.proj)

    def tearDown(self):
        presets.PROJECT_ROOTS[:] = self.roots

    def write(self, doc):
        with open(os.path.join(self.proj, 'presets', 'performance', 'performance.json'), 'w', encoding='utf-8') as fh:
            json.dump(doc, fh)


class Declaration(_Project):
    def test_one_take_is_no_round_robin(self):
        self.write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 1}})
        self.assertIsNone(bp.for_model({'role': 'melody'}, MODEL)['round_robin'])

    def test_takes_are_granted_with_their_variation(self):
        self.write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4, 'variation': 0.2}})
        got = bp.for_model({'role': 'melody'}, MODEL)['round_robin']
        self.assertEqual(got, {'takes': 4, 'variation': 0.2})

    def test_a_role_outside_the_list_gets_none(self):
        self.write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4, 'roles': ['bass']}})
        self.assertIsNone(bp.for_model({'role': 'melody'}, MODEL)['round_robin'])

    def test_a_recorded_key_off_is_reported_when_the_piece_asks_for_one(self):
        self.write({'name': 'performance', 'character': 'x', 'release': {'enabled': True}})
        self.assertIn('release', bp.for_model({'role': 'melody'}, MODEL)['unsupported'])

    def test_the_shipped_key_off_default_is_not_reported(self):
        self.write({'name': 'performance', 'character': 'x'})
        self.assertEqual(bp.for_model({'role': 'melody'}, MODEL)['unsupported'], [])

    def test_the_older_engine_cannot_take_variants_and_says_so(self):
        self.write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4}})
        out = bp.for_model({'role': 'melody'}, LEGACY)
        self.assertIsNone(out['round_robin'])
        self.assertIn('round_robin', out['unsupported'])

    def test_a_track_overrides_the_piece_for_itself(self):
        self.write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4}})
        tr = {'role': 'melody', 'performance': {'round_robin': {'takes': 1}}}
        self.assertIsNone(bp.for_model(tr, MODEL)['round_robin'])


class ThroughTheEngine(_Project):
    def test_one_take_is_repeatable_and_a_second_take_is_not_the_first(self):
        a = isyn.render_note(MODEL, 60, dur=1.0, vel=100, seed=5, take=0)
        a2 = isyn.render_note(MODEL, 60, dur=1.0, vel=100, seed=5, take=0)
        b = isyn.render_note(MODEL, 60, dur=1.0, vel=100, seed=5, take=1, variation=0.3)
        self.assertTrue(np.array_equal(a, a2), 'one take, one performance: a render is repeatable')
        self.assertGreater(float(np.abs(a - b).max()), 1e-4, 'a second take must not be the first one again')
        self.assertLess(abs(float(np.abs(a).max()) - float(np.abs(b).max())), 0.02,
                        'a take changes the colour of the strike, not its level')

    def test_a_joined_note_has_no_second_onset(self):
        struck = isyn.render_note(MODEL, 60, dur=1.0, vel=100, seed=5, attack=True)
        joined = isyn.render_note(MODEL, 60, dur=1.0, vel=100, seed=5, attack=False)
        self.assertGreater(float(np.abs(joined[:44]).max()), 2.0 * float(np.abs(struck[:44]).max()),
                           'the joined note starts inside the stroke, not with a fade in')

    def test_a_repeated_line_takes_the_next_variant(self):
        p = MODEL
        events = [dict(t=0.0, dur=0.4, p=60, v=100), dict(t=1.2, dur=0.4, p=60, v=100)]
        perf = {'round_robin': {'takes': 2, 'variation': 0.3}}
        with_takes = isyn.render_events(p, events, sr=8000, performance=perf)
        one_take = isyn.render_events(p, events, sr=8000, performance={})
        n = int(0.4 * 8000)
        first = np.abs(with_takes[:n] - one_take[:n]).max()     # take 0 is the plain strike
        second = np.abs(with_takes[int(1.2 * 8000):int(1.2 * 8000) + n]
                        - one_take[int(1.2 * 8000):int(1.2 * 8000) + n]).max()
        self.assertLess(first, 1e-6, 'the first note of a line is the first take')
        self.assertGreater(float(second), 1e-4, 'the repeat takes the next variant')

    def test_a_slurred_pair_differs_from_a_struck_pair(self):
        p = isyn.preset('violin')
        events = [dict(t=0.0, dur=0.6, p=60, v=100), dict(t=0.6, dur=0.6, p=62, v=100, art='legato')]
        perf = {'legato': {'window_s': 0.05, 'articulations': {'legato'}}}
        joined = isyn.render_events(p, events, sr=8000, performance=perf)
        struck = isyn.render_events(p, events, sr=8000, performance={})
        self.assertEqual(joined.shape, struck.shape)
        self.assertGreater(float(np.abs(joined - struck).max()), 1e-4)


class Gate(unittest.TestCase):
    def setUp(self):
        self.roots = list(presets.PROJECT_ROOTS)
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, 'presets', 'performance'))
        presets.add_project(self.proj)

    def tearDown(self):
        presets.PROJECT_ROOTS[:] = self.roots

    def _rows(self, inst):
        score = {'bpm': 90, 'ts': [4, 4], 'plan': {'sections': []},
                 'tracks': [dict(name='lead', instrument=inst, role='melody',
                                 notes=[dict(t=0, d=1, p=60, v=90), dict(t=1, d=1, p=60, v=90)])]}
        return [r for r in preflight_lint.checks(score, None, lookup=lambda k, n: None,
                                                 patch_range=lambda b, p: None, probe=False)
                if r[1] == 'preflight.performance_features']

    def _write(self, doc):
        with open(os.path.join(self.proj, 'presets', 'performance', 'performance.json'), 'w', encoding='utf-8') as fh:
            json.dump(doc, fh)

    def test_a_model_that_gets_its_variants_passes(self):
        self._write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4}})
        rows = self._rows('synth:marimba')
        self.assertTrue(rows and rows[0][0] == 'PASS', rows)
        self.assertIn('round_robin', rows[0][2])

    def test_a_key_off_asked_of_a_model_is_a_warning_naming_the_reason(self):
        self._write({'name': 'performance', 'character': 'x', 'release': {'enabled': True}})
        rows = self._rows('synth:marimba')
        self.assertTrue(rows and rows[0][0] == 'WARN', rows)
        self.assertIn('no key-off sample', rows[0][2])

    def test_a_legacy_model_asked_for_variants_says_which_engine_to_use(self):
        self._write({'name': 'performance', 'character': 'x', 'round_robin': {'takes': 4}})
        d = os.path.join(self.proj, 'presets', 'instruments')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'legacy_probe.json'), 'w', encoding='utf-8') as fh:
            json.dump(LEGACY, fh)
        rows = self._rows('synth:legacy_probe')
        self.assertTrue(rows and rows[0][0] == 'WARN', rows)
        self.assertIn('instrument/2', rows[0][2])


if __name__ == '__main__':
    unittest.main()
