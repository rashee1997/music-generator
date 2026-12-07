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

"""The invariant: a single-layer/dry SF2 part runs exactly the chain it ran before the recorded-wet work.

Run: python -m unittest tests.test_sf2_dry_regression
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import family_dsp            # noqa: E402
import mixer                 # noqa: E402
import part_profile          # noqa: E402

SR = 44100


class DryStaysDry(unittest.TestCase):
    def tearDown(self):
        mixer.use_mix(None)

    def test_a_gm_part_resolves_dry(self):
        for tr in ({'instrument': 'piano'}, {'instrument': 'violin', 'role': 'melody'},
                   {'instrument': 'cello', 'audit': {'min_rr': 1}}):
            self.assertFalse(part_profile.is_wet(part_profile.for_track(tr, {})), tr)

    def test_a_gm_spec_carries_no_compensation(self):
        spec = mixer.default_spec({'instrument': 'piano', 'role': 'chord'})
        self.assertEqual(spec['input_dryness'], 0.0)
        self.assertEqual(spec['library_profile'], 'sf2_dry')

    def test_the_wet_reflection_floor_is_not_applied_to_a_dry_part(self):
        """A dry part's early reflections keep the shipped 120 Hz high-pass: `_stereo_room` reads `wet` 0."""
        from mix_engine import placement
        import mix_schema
        # stereo_room is off by default (one room per piece); enable it to test the dry part's reflection band
        mx = mixer._install(mix_schema.with_defaults({'stereo_room': {'enabled': True}}))
        spec = {'role': 'melody', 'input_dryness': 0.0}
        cfg = placement._stereo_room_cfg(mx, spec, {}, False, False)
        self.assertIsNotNone(cfg)
        self.assertEqual(float(cfg['reflection_hpf_hz']), 120.0)


class FamilyLaws(unittest.TestCase):
    """A dry bank gets its treatment from `treatment.apply`; a wet part is never sent there at all."""

    def test_dry_bank_gets_the_treatment(self):
        import render_natural
        import treatment
        calls = []
        old = treatment.apply
        treatment.apply = lambda stem, **kw: (calls.append(kw.get('layers')), stem)[1]
        try:
            x = np.zeros((1000, 2), np.float32)
            y = render_natural._bank_laws(x, {'instrument': 'violin'}, {}, 'melody', [], 0)
        finally:
            treatment.apply = old
        self.assertEqual(calls, ['one'])
        np.testing.assert_allclose(y, x, atol=1e-6)      # the stages ran and the stem came back

    def test_wet_part_bypasses_them(self):
        import render_natural
        import treatment
        calls = []
        old = treatment.apply
        treatment.apply = lambda stem, **kw: (calls.append(1), stem)[1]
        try:
            x = np.zeros((1000, 2), np.float32)
            y = render_natural._bank_laws(x, {'instrument': 'sfz:vsco/vln'}, {}, 'melody', [], 0)
        finally:
            treatment.apply = old
        self.assertEqual(calls, [])
        self.assertIs(y, x)

    def test_wet_track_is_not_sent_to_mechanics(self):
        import render_natural
        self.assertTrue(render_natural._is_wet_track({'instrument': 'sfz:vsco/vln'}, {}))
        self.assertFalse(render_natural._is_wet_track({'instrument': 'violin'}, {}))


if __name__ == '__main__':
    unittest.main()
