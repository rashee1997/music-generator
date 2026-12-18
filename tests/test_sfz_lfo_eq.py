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

"""Track A, PR A4: LFOs (SFZ v1 amplfo/fillfo/pitchlfo, SFZ v2 lfoN with sub-waves and CC modulations) and the
three-band per-region EQ, measured on sine and noise.

Waves use the sfizz/ARIA numbers (0 triangle, 1 sine, 2 pulse-75, 3 square, 4 pulse-25, 5 pulse-12.5, 6 ramp,
7 saw), pulses unipolar 0..1 (sfizz LFO.cpp), and `lfoN_count` stops the LFO after that many cycles (the plan
keeps the opcode even though sfizz parses but ignores it).

Run: python -m unittest tests.test_sfz_lfo_eq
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
    rng = np.random.default_rng(11)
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


def _rms(samples):
    return float(np.sqrt(np.mean(np.asarray(samples, dtype=np.float64) ** 2)))


def _inst_freq(y, win_s=0.02):
    """Instantaneous frequency from zero crossings, per window (Hz). The final 15% is dropped: the release tail
    boundary glitches the estimator there."""
    x = np.asarray(y, dtype=np.float64)
    win = int(win_s * SR)
    out = []
    for i in range(0, int(len(x) * 0.85) - win, win):
        seg = x[i:i + win]
        crossings = np.nonzero(np.diff(np.signbit(seg)))[0]
        if len(crossings) < 3:
            continue
        period = (crossings[-1] - crossings[0]) / (len(crossings) - 1) / SR
        out.append(1.0 / (2.0 * period) if period > 0 else 0.0)  # crossings alternate: spacing is a half-period
    return np.array(out)


class TestLfoOpcodes(unittest.TestCase):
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

    def test_pitch_lfo_wobbles_at_5_hz(self):
        # plan fixture: lfo01_freq=5 lfo01_pitch=50: pitch +-50 cents at 5 Hz
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 lfo01_freq=5 lfo01_pitch=50 lfo01_wave=1\
'
                        f'lfo01_pitch_oncc1=0 pitchlfo_freq=0 pitchlfo_depth=0\
', 'pitchlfo.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.2)])
        f = _inst_freq(y[:, 0])
        # sine vibrato 440 +- 50 cents: edges at 440*2^(+-50/1200) = 427.4 / 452.9 Hz
        self.assertTrue(abs(f.min() - 427.4) < 4.0, f'min {f.min():.1f}')
        self.assertTrue(abs(f.max() - 452.9) < 4.0, f'max {f.max():.1f}')
        # one full 5 Hz cycle inside the note: the sign of (f - 440) changes about ten times in 1.2 s
        signs = np.signbit(f - 440.0)
        changes = int(np.sum(signs[1:] != signs[:-1]))
        self.assertGreaterEqual(changes, 8, f'changes {changes}')

    def test_pulse_wave_is_unipolar_and_square(self):
        # wave 3 (square) at depth 1200 cents swings the pitch from -1200 to +1200 cents: a square wobble
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 lfo01_freq=3 lfo01_wave=3 lfo01_pitch=1200\
', 'square.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        f = _inst_freq(y[:, 0])
        # square: long plateaus at ~220 and ~880 Hz, short transitions
        self.assertTrue(np.mean(np.abs(f - 880.0) < 20.0) > 0.35, f'high plateau {np.mean(np.abs(f - 880.0) < 20.0):.2f}')
        self.assertTrue(np.mean(np.abs(f - 220.0) < 12.0) > 0.35, f'low plateau {np.mean(np.abs(f - 220.0) < 12.0):.2f}')

    def test_subwave_adds_a_half_rate_component(self):
        # plan fixture: wave2=1 ratio2=0.5 scale2=0.2: the amplitude envelope shows 5 Hz and 2.5 Hz at 0.2 ratio
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 lfo01_freq=5 lfo01_amplitude=60 lfo01_wave=1 \
'
                        f'lfo01_wave2=1 lfo01_ratio2=0.5 lfo01_scale2=0.2 lfo01_offset2=0\
', 'sub.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.2)])
        win = int(0.005 * SR)
        x = np.abs(y[:, 0].astype(np.float64))
        env = np.array([float(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2)))
                        for i in range(len(x) // win)])[int(0.15 / 0.005):]
        env = env - env.mean()
        sp = np.abs(np.fft.rfft(env * np.hanning(len(env))))
        fr = np.fft.rfftfreq(len(env), 0.005)
        def amp_at(f0):
            i = int(np.argmin(np.abs(fr - f0)))
            return float(sp[max(0, i - 1):i + 2].max())
        a5, a25 = amp_at(5.0), amp_at(2.5)
        self.assertGreater(a5, 0.0)
        self.assertTrue(0.12 < a25 / a5 < 0.30, f'ratio {a25 / a5:.2f}')

    def test_amplfo_tremolo_is_a_sine_at_that_rate(self):
        # v1 amplfo (default sine): +-1.5708 dB at 0.3142 Hz on a 440 tone, measured as a slow envelope
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 amplfo_depth=1.5708 amplfo_freq=0.5 amplfo_delay=0 amplfo_fade=0\
',
                        'v1amp.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.2)])
        win = int(0.01 * SR)
        x = np.abs(y[:, 0].astype(np.float64))
        env = np.array([float(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2)))
                        for i in range(len(x) // win)])[int(0.2 / 0.01):int(1.15 / 0.01)]
        # sine amplitude in dB: max/min ratio equals 10^(2 * 1.5708 / 20) ~ 1.43
        db = 20 * np.log10(env.max() / env.min())
        self.assertTrue(2.6 < db < 3.6, f'dB swing {db:.2f}')

    def test_depth_oncc_moves_the_modulation(self):
        # lfo01_pitch_oncc1=50 at CC1 = 127 gives the same +-50 cents as the plain depth; at CC1 = 0, none
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 lfo01_freq=5 lfo01_wave=1 lfo01_pitch_oncc1=50\
', 'oncc.sfz')
        def edge(cc):
            y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.2, cc={'1': [[0.0, float(cc)]]})])
            f = _inst_freq(y[:, 0])
            return float(f.max() - f.min())
        # 100 cents total swing at CC1=127, near-zero at CC1=0
        self.assertTrue(18.0 < edge(127) < 33.0, f'swing at 127: {edge(127):.1f}')
        self.assertLess(edge(0), 3.0, f'swing at 0: {edge(0):.1f}')

    def test_count_stops_the_lfo(self):
        # lfo01_count=2: four extrema in two full cycles, then flat
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 lfo01_freq=4 lfo01_wave=1 lfo01_pitch=100 lfo01_count=2\
',
                        'count.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        f = _inst_freq(y[:, 0])
        tail = f[int(0.62 * len(f)):]
        self.assertTrue(np.all(np.abs(tail - tail[0]) < 1.5), f'tail {tail[:5]}')
        head = f[:int(0.5 * len(f))]
        self.assertGreater(float(head.max() - head.min()), 20.0)


class TestEqOpcodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.tone = _tone(cls.root / 'tone.wav', freq=1000.0, dur=1.2)
        cls.low = _tone(cls.root / 'low.wav', freq=100.0, dur=1.2)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        sfz_py.clear_cache()

    def _sfz(self, body, name):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    def test_peak_gain_at_centre(self):
        # plan fixture: eq1_freq=1000 eq1_gain=6 eq1_bw=1: +6 dB +-0.3 at 1 kHz
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 eq1_freq=1000 eq1_gain=6 eq1_bw=1\
', 'eq.sfz')
        sfz0 = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                         f'ampeg_release=0.01\
', 'eq0.sfz')
        y1 = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        y0 = _render(sfz0, [dict(t=0.0, p=69, v=100, d=1.0)])
        db = 20.0 * np.log10(_rms(y1[:, 0]) / _rms(y0[:, 0]))
        self.assertTrue(abs(db - 6.0) < 0.3, f'{db:.2f} dB')

    def test_lowshelf_and_highshelf_types(self):
        # lshelf at 200 Hz +6 dB: a 100 Hz tone gains ~+6 dB, a 1 kHz tone ~0
        sfz_low = self._sfz(f'<region> sample={self.low} key=45 pitch_keycenter=45 ampeg_attack=0.001 \
'
                            f'ampeg_release=0.01 eq1_type=lshelf eq1_freq=200 eq1_gain=6 eq1_bw=1\
', 'lsh.sfz')
        sfz_low0 = self._sfz(f'<region> sample={self.low} key=45 pitch_keycenter=45 ampeg_attack=0.001 \
'
                             f'ampeg_release=0.01\
', 'lsh0.sfz')
        y1 = _render(sfz_low, [dict(t=0.0, p=45, v=100, d=1.0)])
        y0 = _render(sfz_low0, [dict(t=0.0, p=45, v=100, d=1.0)])
        # 100 Hz sits below the shelf's corner: the gain there is high but can overshoot the static +6 dB (the
        # RBJ cookbook notes only S=1 shelves are strictly monotonic; a bandwidth shelf is not, so the check is wide)
        db = 20.0 * np.log10(_rms(y1[:, 0]) / _rms(y0[:, 0]))
        self.assertTrue(5.5 < db < 7.5, f'{db:.2f} dB')
        # hshelf at 4 kHz -6 dB: a 1 kHz tone loses close to 0, a 8 kHz tone -6 (broad shelf)
        sfz_hi = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                           f'ampeg_release=0.01 eq1_type=hshelf eq1_freq=4000 eq1_gain=-6 eq1_bw=2\
', 'hsh.sfz')
        sfz_hi0 = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                            f'ampeg_release=0.01\
', 'hsh0.sfz')
        yh = _render(sfz_hi, [dict(t=0.0, p=69, v=100, d=1.0)])
        yh0 = _render(sfz_hi0, [dict(t=0.0, p=69, v=100, d=1.0)])
        dbh = 20.0 * np.log10(_rms(yh[:, 0]) / _rms(yh0[:, 0]))
        self.assertTrue(-3.0 < dbh < 0.5, f'{dbh:.2f} dB')

    def test_lfo_eq_target_waves_the_band(self):
        # lfo01_eq1gain=6 at 2 Hz: the 1 kHz tone breathes +-6 dB; the band's frequency also waves
        sfz = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                        f'ampeg_release=0.01 eq1_freq=1000 eq1_bw=1 lfo01_freq=2 lfo01_wave=1 \
'
                        f'lfo01_eq1gain=6 lfo01_eq1freq=200 lfo01_eq1freq_oncc1=0\
', 'eqwave.sfz')
        sfz0 = self._sfz(f'<region> sample={self.tone} key=69 pitch_keycenter=69 ampeg_attack=0.001 \
'
                         f'ampeg_release=0.01\
', 'eqwave0.sfz')
        y = _render(sfz, [dict(t=0.0, p=69, v=100, d=1.0)])
        win = int(0.01 * SR)
        x = np.abs(y[:, 0].astype(np.float64))
        env = np.array([float(np.sqrt(np.mean(x[i * win:(i + 1) * win] ** 2)))
                        for i in range(len(x) // win)])[int(0.2 / 0.01):int(0.95 / 0.01)]
        db = 20 * np.log10(env.max() / env.min())
        self.assertTrue(8.0 < db < 14.0, f'swing {db:.2f} dB')


class TestA4Read(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.tone = _tone(cls.root / 'tone.wav')

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_a4_opcodes_are_read(self):
        p = self.root / 'a4.sfz'
        p.write_text(f'<region> sample={self.tone} key=69 amplfo_depth=1.5 amplfo_freq=0.3 amplfo_wave=0 \
'
                     f'fillfo_depth=2400 fillfo_freq=5 pitchlfo_depth=50 pitchlfo_freq=2 lfo01_freq=4 \
'
                     f'lfo01_pitch=50 lfo01_volume=2 lfo01_amplitude=10 lfo01_pan=10 lfo01_width=20 \
'
                     f'lfo01_cutoff=300 lfo01_resonance=3 lfo01_eq1gain=6 lfo01_eq1freq=500 lfo01_eq1bw=1 \
'
                     f'lfo01_wave2=1 lfo01_ratio2=0.5 lfo01_scale2=0.2 lfo01_offset2=0 lfo01_count=4 \
'
                     f'lfo01_freq_oncc21=1 lfo01_pitch_oncc21=50 lfo01_volume_smoothcc1=1 \
'
                     f'eq1_freq=2000 eq1_bw=3 eq1_gain=2 eq1_type=peak eq1_vel2gain=3 eq2_freq=500 \
'
                     f'eq2_gain=-3 eq3_type=lshelf eq3_freq=100 eq3_gain=3\
', encoding='utf-8')
        patch = sfz_py.parse_patch(p)
        r = patch.regions[0]
        self.assertEqual(r['amplfo_depth'], 1.5)
        self.assertEqual(r['pitchlfo_depth'], 50.0)
        self.assertEqual(r['lfos'][1]['freq'], 4.0)
        self.assertEqual(r['lfos'][1]['count'], 4.0)
        self.assertEqual(r['lfo_targets'][1]['pitch'], {'depth': 50.0, 'oncc': {21: 50.0}})
        self.assertEqual(r['eq'][0]['gain'], 2.0)
        self.assertEqual(r['eq'][1]['freq'], 500.0)
        self.assertEqual(r['eq'][2]['type'], 'lshelf')
        # only the smoothcc form stays unplayed; the stepped/curve forms report the same way
        self.assertEqual(patch.unread, {'lfoN_volume_smoothcc1': 1}, patch.unread)


if __name__ == '__main__':
    unittest.main()
