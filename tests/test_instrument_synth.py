"""Virtual instruments: presets that make a pitched sound with no SoundFont program and no recording."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import instrument_synth as isyn          # noqa: E402
import presets                           # noqa: E402

SR = 44100


def peak_hz(x, lo, hi):
    m = x.mean(axis=1) if x.ndim > 1 else x
    w = np.hanning(len(m))
    X = np.abs(np.fft.rfft(m * w))
    fr = np.fft.rfftfreq(len(m), 1.0 / SR)
    band = (fr >= lo) & (fr <= hi)
    return float(fr[band][X[band].argmax()])


def rms_db(x):
    return 20 * np.log10(float(np.sqrt((x.astype(float) ** 2).mean())) + 1e-12)


class Presets(unittest.TestCase):
    def test_shipped_presets_are_listed_and_valid(self):
        got = isyn.list_presets()
        self.assertIn('handpan', got)
        self.assertIn('glass_harmonica', got)
        for name in ('handpan', 'glass_harmonica'):
            self.assertEqual(isyn.validate(isyn.preset(name)), [], name)

    def test_a_preset_without_sources_is_refused(self):
        p = dict(isyn.preset('handpan'))
        p['sources'] = []
        self.assertTrue(any('source' in s for s in isyn.validate(p)))

    def test_a_top_mode_above_nyquist_is_refused(self):
        p = dict(isyn.preset('handpan'))
        p['range'] = [100, 108]                      # 4.2 kHz fundamental x 6.31 modes is past 22.05 kHz
        problems = isyn.validate(p)
        self.assertTrue(any('Nyquist' in s for s in problems), problems)

    def test_a_project_preset_overrides_the_shipped_one(self):
        with tempfile.TemporaryDirectory() as td:
            d = os.path.join(td, 'presets', 'instruments')
            os.makedirs(d)
            p = dict(isyn.preset('handpan'))
            p['modes'] = dict(p['modes'], t60=0.4)
            with open(os.path.join(d, 'handpan.json'), 'w', encoding='utf-8') as f:
                json.dump(p, f)
            presets.add_project(td)
            try:
                self.assertEqual(isyn.preset('handpan')['modes']['t60'], 0.4)
            finally:
                presets.reset_projects()

    def test_an_unknown_preset_is_an_error_not_silence(self):
        with self.assertRaises(ValueError):
            isyn.render_note('no_such_instrument', 60, 0.5)


class Sound(unittest.TestCase):
    def test_the_fundamental_is_the_written_pitch(self):
        for midi in (55, 62, 74):
            y = isyn.render_note('handpan', midi, 1.0, 100)
            want = 440.0 * 2 ** ((midi - 69) / 12.0)
            got = peak_hz(y, want * 0.8, want * 1.2)
            self.assertLess(abs(1200 * np.log2(got / want)), 12.0, f'MIDI {midi}: {got:.1f} Hz vs {want:.1f}')

    def test_a_louder_note_is_louder(self):
        soft = isyn.render_note('handpan', 60, 0.5, 40)
        loud = isyn.render_note('handpan', 60, 0.5, 112)
        self.assertGreater(rms_db(loud) - rms_db(soft), 3.0)

    def test_a_struck_note_rings_past_its_written_length(self):
        y = isyn.render_note('handpan', 60, 0.25, 100)
        tail = y[int(SR * 1.0):int(SR * 1.4)]
        self.assertGreater(np.abs(tail).max(), 1e-3)

    def test_a_sustained_preset_stops_at_the_note_end(self):
        y = isyn.render_note('glass_harmonica', 72, 0.5, 100)
        self.assertLess(np.abs(y[int(SR * 0.55):]).max(), 1e-4)

    def test_out_of_range_is_refused_with_the_range(self):
        with self.assertRaises(ValueError) as cm:
            isyn.render_note('handpan', 30, 0.5)
        self.assertIn('48', str(cm.exception))

    def test_events_are_placed_at_their_own_times(self):
        ev = [dict(t=0.0, dur=0.4, p=60, v=100), dict(t=1.5, dur=0.4, p=72, v=100)]
        y = isyn.render_events('handpan', ev)
        a = np.abs(y[:, 0])
        self.assertGreater(a[:int(SR * 0.5)].max(), 0.01)
        self.assertGreater(a[int(SR * 1.5):int(SR * 2.0)].max(), 0.01)
        self.assertLess(a[int(SR * 0.9):int(SR * 1.35)].max(), a[int(SR * 1.5):int(SR * 2.0)].max())

    def test_a_synth_instrument_finds_its_preset_in_project_mode(self):
        """`synth:handpan` must resolve to presets/instruments/handpan.json even when lookup guesses nothing, or the
        mixer, the gate's staging rows and preflight see a part with no preset (no spatial, no level, no send)."""
        was = presets.STRICT
        presets.STRICT = True
        try:
            cfg = presets.find_instrument('synth:handpan')
            self.assertIsInstance(cfg, dict)
            self.assertEqual(cfg.get('engine'), 'modal/1')
            self.assertEqual(cfg.get('range'), [48, 79])
            self.assertIsNone(presets.find_instrument('synth:no_such_instrument'))
        finally:
            presets.STRICT = was

    def test_the_aliasing_guard_adds_a_noise_bed_and_a_body(self):
        p = isyn.preset('handpan')
        self.assertIn('noise', p)
        self.assertIn('body', p)


class Renderer(unittest.TestCase):
    def test_a_synth_track_renders_through_render_natural(self):
        import render_natural as rn
        score = {'title': 't', 'bpm': 100, 'meter': [4, 4], 'tracks': [
            {'name': 'pan', 'instrument': 'synth:handpan', 'role': 'melody',
             'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 0.8}, {'t': 2, 'd': 1, 'p': 67, 'v': 0.9}]}]}
        stems, tm = rn.build_stems(score, verbose=False)
        self.assertIn('pan', stems)
        self.assertGreater(np.abs(stems['pan']).max(), 0.01)

    def test_sustain_is_read_from_the_preset(self):
        import render_natural as rn
        self.assertFalse(rn._is_sustained({'instrument': 'synth:handpan'}))
        self.assertTrue(rn._is_sustained({'instrument': 'synth:glass_harmonica'}))


class Sfz(unittest.TestCase):
    def test_export_writes_samples_and_a_mapping(self):
        p = dict(isyn.preset('handpan'))
        p['name'] = 'testbell'
        p['range'] = [60, 64]
        with tempfile.TemporaryDirectory() as td:
            path = isyn.export_sfz(p, td, step=4, layers=(60, 100))
            self.assertTrue(os.path.exists(path))
            text = open(path, encoding='utf-8').read()
            self.assertIn('<control> default_path=samples/', text)
            self.assertIn('pitch_keycenter=60', text)
            self.assertIn('hikey=64', text)
            samples = os.listdir(os.path.join(td, 'testbell', 'samples'))
            self.assertEqual(len(samples), 4)          # two roots x two layers


if __name__ == '__main__':
    unittest.main()
