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

"""The CPU SFZ renderer: a minimal .sfz fixture rendered to a stereo stem with no external binary.

Run: python -m unittest tests.test_sfz_cpu
"""
import os
import sys
import tempfile
import unittest

import numpy as np
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

SR = 22050


def _fixture(root):
    """A one-region .sfz over a generated sample, and its path."""
    import soundfile as sf
    t = np.arange(int(SR * 0.8)) / SR
    wav = os.path.join(root, 'tone.wav')
    sf.write(wav, (0.5 * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32), SR)
    sfz = os.path.join(root, 'patch.sfz')
    with open(sfz, 'w', encoding='utf-8') as fh:
        fh.write('<group>\nampeg_attack=0.001\nampeg_release=0.15\n'
                 f'<region> sample={wav} key=57 pitch_keycenter=57 lokey=0 hikey=127\n')
    return sfz


def _events(notes):
    ev = [{'t': float(t), 'p': int(p), 'v': int(v), 'dur': float(d)} for t, p, v, d in notes]
    offs = [e['t'] + e['dur'] for e in ev]
    return ev, offs


def _const(v):
    return lambda t: v


class CpuSfz(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.sfz = _fixture(cls._td.name)
        import sfz_cpu
        cls.cpu = sfz_cpu
        # the patch has to look like a registered library to sfz_libs.find_patch
        cls._orig = (sfz_cpu.__dict__.get('_unused'),)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def _render(self, notes, dyn=1.0, tail=1.0, blk=None):
        import sfz_libs
        ev, offs = _events(notes)
        blk = dict({'library': 'fixture', 'patch': 'patch', 'tail_s': tail}, **(blk or {}))
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: Path(self.sfz)
        try:
            return self.cpu.render_track(ev, offs, blk, _const(dyn), SR)
        finally:
            sfz_libs.find_patch = old

    def test_renders_non_silent_stereo_float32(self):
        y = self._render([(0.0, 57, 100, 0.4)])
        self.assertEqual(y.dtype, np.float32)
        self.assertEqual(y.ndim, 2)
        self.assertEqual(y.shape[1], 2)
        self.assertGreater(float(np.abs(y).max()), 1e-4)
        self.assertEqual(len(y), int(round((0.4 + 1.0) * SR)) + 1)

    def test_release_tail_is_rendered_past_note_off(self):
        y = self._render([(0.0, 57, 100, 0.2)], tail=0.8)
        off = int(0.2 * SR)
        tail_energy = float(np.sqrt(np.mean(y[off:off + int(0.2 * SR)] ** 2)))
        self.assertGreater(tail_energy, 1e-5)          # the release rings on after the note-off

    def test_velocity_changes_the_result(self):
        quiet = self._render([(0.0, 57, 20, 0.3)])
        loud = self._render([(0.0, 57, 120, 0.3)])
        self.assertGreater(float(np.abs(loud).max()), float(np.abs(quiet).max()))

    def test_two_notes_are_summed_at_their_onsets(self):
        one = self._render([(0.0, 57, 100, 0.3)])
        two = self._render([(0.0, 57, 100, 0.3), (0.5, 64, 100, 0.3)])
        self.assertGreater(len(two), len(one))                 # the stem runs to the later note's tail
        self.assertGreater(float(np.abs(two[int(0.5 * SR):]).max()), 1e-4)

    def test_render_is_deterministic(self):
        a = self._render([(0.0, 57, 90, 0.3), (0.4, 60, 90, 0.3)])
        b = self._render([(0.0, 57, 90, 0.3), (0.4, 60, 90, 0.3)])
        np.testing.assert_array_equal(a, b)

    def test_available_reports_the_engine(self):
        info = self.cpu.info()
        if info.get('engine') is None:
            self.skipTest(info.get('why'))
        self.assertEqual(info['engine'], 'pysfizz')

    def test_sfz_render_falls_back_to_the_cpu_when_no_binary(self):
        import sfz_libs
        import sfz_render
        ev, offs = _events([(0.0, 57, 100, 0.3)])
        old_block, old_engine = sfz_libs.effective_block, sfz_libs.find_engine
        sfz_libs.effective_block = lambda blk, project=None: dict(blk)
        sfz_libs.find_engine = lambda project=None: None
        old_patch = sfz_libs.find_patch
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: Path(self.sfz)
        try:
            y = sfz_render.render(ev, offs, None, {'library': 'fixture', 'patch': 'patch', 'tail_s': 1.0},
                                  _const(1.0), SR)
        finally:
            sfz_libs.effective_block, sfz_libs.find_engine, sfz_libs.find_patch = old_block, old_engine, old_patch
        self.assertEqual(y.dtype, np.float32)
        self.assertGreater(float(np.abs(y).max()), 1e-4)

    def test_a_missing_patch_raises_the_cpu_error(self):
        import sfz_libs
        old = sfz_libs.find_patch
        ev, offs = _events([(0.0, 57, 100, 0.3)])
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: (_ for _ in ()).throw(LookupError('no such patch'))
        try:
            with self.assertRaises(self.cpu.SfzCpuUnavailable):
                self.cpu.render_track(ev, offs, {'library': 'fixture', 'patch': 'patch'}, _const(1.0), SR)
        finally:
            sfz_libs.find_patch = old


if __name__ == '__main__':
    unittest.main()
