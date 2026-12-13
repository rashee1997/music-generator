"""hybrid:<name> - an instrument of model and SoundFont layers, heard as one stem."""
import copy
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import hybrid       # noqa: E402
import presets      # noqa: E402

SR = 44100


def good():
    return copy.deepcopy(presets.exact('hybrids', 'glass_cello'))


class Preset(unittest.TestCase):
    def test_every_shipped_hybrid_is_valid_and_has_both_kinds_of_layer(self):
        found = presets.load('hybrids')
        self.assertGreaterEqual(len(found), 6)
        for name, p in found.items():
            self.assertEqual(hybrid.problems(p), [], name)
            kinds = {ly['source'] for ly in p['layers']}
            self.assertGreaterEqual(len(kinds), 2, name)                 # model, sf2 and sfz: at least two different kinds
            self.assertLessEqual(kinds, set(hybrid.SOURCES), name)
            self.assertIsInstance(p.get('invention'), bool, f'{name}: a shipped hybrid says whether it is an invention')

    def test_presets_validate_covers_the_kind(self):
        self.assertEqual([x for x in presets.validate() if x.startswith('hybrids/')], [])

    def test_a_bad_hybrid_is_refused_with_the_reason(self):
        def broken(mut):
            p = good()
            mut(p)
            return hybrid.problems(p)
        self.assertTrue(broken(lambda p: p['layers'].pop()))                                       # one layer is not a hybrid
        self.assertTrue(any('different' in x for x in broken(lambda p: p['layers'][1].update(source='model', instrument='flute'))))
        self.assertTrue(broken(lambda p: p['layers'][0].update(instrument='no_such_model')))
        self.assertTrue(broken(lambda p: p['layers'][1].update(instrument='no_such_gm_name')))
        self.assertTrue(broken(lambda p: p['layers'][0].update(gain_db=99)))
        self.assertTrue(broken(lambda p: p['layers'][0].update(wat=1)))
        self.assertTrue(broken(lambda p: p['layers'][1].update(hpf_hz=9000, lpf_hz=1000)))
        self.assertTrue(broken(lambda p: p['layers'][0].update(why='x')))
        self.assertTrue(broken(lambda p: p.update(sources=[])))
        self.assertTrue(broken(lambda p: p.update(nonsense=1)))

    def test_an_unknown_hybrid_lists_the_known_ones(self):
        with self.assertRaises(ValueError) as cm:
            hybrid.preset('hybrid:not_a_thing')
        self.assertIn('glass_cello', str(cm.exception))

    def test_readers_find_a_hybrid_as_an_instrument(self):
        got = presets.find_instrument('hybrid:glass_cello')
        self.assertIsNotNone(got)
        self.assertEqual([ly['name'] for ly in got['layers']], ['glass', 'body'])
        self.assertIsNone(presets.find_instrument('hybrid:not_a_thing'))


class Layers(unittest.TestCase):
    def test_a_layer_plays_the_same_part_transposed_scaled_and_range_limited(self):
        tr = dict(name='x', instrument='hybrid:y', role='melody', register=dict(split_pitch=70),
                  notes=[dict(t=0, d=1, p=48, v=100), dict(t=1, d=1, p=64, v=100), dict(t=2, d=1, p=80, v=0.8)])
        sub = hybrid.layer_track(tr, dict(name='a', source='model', instrument='flute', pitch_range=[60, 96], transpose=12, velocity_scale=0.5))
        self.assertEqual([n['p'] for n in sub['notes']], [76, 92])
        self.assertEqual([n['v'] for n in sub['notes']], [50, 0.4])
        self.assertEqual((sub['instrument'], sub['name']), ('synth:flute', 'x.a'))
        self.assertNotIn('register', sub)
        self.assertEqual(hybrid.layer_track(tr, dict(name='b', source='sf2', instrument='cello'))['instrument'], 'cello')

    def test_a_layers_gain_delay_and_band_are_applied(self):
        y = np.ones((SR, 2), np.float32)
        out = hybrid.treat(y, dict(gain_db=-6.0, delay_ms=10.0), SR)
        self.assertEqual(len(out), SR + int(0.01 * SR))
        self.assertAlmostEqual(float(out[-1, 0]), 10 ** (-6 / 20), places=4)
        self.assertEqual(float(np.abs(out[:int(0.01 * SR)]).max()), 0.0)
        hp = hybrid.treat(np.random.default_rng(0).standard_normal((SR, 2)).astype(np.float32), dict(hpf_hz=4000.0), SR)
        lo = float(np.abs(np.fft.rfft(hp[:, 0]))[50:500].sum())
        hi = float(np.abs(np.fft.rfft(hp[:, 0]))[5000:9000].sum())
        self.assertLess(lo, 0.05 * hi)


