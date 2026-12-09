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

"""The scoped fixes for a `recorded_wet` part, and the proof that a dry part reads none of them.

Run: python -m unittest tests.test_recorded_wet_dsp
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import mixer                 # noqa: E402
import mix_schema            # noqa: E402
from mix_engine import dsp_utils, placement     # noqa: E402

SR = 44100


def stereo(secs=2.0, f=220.0):
    t = np.arange(int(SR * secs)) / SR
    l = 0.3 * np.sin(2 * np.pi * f * t)
    r = 0.25 * np.sin(2 * np.pi * f * t + 0.9)          # a real side component, not a copy
    return np.stack([l, r], 1).astype(np.float32)


class Send(unittest.TestCase):
    def test_a_dry_part_is_unchanged(self):
        spec = {'reverb': 0.2, 'spatial': {'distance': 1.5}}
        self.assertAlmostEqual(dsp_utils.reverb_send_level(spec), 0.2, places=6)

    def test_a_wet_part_is_scaled_by_one_minus_dryness(self):
        spec = {'reverb': 0.2, 'spatial': {'distance': 1.5}, 'input_dryness': 0.75}
        self.assertAlmostEqual(dsp_utils.reverb_send_level(spec), 0.05, places=6)

    def test_fully_wet_sends_nothing(self):
        spec = {'reverb': 0.2, 'spatial': {'distance': 1.5}, 'input_dryness': 1.0}
        self.assertAlmostEqual(dsp_utils.reverb_send_level(spec), 0.0, places=6)


class StereoRoom(unittest.TestCase):
    def setUp(self):
        # the stereo room is off by default (the space preset is the one room of a piece); these tests are about
        # what the room does to a part when a preset asks for it
        import mix_schema
        self.mx = mixer._install(mix_schema.with_defaults({'stereo_room': {'enabled': True}}))

    def tearDown(self):
        mixer.use_mix(None)

    def test_a_dry_part_takes_part_in_the_room(self):
        spec = {'role': 'melody', 'input_dryness': 0.0}
        self.assertIsNotNone(placement._stereo_room_cfg(self.mx, spec, {}, False, False))

    def test_a_half_wet_part_still_takes_part(self):
        spec = {'role': 'melody', 'input_dryness': 0.3}
        self.assertIsNotNone(placement._stereo_room_cfg(self.mx, spec, {}, False, False))

    def test_a_wet_part_is_skipped(self):
        spec = {'role': 'melody', 'input_dryness': 0.75}
        self.assertIsNone(placement._stereo_room_cfg(self.mx, spec, {}, False, False))


class MidSide(unittest.TestCase):
    """A recorded stereo stem keeps its side image through placement."""

    def tearDown(self):
        mixer.use_mix(None)

    def test_the_side_channel_survives_placement(self):
        x = stereo()
        dry_side = float(np.sqrt(np.mean(((x[:, 0] - x[:, 1]) / 2.0) ** 2)))
        score = {'room': 'none', 'tracks': [{'name': 'v', 'role': 'melody', 'instrument': 'violin',
                                             'input_dryness': 0.3, 'gain_db': 0.0,
                                             'spatial': {'distance': 2.0}}]}
        out = mixer.mix_stems(score, {'v': x}, SR)
        side = float(np.sqrt(np.mean(((out[:, 0] - out[:, 1]) / 2.0) ** 2)))
        mid = float(np.sqrt(np.mean(((out[:, 0] + out[:, 1]) / 2.0) ** 2)))
        # the mix re-levels the stem, so compare the side to the mid rather than to the input level:
        # a folded stem would have no side at all, whatever the gain
        self.assertGreater(side / max(mid, 1e-9), 0.25 * (dry_side / 0.186))
        self.assertGreater(side, 1e-4)


class TailGate(unittest.TestCase):
    def test_the_baked_tail_is_pushed_down(self):
        x = np.full((SR, 2), 1e-3, np.float32)            # -60 dBFS, under the -55 dB floor
        y = dsp_utils.wet_tail_gate(x, SR, {'threshold_db': -55.0, 'release_ms': 10.0, 'ratio': 4.0})
        self.assertLess(float(np.abs(y[-100:]).mean()), 0.5 * float(np.abs(x).mean()))

    def test_programme_material_passes_untouched(self):
        x = np.full((SR, 2), 0.5, np.float32)
        y = dsp_utils.wet_tail_gate(x, SR, {'threshold_db': -55.0, 'release_ms': 10.0, 'ratio': 4.0})
        np.testing.assert_allclose(y, x, atol=1e-6)

    def test_a_tone_above_the_threshold_is_not_chopped_at_its_zero_crossings(self):
        # the first version read the raw sample: every zero crossing of a waveform dropped the gain to nothing
        t = np.arange(SR) / SR
        tone = (10 ** (-40 / 20) * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
        x = np.stack([tone, tone], 1)
        y = dsp_utils.wet_tail_gate(x, SR, {'threshold_db': -55.0, 'release_ms': 120.0, 'ratio': 4.0})
        np.testing.assert_allclose(y[SR // 10:], x[SR // 10:], atol=1e-6)

    def test_a_quiet_tail_is_pushed_down_smoothly_not_pumped(self):
        t = np.arange(SR) / SR
        tone = (10 ** (-70 / 20) * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)
        x = np.stack([tone, tone], 1)
        y = dsp_utils.wet_tail_gate(x, SR, {'threshold_db': -55.0, 'release_ms': 120.0, 'ratio': 4.0})
        seg = np.abs(y[SR // 2:, 0]) / np.maximum(np.abs(x[SR // 2:, 0]), 1e-12)
        on = np.abs(x[SR // 2:, 0]) > 0.5 * float(np.abs(x).max())          # gain read where the tone is not near zero
        g = seg[on]
        self.assertLess(float(np.median(g)), 0.5)                            # pushed down
        self.assertLess(float(g.max() / max(g.min(), 1e-12)), 1.5)          # one steady gain, not a pumping one

    def test_it_never_closes_to_silence(self):
        x = np.full((SR, 2), 1e-6, np.float32)
        y = dsp_utils.wet_tail_gate(x, SR, {'threshold_db': -55.0, 'release_ms': 10.0, 'ratio': 4.0})
        self.assertGreater(float(np.abs(y).min()), 0.0)


class GainStaging(unittest.TestCase):
    def tearDown(self):
        mixer.use_mix(None)

    def test_a_wet_parts_boost_is_capped(self):
        quiet = (np.ones((SR, 2), np.float32) * 1e-2)
        score = {'room': 'none', 'tracks': [{'name': 'v', 'role': 'melody', 'instrument': 'violin',
                                             'input_dryness': 0.75, 'gain_db': 0.0}]}
        mixer.mix_stems(score, {'v': quiet}, SR)
        gain = mixer.STATE.get('gain', {}).get('v')
        cap = float(mix_schema.section(mixer.use_mix('default'), 'recorded_wet')['max_boost_db'])
        self.assertIsNotNone(gain)
        self.assertLessEqual(gain, cap + 1e-6)

    def test_a_dry_parts_boost_is_not_capped_by_the_wet_rule(self):
        # a sine, not a constant: a constant has no crest, so the adaptive crest guard would limit both runs
        # equally and the comparison would say nothing about the wet cap
        t_ax = np.arange(SR) / SR
        quiet = np.stack([np.sin(2 * np.pi * 220.0 * t_ax)] * 2, 1).astype(np.float32) * 1e-2
        score = {'room': 'none', 'tracks': [{'name': 'v', 'role': 'melody', 'instrument': 'violin',
                                             'input_dryness': 0.0, 'gain_db': 0.0}]}
        mixer.mix_stems(score, {'v': quiet}, SR)
        dry = mixer.STATE.get('gain', {}).get('v')
        # the invariant is the comparison, not a magic number: the wet rule caps a recorded part's boost at
        # `recorded_wet.max_boost_db`, and a dry part is lifted further for the same signal
        score['tracks'][0]['input_dryness'] = 0.75
        mixer.mix_stems(score, {'v': quiet}, SR)
        wet = mixer.STATE.get('gain', {}).get('v')
        self.assertGreater(dry, 0.0)
        self.assertGreater(dry, wet)


class SpecProfile(unittest.TestCase):
    def tearDown(self):
        mixer.use_mix(None)

    def test_default_spec_marks_a_bank_dry_and_an_sfz_part_wet(self):
        dry = mixer.default_spec({'instrument': 'violin', 'role': 'melody'})
        self.assertEqual((dry['library_profile'], dry['input_dryness']), ('sf2_dry', 0.0))
        wet = mixer.default_spec({'instrument': 'sfz:vsco/1st Violins', 'role': 'melody'})
        self.assertEqual(wet['library_profile'], 'recorded_wet')
        self.assertGreater(wet['input_dryness'], 0.0)

    def test_a_track_can_override_the_dryness(self):
        spec = mixer.default_spec({'instrument': 'sfz:vsco/1st Violins', 'role': 'melody', 'input_dryness': 0.2})
        self.assertAlmostEqual(spec['input_dryness'], 0.2)


if __name__ == '__main__':
    unittest.main()
