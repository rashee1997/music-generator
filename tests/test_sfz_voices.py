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

"""Track A, PR A5: voice management and triggers (first/legato triggers, choke off_by/off_mode, delay, offset,
loop_crossfade, polyphony, the pedal rules, keyswitch variants and the range gates), measured on sine fixtures.

Run: python -m unittest tests.test_sfz_voices
"""
import os
import struct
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
    return str(path).replace('\\', '/')


def _loop_tone(path, freq=330.0, dur=0.5, smpl=(2000, 8000), sr=SR):
    """A sine with a RIFF `smpl` loop chunk (no crossfade in the file: the loop seam is a phase jump)."""
    import soundfile as sf
    _tone(path, freq, dur)
    data = bytearray(Path(path).read_bytes())
    body = struct.pack('<9I', 0, 0, 0, 60, 0, 0, 0, 1, 0) + struct.pack('<6I', 0, 0, smpl[0], smpl[1], 0, 0)
    data += b'smpl' + struct.pack('<I', len(body)) + body
    struct.pack_into('<I', data, 4, len(data) - 8)
    Path(path).write_bytes(bytes(data))
    return str(path).replace('\\', '/')


def _two_part(path, freqs_a, freqs_b, sr=SR, dur=0.12):
    """A sample that is `freqs_a` for its first 1000 frames and `freqs_b` after: the start offset is readable."""
    import soundfile as sf
    n = int(sr * dur)
    t = np.arange(n) / sr
    f = np.where(np.arange(n) < 1000, freqs_a, freqs_b)
    ph = 2 * np.pi * np.cumsum(f) / sr
    y = (0.5 * np.sin(ph)).astype(np.float32)
    sf.write(str(path), np.stack([y, y], 1), sr)
    return str(path).replace('\\', '/')


def _render(sfz, notes, blk=None, sr=SR):
    ev = [dict(n) for n in notes]
    offs = [float(n['t']) + float(n['d']) for n in notes]
    b = dict({'library': 'fixture', 'patch': 'p', 'tail_s': 0.05}, **(blk or {}))
    old = sfz_libs.find_patch
    sfz_libs.find_patch = lambda *a, **k: Path(sfz)
    try:
        return sfz_py.render_track(ev, offs, b, lambda t: 1.0, sr)
    finally:
        sfz_libs.find_patch = old


def _rms(y, t0, t1, sr=SR):
    seg = np.asarray(y[int(t0 * sr):int(t1 * sr), 0], dtype=np.float64)
    return float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0


def _amp_at(y, freq, t0, t1, sr=SR):
    """Amplitude of `freq` in the window [t0, t1] (Hann-windowed single-bin DFT, normalised to a sine peak)."""
    x = np.asarray(y[int(t0 * sr):int(t1 * sr), 0], dtype=np.float64)
    if len(x) < 8:
        return 0.0
    n = np.arange(len(x))
    w = np.hanning(len(x))
    c = np.sum(x * w * np.exp(-2j * np.pi * freq * n / sr))
    return float(2.0 * abs(c) / np.sum(w))


def _zc_hz(y, t0, t1, sr=SR):
    """Frequency from zero crossings in [t0, t1] (a near-sinusoid segment)."""
    x = np.asarray(y[int(t0 * sr):int(t1 * sr), 0], dtype=np.float64)
    x = x - np.mean(x)
    k = np.nonzero(np.diff(np.signbit(x)))[0]
    if len(k) < 2:
        return 0.0
    period = (k[-1] - k[0]) / (len(k) - 1)
    # account for fractional crossings: parabolic correction on the mean spacing is not needed here
    return float(sr / (2.0 * period))


