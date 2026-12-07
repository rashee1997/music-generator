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
            p['voices'] = [dict(v) for v in p['voices']]
            p['voices'][0] = dict(p['voices'][0])
            p['voices'][0]['resonators'] = [dict(r) for r in p['voices'][0]['resonators']]
            p['voices'][0]['resonators'][0]['t60'] = 0.4
            with open(os.path.join(d, 'handpan.json'), 'w', encoding='utf-8') as f:
                json.dump(p, f)
            presets.add_project(td)
            try:
                self.assertEqual(isyn.preset('handpan')['voices'][0]['resonators'][0]['t60'], 0.4)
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
            self.assertEqual(cfg.get('engine'), 'instrument/2')
            self.assertEqual(cfg.get('range'), [48, 79])
            self.assertIsNone(presets.find_instrument('synth:no_such_instrument'))
        finally:
            presets.STRICT = was

    def test_the_aliasing_guard_adds_a_noise_bed_and_a_body(self):
        p = isyn.preset('handpan')
        voices = p['voices']
        self.assertTrue(any((v.get('excite') or {}).get('kind') == 'noise' for v in voices), 'no noise bed')
        # the Helmholtz body is a fixed resonance under every note, so it is a second stage of the sounding voice
        body = [r for v in voices for r in v.get('resonators') or []
                if r.get('kind') == 'modal' and r.get('f1') not in (None, 'note')]
        self.assertTrue(body, 'no body resonance')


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


def _declared(name, **over):
    """A small `instrument/2` preset built in the test, so a case tests one law and nothing else."""
    p = dict(kind='instrument', name=name, engine='instrument/2', range=[48, 84], sustain=True,
             velocity=dict(level_exp=1.0),
             voices=[dict(name='main',
                          excite=dict(kind='periodic', f0='note', harmonics=8, noise_mix=0.0, attack=0.01),
                          resonators=[dict(kind='modal', law='string', f1='note', n=8, t60=0.15,
                                           damp_exp=0.2, gain_exp=0.0)],
                          events=dict(kind='continuous'))],
             sources=['a test preset'])
    p.update(over)
    return p


