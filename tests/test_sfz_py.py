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

"""The built-in SFZ renderer: parsing, mapping, round robin, keyswitches, loops, release samples and envelopes.

Every fixture is generated here (a sine per sample), so the tests measure the engine's own behaviour, not a library.

Run: python -m unittest tests.test_sfz_py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

SR = 22050


def _write_tone(path, freq, dur=0.3, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    env = np.minimum(1.0, np.minimum(t / 0.005, (dur - t) / 0.01))
    sf.write(path, (0.5 * np.sin(2 * np.pi * freq * t) * np.clip(env, 0, 1)).astype(np.float32), sr)
    return path


def _peak(y, sr, a, b):
    """Dominant frequency of the left channel in [a, b) seconds, by FFT."""
    seg = np.asarray(y[int(a * sr):int(b * sr), 0], dtype=np.float64)
    if len(seg) < 16:
        return 0.0
    sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    return float(np.argmax(sp) * sr / len(seg))


def _rms(y, sr, a, b):
    seg = np.asarray(y[int(a * sr):int(b * sr)], dtype=np.float64)
    return float(np.sqrt(np.mean(seg ** 2))) if seg.size else 0.0


def _const(v):
    return lambda t: v


def _events(notes):
    ev = [{'t': float(t), 'p': int(p), 'v': int(v), 'dur': float(d)} for t, p, v, d in notes]
    return ev, [e['t'] + e['dur'] for e in ev]


class SfzPyEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        root = Path(cls._td.name)
        cls.a220 = str(_write_tone(root / 'a220.wav', 220.0, 0.4))
        cls.b660 = str(_write_tone(root / 'b660.wav', 660.0, 0.4))
        cls.c880 = str(_write_tone(root / 'c880.wav', 880.0, 0.1))
        cls.short = str(_write_tone(root / 'short.wav', 220.0, 0.2))
        import sfz_py
        cls.py = sfz_py

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def _sfz(self, body, name='patch.sfz'):
        root = Path(self._td.name)
        p = root / name
        p.write_text(body, encoding='utf-8')
        return p

    def _render(self, sfz, notes, blk=None, sr=SR):
        import sfz_libs
        ev, offs = _events(notes)
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: Path(sfz)
        try:
            return self.py.render_track(ev, offs, dict({'library': 'fixture', 'patch': 'patch', 'tail_s': 0.6},
                                                      **(blk or {})), _const(1.0), sr)
        finally:
            sfz_libs.find_patch = old

    # ------------------------------------------------------------ mapping and parsing
    def test_renders_a_stereo_float32_stem(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.3)])
        self.assertEqual(y.dtype, np.float32)
        self.assertEqual(y.shape[1], 2)
        self.assertGreater(float(np.abs(y).max()), 1e-3)

    def test_key_names_and_group_inheritance(self):
        sfz = self._sfz('<group> ampeg_attack=0.001 ampeg_release=0.05\n'
                        f'<region> sample={self.a220} key=c4 pitch_keycenter=c4\n')
        patch = self.py.parse_patch(sfz)
        self.assertEqual(len(patch.regions), 1)
        r = patch.regions[0]
        self.assertEqual((r['lokey'], r['hikey'], r['pitch_keycenter']), (60, 60, 60))
        self.assertEqual(r['attack'], 0.001)
        self.assertEqual(r['release'], 0.05)

    def test_include_macros_and_default_path(self):
        root = Path(self._td.name)
        (root / 'samples').mkdir(exist_ok=True)
        _write_tone(root / 'samples' / 'amp.wav', 220.0, 0.2)
        (root / 'regions.sfz').write_text('<region> sample=$S.wav key=57 pitch_keycenter=57\n', encoding='utf-8')
        sfz = self._sfz('<control> default_path=samples/\n#define $S amp\n#include "regions.sfz"\n', name='main.sfz')
        patch = self.py.parse_patch(sfz)
        self.assertEqual(len(patch.regions), 1)
        self.assertTrue(str(patch.regions[0]['sample']).replace('\\', '/').endswith('samples/amp.wav'))

    def test_velocity_selects_the_layer(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 lovel=1 hivel=63\n'
                        f'<region> sample={self.b660} key=57 pitch_keycenter=57 lovel=64 hivel=127\n')
        soft = self._render(sfz, [(0.0, 57, 40, 0.25)])
        loud = self._render(sfz, [(0.0, 57, 110, 0.25)])
        self.assertAlmostEqual(_peak(soft, SR, 0.02, 0.2), 220.0, delta=15.0)
        self.assertAlmostEqual(_peak(loud, SR, 0.02, 0.2), 660.0, delta=20.0)

    def test_pitch_follows_the_keycentre(self):
        sfz = self._sfz(f'<region> sample={self.a220} lokey=0 hikey=127 pitch_keycenter=57\n')
        y = self._render(sfz, [(0.0, 69, 100, 0.25)])          # one octave up: 220 -> 440 Hz
        self.assertAlmostEqual(_peak(y, SR, 0.02, 0.2), 440.0, delta=15.0)

    def test_tune_and_transpose_shift_pitch(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 transpose=12\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.25)])
        self.assertAlmostEqual(_peak(y, SR, 0.02, 0.2), 440.0, delta=15.0)

    # ------------------------------------------------------------ performance features
    def test_round_robin_alternates_regions(self):
        sfz = self._sfz(f'<group> seq_length=2 key=57 pitch_keycenter=57\n'
                        f'<region> sample={self.a220} seq_position=1\n'
                        f'<region> sample={self.b660} seq_position=2\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.2), (0.45, 57, 100, 0.2)])
        self.assertAlmostEqual(_peak(y, SR, 0.02, 0.18), 220.0, delta=15.0)
        self.assertAlmostEqual(_peak(y, SR, 0.47, 0.6), 660.0, delta=20.0)

    def test_keyswitch_selects_the_articulation(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 sw_last=12 sw_lokey=12 sw_hikey=24\n'
                        f'<region> sample={self.b660} key=57 pitch_keycenter=57 sw_last=24 sw_lokey=12 sw_hikey=24\n'
                        f'<region> sample={self.short} key=12 sw_lokey=12 sw_hikey=24\n')
        y = self._render(sfz, [(0.0, 12, 100, 0.05), (0.1, 57, 100, 0.2),
                               (0.4, 24, 100, 0.05), (0.5, 57, 100, 0.2)])
        self.assertAlmostEqual(_peak(y, SR, 0.12, 0.28), 220.0, delta=15.0)
        self.assertAlmostEqual(_peak(y, SR, 0.52, 0.68), 660.0, delta=20.0)

    def test_choke_group_silences_the_earlier_voice(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 off_group=1 ampeg_release=0.01\n'
                        f'<region> sample={self.c880} key=64 pitch_keycenter=64 group=1\n')
        alone = self._render(sfz, [(0.0, 57, 100, 0.8)])
        choked = self._render(sfz, [(0.0, 57, 100, 0.8), (0.2, 64, 100, 0.05)])
        self.assertGreater(_rms(alone, SR, 0.28, 0.38), 1e-3)
        self.assertLess(_rms(choked, SR, 0.28, 0.38), _rms(alone, SR, 0.28, 0.38) * 0.2)

    # ------------------------------------------------------------ sample playback
    def test_loop_sustains_past_the_sample_end(self):
        n = int(0.2 * SR) - 2
        sfz = self._sfz(f'<region> sample={self.short} key=57 pitch_keycenter=57 loop_mode=loop_continuous '
                        f'loop_start=200 loop_end={n}\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.8)])
        self.assertGreater(_rms(y, SR, 0.45, 0.65), _rms(y, SR, 0.05, 0.15) * 0.3)

    def test_release_trigger_plays_after_note_off(self):
        sfz = self._sfz(f'<region> sample={self.short} key=57 pitch_keycenter=57 ampeg_release=0.02\n'
                        f'<region> sample={self.b660} key=57 pitch_keycenter=57 trigger=release\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.15)])
        self.assertGreater(_rms(y, SR, 0.2, 0.3), 1e-4)
        self.assertAlmostEqual(_peak(y, SR, 0.2, 0.3), 660.0, delta=20.0)

    def test_release_envelope_rings_past_note_off(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 ampeg_release=0.25\n')
        y = self._render(sfz, [(0.0, 57, 100, 0.1)])
        self.assertGreater(_rms(y, SR, 0.13, 0.25), 1e-4)

    def test_cutoff_filter_darkens_the_sample(self):
        sfz = self._sfz(f'<region> sample={self.b660} key=57 pitch_keycenter=57 fil_type=lpf_2p cutoff=300\n')
        dark = self._render(sfz, [(0.0, 57, 100, 0.25)])
        plain = self._render(self._sfz(f'<region> sample={self.b660} key=57 pitch_keycenter=57\n',
                                       name='plain.sfz'), [(0.0, 57, 100, 0.25)])
        self.assertLess(_rms(dark, SR, 0.05, 0.2), _rms(plain, SR, 0.05, 0.2) * 0.5)

    def test_amplitude_follows_velocity(self):
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57\n')
        quiet = self._render(sfz, [(0.0, 57, 20, 0.25)])
        loud = self._render(sfz, [(0.0, 57, 120, 0.25)])
        self.assertGreater(_rms(loud, SR, 0.02, 0.2), _rms(quiet, SR, 0.02, 0.2) * 4.0)

    # ------------------------------------------------------------ interface
    def test_a_missing_patch_raises_the_engine_error(self):
        import sfz_libs
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: (_ for _ in ()).throw(LookupError('no such patch'))
        try:
            with self.assertRaises(self.py.SfzPyUnavailable):
                self.py.render_track([{'t': 0.0, 'p': 57, 'v': 100}], [0.3],
                                     {'library': 'fixture', 'patch': 'nope'}, _const(1.0), SR)
        finally:
            sfz_libs.find_patch = old

    def test_a_patch_without_a_sample_is_reported(self):
        import sfz_libs
        sfz = self._sfz('<region> key=57\n', name='empty.sfz')
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda *a, **k: sfz
        try:
            with self.assertRaises(self.py.SfzPyUnavailable):
                self.py.render_track([{'t': 0.0, 'p': 57, 'v': 100}], [0.3],
                                     {'library': 'fixture', 'patch': 'empty'}, _const(1.0), SR)
        finally:
            sfz_libs.find_patch = old

    def test_info_reports_the_builtin_engine(self):
        got = self.py.info()
        self.assertEqual(got['engine'], 'sfz_py')
        self.assertTrue(self.py.available())

    def test_sfz_render_uses_the_builtin_engine_without_a_binary(self):
        import sfz_libs
        import sfz_render
        sfz = self._sfz(f'<region> sample={self.a220} key=57 pitch_keycenter=57 ampeg_release=0.1\n')
        ev, offs = _events([(0.0, 57, 100, 0.3)])
        old_block, old_engine, old_patch = sfz_libs.effective_block, sfz_libs.find_engine, sfz_libs.find_patch
        sfz_libs.effective_block = lambda blk, project=None: dict(blk)
        sfz_libs.find_engine = lambda project=None: None
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: sfz
        try:
            y = sfz_render.render(ev, offs, None, {'library': 'fixture', 'patch': 'patch', 'tail_s': 0.4},
                                  _const(1.0), SR)
        finally:
            sfz_libs.effective_block, sfz_libs.find_engine, sfz_libs.find_patch = old_block, old_engine, old_patch
        self.assertGreater(float(np.abs(y).max()), 1e-4)


if __name__ == '__main__':
    unittest.main()
