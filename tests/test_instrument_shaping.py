"""The playable layer of a modelled voice (instrument_engine/shaping.py): zones, envelopes, filter, LFOs, mod matrix, macros,
and the hybrid layer's pan / mute / macros. A voice that declares none of it must render exactly as before."""
import copy
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from instrument_engine import preset as P, render, schema, shaping  # noqa: E402

SR = 44100


def _violin():
    return copy.deepcopy(P.preset('violin'))


def _centroid(y):
    m = np.abs(np.fft.rfft(y.mean(axis=1) if y.ndim == 2 else y))
    f = np.fft.rfftfreq(len(y), 1.0 / SR)
    return float((m * f).sum() / (m.sum() + 1e-12))


class Zones(unittest.TestCase):
    def test_inside_outside_and_fade(self):
        v = {'keys': [48, 72], 'key_fade': 6, 'vels': [40, 127]}
        self.assertEqual(shaping.zone_gain(v, 60, 100), 1.0)
        self.assertEqual(shaping.zone_gain(v, 40, 100), 0.0)
        self.assertAlmostEqual(shaping.zone_gain(v, 45, 100), np.cos(np.pi / 4), places=6)
        self.assertEqual(shaping.zone_gain(v, 60, 20), 0.0)            # no velocity fade: a hard edge

    def test_a_voice_outside_its_zone_is_not_heard(self):
        p = _violin()
        for v in p['voices']:
            v['keys'] = [80, 100]
        y = render.render_note(p, 60, 0.4, 100, seed=1)
        self.assertLess(float(np.abs(y).max()), 1e-9)


class Envelope(unittest.TestCase):
    def test_dahdsr_levels(self):
        e = {'delay': 0.1, 'attack': 0.1, 'hold': 0.1, 'decay': 0.2, 'sustain': 0.5, 'release': 0.3, 'curve': 0.0}
        y = shaping.env_array(e, int(1.5 * SR), 1.0, SR)
        at = lambda t: y[int(t * SR)]
        self.assertEqual(at(0.05), 0.0)
        self.assertAlmostEqual(at(0.15), 0.5, places=2)                # half way up a straight attack
        self.assertAlmostEqual(at(0.25), 1.0, places=6)                # hold
        self.assertAlmostEqual(at(0.8), 0.5, places=6)                 # sustain
        self.assertAlmostEqual(at(1.15), 0.25, places=2)               # half way down a straight release
        self.assertEqual(at(1.45), 0.0)

    def test_release_rings_past_note_off(self):
        p = _violin()
        p['voices'][0]['amp'] = {'attack': 0.01, 'decay': 0.1, 'sustain': 0.8, 'release': 0.8}
        self.assertAlmostEqual(render.ring_s(p), 0.8)
        y = render.render_note(p, 64, 0.5, 100, seed=2)
        tail = y[int(0.7 * SR):int(0.9 * SR)]
        self.assertGreater(float(np.abs(tail).max()), 1e-3)             # still sounding 0.2-0.4 s after key-up
        self.assertGreater(len(y), int(1.3 * SR))


class Filter(unittest.TestCase):
    def test_rust_and_numpy_agree(self):
        if shaping._RS_SVF is None:
            self.skipTest('Rust kernels not built')
        x = np.random.default_rng(0).standard_normal(4000)
        fc = 400 * 2 ** np.sin(np.arange(4000) / 200)
        for t in shaping.FILTER_TYPES:
            for slope in (12, 24):
                a = shaping.svf(x, fc, 0.4, t, slope, SR)
                rs, shaping._RS_SVF = shaping._RS_SVF, None
                try:
                    b = shaping.svf(x, fc, 0.4, t, slope, SR)
                finally:
                    shaping._RS_SVF = rs
                self.assertLess(float(np.abs(a - b).max()), 1e-9, (t, slope))

    def test_lowpass_darkens_and_resonance_peaks(self):
        n = SR
        x = np.random.default_rng(1).standard_normal(n)
        lp = shaping.svf(x, 500.0, 0.0, 'lp', 24, SR)
        self.assertLess(_centroid(lp), _centroid(x) / 4)
        spec = lambda y: np.abs(np.fft.rfft(y))
        f = np.fft.rfftfreq(n, 1 / SR)
        band = (f > 900) & (f < 1100)
        flat = shaping.svf(x, 1000.0, 0.0, 'lp', 12, SR)
        peak = shaping.svf(x, 1000.0, 0.9, 'lp', 12, SR)
        self.assertGreater(spec(peak)[band].mean(), 3 * spec(flat)[band].mean())

    def test_a_filtered_voice_is_darker(self):
        p, q = _violin(), _violin()
        for v in q['voices']:                               # every voice: one voice filtered alone leaves the bow noise on top
            v['filter'] = {'type': 'lp', 'slope': 24, 'cutoff_hz': 600, 'resonance': 0.1}
        self.assertEqual(schema.problems(q), [])
        a, b = render.render_note(p, 69, 0.6, 100, seed=3), render.render_note(q, 69, 0.6, 100, seed=3)
        self.assertLess(_centroid(b), _centroid(a) * 0.7)


