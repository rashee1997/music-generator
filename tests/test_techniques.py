"""Short playing techniques of a modelled note (instrument_engine/techniques.py, data in presets/techniques/techniques.json).

Each test checks the sound, not only that the code runs: a staccato stops, a spiccato is one short stroke, sul ponticello
is brighter but keeps its fundamental, flautando is darker, a pizzicato is a plucked string that decays, a tremolo dips."""
import copy
import json
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from instrument_engine import preset as P, render, techniques  # noqa: E402

SR = 44100


def _tone(f0=220.0, sec=1.0, harmonics=20):
    t = np.arange(int(sec * SR)) / SR
    return sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, harmonics + 1))


def _centroid(y):
    m = np.abs(np.fft.rfft(y.mean(axis=1) if y.ndim == 2 else y))
    f = np.fft.rfftfreq(len(y), 1.0 / SR)
    return float((m * f).sum() / (m.sum() + 1e-12))


def _bin_level(y, f):
    y = y.mean(axis=1) if y.ndim == 2 else y
    m = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    k = int(round(f * len(y) / SR))
    return float(m[max(0, k - 2):k + 3].max())


def _rms(y):
    return float(np.sqrt(np.mean(np.square(y)))) + 1e-12


def _rng(seed=0):
    return np.random.default_rng(seed)


class Data(unittest.TestCase):
    def test_every_technique_names_a_known_model_its_reason_and_the_file_has_sources(self):
        doc = techniques.table()
        self.assertTrue(doc['sources'])
        for name, t in doc['techniques'].items():
            self.assertIn(t['model'], techniques.MODELS, name)
            self.assertTrue(t.get('why'), name)

    def test_long_and_unknown_names_change_nothing(self):
        y = _tone()
        for a in (None, '', 'legato', 'tenuto', 'not_a_technique'):
            self.assertIs(techniques.spec(a), None)
            np.testing.assert_array_equal(techniques.apply(y, a, SR, _rng()), y)

    def test_no_number_is_left_in_the_old_code(self):
        import inspect
        from instrument_engine import shaping
        self.assertNotIn('uniform(8.0, 14.0)', inspect.getsource(shaping))
        from humanize_engine import articulation
        self.assertFalse(hasattr(articulation, 'apply_articulation'))


class Strokes(unittest.TestCase):
    def test_a_staccato_stops_well_before_the_written_end(self):
        y = techniques.apply(_tone(), 'staccato', SR, _rng())
        self.assertLess(_rms(y[int(0.7 * SR):]) / _rms(y[:int(0.2 * SR)]), 10 ** (-40 / 20))

    def test_a_spiccato_is_one_short_stroke_not_a_repeated_gate(self):
        y = techniques.apply(_tone(), 'spiccato', SR, _rng())
        env = np.abs(y).reshape(-1, 441).max(axis=1)              # 10 ms frames
        loud = env > env.max() * 10 ** (-20 / 20)
        first_quiet = int(np.argmin(loud))
        self.assertLess(first_quiet * 0.01, 0.2)                    # one stroke, under 200 ms to -20 dB
        self.assertFalse(loud[first_quiet:].any())                  # and it does not come back

    def test_a_marcato_is_louder_at_the_front_and_level_after(self):
        x = _tone()
        y = techniques.apply(x, 'marcato', SR, _rng())
        self.assertGreater(_rms(y[:2000]), 1.2 * _rms(x[:2000]))
        np.testing.assert_allclose(y[int(0.5 * SR):], x[int(0.5 * SR):])

    def test_a_tremolo_dips_and_its_rate_differs_between_notes(self):
        x = _tone()
        a = techniques.apply(x, 'tremolo', SR, _rng(1))
        b = techniques.apply(x, 'tremolo', SR, _rng(2))
        self.assertLess(_rms(a), _rms(x))
        self.assertFalse(np.allclose(a, b))

    def test_stereo_is_shaped_on_the_time_axis(self):
        x = np.stack([_tone(), _tone()], 1)
        y = techniques.apply(x, 'staccato', SR, _rng())
        self.assertEqual(y.shape, x.shape)
        np.testing.assert_allclose(y[:, 0], y[:, 1])


class BowPosition(unittest.TestCase):
    def test_sul_ponticello_is_brighter_and_keeps_its_fundamental(self):
        x = _tone(220.0)
        y = techniques.apply(x, 'sul_pont', SR, _rng(), f0=220.0)
        self.assertGreater(_centroid(y), 1.3 * _centroid(x))
        self.assertGreater(_bin_level(y, 220.0), 0.4 * _bin_level(x, 220.0))   # weaker, never removed (old code: 6 kHz high-pass)

    def test_flautando_is_darker_and_keeps_its_fundamental(self):
        x = _tone(220.0)
        y = techniques.apply(x, 'flautando', SR, _rng(), f0=220.0)
        self.assertLess(_centroid(y), 0.85 * _centroid(x))
        self.assertGreater(_bin_level(y, 220.0), 0.8 * _bin_level(x, 220.0))

    def test_the_corner_follows_the_note(self):
        lo = techniques.apply(_tone(110.0), 'sul_pont', SR, _rng(), f0=110.0)
        hi = techniques.apply(_tone(440.0), 'sul_pont', SR, _rng(), f0=440.0)
        r_lo = _centroid(lo) / _centroid(_tone(110.0))
        r_hi = _centroid(hi) / _centroid(_tone(440.0))
        self.assertLess(abs(np.log(r_lo / r_hi)), 0.35)              # same relative brightening at both pitches


class Pizzicato(unittest.TestCase):
    def test_the_bowed_exciter_becomes_a_pluck_and_the_bow_noise_goes(self):
        t = techniques.plucks('pizzicato')
        voices = techniques.pluck_voices(copy.deepcopy(P.preset('violin'))['voices'], t)
        kinds = [v['excite']['kind'] for v in voices]
        self.assertIn('impact', kinds)
        self.assertNotIn('periodic', kinds)
        self.assertFalse(any(v['excite']['kind'] == 'noise' and (v.get('events') or {}).get('kind') == 'continuous' for v in voices))

    def test_a_pizzicato_note_decays_like_a_plucked_string_and_a_bowed_one_holds(self):
        pz = render.render_note('violin', 67, dur=1.0, vel=100, articulation='pizzicato').mean(axis=1)
        bw = render.render_note('violin', 67, dur=1.0, vel=100).mean(axis=1)
        early = slice(int(0.01 * SR), int(0.1 * SR))
        late = slice(int(0.7 * SR), int(0.9 * SR))
        self.assertLess(_rms(pz[late]) / _rms(pz[early]), 0.3)
        self.assertGreater(_rms(bw[late]) / _rms(bw[early]), 0.3)
        self.assertLess(int(np.argmax(np.abs(pz))), int(0.03 * SR))   # an impulsive front


if __name__ == '__main__':
    unittest.main()
