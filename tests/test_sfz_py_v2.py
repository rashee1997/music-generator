"""The SFZ renderer's v2 behaviours: the defects that made a VSCO 2 CE render sound like a weak FM radio with sudden
silences, each pinned by a measurement on generated fixtures.

  * random round robin (lorand/hirand) plays ONE take per note, not every take at once (stacked takes comb-filter);
  * sw_default selects an articulation before any keyswitch is pressed (a KS patch was silent);
  * a note's `art` selects its keyswitch from the track's `keyswitches` map;
  * locc/hicc and the CC crossfade follow the track's dynamics controller;
  * a sample that runs out under a held note fades instead of holding its last value, and `auto_loop` keeps it going;
  * loop points stored in a WAV `smpl` chunk are read;
  * a repeated pitch releases the voice it replaces; the release floor stops a dead cut at note-off;
  * cubic reads with an anti-alias low-pass keep transposition images down.

Run: python -m unittest tests.test_sfz_py_v2
"""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

SR = 22050


def _tone(path, freq, dur, sr=SR, phase=0.0, amp=0.5, env=True):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    y = amp * np.sin(2 * np.pi * freq * t + phase)
    if env:
        y *= np.clip(np.minimum(t / 0.005, 1.0), 0, 1)
    sf.write(path, y.astype(np.float32), sr)
    return str(path)


def _add_smpl(path, start, end):
    """Append a RIFF `smpl` chunk with one forward loop to a WAV file and fix the RIFF size."""
    raw = bytearray(Path(path).read_bytes())
    body = struct.pack('<9I', 0, 0, 0, 60, 0, 0, 0, 1, 0) + struct.pack('<6I', 0, 0, start, end, 0, 0)
    raw += b'smpl' + struct.pack('<I', len(body)) + body
    raw[4:8] = struct.pack('<I', len(raw) - 8)
    Path(path).write_bytes(bytes(raw))


def _rms(y, sr, a, b):
    seg = np.asarray(y[int(a * sr):int(b * sr)], dtype=np.float64)
    return float(np.sqrt(np.mean(seg ** 2))) if seg.size else 0.0


def _db(x):
    return 20 * np.log10(max(x, 1e-12))