class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import render_natural as rn
        import soundbank as sb
        import humanize as hz
        cls.rn, cls.hz = rn, hz
        cls.sf = sb.ensure_soundfont()

    def _render(self, inst, notes, **extra):
        tr = dict(name='h', instrument=inst, role='melody', notes=notes, **extra)
        tm = self.hz.TempoMap(100, total_beats=12)
        return self.rn.render_track(tr, tm, self.sf, [[0, 0.8], [12, 0.8]], 'natural', 7, (4, 4), 0.5)

    def test_a_hybrid_is_one_stem_that_contains_both_layers(self):
        notes = [dict(t=float(i), d=0.9, p=62 + (i * 3) % 7, v=90) for i in range(4)]
        both = self._render('hybrid:ember_santoor', notes)
        model = self._render('synth:santoor', notes)
        sf2 = self._render('harp', notes)
        self.assertEqual(both.ndim, 2)
        n = min(len(both), len(model), len(sf2))
        self.assertFalse(np.allclose(both[:n], model[:n], atol=1e-4))
        self.assertFalse(np.allclose(both[:n], sf2[:n], atol=1e-4))
        self.assertGreater(float(np.sqrt(np.mean(both[:n] ** 2))), float(np.sqrt(np.mean(model[:n] ** 2))) * 0.8)

    def test_the_render_is_repeatable(self):
        notes = [dict(t=float(i), d=0.9, p=60 + i, v=90) for i in range(3)]
        a = self._render('hybrid:bowl_pad', notes)
        b = self._render('hybrid:bowl_pad', notes)
        self.assertEqual(a.shape, b.shape)
        self.assertLess(float(np.abs(a - b).max()), 1e-3 * max(float(np.abs(a).max()), 1e-6))   # the sampler itself repeats to ~1e-4, not bit for bit

    def test_every_shipped_hybrid_renders_sound(self):
        for name, p in presets.load('hybrids').items():
            mid = sum(p['range']) // 2
            y = self._render('hybrid:' + name, [dict(t=0.0, d=0.8, p=mid, v=90), dict(t=1.0, d=0.8, p=mid + 4, v=70)])
            self.assertTrue(np.isfinite(y).all() and float(np.abs(y).max()) > 1e-3, name)

    def test_sustain_follows_the_declaration(self):
        self.assertTrue(self.rn._is_sustained(dict(instrument='hybrid:glass_cello')))
        self.assertFalse(self.rn._is_sustained(dict(instrument='hybrid:ember_santoor')))


class Gate(unittest.TestCase):
    def test_the_project_gate_accepts_a_known_hybrid_and_names_an_unknown_one(self):
        import tempfile
        import project_gate
        score = dict(tracks=[dict(name='a', instrument='hybrid:glass_cello', role='melody', notes=[dict(t=0, d=1, p=70, v=90)]),
                             dict(name='b', instrument='hybrid:nope', role='melody', notes=[dict(t=0, d=1, p=70, v=90)])])
        with tempfile.TemporaryDirectory() as td:
            out = project_gate.track_problems(score, td)
        self.assertTrue(any('unknown hybrid "nope"' in x for x in out))
        self.assertFalse(any('"a"' in x for x in out))


if __name__ == '__main__':
    unittest.main()