class TestVoicesAndTriggers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.f440 = _tone(cls.root / 'f440.wav', 440.0)
        cls.f880 = _tone(cls.root / 'f880.wav', 880.0)
        cls.loop = _loop_tone(cls.root / 'loop.wav', 330.0, 0.5, smpl=(2000, 8000))
        cls.step = _two_part(cls.root / 'step.wav', 220.0, 880.0, dur=0.14)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        sfz_py.clear_cache()

    def _sfz(self, body, name='p.sfz'):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    # ---- triggers: first / legato ----------------------------------------------------------------
    def test_first_and_legato_triggers(self):
        # plan fixture: trigger=first (440) and trigger=legato (880). A detached pair plays 440, 440; an
        # overlapped pair plays 440, 880.
        sfz = self._sfz(f'<region> sample={self.f440} key=60 trigger=first ampeg_release=0.01\n'
                        f'<region> sample={self.f880} key=60 pitch_keycenter=60 trigger=legato ampeg_release=0.01\n')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.15), dict(t=0.3, p=60, v=100, d=0.15)])
        self.assertLess(abs(_zc_hz(y, 0.03, 0.12) - 440.0), 12.0)
        self.assertLess(abs(_zc_hz(y, 0.33, 0.42) - 440.0), 12.0)
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.3), dict(t=0.2, p=60, v=100, d=0.15)])
        self.assertLess(abs(_zc_hz(y, 0.03, 0.15) - 440.0), 12.0)     # the first note is the first-trigger region
        self.assertLess(abs(_zc_hz(y, 0.32, 0.42) - 880.0), 20.0)     # the held note makes the second one legato
        self.assertGreater(_amp_at(y, 880.0, 0.22, 0.30), 0.05)        # the legato sample starts at its onset
        self.assertLess(_amp_at(y, 880.0, 0.03, 0.15), 0.002)

    # ---- choke: off_by / off_mode / off_time -----------------------------------------------------
    def test_off_by_time_choke(self):
        # plan fixture: group=1 off_by=1 off_mode=time off_time=0.1: the first note is gone 0.1 s after the second
        # starts (+-5 ms). Region 1 (key 60, 440 Hz) is choked by the group-1 voice of region 2 (key 62, 880 Hz).
        sfz = self._sfz(f'<region> sample={self.f440} key=60 group=1 off_by=1 off_mode=time off_time=0.1 ampeg_release=1\n'
                        f'<region> sample={self.f880} key=62 pitch_keycenter=62 group=1 ampeg_release=0.05\n')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.9), dict(t=0.2, p=62, v=100, d=0.4)])
        a0 = _amp_at(y, 440.0, 0.05, 0.15)
        self.assertGreater(a0, 0.3)
        # linear fade from 0.2 to 0.3: the 440 amplitude at 0.25 is about half, and gone after 0.305
        a_mid = _amp_at(y, 440.0, 0.235, 0.265)
        self.assertTrue(0.25 * a0 < a_mid < 0.75 * a0, f'mid {a_mid} of {a0}')
        self.assertLess(_amp_at(y, 440.0, 0.308, 0.34), 0.01 * a0)
        # the same region with off_mode=fast (default) is gone within 6 ms of the second note
        sfz_fast = self._sfz(f'<region> sample={self.f440} key=60 group=1 off_by=1 ampeg_release=1\n'
                             f'<region> sample={self.f880} key=62 pitch_keycenter=62 group=1 ampeg_release=0.05\n', 'fast.sfz')
        yf = _render(sfz_fast, [dict(t=0.0, p=60, v=100, d=0.9), dict(t=0.2, p=62, v=100, d=0.4)])
        self.assertLess(_amp_at(yf, 440.0, 0.21, 0.24), 0.01 * a0)
        # off_mode=normal takes the region's own release (1 s here): the 440 voice is still there 0.25 s later
        sfz_norm = self._sfz(f'<region> sample={self.f440} key=60 group=1 off_by=1 off_mode=normal ampeg_release=1\n'
                             f'<region> sample={self.f880} key=62 pitch_keycenter=62 group=1 ampeg_release=0.05\n', 'norm.sfz')
        yn = _render(sfz_norm, [dict(t=0.0, p=60, v=100, d=0.9), dict(t=0.2, p=62, v=100, d=0.4)])
        self.assertGreater(_amp_at(yn, 440.0, 0.35, 0.45), 0.3 * a0)

    def test_off_group_alias_still_plays_and_is_reported(self):
        before = sfz_py.STATS.get('off_group_alias', 0)
        sfz = self._sfz(f'<region> sample={self.f440} key=60 group=1 off_group=1 ampeg_release=1\n'
                        f'<region> sample={self.f880} key=62 pitch_keycenter=62 group=1 ampeg_release=0.05\n')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.9), dict(t=0.2, p=62, v=100, d=0.4)])
        self.assertGreater(_amp_at(y, 440.0, 0.05, 0.15), 0.3)
        self.assertLess(_amp_at(y, 440.0, 0.22, 0.3), 0.01)          # the alias chokes like off_by
        self.assertEqual(sfz_py.STATS.get('off_group_alias', 0) - before, 1)

    # ---- note start: delay / delay_random / delay_onccN ------------------------------------------
    def test_delay_and_delay_random(self):
        # plan fixture: delay=0.04: the onset is 40 ms late (+-1 ms)
        sfz = self._sfz(f'<region> sample={self.f440} key=60 delay=0.04\n')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.25)])
        k = np.nonzero(np.abs(y[:, 0]) > 1e-3)[0]
        self.assertLess(abs(k[0] / SR - 0.04), 0.001)
        # delay_oncc1=0.1 at CC1=64 adds 0.1 * 64/127 = 0.0504 s
        sfz = self._sfz(f'<region> sample={self.f440} key=60 delay_oncc1=0.1\n', 'dcc.sfz')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.25)], blk={'controls': {'1': 64}})
        k = np.nonzero(np.abs(y[:, 0]) > 1e-3)[0]
        self.assertLess(abs(k[0] / SR - 0.1 * 64 / 127.0), 0.001)
        # delay_random=0.05: the onset falls in 0..0.05 s, and a second render gives the same onset
        sfz = self._sfz(f'<region> sample={self.f440} key=60 delay_random=0.05\n', 'dr.sfz')
        y1 = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.25)])
        y2 = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.25)])
        k = np.nonzero(np.abs(y1[:, 0]) > 1e-3)[0]
        self.assertTrue(0.0 <= k[0] / SR <= 0.05 + 1e-6, k[0] / SR)
        self.assertTrue(np.array_equal(y1, y2))

    # ---- offset_random -------------------------------------------------------------------------
    def test_offset_random_spread_and_repeat(self):
        # plan fixture: offset_random=1000 with 16 hits: the start offsets spread over 0..1000 samples and the
        # same spread comes out on a second render. The sample is 220 Hz for its first 1000 frames, 880 Hz after, so
        # the switch time reads the start offset: offset = 1000 - t_switch * sr.
        sfz = self._sfz(f'<region> sample={self.step} key=60 ampeg_release=0.01\n')
        notes = [dict(t=0.25 * k, p=60, v=100, d=0.1) for k in range(16)]
        sfz_o = self._sfz(f'<region> sample={self.step} key=60 offset_random=1000 ampeg_release=0.01\n', 'or.sfz')

        def offsets(y):
            out = []
            for k in range(16):
                base = 0.25 * k
                ts = None
                for j in range(1, 104):
                    t0 = base + j * 0.0005
                    if _zc_hz(y, t0, t0 + 0.002) > 500:
                        ts = t0
                        break
                self.assertIsNotNone(ts, f'no switch in hit {k}')
                out.append(1000.0 - (ts - base) * SR)
            return out

        y1 = _render(sfz_o, notes)
        y2 = _render(sfz_o, notes)
        off1, off2 = offsets(y1), offsets(y2)
        self.assertEqual(off1, off2)
        self.assertLess(min(off1), 150.0)
        self.assertGreater(max(off1), 850.0)
        self.assertTrue(all(-70.0 <= o <= 1070.0 for o in off1))
        # without offset_random every hit starts at the sample start (the switch is at 1000 samples: offset 0)
        y0 = _render(sfz, notes)
        self.assertLess(abs(offsets(y0)[0]), 70.0)

    # ---- loop_crossfade ------------------------------------------------------------------------
    def test_loop_crossfade_smooths_the_seam(self):
        body = ('<region> sample={s} key=60 pitch_keycenter=60 loop_mode=loop_continuous loop_start=2000 '
                'loop_end=8000 loop_crossfade=0.05 ampeg_release=0.01\n')
        sfz = self._sfz(body.format(s=self.loop), 'lc.sfz')
        sfz_no = self._sfz(body.replace(' loop_crossfade=0.05', '').format(s=self.loop), 'lc0.sfz')
        notes = [dict(t=0.0, p=60, v=100, d=0.8)]
        y = _render(sfz, notes)
        y0 = _render(sfz_no, notes)
        d = np.abs(np.diff(y[int(0.1 * SR):int(0.6 * SR), 0].astype(np.float64)))
        d0 = np.abs(np.diff(y0[int(0.1 * SR):int(0.6 * SR), 0].astype(np.float64)))
        self.assertGreater(d0.max(), 0.1)                 # the un-crossfaded loop jumps at the seam
        self.assertLess(d.max(), 0.5 * d0.max())          # the equal-power crossfade closes it

    # ---- pedal rules: sustain_sw / sustain_cc / sustain_lo ---------------------------------------
    def test_sustain_sw_off_ignores_the_pedal(self):
        sfz = self._sfz(f'<region> sample={self.f440} key=60 ampeg_release=0.02 sustain_sw=off\n'
                        f'<region> sample={self.f880} key=62 pitch_keycenter=62 ampeg_release=0.02\n')
        blk = {'play': {'pedal': True}}
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.1), dict(t=0.5, p=62, v=100, d=0.1)], blk=blk)
        self.assertGreater(_amp_at(y, 440.0, 0.02, 0.09), 0.2)
        self.assertLess(_amp_at(y, 440.0, 0.2, 0.4), 0.002)          # sustain_sw=off: the written off holds
        self.assertGreater(_amp_at(y, 880.0, 0.52, 0.58), 0.2)
        y2 = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.1), dict(t=0.5, p=62, v=100, d=0.1)], blk={})
        self.assertLess(_amp_at(y2, 440.0, 0.2, 0.4), 0.002)         # no pedal: the same short note

    def test_sustain_cc_and_lo(self):
        sfz = self._sfz(f'<region> sample={self.f440} key=60 ampeg_release=0.02 sustain_cc=1 sustain_lo=100\n')
        notes = [dict(t=0.0, p=60, v=100, d=0.1), dict(t=0.5, p=64, v=100, d=0.1)]
        # CC1 at 127 (>= sustain_lo 100) holds the pedal down: the phrase-gap rule keeps the note sounding
        y = _render(sfz, notes, blk={'play': {'pedal': True}, 'controls': {'1': 127}})
        self.assertGreater(_amp_at(y, 440.0, 0.2, 0.4), 0.1)
        # CC1 at 40 (< sustain_lo 100) reads as pedal-up: the note ends at its written off
        y2 = _render(sfz, notes, blk={'play': {'pedal': True}, 'controls': {'1': 40}})
        self.assertLess(_amp_at(y2, 440.0, 0.2, 0.4), 0.002)

    # ---- keyswitch variants and count ------------------------------------------------------------
    def test_count_plays_n_times(self):
        sfz = self._sfz(f'<region> sample={self.f440} key=60 pitch_keytrack=0 count=2 ampeg_release=0.01\n')
        notes = [dict(t=0.3 * k, p=60, v=100, d=0.1) for k in range(4)]
        y = _render(sfz, notes)
        for k in (0, 1):
            self.assertGreater(_rms(y, 0.3 * k + 0.02, 0.3 * k + 0.09), 0.05)
        for k in (2, 3):
            self.assertLess(_rms(y, 0.3 * k + 0.02, 0.3 * k + 0.09), 0.002)

    def test_sw_previous_and_sw_vel(self):
        sfz = self._sfz(f'<region> sample={self.f440} lokey=60 hikey=65 pitch_keytrack=0 sw_previous=60 '
                        f'ampeg_release=0.01\n')
        notes = [dict(t=0.0, p=60, v=100, d=0.1), dict(t=0.3, p=62, v=100, d=0.1), dict(t=0.6, p=62, v=100, d=0.1)]
        y = _render(sfz, notes)
        self.assertLess(_rms(y, 0.02, 0.09), 0.002)          # no previous note: does not play
        self.assertGreater(_rms(y, 0.32, 0.39), 0.05)        # previous note was 60: plays
        self.assertLess(_rms(y, 0.62, 0.69), 0.002)          # previous note was 62: does not play
        # sw_vel=previous: the voice's velocity is the previous note's (a quiet predecessor makes the voice quiet)
        sfz2 = self._sfz(f'<region> sample={self.f440} lokey=60 hikey=65 pitch_keytrack=0 sw_vel=previous '
                         f'ampeg_release=0.01\n', 'swv.sfz')
        sfz3 = self._sfz(f'<region> sample={self.f440} lokey=60 hikey=65 pitch_keytrack=0 ampeg_release=0.01\n', 'swc.sfz')
        n2 = [dict(t=0.0, p=60, v=30, d=0.1), dict(t=0.3, p=62, v=127, d=0.1)]
        yp = _render(sfz2, n2)
        yc = _render(sfz3, n2)
        self.assertGreater(_rms(yc, 0.33, 0.39), 0.2)
        self.assertLess(_rms(yp, 0.33, 0.39), 0.4 * _rms(yc, 0.33, 0.39))

    def test_sw_up_and_sw_down(self):
        # sw_down=62: the region plays only while the key 62 is held; sw_up=62: plays only while it is not held
        notes = [dict(t=0.0, p=62, v=100, d=0.5), dict(t=0.2, p=60, v=100, d=0.1), dict(t=0.7, p=60, v=100, d=0.1)]
        down = self._sfz(f'<region> sample={self.f440} key=60 pitch_keytrack=0 sw_down=62 ampeg_release=0.01\n', 'down.sfz')
        yd = _render(down, notes)
        self.assertGreater(_rms(yd, 0.22, 0.29), 0.05)        # key 62 held: sw_down plays
        self.assertLess(_rms(yd, 0.72, 0.79), 0.002)          # key 62 released: sw_down does not play
        up = self._sfz(f'<region> sample={self.f440} key=60 pitch_keytrack=0 sw_up=62 ampeg_release=0.01\n', 'up.sfz')
        yu = _render(up, notes)
        self.assertLess(_rms(yu, 0.22, 0.29), 0.002)          # key 62 held: sw_up does not play
        self.assertGreater(_rms(yu, 0.72, 0.79), 0.05)        # key 62 released: sw_up plays

    # ---- polyphony / note_polyphony / note_selfmask ----------------------------------------------
    def test_region_polyphony_steals_the_oldest(self):
        sfz = self._sfz('<group> group=1 polyphony=1 ampeg_release=0.05\n'
                        f'<region> sample={self.f440} key=60 pitch_keycenter=60\n'
                        f'<region> sample={self.f880} key=64 pitch_keycenter=64\n')
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.6), dict(t=0.2, p=64, v=100, d=0.3)])
        self.assertGreater(_amp_at(y, 440.0, 0.05, 0.15), 0.3)
        self.assertLess(_amp_at(y, 440.0, 0.22, 0.35), 0.002)      # oldest voice (440) stolen by the 880 note
        self.assertGreater(_amp_at(y, 880.0, 0.22, 0.35), 0.3)

    def test_note_polyphony_and_selfmask(self):
        body = ('<group> key=60 pitch_keycenter=60 pitch_keytrack=0 note_polyphony=1{s}\n'
                f'<region> lovel=100 hivel=127 sample={self.f880} ampeg_release=0.02\n'
                f'<region> lovel=1 hivel=99 sample={self.f440} ampeg_release=0.02\n')
        on = self._sfz(body.format(s=''), 'np_on.sfz')
        off = self._sfz(body.format(s=' note_selfmask=off'), 'np_off.sfz')
        blk = {'play': {'same_key': 'stack'}}        # the engine same-key rule off: note_polyphony decides
        # louder after softer: the louder note steals the softer one (selfmask on)
        y = _render(on, [dict(t=0.0, p=60, v=70, d=0.8), dict(t=0.2, p=60, v=110, d=0.4)], blk=blk)
        self.assertGreater(_amp_at(y, 880.0, 0.25, 0.35), 0.2)
        self.assertLess(_amp_at(y, 440.0, 0.22, 0.35), 0.02)
        # softer after louder: with selfmask on the softer note plays and the louder one stays
        y = _render(on, [dict(t=0.0, p=60, v=110, d=0.8), dict(t=0.2, p=60, v=70, d=0.4)], blk=blk)
        self.assertGreater(_amp_at(y, 880.0, 0.3, 0.45), 0.2)
        self.assertGreater(_amp_at(y, 440.0, 0.3, 0.45), 0.1)
        # note_selfmask=off: the softer note steals the louder one regardless of velocity
        y = _render(off, [dict(t=0.0, p=60, v=110, d=0.8), dict(t=0.2, p=60, v=70, d=0.4)], blk=blk)
        self.assertLess(_amp_at(y, 880.0, 0.3, 0.45), 0.02)
        self.assertGreater(_amp_at(y, 440.0, 0.3, 0.45), 0.1)

    # ---- CC-triggered regions and range gates ----------------------------------------------------
    def test_cc_trigger_and_range_gates(self):
        # on_locc64=127 on_hicc64=127 key=-1: the region plays when CC64 enters 127 and follows the curve
        sfz = self._sfz(f'<region> sample={self.f440} key=-1 on_locc64=127 on_hicc64=127 pitch_keycenter=60 '
                        f'ampeg_release=0.01\n')
        y = _render(sfz, [dict(t=0.0, p=50, v=100, d=0.1), dict(t=0.6, p=50, v=100, d=0.1)],
                    blk={'cc_curves': {'64': [[0.0, 0.0], [0.2, 127.0], [0.4, 127.0], [0.5, 0.0], [1.0, 0.0]]}})
        self.assertGreater(_amp_at(y, 440.0, 0.24, 0.38), 0.3)
        self.assertLess(_amp_at(y, 440.0, 0.03, 0.15), 0.002)
        self.assertLess(_amp_at(y, 440.0, 0.52, 0.6), 0.002)
        # lochan=2 hichan=2: a region on another MIDI channel never plays (reported once)
        sfz2 = self._sfz(f'<region> sample={self.f440} key=60 lochan=2 hichan=2\n', 'ch.sfz')
        before = sfz_py.STATS.get('voice_range_channel', 0)
        y2 = _render(sfz2, [dict(t=0.0, p=60, v=100, d=0.1)])
        self.assertLess(_rms(y2, 0.0, 0.1), 1e-6)
        self.assertEqual(sfz_py.STATS.get('voice_range_channel', 0) - before, 1)
        # loprog=5 hiprog=127: program 0 is outside the range
        sfz3 = self._sfz(f'<region> sample={self.f440} key=60 loprog=5 hiprog=127\n', 'pr.sfz')
        y3 = _render(sfz3, [dict(t=0.0, p=60, v=100, d=0.1)])
        self.assertLess(_rms(y3, 0.0, 0.1), 1e-6)
        # lobpm=130: a nominal 120 bpm excludes the region
        sfz4 = self._sfz(f'<region> sample={self.f440} key=60 lobpm=130\n', 'bpm.sfz')
        y4 = _render(sfz4, [dict(t=0.0, p=60, v=100, d=0.1)])
        self.assertLess(_rms(y4, 0.0, 0.1), 1e-6, 'a region outside the nominal tempo range must not play')
        # lobend/hibend are in pitch-bend units (8192 = bend_range_cents): a +100 cent bend is 4096 units
        sfz5 = self._sfz(f'<region> sample={self.f440} key=60 lobend=0 hibend=1000\n', 'bend.sfz')
        y5 = _render(sfz5, [dict(t=0.0, p=60, v=100, d=0.1, c=100.0)])
        self.assertLess(_rms(y5, 0.0, 0.1), 1e-6)
        y6 = _render(sfz5, [dict(t=0.0, p=60, v=100, d=0.1, c=10.0)])
        self.assertGreater(_rms(y6, 0.0, 0.1), 0.05)

    # ---- parser: every A5 opcode is read (no unread report) --------------------------------------
    def test_a5_opcodes_are_read(self):
        p = self._sfz(f'<region> sample={self.f440} key=60 off_mode=time off_time=0.05 off_shape=2 off_by=3 '
                      'delay=0.01 delay_random=0.02 delay_oncc1=0.03 offset_random=50 offset_oncc1=10 '
                      'loop_crossfade=0.05 polyphony=2 note_polyphony=1 note_selfmask=off '
                      'sustain_cc=1 sustain_sw=off sustain_lo=64 count=3 sw_up=61 sw_down=62 sw_previous=60 '
                      'sw_vel=previous sw_lolast=24 sw_hilast=30 lobend=-100 hibend=100 lochan=1 hichan=2 '
                      'lobpm=0 hibpm=500 loprog=0 hiprog=127 on_locc64=0 on_hicc64=127 lohdcc1=0.1 hihdcc1=0.9\n',
                      'read.sfz')
        patch = sfz_py.parse_patch(p)
        self.assertEqual(patch.unread, {})
        r = patch.regions[0]
        self.assertEqual(r['off_mode'], 'time')
        self.assertEqual(r['off_by'], 3)
        self.assertEqual(r['delay_cc'], {1: 0.03})
        self.assertEqual(r['offset_cc'], {1: 10.0})
        self.assertEqual(r['on_locc'], {64: 0.0})
        self.assertEqual(r['on_hicc'], {64: 127.0})
        self.assertEqual(r['lohdcc'], {1: 0.1})
        self.assertEqual(r['hihdcc'], {1: 0.9})
        self.assertEqual(r['sustain_cc'], 1)
        self.assertFalse(r['sustain_sw'])
        self.assertEqual(r['sustain_lo'], 64.0)
        self.assertEqual(r['count'], 3)
        self.assertEqual(r['sw_up'], 61)
        self.assertEqual(r['sw_down'], 62)
        self.assertEqual(r['sw_previous'], 60)
        self.assertEqual(r['sw_vel'], 'previous')
        self.assertEqual(r['sw_lolast'], 24)
        self.assertEqual(r['sw_hilast'], 30)
        self.assertFalse(r['selfmask'])
        self.assertEqual(r['region_polyphony'], 2)
        self.assertEqual(r['note_polyphony'], 1)
        self.assertIn(64, patch.cc_used)


if __name__ == '__main__':
    unittest.main()