class Modulation(unittest.TestCase):
    def test_lfo_shapes_are_bounded(self):
        rng = np.random.default_rng(0)
        for shape in shaping.LFO_SHAPES:
            w = shaping.lfo_array({'shape': shape, 'hz': 3.0, 'phase': 0.0}, SR, SR, rng)
            self.assertLessEqual(float(np.abs(w).max()), 1.0 + 1e-9, shape)
            self.assertGreater(float(np.abs(w).max()), 0.5, shape)

    def test_pan_routing_moves_the_voice(self):
        p = _violin()
        p['voices'][0].update(pan=-0.8)
        y = render.render_note(p, 64, 0.5, 100, seed=4)
        self.assertEqual(y.shape[1], 2)
        rms = np.sqrt((y ** 2).mean(axis=0))
        self.assertGreater(rms[0], 2 * rms[1])

    def test_matrix_refuses_what_is_not_declared(self):
        p = _violin()
        p['voices'][0]['mods'] = [{'source': 'lfo1', 'target': 'cutoff', 'amount': 1.0}]
        bad = ' | '.join(schema.problems(p))
        self.assertIn('lfo1 is not declared', bad)
        self.assertIn('needs a "filter"', bad)
        p['voices'][0]['mods'] = [{'source': 'velocity', 'target': 'gain', 'amount': 99}]
        self.assertTrue(any('amount' in w for w in schema.problems(p)))


class Macros(unittest.TestCase):
    def test_a_macro_sets_its_targets(self):
        p = _violin()
        p['voices'][0]['filter'] = {'cutoff_hz': 1000}
        p['macros'] = [{'name': 'Bright', 'value': 0.25, 'targets': [{'path': 'voices.string.filter.cutoff_hz', 'min': 200, 'max': 1000},
                                                                     {'path': 'voices.1.gain_db', 'min': -40, 'max': 0}]}]
        self.assertEqual(schema.problems(p), [])
        r = shaping.resolve_macros(p)
        self.assertAlmostEqual(r['voices'][0]['filter']['cutoff_hz'], 400.0)
        self.assertAlmostEqual(r['voices'][1]['gain_db'], -30.0)
        self.assertEqual(p['voices'][0]['filter']['cutoff_hz'], 1000)       # a copy: the preset itself is untouched

    def test_bad_macros_are_named(self):
        p = _violin()
        p['macros'] = [{'name': 'x', 'value': 2, 'targets': [{'path': 'voices.nobody.gain_db', 'min': 0, 'max': 1}]}]
        bad = ' | '.join(schema.problems(p))
        self.assertIn('value must be from 0 to 1', bad)
        self.assertIn('names nothing', bad)


class Unchanged(unittest.TestCase):
    def test_without_the_layer_a_render_is_identical(self):
        p = _violin()
        a = render.render_note(p, 64, 0.5, 90, seed=5)
        p['macros'] = []                                     # an empty macro list changes nothing either
        b = render.render_note(p, 64, 0.5, 90, seed=5)
        self.assertTrue(np.array_equal(a, b))
        self.assertEqual(a.dtype, np.float32)


class HybridLayer(unittest.TestCase):
    def test_pan_mute_and_macros(self):
        import hybrid
        p = copy.deepcopy(hybrid.preset('glass_cello'))
        p['layers'][1]['pan'] = 0.5
        p['layers'][0]['mute'] = True
        p['macros'] = [{'name': 'Body', 'value': 1.0, 'targets': [{'path': 'layers.1.gain_db', 'min': -20, 'max': -2}]}]
        self.assertEqual(hybrid.problems(p), [])
        tr = {'name': 't', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 0.8}]}
        self.assertEqual(hybrid.layer_track(tr, p['layers'][0])['notes'], [])
        self.assertEqual(len(hybrid.layer_track(tr, p['layers'][1])['notes']), 1)
        y = np.ones((100, 2), np.float32)
        out = hybrid.treat(y, {'pan': 0.5, 'gain_db': 0.0}, SR)
        self.assertGreater(out[0, 1], out[0, 0])
        p['layers'][1]['pan'] = 3
        p['layers'][0]['mute'] = 'yes'
        bad = ' | '.join(hybrid.problems(p))
        self.assertIn('pan', bad)
        self.assertIn('mute must be true or false', bad)


if __name__ == '__main__':
    unittest.main()
