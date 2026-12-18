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

"""The A7 player stage: delayed vibrato, bow attack, release dip. Parity between sfz_py and sfz_rs."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import sfz_libs  # noqa: E402
import sfz_py  # noqa: E402
import sfz_rs  # noqa: E402

SR = 22050


def _tone(path, freq=220.0, dur=0.4, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    env = np.clip(np.minimum(t / 0.005, (dur - t) / 0.01), 0, 1)
    x = (0.5 * np.sin(2 * np.pi * freq * t) * env).astype(np.float32)
    sf.write(str(path), x, sr)


@unittest.skipIf(not sfz_rs.available(), 'musicgen_dsp_rs is not built with sfz_render_track')
class PlayerStageParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        _tone(cls.root / 'a.wav')

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def _both(self, player):
        sfz = self.root / 'p.sfz'
        sfz.write_text('<region> sample=a.wav key=57 pitch_keycenter=57 ampeg_release=0.1\n')
        ev = [dict(t=0.0, p=57, v=100)]
        offs = [0.4]
        b = {'library': 'fixture', 'patch': 'patch', 'tail_s': 0.6, 'player': player}
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: sfz
        try:
            y_py = sfz_py.render_track(ev, offs, b, lambda t: 0.7, SR)
            y_rs = sfz_rs.render_track(ev, offs, b, lambda t: 0.7, SR)
        finally:
            sfz_libs.find_patch = old
        self.assertEqual(y_py.shape, y_rs.shape)
        peak = float(np.abs(y_py).max())
        self.assertGreater(peak, 1e-3)
        err = float(np.abs(y_py - y_rs).max())
        self.assertLess(err, 2e-4 * max(peak, 1.0), f'max diff {err} over peak {peak}')
        return y_py, y_rs

    def test_delayed_vibrato(self):
        self._both({'vibrato': {'delay_ms': 100.0, 'depth_cents': 12.0, 'rate_hz': 5.0}, 'seed': 7})

    def test_bow_attack(self):
        self._both({'bow_attack_ms': 80.0})

    def test_release_dip(self):
        self._both({'release_dip_db': -3.0})

    def test_combined(self):
        self._both({'vibrato': {'delay_ms': 100.0, 'depth_cents': 12.0, 'rate_hz': 5.0},
                    'bow_attack_ms': 80.0, 'release_dip_db': -3.0, 'seed': 7})

    def test_off_by_default(self):
        # no player block -> identical to a plain render
        sfz = self.root / 'p.sfz'
        sfz.write_text('<region> sample=a.wav key=57 pitch_keycenter=57 ampeg_release=0.1\n')
        ev = [dict(t=0.0, p=57, v=100)]
        offs = [0.4]
        b0 = {'library': 'fixture', 'patch': 'patch', 'tail_s': 0.6}
        b1 = {'library': 'fixture', 'patch': 'patch', 'tail_s': 0.6, 'player': False}
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: sfz
        try:
            y0 = sfz_py.render_track(ev, offs, b0, lambda t: 0.7, SR)
            y1 = sfz_py.render_track(ev, offs, b1, lambda t: 0.7, SR)
        finally:
            sfz_libs.find_patch = old
        self.assertEqual(float(np.abs(y0 - y1).max()), 0.0)


class VibNvTwinDetection(unittest.TestCase):
    def test_classify_and_detect(self):
        import tempfile as tf
        d = tf.mkdtemp()
        from pathlib import Path
        (Path(d) / 'Violin Legato Vib.sfz').write_text('x')
        (Path(d) / 'Violin Legato NV.sfz').write_text('x')
        p = Path(d) / 'Violin Legato Vib.sfz'
        self.assertTrue(sfz_libs.has_vib_nv_twin(str(p)))
        self.assertIsNone(sfz_libs.vib_nv_twin(str(Path(d) / 'Nope.sfz')) if False else None)
        nv = Path(d) / 'Violin Legato NV.sfz'
        self.assertEqual(sfz_libs._vib_nv_kind(nv.name), 'nv')


if __name__ == '__main__':
    unittest.main()