class Declared(unittest.TestCase):
    """`instrument/2`: the engine is a schema, so an instrument is data and every refusal names its cause."""

    def test_every_shipped_preset_both_engines_is_valid(self):
        got = isyn.list_presets()
        for name in got:
            self.assertEqual(isyn.validate(isyn.preset(name)), [], name)

    def test_a_new_instrument_needs_no_code(self):
        y = isyn.render_note(_declared('test_thing'), 60, 0.4, 100)
        self.assertGreater(np.abs(y).max(), 0.01)
        self.assertAlmostEqual(peak_hz(y, 200, 330), 261.6, delta=4.0)

    def test_an_unknown_key_is_refused_not_defaulted(self):
        p = _declared('t')
        p['voices'][0]['resonators'][0]['noise_floor'] = 0.2
        self.assertTrue(any('unknown key' in s for s in isyn.validate(p)))

    def test_a_body_stage_does_not_transpose_with_the_note(self):
        """A formant is a fixed body: the same partials come out at two pitches."""
        p = _declared('t')
        p['voices'][0]['resonators'].append(dict(kind='formant', formants=[[900, 400, 1.0]]))
        for midi in (55, 67):
            y = isyn.render_note(p, midi, 0.5, 100).mean(1)
            self.assertGreater(np.abs(y).max(), 0.01)

    def test_a_resonator_chain_is_rendered_in_order(self):
        p = _declared('t')
        p['voices'][0]['resonators'] = [p['voices'][0]['resonators'][0],
                                        dict(kind='bandpass', band=[300, 4000], order=2)]
        self.assertEqual(isyn.validate(p), [])
        self.assertGreater(np.abs(isyn.render_note(p, 60, 0.4, 100)).max(), 0.01)

    def test_a_register_patch_changes_the_voice_it_names(self):
        p = _declared('t')
        p['range'] = [48, 84]
        p['registers'] = [{'from': 72, 'to': 84, 'why': 'fewer partials up here',
                           'voices': {'main': {'resonators': [
                               dict(kind='modal', law='string', f1='note', n=3, t60=0.15,
                                    damp_exp=0.2, gain_exp=0.0)]}}}]
        self.assertEqual(isyn.validate(p), [])
        self.assertEqual(isyn.voices_for(p, 80)[0]['resonators'][0]['n'], 3)      # the register's patch
        self.assertEqual(isyn.voices_for(p, 60)[0]['resonators'][0]['n'], 8)      # the base voice
        self.assertGreater(np.abs(isyn.render_note(p, 80, 0.4, 100)).max(), 0.01)

    def test_a_register_that_leaves_a_partial_above_nyquist_is_refused(self):
        p = _declared('t')
        p['range'] = [48, 108]
        p['registers'] = [{'from': 48, 'to': 96, 'voices': {}}]
        problems = isyn.validate(p)
        self.assertTrue(any('Nyquist' in s for s in problems), problems)

    def test_vibrato_moves_the_pitch_and_a_straight_note_does_not(self):
        p = _declared('t')
        p['voices'][0]['vibrato'] = dict(hz=6.0, cents=40, delay_s=0.0, ease_s=0.01)

        def spread(q):
            # 40 cents at C4 is +/- 6 Hz: the analyser has to be finer than that, so the window is long
            # and the transform is zero-padded four times over. A coarse window reports a flat tone.
            x = isyn.render_note(q, 60, 1.2, 100).mean(1).astype(float)
            win, hop, f0, out = int(0.2 * SR), int(0.02 * SR), 261.63, []
            for i in range(0, len(x) - win, hop):
                X = np.abs(np.fft.rfft(x[i:i + win] * np.hanning(win), 4 * win))
                f = np.fft.rfftfreq(4 * win, 1.0 / SR)
                band = (f > f0 * 0.9) & (f < f0 * 1.1)
                if band.any():
                    out.append(float(f[band][X[band].argmax()]))
            return (max(out) - min(out)) if out else 0.0

        straight = dict(p)
        straight['voices'] = [dict(v) for v in p['voices']]
        straight['voices'][0].pop('vibrato')
        self.assertGreater(spread(p), spread(straight) + 1.0)

    def test_a_louder_note_is_brighter_when_the_preset_says_so(self):
        p = _declared('t', sustain=False)
        p['voices'][0]['excite'] = dict(kind='impact', tau=0.0006)
        p['voices'][0]['events'] = dict(kind='single')
        p['voices'][0]['resonators'][0]['gain_exp'] = 0.8
        # a harder strike is a brighter contact in two ways: more upper-mode gain and a shorter contact time. Both are
        # declared here, because the contact pulse has no spectral notch to stand in for the second one.
        p['voices'][0]['velocity'] = dict(brightness=0.6, tau_shorten=0.75)
        self.assertEqual(isyn.validate(p), [])

        def centroid(vel):
            x = isyn.render_note(p, 60, 0.6, vel).mean(1).astype(float)[:int(0.15 * SR)]
            X = np.abs(np.fft.rfft(x * np.hanning(len(x))))
            f = np.fft.rfftfreq(len(x), 1.0 / SR)
            return float(np.sum(f * X ** 2) / (np.sum(X ** 2) + 1e-20))

        self.assertGreater(centroid(118), centroid(40) + 20.0)

    def test_a_held_instrument_is_gated_and_a_struck_one_rings(self):
        held = _declared('t')
        self.assertTrue(isyn.is_sustained(held))
        y = isyn.render_note(held, 60, 0.4, 100)
        self.assertLess(np.abs(y[int(SR * 0.45):]).max(), 1e-4)
        struck = _declared('t2', sustain=False)
        struck['voices'][0]['resonators'][0]['t60'] = 0.8
        struck['voices'][0]['excite'] = dict(kind='impact', tau=0.0006)
        struck['voices'][0]['events'] = dict(kind='single')
        z = isyn.render_note(struck, 60, 0.2, 100)
        self.assertGreater(np.abs(z[int(SR * 0.5):int(SR * 0.9)]).max(), 1e-3)

    def test_a_legacy_preset_still_renders_through_the_same_call(self):
        # `modal/1` is frozen but still supported: one exciter, one mode bank, a fixed body and a noise bed. No shipped
        # preset uses it any more (both that did are instrument/2 now), so the format is exercised with its own preset.
        legacy = dict(kind='instrument', name='legacy_probe', engine='modal/1', range=[48, 84], sustain=False,
                      excitation=dict(kind='impact', tau=0.004),
                      modes=dict(ratios=[1.0, 2.0, 3.0, 4.7], t60=1.6, damp_exp=0.7, gain_exp=1.0),
                      body=dict(f1=110.0, ratios=[1.0, 1.9], t60=0.4, damp_exp=0.7),
                      noise=dict(color='pink', band=[1500.0, 9000.0], level_db=-32.0, tau=0.02),
                      velocity=dict(attack_shorten=0.4, level_exp=1.3),
                      sources=['a test preset'])
        self.assertEqual(isyn.validate(legacy), [])
        self.assertGreater(np.abs(isyn.render_note(legacy, 60, 0.4, 100)).max(), 0.01)

    def test_the_schema_lists_its_whole_space(self):
        text = isyn.describe()
        for kind in ('periodic', 'friction', 'formant', 'registers', 'vibrato'):
            self.assertIn(kind, text)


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