class SfzPyV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        import sfz_py
        cls.py = sfz_py
        cls.t1 = _tone(cls.root / 't1.wav', 440.0, 0.5)
        cls.t2 = _tone(cls.root / 't2.wav', 441.5, 0.5, phase=1.0)
        cls.lo = _tone(cls.root / 'lo.wav', 220.0, 0.5)
        cls.hi = _tone(cls.root / 'hi.wav', 880.0, 0.5)
        cls.short = _tone(cls.root / 'short.wav', 440.0, 0.4)
        cls.looped = _tone(cls.root / 'looped.wav', 441.0, 0.3)
        _add_smpl(cls.looped, 2205, 4410)          # a whole number of 441 Hz cycles: a clean loop

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        self.py.clear_cache()
        self.py.STATS.clear()

    def _sfz(self, body, name):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    def _render(self, sfz, notes, blk=None, dyn=None):
        import sfz_libs
        ev = [{'t': float(t), 'p': int(p), 'v': int(v)} | ({'art': a} if a else {})
              for t, p, v, d, *rest in notes for a in [rest[0] if rest else None]]
        offs = [float(n[0]) + float(n[3]) for n in notes]
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: Path(sfz)
        try:
            return self.py.render_track(ev, offs, dict({'library': 'fixture', 'patch': 'p', 'tail_s': 0.6}, **(blk or {})),
                                        dyn or (lambda t: 1.0), SR)
        finally:
            sfz_libs.find_patch = old

    # ------------------------------------------------------------ random round robin
    def test_lorand_plays_one_take_per_note(self):
        sfz = self._sfz(f'<region> sample={self.t1} key=69 lorand=0 hirand=0.5\n'
                        f'<region> sample={self.t2} key=69 lorand=0.5 hirand=1\n', 'rr.sfz')
        single = self._sfz(f'<region> sample={self.t1} key=69\n', 'one.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 0.3)])
        ref = self._render(single, [(0.0, 69, 100, 0.3)])
        # two takes summed would be ~+6 dB and beat at 1.5 Hz; one take matches a single region
        self.assertLess(abs(_db(_rms(y, SR, 0.05, 0.25)) - _db(_rms(ref, SR, 0.05, 0.25))), 1.0)
        self.assertEqual(self.py.STATS.get('rand_selected'), 1)

    def test_lorand_uses_both_takes_over_a_phrase_deterministically(self):
        sfz = self._sfz(f'<region> sample={self.lo} key=69 pitch_keycenter=69 lorand=0 hirand=0.5\n'
                        f'<region> sample={self.hi} key=69 pitch_keycenter=69 lorand=0.5 hirand=1\n', 'rr2.sfz')
        notes = [(i * 0.3, 69, 100, 0.2) for i in range(12)]
        a = self._render(sfz, notes)
        b = self._render(sfz, notes)
        np.testing.assert_array_equal(a, b)
        peaks = []
        for i in range(12):
            seg = a[int(i * 0.3 * SR) + 200:int((i * 0.3 + 0.2) * SR), 0]
            peaks.append(np.argmax(np.abs(np.fft.rfft(seg))) * SR / len(seg))
        self.assertTrue(any(p < 400 for p in peaks) and any(p > 600 for p in peaks), peaks)

    # ------------------------------------------------------------ keyswitches
    def test_sw_default_sounds_before_any_keyswitch(self):
        sfz = self._sfz(f'<global> sw_lokey=24 sw_hikey=26 sw_default=24\n'
                        f'<region> sample={self.lo} key=69 sw_last=24\n<region> sample={self.hi} key=69 sw_last=25\n',
                        'ks.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 0.3)])
        self.assertGreater(_rms(y, SR, 0.05, 0.25), 0.05)

    def test_note_art_selects_its_keyswitch(self):
        sfz = self._sfz(f'<global> sw_lokey=24 sw_hikey=26 sw_default=24\n'
                        f'<region> sample={self.lo} key=69 pitch_keycenter=69 sw_last=24\n'
                        f'<region> sample={self.hi} key=69 pitch_keycenter=69 sw_last=25\n', 'ks2.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 0.3, 'pizz')], blk={'keyswitches': {'pizz': 25}})
        seg = y[500:int(0.25 * SR), 0]
        f = np.argmax(np.abs(np.fft.rfft(seg))) * SR / len(seg)
        self.assertGreater(f, 600)

    # ------------------------------------------------------------ controllers
    def test_cc_crossfade_follows_the_dynamics_on_modwheel(self):
        sfz = self._sfz(f'<region> sample={self.lo} key=69 pitch_keycenter=69 xfin_locc1=0 xfin_hicc1=0 xfout_locc1=0 xfout_hicc1=127\n'
                        f'<region> sample={self.hi} key=69 pitch_keycenter=69 xfin_locc1=0 xfin_hicc1=127\n', 'xf.sfz')

        def spectrum_ratio(level):
            y = self._render(sfz, [(0.0, 69, 100, 0.4)], blk={'cc': 'modwheel'}, dyn=lambda t: level)
            sp = np.abs(np.fft.rfft(y[1000:8000, 0]))
            fr = np.fft.rfftfreq(7000, 1 / SR)
            return sp[(fr > 800) & (fr < 960)].sum() / (sp[(fr > 200) & (fr < 240)].sum() + 1e-9)
        self.assertGreater(spectrum_ratio(0.95), 10 * spectrum_ratio(0.1))

    def test_locc_range_selects_regions(self):
        sfz = self._sfz(f'<region> sample={self.lo} key=69 locc1=0 hicc1=63\n'
                        f'<region> sample={self.hi} key=69 locc1=64 hicc1=127\n', 'locc.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 0.3)], blk={'controls': {'1': 100}})
        seg = y[500:int(0.25 * SR), 0]
        self.assertGreater(np.argmax(np.abs(np.fft.rfft(seg))) * SR / len(seg), 600)

    # ------------------------------------------------------------ sample end, loops
    def test_a_sample_that_runs_out_fades_and_does_not_hold_dc(self):
        sfz = self._sfz(f'<region> sample={self.short} key=69 ampeg_release=0.5\n', 'out.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 1.2)])
        tail = y[int(0.45 * SR):int(1.5 * SR)]
        self.assertLess(float(np.abs(tail).max()), 1e-6)
        self.assertEqual(self.py.STATS.get('sample_ran_out'), 1)

    def test_auto_loop_keeps_a_long_note_sounding(self):
        sfz = self._sfz(f'<region> sample={self.short} key=69 ampeg_release=0.2\n', 'al.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 1.5)], blk={'play': {'auto_loop': {'min_loop_s': 0.1, 'xfade_s': 0.05}}})
        held = _rms(y, SR, 0.1, 0.3)
        late = _rms(y, SR, 1.1, 1.4)
        self.assertGreater(late, 0.5 * held)
        self.assertEqual(self.py.STATS.get('auto_looped'), 1)

    def test_smpl_chunk_loop_is_read(self):
        self.assertEqual(self.py.smpl_loop(self.looped), (2205, 4410))
        sfz = self._sfz(f'<region> sample={self.looped} key=69\n', 'smpl.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 1.0)])
        self.assertGreater(_rms(y, SR, 0.7, 0.95), 0.2)

    # ------------------------------------------------------------ voice management
    def test_repeated_pitch_releases_the_previous_voice(self):
        sfz = self._sfz(f'<region> sample={self.t1} key=69 ampeg_release=2\n', 'rep.sfz')
        notes = [(0.0, 69, 100, 0.1), (0.15, 69, 100, 0.1)]
        stacked = self._render(sfz, notes, blk={'play': {'same_key': 'stack'}})
        released = self._render(sfz, notes)
        self.assertLess(_rms(released, SR, 0.3, 0.45), 0.8 * _rms(stacked, SR, 0.3, 0.45))
        self.assertEqual(self.py.STATS.get('same_key_released'), 1)

    def test_release_floor_avoids_a_dead_cut(self):
        sfz = self._sfz(f'<region> sample={self.t1} key=69\n', 'nr.sfz')
        y = self._render(sfz, [(0.0, 69, 100, 0.2)], blk={'play': {'min_release_s': 0.1}})
        self.assertGreater(_rms(y, SR, 0.21, 0.25), 0.02)

    def test_polyphony_steals_the_oldest_voice(self):
        sfz = self._sfz(f'<region> sample={self.t1} lokey=0 hikey=127 pitch_keycenter=69 ampeg_release=1\n', 'poly.sfz')
        import sfz_libs
        ev = [{'t': 0.01 * i, 'p': 60 + i, 'v': 100} for i in range(6)]
        offs = [0.4] * 6
        old = sfz_libs.find_patch
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: Path(sfz)
        try:
            self.py.render_track(ev, offs, {'library': 'f', 'patch': 'p', 'tail_s': 0.5}, lambda t: 1.0, SR, polyphony=4)
        finally:
            sfz_libs.find_patch = old
        self.assertEqual(self.py.STATS.get('voices_stolen'), 2)

    # ------------------------------------------------------------ interpolation
    def test_cubic_antialiased_reads_lower_transposition_images(self):
        bright = _tone(self.root / 'bright.wav', 9000.0, 0.5, env=False)
        sfz = self._sfz(f'<region> sample={bright} lokey=0 hikey=127 pitch_keycenter=60\n', 'img.sfz')

        def alias_db(interp):
            y = self._render(sfz, [(0.0, 67, 127, 0.4)], blk={'play': {'interp': interp}})
            sp = np.abs(np.fft.rfft(y[1000:8000, 0] * np.hanning(7000)))
            # 9 kHz up a fifth is 13.5 kHz, above Nyquist (11.025 kHz): everything left is folded image
            return _db(float(np.sqrt(np.mean(sp ** 2))))
        self.assertLess(alias_db('cubic'), alias_db('linear') - 20.0)

    def test_play_options_reject_unknown_keys(self):
        with self.assertRaises(ValueError):
            self.py.play_options({'play': {'loop_forever': True}})

    # ------------------------------------------------------------ sub-fundamental high-pass
    def test_sub_hp_removes_rumble_under_the_fundamental_and_keeps_the_note(self):
        import soundfile as sf
        t = np.arange(int(SR * 0.6)) / SR
        y = 0.4 * np.sin(2 * np.pi * 440.0 * t) + 0.2 * np.sin(2 * np.pi * 60.0 * t)   # a note over room rumble
        path = self.root / 'rumble.wav'
        sf.write(path, y.astype(np.float32), SR)
        sfz = self._sfz(f'<region> sample={path} key=69 pitch_keycenter=69\n', 'rumble.sfz')

        def band_db(out, hz):
            seg = np.asarray(out[int(0.1 * SR):int(0.5 * SR), 0], dtype=np.float64)
            spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
            f = np.fft.rfftfreq(len(seg), 1.0 / SR)
            return _db(spec[np.abs(f - hz) < 8].max())
        off = self._render(sfz, [(0.0, 69, 100, 0.55)])
        on = self._render(sfz, [(0.0, 69, 100, 0.55)], blk={'play': {'sub_hp': 0.5}})
        self.assertLess(band_db(on, 60.0) - band_db(off, 60.0), -30.0)      # the rumble is gone
        self.assertLess(abs(band_db(on, 440.0) - band_db(off, 440.0)), 0.5)  # the note is not touched
        self.assertGreater(self.py.STATS.get('sub_hp', 0), 0)

    def test_sub_hp_is_off_under_20_hz_and_rejects_a_bad_value(self):
        self.assertIsNone(self.py.sub_hp_hz(24, 0.5))          # C1 is 32.7 Hz: half of it is under 20 Hz
        self.assertAlmostEqual(self.py.sub_hp_hz(69, 0.5), 220.0)
        self.assertIsNone(self.py.sub_hp_hz(69, None))
        for bad in (True, 0, 1.5, 'half'):
            with self.assertRaises(ValueError):
                self.py.play_options({'play': {'sub_hp': bad}})


def _peak_freq(y, sr, a, b):
    """The dominant frequency over [a, b) seconds (FFT peak, the test tones are clean sines, no other voice
    sounding loudly enough in this window to move it)."""
    seg = np.asarray(y[int(a * sr):int(b * sr), 0], dtype=np.float64)
    if len(seg) < 8:
        return 0.0
    seg = seg * np.hanning(len(seg))
    return float(np.argmax(np.abs(np.fft.rfft(seg))) * sr / len(seg))


class LegatoSlur(unittest.TestCase):
    """render_track's own slur join (sfz_py has no sfizz CC path to lean on): a note marked art "legato" that
    follows another one closely starts near the note before it and glides to its written pitch, and sounds a
    little softer, instead of a second full-velocity attack at a fixed pitch next to the first (E22).

    Note 1 ends well before any measurement window (its own duration, not the slur extension, which only moves
    the note's recorded off time, not when its sample has actually decayed away) so every window reads note 2
    alone."""

    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        import sfz_py
        cls.py = sfz_py
        cls.t1 = _tone(cls.root / 'legato_t1.wav', 440.0, 0.6)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        self.py.clear_cache()
        self.py.STATS.clear()

    _sfz = SfzPyV2._sfz
    _render = SfzPyV2._render

    def _pair(self, patch, art2='legato', glide_cents=-1200.0, vel_scale=0.5, glide_s=0.05):
        sfz = self._sfz(f'<region> sample={self.t1} lokey=0 hikey=127 pitch_keycenter=69\n', f'{patch}.sfz')
        # note 1: 0.0-0.3 (an octave below). note 2 (art2): starts at 0.32, 20 ms after note 1's written off,
        # inside the 150 ms join window; it runs to 0.9, long past note 1's release.
        notes = [(0.0, 69, 100, 0.3, 'legato'), (0.32, 81, 100, 0.6, art2)]
        return self._render(sfz, notes, blk={'patch': patch, 'slur_glide_cents': glide_cents,
                                             'slur_glide_s': glide_s, 'slur_vel_scale': vel_scale})

    def test_a_legato_join_starts_near_the_previous_pitch_and_glides_to_its_own(self):
        y = self._pair('sustain')
        early = _peak_freq(y, SR, 0.325, 0.35)     # 5-30 ms into note 2: still gliding
        late = _peak_freq(y, SR, 0.5, 0.56)        # 180 ms in, long past the 50 ms glide: settled
        self.assertLess(early, 700, ('a legato join should not already be at the new note\'s full pitch (880 Hz)', early))
        self.assertGreater(late, 800, late)

    def test_a_legato_join_is_softer_than_the_note_it_follows(self):
        y = self._pair('sustain')
        ref = self._pair('ref', glide_cents=0.0, glide_s=0.0, vel_scale=1.0)
        joined = _db(_rms(y, SR, 0.5, 0.56))
        plain = _db(_rms(ref, SR, 0.5, 0.56))
        self.assertLess(joined, plain - 3.0, (joined, plain))

    def test_a_staccato_patch_is_never_slurred(self):
        y = self._pair('staccato_hard')
        early = _peak_freq(y, SR, 0.325, 0.35)
        self.assertGreater(early, 800, ('a staccato patch name must disable the slur join entirely', early))

    def test_two_separate_phrases_are_not_joined(self):
        sfz = self._sfz(f'<region> sample={self.t1} lokey=0 hikey=127 pitch_keycenter=69\n', 'gap.sfz')
        notes = [(0.0, 69, 100, 0.2, 'legato'), (0.6, 81, 100, 0.5, 'legato')]   # well past the 150 ms window
        y = self._render(sfz, notes, blk={'patch': 'sustain', 'slur_glide_cents': -1200.0, 'slur_glide_s': 0.05})
        early = _peak_freq(y, SR, 0.605, 0.63)
        self.assertGreater(early, 800, ('two notes with a real rest between them are not one bow stroke', early))


class Articulations(unittest.TestCase):
    """sfz_render: a library instrument resolves to patches; each note's art picks its patch."""

    def test_patch_for_art_uses_aliases_and_the_default(self):
        import sfz_render
        arts = {'sustain': 'Sus', 'spiccato': 'Spic', 'pizz': 'Pizz', 'tremolo': 'Trem'}
        self.assertEqual(sfz_render.patch_for_art(arts, 'staccato', 'sustain'), 'Spic')
        self.assertEqual(sfz_render.patch_for_art(arts, 'pizzicato', 'sustain'), 'Pizz')
        self.assertEqual(sfz_render.patch_for_art(arts, 'legato', 'sustain'), 'Sus')
        self.assertEqual(sfz_render.patch_for_art(arts, 'col_legno', 'sustain'), 'Sus')
        self.assertEqual(sfz_render.patch_for_art(arts, None, 'sustain'), 'Sus')

    def test_expand_block_merges_library_play_and_instrument(self):
        import sfz_render
        blk = sfz_render.expand_block({'library': 'vsco2_ce', 'instrument': 'celli', 'play': {'min_release_s': 0.5}})
        self.assertEqual(blk['patch'], 'CelloEnsSusVib')
        self.assertEqual(blk['articulations']['pizz'], 'CelloEnsPizz')
        self.assertEqual(blk['play']['min_release_s'], 0.5)              # the track's own value wins
        self.assertTrue(blk['play']['auto_loop'])                         # the library's default stays
        self.assertEqual(sfz_render.expand_block({'library': 'sso', 'patch': 'x'}), {'library': 'sso', 'patch': 'x'})
        with self.assertRaises(sfz_render.SfzUnavailable):
            sfz_render.expand_block({'library': 'vsco2_ce', 'instrument': 'banjo'})

    def test_vsco_preset_is_valid_and_fetches_the_sfz_branch(self):
        import sfz_libs
        e = sfz_libs.registry()['vsco2_ce']
        self.assertEqual(sfz_libs.entry_problems('vsco2_ce', e), [])
        self.assertEqual(e['source']['ref'], 'SFZ')
        self.assertIn('/*.sfz', sfz_libs._git_paths(e, ['core']))
        bad = dict(e, instruments={'x': {'articulations': {'a': 'P'}, 'default': 'b'}})
        self.assertTrue(any('default' in p for p in sfz_libs.entry_problems('vsco2_ce', bad)))

    def test_render_splits_a_part_by_articulation(self):
        import sfz_libs
        import sfz_render
        root = Path(tempfile.mkdtemp())
        lo = _tone(root / 'lo.wav', 220.0, 0.5)
        hi = _tone(root / 'hi.wav', 880.0, 0.5)
        (root / 'Sus.sfz').write_text(f'<region> sample={lo} key=69 pitch_keycenter=69\n')
        (root / 'Pizz.sfz').write_text(f'<region> sample={hi} key=69 pitch_keycenter=69\n')
        old_find, old_engine = sfz_libs.find_patch, sfz_libs.find_engine
        sfz_libs.find_patch = lambda lib, ref, project=None, dest=None: root / (ref + '.sfz')
        sfz_libs.find_engine = lambda project=None: None
        try:
            ev = [{'t': 0.0, 'p': 69, 'v': 100, 'art': 'sustain'}, {'t': 0.6, 'p': 69, 'v': 100, 'art': 'pizz'}]
            y = sfz_render.render(ev, [0.4, 1.0], None, {'library': 'fixture', 'patch': 'Sus', 'tail_s': 0.3,
                                                         'articulations': {'sustain': 'Sus', 'pizz': 'Pizz'}},
                                  lambda t: 1.0, SR)
        finally:
            sfz_libs.find_patch, sfz_libs.find_engine = old_find, old_engine

        def peak_hz(a, b):
            seg = y[int(a * SR):int(b * SR), 0]
            return np.argmax(np.abs(np.fft.rfft(seg))) * SR / len(seg)
        self.assertLess(peak_hz(0.05, 0.35), 400)
        self.assertGreater(peak_hz(0.65, 0.95), 600)


if __name__ == '__main__':
    unittest.main()
