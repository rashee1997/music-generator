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

"""Track A, PR A3: envelope generators by velocity and CC (ampeg velocity terms, _onccN, shapes, start,
ampeg_dynamic, fileg, pitcheg), measured on sine and noise.

Run: python -m unittest tests.test_sfz_envelopes
"""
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


def _tone(path, freq=440.0, dur=1.5, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    y = (0.5 * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    sf.write(str(path), np.stack([y, y], 1), sr)
    return str(path)


def _noise(path, dur=1.5, sr=SR):
    import soundfile as sf
    rng = np.random.default_rng(7)
    x = (0.25 * rng.standard_normal(int(sr * dur))).astype(np.float32)
    sf.write(str(path), np.stack([x, x], 1), sr)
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


def _rms_env(y, win_s=0.005):
    win = int(win_s * SR)
    x = y[:, 0].astype(np.float64)
    n = len(x) // win
    return np.array([float(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2))) for i in range(n)]), win


def _time_to(env, win, level):
    idx = np.nonzero(env >= level)[0]
    return float(idx[0] * win) / SR if len(idx) else float('nan')


class TestEnvelopeOpcodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.tone = _tone(cls.root / 'tone.wav')
        cls.noise = _noise(cls.root / 'noise.wav')

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        sfz_py.clear_cache()

    def _sfz(self, body, name):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    def test_vel2decay_halves_the_decay_at_loud_velocity(self):
        # plan fixture: ampeg_decay=1 ampeg_vel2decay=-0.5: decay to -60 dB is 1.0 s at vel 0, 0.5 s at vel 127
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \n'
                        f'ampeg_decay=1 ampeg_vel2decay=-0.5 ampeg_sustain=0 ampeg_release=0.01\n', 'vel2decay.sfz')
        def decay_time(vel):
            y = _render(sfz, [dict(t=0.0, p=69, v=vel, d=1.2)])
            env, win = _rms_env(y)
            peak = env.max()
            # last time the envelope is at -60 dB (1e-3 of peak) while falling from the peak
            pk = int(np.argmax(env >= 0.99 * peak))
            below = np.nonzero(env[pk:] < 1e-3 * peak)[0]
            return float((pk + below[0]) * win) / SR if len(below) else float('nan')
        lo = decay_time(1)
        hi = decay_time(127)
        self.assertAlmostEqual(lo, 1.0, delta=0.06, msg=f'vel 1 decay {lo}')
        self.assertAlmostEqual(hi, 0.5, delta=0.05, msg=f'vel 127 decay {hi}')

    def test_start_level_and_attack_shape(self):
        # ampeg_start=50: the note begins at half level; attack_shape=4 (k=2) reaches 25% at half the attack
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_start=50 ampeg_attack=0.5 \n'
                        f'ampeg_decay=0.001 ampeg_sustain=100\n', 'start.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        env, win = _rms_env(y)
        peak = env.max()
        first = env[0] / peak
        self.assertAlmostEqual(first, 0.5, delta=0.08, msg=f'first window {first}')
        sfz_shape = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_start=0 ampeg_attack=0.5 \n'
                              f'ampeg_attack_shape=4 ampeg_decay=0.001 ampeg_sustain=100\n', 'shape.sfz')
        y2 = _render(sfz_shape, [dict(t=0.0, p=69, v=100, d=1.0)])
        env2, win2 = _rms_env(y2)
        t25 = _time_to(env2, win2, 0.25 * env2.max())
        # linear reaches 25% at 0.125 s; k=2 (u^2) reaches it at 0.25 s
        y1 = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        t25_lin = _time_to(*(_rms_env(y1)), 0.25 * _rms_env(y1)[0].max())
        self.assertTrue(0.18 < t25 < 0.33, f'shaped 25% at {t25}')
        self.assertGreater(t25, t25_lin + 0.05)

    def test_attack_oncc1_sets_the_attack_from_cc(self):
        # plan fixture: ampeg_attack_oncc1=1 with no base attack: attack 0 s at CC1=0, 1 s at CC1=127
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0 \n'
                        f'ampeg_attack_oncc1=1 ampeg_decay=0.001 ampeg_sustain=100\n', 'attackcc.sfz')
        def t50(cc_val):
            cc = {'1': [[0.0, float(cc_val)]]}
            y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.2, cc=cc)])
            env, win = _rms_env(y)
            return _time_to(env, win, 0.5 * env.max())
        self.assertLess(t50(0), 0.1)
        self.assertTrue(0.35 < t50(127) < 0.65, f'CC1=127 50% at {t50(127)}')

    def test_fileg_rises_the_centroid_over_the_attack(self):
        # plan fixture: fileg_depth=2400 fileg_attack=0.5 on noise: centroid rises over 0.5 s then holds
        sfz = self._sfz(f'<region> sample={self.noise} key=60 pitch_keycenter=60 cutoff=400 fil_type=lpf_2p \n'
                        f'resonance=0 fileg_depth=2400 fileg_attack=0.5 fileg_hold=0.4 fileg_decay=0.001 \n'
                        f'fileg_sustain=100 ampeg_release=0.01\n', 'fileg.sfz')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=1.2)])
        def centroid(a, b):
            seg = y[int(a * SR):int(b * SR), 0].astype(np.float64)
            sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
            fr = np.fft.rfftfreq(len(seg), 1.0 / SR)
            return float((sp * fr).sum() / (sp.sum() + 1e-12))
        c_early = centroid(0.02, 0.15)     # filter still closed (400 Hz, +0 cents of 2400)
        c_late = centroid(0.75, 1.05)      # attack done, held at full depth (400 Hz + 2400 cents = 1600 Hz)
        self.assertGreater(c_late, 1.8 * c_early, f'early {c_early:.0f} late {c_late:.0f}')

    def test_pitcheg_opens_one_semitone_sharp(self):
        # plan fixture: pitcheg_depth=100 pitcheg_decay=0.2: the first 10 ms read one semitone sharp
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 pitcheg_depth=100 \n'
                        f'pitcheg_decay=0.2 pitcheg_sustain=0 ampeg_attack=0.001 ampeg_release=0.01\n', 'pitcheg.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=0.6)])
        seg = y[:int(0.015 * SR), 0].astype(np.float64)
        t_axis = np.arange(len(seg)) / SR
        best = None
        for f in np.arange(430.0, 480.0, 0.5):
            s = np.sin(2 * np.pi * f * t_axis)
            c = np.sin(2 * np.pi * f * t_axis + np.pi / 2)
            resid = seg - (np.dot(seg, s) * s + np.dot(seg, c) * c) / max(np.dot(s, s), 1e-12)
            err = float(np.mean(resid ** 2))
            if best is None or err < best[1]:
                best = (float(f), err)
        expected = 440.0 * 2 ** (100 / 1200.0)
        self.assertTrue(abs(best[0] - expected) < 3.0, f'f0 {best[0]} expected {expected}')

    def test_a3_opcodes_are_read(self):
        sfz = self._sfz(f'<region> sample={self.tone} key=69 ampeg_start=20 ampeg_vel2decay=-0.5 ampeg_dynamic=1 \n'
                        f'ampeg_attack_oncc1=1 fileg_depth=2400 pitcheg_depth=100\n', 'read.sfz')
        patch = sfz_py.parse_patch(sfz)
        self.assertEqual(patch.unread, {})
        r = patch.regions[0]
        self.assertEqual(r['ampeg_start'], 20.0)
        self.assertTrue(r['ampeg_dynamic'])
        self.assertEqual(r['ampeg_attack_oncc'], {1: 1.0})


if __name__ == '__main__':
    unittest.main()
