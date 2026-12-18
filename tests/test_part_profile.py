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

"""Per-track dry / recorded-wet detection and the hybrid routing it enables.

Run: python -m unittest tests.test_part_profile
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import part_profile            # noqa: E402


class Detection(unittest.TestCase):
    def test_a_plain_gm_part_is_dry(self):
        p = part_profile.for_track({'instrument': 'piano', 'role': 'chord'}, {})
        self.assertEqual(p['mode'], part_profile.MODE_DRY)
        self.assertEqual(p['input_dryness'], 0.0)

    def test_an_sfz_part_is_wet(self):
        for tr in ({'instrument': 'sfz:vsco/strings'}, {'instrument': 'violin', 'sfz': {'library': 'vsco', 'patch': 'v'}}):
            p = part_profile.for_track(tr, {})
            self.assertEqual(p['mode'], part_profile.MODE_WET, tr)
            self.assertEqual(p['source'], 'sfz-backend')
            self.assertGreater(p['input_dryness'], 0.0)

    def test_an_sfz_block_on_the_preset_is_wet(self):
        p = part_profile.for_track({'instrument': 'violin'}, {'sfz': {'library': 'sso', 'patch': 'vln'}})
        self.assertEqual(p['mode'], part_profile.MODE_WET)

    def test_a_known_library_name_is_wet(self):
        p = part_profile.for_track({'instrument': 'violin', 'name': 'VSCO Cello'}, {})
        self.assertEqual(p['mode'], part_profile.MODE_WET)
        self.assertEqual(p['source'], 'library-name')

    def test_a_recorded_room_flag_is_wet(self):
        p = part_profile.for_track({'instrument': 'violin', 'bank_audit': {'recorded_room': True}}, {})
        self.assertEqual(p['mode'], part_profile.MODE_WET)
        self.assertEqual(p['source'], 'bank-recorded-room')

    def test_three_velocity_layers_are_wet(self):
        p = part_profile.for_track({'instrument': 'violin', 'audit': {'min_rr': 3}}, {})
        self.assertEqual(p['mode'], part_profile.MODE_WET)
        self.assertEqual(p['source'], 'bank-layers')

    def test_two_layers_stay_dry(self):
        p = part_profile.for_track({'instrument': 'violin', 'audit': {'min_rr': 2}}, {})
        self.assertEqual(p['mode'], part_profile.MODE_DRY)

    def test_explicit_answers_win(self):
        p = part_profile.for_track({'instrument': 'sfz:vsco/vln', 'library_profile': 'sf2_dry'}, {})
        self.assertEqual((p['mode'], p['input_dryness']), (part_profile.MODE_DRY, 0.0))
        p = part_profile.for_track({'instrument': 'piano', 'input_dryness': 0.4}, {})
        self.assertEqual((p['mode'], p['input_dryness']), (part_profile.MODE_WET, 0.4))

    def test_a_bad_explicit_value_falls_back_to_dry(self):
        p = part_profile.for_track({'instrument': 'piano', 'library_profile': 'nonsense'}, {})
        self.assertEqual(p['mode'], part_profile.MODE_DRY)
        self.assertTrue(p['source'].startswith('error:'))

    def test_dryness_is_clamped(self):
        self.assertEqual(part_profile.for_track({'instrument': 'piano', 'input_dryness': 9.0})['input_dryness'], 1.0)
        self.assertEqual(part_profile.for_track({'instrument': 'piano', 'input_dryness': -2.0})['mode'],
                         part_profile.MODE_DRY)


class ProjectMode(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(part_profile.project_mode([{'mode': 'sf2_dry'}] * 3), 'sf2')
        self.assertEqual(part_profile.project_mode([{'mode': 'recorded_wet'}] * 2), 'vsco')
        self.assertEqual(part_profile.project_mode([{'mode': 'sf2_dry'}, {'mode': 'recorded_wet'}]), 'hybrid')
        self.assertEqual(part_profile.project_mode([]), 'sf2')

    def test_summary_counts_the_rules(self):
        profs = [part_profile.resolve({'instrument': 'piano'}, {}),
                 part_profile.resolve({'instrument': 'sfz:vsco/x'}, {})]
        line = part_profile.summary(profs)
        self.assertIn('hybrid', line)
        self.assertIn('1/2', line)


if __name__ == '__main__':
    unittest.main()


class MeasuredDryness(unittest.TestCase):
    def test_explicit_input_dryness_wins(self):
        p = part_profile.for_track({'instrument': 'violin', 'sfz': {'library': 'vsco2_ce', 'patch': 'v'}, 'input_dryness': 0.4}, {})
        self.assertEqual(p['mode'], part_profile.MODE_WET)
        self.assertAlmostEqual(p['input_dryness'], 0.4, places=2)
        self.assertIn('explicit', p['source'])

    def test_measure_value_is_accepted(self):
        p = part_profile.for_track({'instrument': 'violin', 'sfz': {'library': 'vsco2_ce', 'patch': 'v'}, 'input_dryness': 'measure'}, {})
        self.assertEqual(p['mode'], part_profile.MODE_WET)
        self.assertGreaterEqual(p['input_dryness'], 0.0)
