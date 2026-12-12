# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""Velocity layers: does a part actually reach them, and does it stop flickering at the seam?

The measured complaint these cover: a VSCO string patch has two layers (0-62, 63-127) and the
written violins sat entirely in one, so no widening of the humanizer's velocity spread could
change the timbre. `project_velocities` widens a part until its extremes clear the nearest seam
and keeps it off the seam itself, where a one-step difference between adjacent notes switches
sample and reads as MIDI.
"""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'scripts'))

import sfz_layers  # noqa: E402

TWO = [(0, 62), (63, 127)]


class LayerIndexAndCoverage(unittest.TestCase):
    def test_layer_index_is_inclusive(self):
        self.assertEqual(sfz_layers.layer_index(62, TWO), 0)
        self.assertEqual(sfz_layers.layer_index(63, TWO), 1)
        self.assertEqual(sfz_layers.layer_index(1, TWO), 0)
        self.assertEqual(sfz_layers.layer_index(127, TWO), 1)
        self.assertEqual(sfz_layers.layer_index(0, [(10, 20), (21, 30)]), -1)

    def test_the_most_specific_layer_wins(self):
        """A catch-all 0-127 region beside the real layers must not swallow every note."""
        layers = [(0, 62), (0, 127), (63, 127)]
        self.assertEqual(sfz_layers.layer_index(40, layers), 0)
        self.assertEqual(sfz_layers.layer_index(100, layers), 2)
        self.assertEqual(sfz_layers.layer_index(0, [(0, 127)]), 0)

    def test_coverage_reports_a_pinned_part(self):
        cov = sfz_layers.coverage([70, 75, 80, 85], TWO)
        self.assertTrue(cov['single_layer'])
        self.assertEqual(cov['used_layers'], 1)
        self.assertEqual(cov['counts'], [0, 4])
        self.assertEqual(cov['unhit'], 0)
        self.assertAlmostEqual(cov['entropy_bits'], 0.0, places=6)

    def test_coverage_counts_a_spanning_part(self):
        cov = sfz_layers.coverage([40, 60, 70, 100], TWO)
        self.assertFalse(cov['single_layer'])
        self.assertEqual(cov['counts'], [2, 2])
        self.assertAlmostEqual(cov['entropy_bits'], 1.0, places=6)


class Spread(unittest.TestCase):
    def test_maps_min_to_low_edge_and_max_to_high_edge(self):
        vels = [70.0, 80.0, 90.0]
        out, k = sfz_layers.spread_velocities(vels, TWO)          # margin 2 -> [2, 125]
        self.assertGreater(k, 1.0)
        self.assertAlmostEqual(out[0], 2.0, places=6)
        self.assertAlmostEqual(out[-1], 125.0, places=6)
        self.assertLess(out[0], out[1])
        self.assertLess(out[1], out[2])

    def test_a_part_already_wider_than_the_layers_is_untouched(self):
        vels = [1.0, 60.0, 127.0]
        out, k = sfz_layers.spread_velocities(vels, TWO)
        self.assertEqual(k, 1.0)
        self.assertEqual(out, vels)

    def test_one_layer_or_one_note_is_a_no_op(self):
        self.assertEqual(sfz_layers.spread_velocities([50, 60], [(0, 127)])[1], 1.0)
        self.assertEqual(sfz_layers.spread_velocities([50], TWO)[1], 1.0)

    def test_identical_velocities_do_not_blow_up(self):
        out, _k = sfz_layers.spread_velocities([72, 72, 72], TWO)
        self.assertTrue(all(0 <= v <= 127 for v in out))


class Trim(unittest.TestCase):
    def test_a_part_is_widened_about_its_own_mean_not_re_centred(self):
        vels = [66.0, 68.0, 70.0, 72.0, 74.0]          # mean 70, seam at 62
        out, k = sfz_layers.trim_velocities(vels, TWO)
        self.assertGreater(k, 1.0)
        self.assertAlmostEqual(float(np.mean(out)), 70.0, places=6)   # the dynamic centre is kept
        self.assertLess(min(out), 62.0)                              # and it reaches the soft layer
        self.assertGreater(max(out), 63.0)

    def test_a_part_already_far_from_the_seam_is_untouched(self):
        out, k = sfz_layers.trim_velocities([110.0, 112.0, 114.0], [(0, 39), (40, 79), (80, 127)])
        self.assertEqual(k, 1.0)
        self.assertEqual(out, [110.0, 112.0, 114.0])


class Project(unittest.TestCase):
    def test_seam_is_never_straddled(self):
        """The point of the projection: no note lands one step either side of 62/63."""
        vels = [float(v) for v in range(60, 81)]
        out, k, pushed = sfz_layers.project_velocities(vels, TWO)
        self.assertGreater(k, 1.0)
        self.assertGreater(pushed, 0)
        for v in out:
            self.assertFalse(abs(v - 62.0) < 1e-9, f'{v} sits on the seam')
            self.assertGreaterEqual(v, 2.0)
            self.assertLessEqual(v, 125.0)

    def test_a_note_clear_of_the_seam_is_left_alone(self):
        out, _k, pushed = sfz_layers.project_velocities([50.0, 70.0], TWO, hysteresis=2.5)
        self.assertEqual(pushed, 0)

    def test_span_mode_reaches_the_outer_layers(self):
        out, _k, _p = sfz_layers.project_velocities([70.0, 80.0, 90.0], TWO, mode='span')
        self.assertAlmostEqual(out[0], 2.0, places=6)
        self.assertAlmostEqual(out[-1], 125.0, places=6)


class RenderHook(unittest.TestCase):
    """`layer_span` in an sfz block must reach the MIDI the engine plays."""

    def setUp(self):
        try:
            import pretty_midi  # noqa: F401
        except Exception as exc:                      # the SFZ path needs it anyway
            self.skipTest(f'pretty_midi unavailable: {exc}')

    def _patch(self, tmp):
        path = os.path.join(tmp, 'two_layers.sfz')
        body = ('<group> ampeg_attack=0.001\n'
                '<region> sample=a.wav pitch_keycenter=60 lovel=1 hivel=62\n'
                '<region> sample=b.wav pitch_keycenter=60 lovel=63 hivel=127\n')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(body)
        return path

    def test_velocities_are_projected_and_reported(self):
        import tempfile

        import sfz_render
        with tempfile.TemporaryDirectory() as tmp:
            path = self._patch(tmp)
            ev = [dict(t=0.1 * i, p=60, v=v, art='staccato')
                  for i, v in enumerate([68, 69, 70, 71, 72, 73])]
            offs = [e['t'] + 0.08 for e in ev]
            pm = sfz_render.midi_for(ev, offs, dict(cc='none', layer_span='trim'), lambda t: 1.0,
                                     'two_layers', patch_path=path)
            vels = [n.velocity for n in pm.instruments[0].notes]
            self.assertEqual(len(vels), len(ev))
            self.assertTrue(any(v < 62 for v in vels) and any(v > 63 for v in vels),
                            f'part did not reach both layers: {vels}')
            for v in vels:
                self.assertFalse(abs(v - 62) <= 2, f'{v} sits on the seam')
            self.assertIsNotNone(pm._layer_span)
            self.assertEqual(pm._layer_span['mode'], 'trim')

    def test_without_the_key_the_written_velocity_is_kept(self):
        import tempfile

        import sfz_render
        with tempfile.TemporaryDirectory() as tmp:
            path = self._patch(tmp)
            ev = [dict(t=0.1 * i, p=60, v=v, art='staccato') for i, v in enumerate([68, 69, 70])]
            offs = [e['t'] + 0.08 for e in ev]
            pm = sfz_render.midi_for(ev, offs, dict(cc='none'), lambda t: 1.0, 'two_layers',
                                     patch_path=path)
            self.assertEqual([n.velocity for n in pm.instruments[0].notes], [68, 69, 70])
            self.assertIsNone(pm._layer_span)


class Boundaries(unittest.TestCase):
    def test_boundaries_are_the_upper_edge_of_each_layer_but_the_last(self):
        self.assertEqual(sfz_layers.layer_boundaries(TWO), [62.0])
        self.assertEqual(sfz_layers.layer_boundaries([(0, 39), (40, 79), (80, 127)]), [39.0, 79.0])
        self.assertEqual(sfz_layers.layer_boundaries([(0, 127)]), [])


if __name__ == '__main__':
    unittest.main()
