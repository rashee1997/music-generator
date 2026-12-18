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

"""The Rust SFZ engine (sfz_rs.py, crate sfz_core) against sfz_py: the same track rendered by both must null.

Each case is a generated patch exercising one part of the sampler (velocity layers with crossfades and phase-aligned
blending, random and sequence round robin, keyswitches, release samples, loops and auto-loop, filters, sustain pedal,
slurred legato, choke groups, voice stealing, CC1/CC11 crossfade curves, a FLAC sample). Skipped when musicgen_dsp_rs
is not built.

Run: python -m unittest tests.test_sfz_rs
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import sfz_libs  # noqa: E402
import sfz_py  # noqa: E402
import sfz_rs  # noqa: E402

SR = 22050


def _tone(path, freq, dur=0.4, sr=SR, square=False, smpl=None):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    env = np.clip(np.minimum(t / 0.005, (dur - t) / 0.01), 0, 1)
    x = np.sin(2 * np.pi * freq * t)
    if square:
        x = np.sign(x) * 0.6
    y = (0.5 * x * env).astype(np.float32)
    sf.write(str(path), np.stack([y, 0.8 * y], 1) if str(path).endswith('flac') else y, sr)
    if smpl:                                   # append a RIFF smpl chunk with one loop
        import struct
        data = bytearray(Path(path).read_bytes())
        body = struct.pack('<9I', 0, 0, 0, 60, 0, 0, 0, 1, 0) + struct.pack('<6I', 0, 0, smpl[0], smpl[1], 0, 0)
        data += b'smpl' + struct.pack('<I', len(body)) + body
        struct.pack_into('<I', data, 4, len(data) - 8)
        Path(path).write_bytes(bytes(data))
    return str(path)


@unittest.skipIf(not sfz_rs.available(), 'musicgen_dsp_rs is not built with sfz_render_track')
class SfzRustMatchesPython(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        _tone(cls.root / 'a220.wav', 220.0)
        _tone(cls.root / 'a220sq.wav', 220.0, square=True)
        _tone(cls.root / 'b660.wav', 660.0)
        _tone(cls.root / 'c880.flac', 880.0, 0.3)
        _tone(cls.root / 'loop.wav', 330.0, 0.5, smpl=(2000, 8000))
        _tone(cls.root / 'rel.wav', 440.0, 0.15)
        _tone(cls.root / 'long.wav', 220.0, 1.3)
        _tone(cls.root / 'longsq.wav', 220.0, 1.3, square=True)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def _both(self, text, notes, blk=None, dyn=lambda t: np.full(np.shape(t), 0.7) if np.ndim(t) else 0.7):
        sfz = self.root / f'p{abs(hash(text)) % 10**8}.sfz'
        sfz.write_text(text)
        ev = [dict(t=float(n[0]), p=int(n[1]), v=float(n[2]), **(n[4] if len(n) > 4 else {})) for n in notes]
        offs = [float(n[0]) + float(n[3]) for n in notes]
        b = dict({'library': 'fixture', 'patch': 'patch', 'tail_s': 0.6}, **(blk or {}))
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: sfz
        try:
            y_py = sfz_py.render_track(ev, offs, b, dyn, SR)
            y_rs = sfz_rs.render_track(ev, offs, b, dyn, SR)
        finally:
            sfz_libs.find_patch = old
        self.assertEqual(y_py.shape, y_rs.shape)
        peak = float(np.abs(y_py).max())
        self.assertGreater(peak, 1e-3)
        err = float(np.abs(y_py - y_rs).max())
        self.assertLess(err, 2e-4 * max(peak, 1.0), f'max diff {err} over peak {peak}')
        return y_rs

    def test_layers_crossfade_and_phase_align(self):
        self._both('<group> lokey=40 hikey=80 pitch_keycenter=57\n'
                   '<region> sample=a220.wav xfin_lovel=0 xfin_hivel=1 xfout_lovel=40 xfout_hivel=110\n'
                   '<region> sample=a220sq.wav xfin_lovel=40 xfin_hivel=110\n',
                   [(0.0, 57, 30, 0.3), (0.3, 60, 80, 0.3), (0.6, 64, 120, 0.25)])

    def test_round_robin_keyswitch_release(self):
        self._both('<global> sw_lokey=24 sw_hikey=25 sw_default=24\n'
                   '<group> sw_last=24 lokey=40 hikey=80 pitch_keycenter=57 lorand=0 hirand=0.5\n<region> sample=a220.wav\n'
                   '<group> sw_last=24 lokey=40 hikey=80 pitch_keycenter=57 lorand=0.5 hirand=1\n<region> sample=b660.wav pitch_keycenter=69\n'
                   '<group> sw_last=25 lokey=40 hikey=80 pitch_keycenter=81 seq_length=2\n'
                   '<region> seq_position=1 sample=c880.flac\n<region> seq_position=2 sample=a220.wav pitch_keycenter=57\n'
                   '<region> trigger=release sample=rel.wav lokey=40 hikey=80 pitch_keycenter=69 rt_decay=6\n',
                   [(0.0, 57, 90, 0.2), (0.25, 59, 90, 0.2), (0.5, 61, 90, 0.2), (0.75, 25, 90, 0.05),
                    (0.8, 62, 90, 0.2), (1.05, 64, 90, 0.2), (1.3, 57, 90, 0.2, {'art': 'pizz'})],
                   blk={'keyswitches': {'pizz': 24}})

    def test_loops_filter_pedal_bend_choke_steal(self):
        # pedal and polyphony together, with a dynamics curve that moves
        self._both('<region> sample=loop.wav lokey=40 hikey=70 pitch_keycenter=60 cutoff=1500 fil_type=lpf_2p '
                   'resonance=3 ampeg_release=0.2 group=1 off_group=1\n'
                   '<region> sample=a220.wav lokey=71 hikey=90 pitch_keycenter=57 ampeg_attack=0.02 ampeg_release=0.3 pan=40\n',
                   [(0.0, 60, 100, 1.2, {'c': 30}), (0.5, 62, 100, 0.4), (0.6, 75, 70, 0.9), (0.65, 77, 70, 0.9),
                    (0.7, 79, 70, 0.9), (0.75, 81, 70, 0.9), (1.4, 84, 110, 0.5)],
                   blk={'play': {'pedal': True, 'auto_loop': True, 'vel_curve': {'gamma': 0.8}}},
                   dyn=lambda t: 0.4 + 0.3 * np.asarray(t, dtype=np.float64) if np.ndim(t) else 0.4 + 0.3 * float(t))

    def test_a1_filters_velocity_keycentre_and_second_filter(self):
        # fil_veltrack + fil_keycenter changes the cutoff per note; the second filter (a high shelf) is in series
        self._both('<region> sample=a220.wav key=57 pitch_keycenter=57 cutoff=800 fil_type=lpf_2p fil_veltrack=4800 '
                   'fil_keycenter=48 resonance=3 ampeg_release=0.1\n'
                   '<region> sample=b660.wav key=69 pitch_keycenter=69 cutoff=1200 fil_type=lpf_2p fil2_type=hsh '
                   'fil2_keycenter=69 cutoff2=2000 fil2_gain=6 resonance=2 ampeg_release=0.1\n',
                   [(0.0, 57, 40, 0.4), (0.4, 57, 120, 0.4), (0.8, 69, 100, 0.4)])

    def test_a1_cc_cutoff_ramp(self):
        # a CC1 curve drives cutoff_oncc1 over the note (the time-varying filter path, 32-sample blocks)
        self._both('<region> sample=a220.wav key=57 pitch_keycenter=57 cutoff=600 fil_type=lpf_2p '
                   'cutoff_oncc1=3600 resonance=0 ampeg_release=0.1\n'
                   '<region> sample=b660.wav key=69 pitch_keycenter=69 cutoff=900 fil_type=lpf_2p '
                   'cutoff_oncc1=2400 resonance_oncc1=6 ampeg_release=0.1\n',
                   [(0.0, 57, 100, 0.6, {'cc': {'1': [[0.0, 0.0], [0.6, 127.0]]}}),
                    (0.8, 69, 100, 0.5, {'cc': {'1': [[0.0, 127.0], [0.5, 0.0]]}})])

    def test_a2_gain_cc_width_and_volume_hierarchy(self):
        # CC gain and pan/width stage, static width M/S, amp_velcurve-N, hierarchy
        self._both('<global> global_volume=-2 global_amplitude=80\n'
                   '<group> group_volume=-3\n'
                   '<region> sample=a220.wav key=57 pitch_keycenter=57 gain_cc1=-18 amplitude_cc1=40 pan_oncc1=50 '
                   'width_oncc1=60 pan=20 width=120 ampeg_release=0.1\n'
                   '<region> sample=b660.wav key=69 pitch_keycenter=69 amp_velcurve_64=0.25 amp_keytrack=-0.5 '
                   'amp_keycenter=60 pan_veltrack=20 position=10 width=0 ampeg_release=0.1\n',
                   [(0.0, 57, 100, 0.5, {'cc': {'1': [[0.0, 0.0], [0.5, 127.0]]}}),
                    (0.6, 57, 100, 0.4, {'cc': {'1': [[0.0, 127.0]]}}),
                    (1.1, 69, 64, 0.3), (1.5, 69, 127, 0.3)])

    def test_a3_envelopes_vel2_oncc_fileg_pitcheg(self):
        # vel2decay + attack_oncc1 + ampeg_dynamic (frozen vs live CC), fileg on the cutoff, pitcheg on the rate
        self._both('<region> sample=a220.wav key=57 pitch_keycenter=57 ampeg_decay=1 ampeg_vel2decay=-0.5 '
                   'ampeg_sustain=40 ampeg_release=0.1\n'
                   '<region> sample=b660.wav key=69 pitch_keycenter=69 ampeg_attack_oncc1=0.8 ampeg_dynamic=1 '
                   'cutoff=500 fil_type=lpf_2p fileg_depth=1800 fileg_attack=0.3 fileg_decay=0.2 fileg_sustain=50 '
                   'pitcheg_depth=60 pitcheg_decay=0.15 pitcheg_sustain=30\n'
                   '<region> sample=a220sq.wav key=81 pitch_keycenter=81 ampeg_start=30 ampeg_attack=0.2 '
                   'ampeg_attack_shape=4 ampeg_decay_shape=-3 ampeg_release_shape=2 ampeg_sustain=70 ampeg_release=0.1\n',
                   [(0.0, 57, 30, 0.9), (0.9, 57, 127, 0.9),
                    (2.0, 69, 100, 0.8, {'cc': {'1': [[0.0, 0.0], [0.5, 127.0]]}}),
                    (3.0, 81, 90, 0.5)])

    def test_a4_lfos_and_eq(self):
        # pitch/volume/amplitude/pan/width LFOs + filter LFOs + the EQ bands and their lfoN targets
        text = ('<region> sample=a220.wav key=57 pitch_keycenter=57 lfo01_freq=5 lfo01_pitch=50 lfo01_wave=1 '
                'lfo01_volume=2 lfo01_amplitude=30 lfo01_count=8\n'
                '<region> sample=b660.wav key=69 pitch_keycenter=69 amplfo_depth=1.5 amplfo_freq=0.6 '
                'fillfo_depth=1200 fillfo_freq=4 cutoff=800 fil_type=lpf_2p\n'
                '<region> sample=loop.wav key=60 pitch_keycenter=60 lfo01_freq=2 lfo01_pan=40 lfo01_width=30 '
                'lfo01_wave2=0 lfo01_ratio2=0.5 lfo01_scale2=0.2\n'
                '<region> sample=long.wav key=57 pitch_keycenter=57 eq1_freq=1200 eq1_gain=6 eq1_bw=1 '
                'eq2_type=hshelf eq2_freq=4000 eq2_gain=-3 eq3_type=lshelf eq3_freq=200 eq3_gain=4 '
                'lfo01_freq=2.5 lfo01_eq1gain=3 lfo01_eq1freq=300\n')
        self._both(text, [(0.0, 57, 100, 0.9), (1.0, 69, 100, 0.9), (2.0, 60, 100, 0.9), (3.0, 57, 100, 0.9)])

    def test_slurred_legato(self):
        self._both('<region> sample=loop.wav lokey=40 hikey=90 pitch_keycenter=60\n',
                   [(0.0, 60, 90, 0.3, {'art': 'legato'}), (0.3, 62, 90, 0.3, {'art': 'legato'}),
                    (0.6, 64, 90, 0.3, {'art': 'legato'})])

    def test_cc1_curve_crossfades_layers(self):
        text = ('<region> sample=long.wav lokey=40 hikey=80 pitch_keycenter=57 xfin_locc1=0 xfin_hicc1=0 '
                'xfout_locc1=20 xfout_hicc1=110\n'
                '<region> sample=longsq.wav lokey=40 hikey=80 pitch_keycenter=57 xfin_locc1=20 xfin_hicc1=110\n')
        y = self._both(text, [(0.0, 57, 100, 1.0), (1.2, 57, 100, 0.5, {'cc': {'1': [[0, 127]]}})],
                       blk={'cc_curves': {'1': [[0.0, 0.0], [1.0, 127.0]]}})
        # the square layer (odd harmonics) grows as CC1 rises
        def odd(a, b):
            seg = y[int(a * SR):int(b * SR), 0].astype(np.float64)
            sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
            k = int(round(660.0 * len(seg) / SR))
            return float(sp[k - 2:k + 3].max())
        self.assertGreater(odd(0.7, 0.95), 4 * odd(0.02, 0.2))

    def test_a5_voices_and_triggers(self):
        # triggers first/legato, off_by time/normal, delay/delay_random/delay_oncc, offset_random, loop_crossfade,
        # polyphony/note_polyphony/selfmask, sustain_sw/sustain_cc/sustain_lo, count, sw_up/down/previous/vel, CC trigger
        text = ('<global> sw_lokey=20 sw_hikey=30 sw_default=20\n'
                '<group> lokey=40 hikey=80 pitch_keycenter=57\n'
                '<region> sample=a220.wav trigger=first group=1 off_by=1 off_mode=time off_time=0.08 delay=0.01\n'
                '<region> sample=b660.wav trigger=legato group=1 off_by=1 off_mode=time off_time=0.08 delay_random=0.02\n'
                '<region> sample=long.wav key=60 pitch_keycenter=60 offset_random=3000 delay_oncc1=0.05\n'
                '<region> sample=loop.wav key=62 pitch_keycenter=62 loop_mode=loop_continuous loop_start=2000 '
                'loop_end=8000 loop_crossfade=0.05\n'
                '<region> sample=a220.wav key=64 pitch_keycenter=64 group=2 polyphony=1 ampeg_release=0.1\n'
                '<region> sample=b660.wav key=66 pitch_keycenter=66 group=3 note_polyphony=1 note_selfmask=on\n'
                '<region> sample=a220.wav key=68 pitch_keycenter=68 sustain_sw=off\n'
                '<region> sample=b660.wav key=70 pitch_keycenter=70 sustain_cc=64 sustain_lo=0.5\n'
                '<region> sample=long.wav key=72 pitch_keycenter=72 count=2\n'
                '<region> sample=a220.wav key=74 pitch_keycenter=74 sw_down=22\n'
                '<region> sample=b660.wav key=76 pitch_keycenter=76 sw_up=22\n'
                '<region> sample=a220.wav key=78 pitch_keycenter=78 sw_previous=57\n'
                '<region> sample=b660.wav key=80 pitch_keycenter=80 sw_vel=previous\n'
                '<region> sample=long.wav key=-1 pitch_keycenter=60 on_locc64=127 on_hicc64=127\n')
        notes = [(0.0, 57, 90, 0.25), (0.25, 59, 90, 0.25), (0.5, 57, 90, 0.25),
                 (0.8, 60, 100, 0.3, {'cc': {'1': [[0.8, 0.0], [1.1, 127.0]]}}),
                 (1.2, 62, 100, 0.4),
                 (1.7, 64, 100, 0.2), (1.8, 64, 100, 0.2), (1.9, 64, 100, 0.2),
                 (2.2, 66, 100, 0.2), (2.3, 66, 60, 0.2), (2.4, 66, 120, 0.2),
                 (2.7, 68, 100, 0.2), (2.8, 70, 100, 0.2),
                 (3.1, 72, 100, 0.1), (3.3, 72, 100, 0.1), (3.5, 72, 100, 0.1),
                 (3.7, 22, 100, 0.3), (3.8, 74, 100, 0.1), (4.0, 76, 100, 0.1),
                 (4.2, 22, 100, 0.05), (4.3, 76, 100, 0.1),
                 (4.5, 57, 100, 0.1), (4.6, 78, 100, 0.1), (4.7, 78, 100, 0.1),
                 (4.9, 57, 30, 0.1), (5.0, 80, 127, 0.1)]
        blk = {'play': {'pedal': True, 'auto_loop': True, 'same_key': 'stack'},
               'cc_curves': {'64': [[0.0, 0.0], [5.2, 0.0], [5.3, 127.0], [5.5, 127.0], [5.6, 0.0], [6.0, 0.0]]}}
        self._both(text, notes, blk=blk)

    def test_speed(self):
        text = ('<group> lokey=30 hikey=100 pitch_keycenter=57\n'
                '<region> sample=a220.wav xfin_lovel=0 xfin_hivel=1 xfout_lovel=40 xfout_hivel=110 ampeg_release=0.3\n'
                '<region> sample=a220sq.wav xfin_lovel=40 xfin_hivel=110 cutoff=3000 ampeg_release=0.3\n')
        rng = np.random.default_rng(1)
        notes = [(i * 0.05, int(rng.integers(40, 90)), int(rng.integers(20, 127)), 0.3) for i in range(600)]
        sfz = self.root / 'speed.sfz'
        sfz.write_text(text)
        ev = [dict(t=n[0], p=n[1], v=n[2]) for n in notes]
        offs = [n[0] + n[3] for n in notes]
        b = {'library': 'fixture', 'patch': 'patch'}
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: sfz
        try:
            t0 = time.perf_counter()
            sfz_py.render_track(ev, offs, b, lambda t: 0.7, SR)
            t1 = time.perf_counter()
            sfz_rs.render_track(ev, offs, b, lambda t: 0.7, SR)
            t2 = time.perf_counter()
        finally:
            sfz_libs.find_patch = old
        print(f'\n  600 notes, 2 layers: sfz_py {t1 - t0:.2f}s, sfz_rs {t2 - t1:.2f}s ({(t1 - t0) / max(t2 - t1, 1e-6):.1f}x)')


if __name__ == '__main__':
    unittest.main()
