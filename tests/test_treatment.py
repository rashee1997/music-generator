# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""One corrective timbre law per part, and no default that colours the music unasked.

`scripts/treatment.py` exists because the render path used to apply a stem-wide tilt and saturator *and* a
per-note family brightness law and saturator to the same stem. Each stage was level-compensated, so no measured
row could see the accumulation. These tests hold the resolution rules, the level invariant, and the mix defaults
that used to room, carve or flatten a piece without being asked.
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, '..', 'scripts')
sys.path.insert(0, SCRIPTS)

import dsp             # noqa: E402
import family_dsp      # noqa: E402
import mix_schema      # noqa: E402
import treatment       # noqa: E402

SR = 44100

BOWED = {'instrument': 'violin', 'family': 'bowed'}          # the family declares velocity_brightness


def _tone(seconds=1.0, db=-18.0, f=220.0):
    t = np.arange(int(SR * seconds)) / SR
    x = (np.sin(2 * np.pi * f * t) * np.sqrt(2) * 10 ** (db / 20)).astype(np.float32)
    return np.stack([x, x], 1)


def _events(n=4, dur=0.2):
    return [dict(t=i * 0.22, dur=dur, p=57 + i, v=30 + 30 * i) for i in range(n)]


def _rms(x):
    return float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2) + 1e-20))


class Plan(unittest.TestCase):
    def test_one_brightness_law_and_one_saturator(self):
        stages, why = treatment.plan('melody', inst_cfg=BOWED)
        self.assertEqual(stages['brightness'], 'family')
        self.assertNotIn('stem-wide dynamic tilt', ' '.join(why))
        # bowed declares velocity_brightness; its drive_k is the family's saturator, so the stem one is out
        self.assertIn(stages['saturation'], ('family', 'off'))
        self.assertEqual(stages['attack'], 'family')

    def test_a_bank_part_with_no_family_gets_the_stem_fallbacks(self):
        stages, _why = treatment.plan('chord', inst_cfg={})
        self.assertEqual(stages['brightness'], 'stem')
        self.assertEqual(stages['saturation'], 'stem')

    def test_a_recorded_library_runs_nothing(self):
        stages, why = treatment.plan('melody', inst_cfg={'instrument': 'vsco_cello'}, layers='recorded')
        self.assertEqual(set(stages.values()), {'off'})
        self.assertEqual(why, [])

    def test_percussion_keeps_its_front(self):
        self.assertEqual(treatment.plan('drum', inst_cfg={})[0]['snap'], 'stem')
        self.assertEqual(treatment.plan('pad', inst_cfg={})[0]['snap'], 'off')

    def test_a_declared_family_wins_over_a_legacy_name(self):
        # the same instrument without the declaration must not get the family law: families.effective() only
        # follows a declaration, and treatment must not invent one
        stages, _why = treatment.plan('melody', inst_cfg={'instrument': 'violin'})
        self.assertEqual(stages['brightness'], 'stem')


class Apply(unittest.TestCase):
    def test_it_never_moves_the_part_in_the_mix(self):
        x = _tone()
        for role, cfg in (('chord', {}), ('melody', BOWED), ('drum', {})):
            y = treatment.apply(x, role=role, inst_cfg=cfg, events=_events(), sr=SR)
            self.assertAlmostEqual(_rms(x), _rms(y), delta=0.02 * _rms(x), msg=role)
            self.assertTrue(np.isfinite(y).all())

    def test_a_recorded_part_is_returned_unchanged(self):
        x = _tone()
        y = treatment.apply(x, role='melody', inst_cfg={}, events=_events(), sr=SR, layers='recorded')
        np.testing.assert_array_equal(x, y)

    def test_the_family_law_replaces_the_stem_law_instead_of_stacking(self):
        x, ev = _tone(), _events()
        # what the renderer used to do: a stem-wide tilt and saturator, then the family laws on top
        old_stack = family_dsp.apply(dsp.enhance_sf2_dynamics(x, sr=SR, role='melody',
                                                              velocity=np.mean([e['v'] for e in ev])),
                                     BOWED, {}, SR, 0, events=ev)
        family_only = family_dsp.apply(x, BOWED, {}, SR, 0, events=ev)
        planned = treatment.apply(x, role='melody', inst_cfg=BOWED, events=ev, sr=SR, match_level=False)
        self.assertFalse(np.allclose(old_stack, planned, atol=1e-4))
        self.assertTrue(np.allclose(family_only, planned, atol=1e-4))


