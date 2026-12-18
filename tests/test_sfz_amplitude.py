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

"""Track A, PR A2: gain, amplitude, pan and the volume hierarchy.

  * `gain_cc1=-24`: CC1 at 0 and at 127 differ by 24 dB;
  * `amp_velcurve_64=0.25`: velocity 64 is -12 dB against velocity 127;
  * `width=0`: a stereo sample becomes mono (L == R);
  * `group_volume=-6`: -6 dB against the same patch without it.

Run: python -m unittest tests.test_sfz_amplitude
"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import sfz_libs
import sfz_py

SR = 22050


def _sine(path, freq=440.0, dur=0.5, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    x = (0.4 * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    sf.write(str(path), x, sr)
    return str(path)


def _stereo(path, fl=220.0, fr=880.0, dur=0.5, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    y = np.stack([0.4 * np.sin(2 * np.pi * fl * t), 0.4 * np.sin(2 * np.pi * fr * t)], 1).astype(np.float32)
    sf.write(str(path), y, sr)
    return str(path)


def _render(sfz, notes, blk=None):
    ev = [dict(n) for n in notes]
    offs = [float(n['t']) + float(n['d']) for n in notes]
    b = dict({'library': 'fixture', 'patch': 'p', 'tail_s': 0.2}, **(blk or {}))
    old = sfz_libs.find_patch
    sfz_libs.find_patch = lambda *a, **k: Path(sfz)
    try:
        return sfz_py.render_track(ev, offs, b, lambda t: 1.0, SR)
    finally:
        sfz_libs.find_patch = old


def _rms(y, a=0.05, b=0.4):
    seg = np.asarray(y[int(a * SR):int(b * SR)], dtype=np.float64)
    return float(np.sqrt(np.mean(seg ** 2)))


def _db(x):
    return 20.0 * math.log10(max(x, 1e-12))


class TestAmplitudeAndGain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.sine = _sine(cls.root / 'sine.wav')
        cls.stereo = _stereo(cls.root / 'stereo.wav')

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        sfz_py.clear_cache()

    def _sfz(self, body, name):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    def test_gain_cc1_moves_level_by_24_db(self):
        sfz = self._sfz(f'<region> sample={self.sine} key=57 pitch_keycenter=57 gain_cc1=-24 ampeg_release=0.01\n',
                        'gaincc1.sfz')
        y0 = _render(sfz, [dict(t=0.0, p=57, v=100, d=0.45, cc={'1': [[0.0, 0.0]]})])
        y127 = _render(sfz, [dict(t=0.0, p=57, v=100, d=0.45, cc={'1': [[0.0, 127.0]]})])
        diff = _db(_rms(y127)) - _db(_rms(y0))
        self.assertAlmostEqual(diff, -24.0, delta=0.2, msg=f'level difference {diff:.2f} dB')

    def test_amp_velcurve_64_replaces_veltrack(self):
        sfz = self._sfz(f'<region> sample={self.sine} key=57 pitch_keycenter=57 amp_velcurve_64=0.25 '
                        f'ampeg_release=0.01\n', 'velcurve.sfz')
        y64 = _render(sfz, [dict(t=0.0, p=57, v=64, d=0.45)])
        y127 = _render(sfz, [dict(t=0.0, p=57, v=127, d=0.45)])
        diff = _db(_rms(y64)) - _db(_rms(y127))
        self.assertAlmostEqual(diff, -12.0, delta=0.2, msg=f'vel64 vs 127: {diff:.2f} dB')

    def test_width_zero_makes_channels_equal(self):
        mono = self._sfz(f'<region> sample={self.stereo} key=57 pitch_keycenter=57 width=0 ampeg_release=0.01\n',
                         'width0.sfz')
        wide = self._sfz(f'<region> sample={self.stereo} key=57 pitch_keycenter=57 width=100 ampeg_release=0.01\n',
                         'width100.sfz')
        y = _render(mono, [dict(t=0.0, p=57, v=100, d=0.4)])
        seg = y[int(0.1 * SR):int(0.35 * SR)]
        self.assertLess(float(np.abs(seg[:, 0] - seg[:, 1]).max()), 1e-6)
        yw = _render(wide, [dict(t=0.0, p=57, v=100, d=0.4)])
        segw = yw[int(0.1 * SR):int(0.35 * SR)]
        self.assertGreater(float(np.abs(segw[:, 0] - segw[:, 1]).max()), 0.01)

    def test_group_volume_is_minus_6_db(self):
        plain = self._sfz(f'<region> sample={self.sine} key=57 pitch_keycenter=57 ampeg_release=0.01\n', 'vol0.sfz')
        grp = self._sfz(f'<group> group_volume=-6\n'
                        f'<region> sample={self.sine} key=57 pitch_keycenter=57 ampeg_release=0.01\n', 'volgrp.sfz')
        a = _render(plain, [dict(t=0.0, p=57, v=100, d=0.45)])
        b = _render(grp, [dict(t=0.0, p=57, v=100, d=0.45)])
        diff = _db(_rms(b)) - _db(_rms(a))
        self.assertAlmostEqual(diff, -6.0, delta=0.1, msg=f'group_volume {diff:.2f} dB')

    def test_volume_hierarchy_adds_and_amplitude_multiplies(self):
        base = self._sfz(f'<region> sample={self.sine} key=57 pitch_keycenter=57 ampeg_release=0.01\n', 'h0.sfz')
        hier = self._sfz(f'<global> global_volume=-3 global_amplitude=50\n'
                         f'<master> master_volume=-1 master_amplitude=80\n'
                         f'<group> group_volume=-2 group_amplitude=50\n'
                         f'<region> sample={self.sine} key=57 pitch_keycenter=57 ampeg_release=0.01\n', 'h1.sfz')
        a = _render(base, [dict(t=0.0, p=57, v=100, d=0.45)])
        b = _render(hier, [dict(t=0.0, p=57, v=100, d=0.45)])
        # -3-1-2 dB = -6 dB and amplitude 0.5*0.8*0.5 = 0.2 -> another -13.98 dB
        expected = -6.0 + _db(0.2)
        diff = _db(_rms(b)) - _db(_rms(a))
        self.assertAlmostEqual(diff, expected, delta=0.2, msg=f'hierarchy {diff:.2f} dB vs {expected:.2f}')

    def test_a2_opcodes_are_read(self):
        sfz = self._sfz(f'<group> group_volume=-2\n'
                        f'<region> sample={self.sine} key=57 pitch_keycenter=57 gain_oncc1=-12 amplitude_cc1=50 '
                        f'pan_oncc1=30 width_oncc1=50 amp_keytrack=-0.5 amp_velcurve_64=0.25 amp_random=1 '
                        f'pan_veltrack=10 pan_keytrack=1 position=10 width=80\n', 'a2read.sfz')
        patch = sfz_py.parse_patch(sfz)
        self.assertEqual(patch.unread, {})
        r = patch.regions[0]
        self.assertEqual(r['gain_cc'], {1: -12.0})
        self.assertEqual(r['amp_velcurve'], {64: 0.25})
        self.assertEqual(r['group_volume'], -2.0)
        self.assertEqual(r['width'], 80.0)


if __name__ == '__main__':
    unittest.main()