class PolicyFile(unittest.TestCase):
    def test_the_policy_is_data_and_names_every_stage(self):
        doc = treatment.policy()
        self.assertEqual(doc['version'], 'treatment/1')
        for profile in doc['profiles'].values():
            self.assertEqual(set(profile), set(treatment.ORDER))

    def test_the_numbers_are_ranges_a_stage_can_use(self):
        n = treatment.policy()['numbers']
        self.assertTrue(0.0 <= n['stem_tilt']['floor'] <= 1.0)
        self.assertTrue(0.0 <= n['stem_tilt']['curve'] <= 4.0)
        self.assertTrue(0.0 <= n['stem_saturation']['drive'] <= 1.0)
        self.assertTrue(0.0 <= n['stem_saturation']['start'] <= 0.95)


class MixDefaultsDoNotColourTheMusic(unittest.TestCase):
    def setUp(self):
        self.d = mix_schema.with_defaults({'name': 'x', 'character': 'y'})

    def test_nothing_rooms_the_piece_on_its_own(self):
        self.assertFalse(self.d['stereo_room']['enabled'])
        self.assertFalse(self.d['sympathetic_resonance']['auto']['enabled'])
        self.assertFalse(self.d['sympathetic_resonance']['enabled'])

    def test_the_static_carve_is_off_and_its_cap_is_real(self):
        self.assertFalse(self.d['auto_carve']['enabled'])
        self.assertGreater(self.d['spectral']['max_auto_cut_db'], 0.0)

    def test_a_rest_is_a_rest(self):
        self.assertIsNone(self.d['mastering']['rest_dip'])

    def test_loudness_does_not_outrank_the_dynamics(self):
        self.assertGreater(self.d['mastering']['crest_floor_db'], 0.0)

    def test_the_gain_hierarchy_is_a_hierarchy(self):
        gs = self.d['gain_staging']
        self.assertEqual(gs['strategy'], 'adaptive')
        ref = gs['ref_by_role']
        self.assertGreater(ref['melody'], ref['pad'])
        self.assertGreater(ref['bass'], ref['drone'])
        self.assertGreater(gs['crest_preserve_db'], 0.0)

    def test_the_send_is_per_role(self):
        sends = self.d['space']['send_by_role']
        self.assertEqual(sends['bass'], 0.0)
        self.assertLess(sends['drum'], sends['pad'])
        self.assertGreater(sends['default'], 0.0)


class Carve(unittest.TestCase):
    def setUp(self):
        import mixer
        self.mixer = mixer
        mixer.reset_context()

    def tearDown(self):
        self.mixer.reset_context()

    def _specs(self):
        return {'lead': dict(role='melody', eq=[]), 'bed': dict(role='pad', eq=[]),
                'bed2': dict(role='chord', eq=[dict(type='peak', f=2600.0, gain=-2.0, q=1.0)])}

    def test_off_by_default(self):
        specs = self._specs()
        self.mixer.carve_for_lead(specs)
        self.assertEqual(specs['bed']['eq'], [])

    def test_when_asked_it_caps_the_dip_and_never_cuts_twice(self):
        self.mixer._install(mix_schema.with_defaults({'auto_carve': {'enabled': True, 'db': -9.0, 'max_db': 3.0}}))
        specs = self._specs()
        self.mixer.carve_for_lead(specs)
        self.assertEqual([d['gain'] for d in specs['bed']['eq']], [-3.0])          # capped, not -9
        # the chord already has a Q=1 bell at 2.6 kHz, whose skirt covers 2 kHz: no second cut
        self.assertEqual(specs['bed2']['eq'], [dict(type='peak', f=2600.0, gain=-2.0, q=1.0)])

    def test_a_boost_in_the_band_is_not_a_cut(self):
        self.mixer._install(mix_schema.with_defaults({'auto_carve': {'enabled': True}}))
        specs = {'lead': dict(role='melody', eq=[]),
                 'bed': dict(role='pad', eq=[dict(type='peak', f=2000.0, gain=2.0, q=1.0)])}
        self.mixer.carve_for_lead(specs)
        self.assertEqual(len(specs['bed']['eq']), 2)

    def test_an_enabled_dynamic_carve_owns_the_rule(self):
        self.mixer._install(mix_schema.with_defaults({'lead_carve': {'enabled': True},
                                                      'auto_carve': {'enabled': True}}))
        specs = self._specs()
        self.mixer.carve_for_lead(specs)
        self.assertEqual(specs['bed']['eq'], [])


if __name__ == '__main__':
    unittest.main()
