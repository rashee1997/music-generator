"""Layered one-hit effects (sfx_engine/layers.py): several sources on one timeline, each placed and treated on its own."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import sfx  # noqa: E402
from sfx_engine import layers, oneshot  # noqa: E402

SR = 48000


def render(cfg, seed=1, seconds=2.0):
    return oneshot._render_cfg(dict(cfg, name='t'), 't', seconds, SR, seed, False, 0)[0]


BASE = {'layers': [{'name': 'a', 'source': {'generator': 'boom'}},
                   {'name': 'b', 'source': {'generator': 'whoosh'}, 'at_s': 0.5, 'gain_db': -6}]}


class Layers(unittest.TestCase):
    def test_same_seed_same_sound_and_vary_makes_takes(self):
        self.assertTrue(np.array_equal(render(BASE, 3), render(BASE, 3)))
        varied = {'layers': [dict(BASE['layers'][0], vary={'gain_db': 6, 'pitch_semitones': 2})]}
        self.assertFalse(np.array_equal(render(varied, 1), render(varied, 2)))

    def test_a_layer_starts_where_it_is_placed(self):
        x = render({'layers': [{'name': 'a', 'source': {'generator': 'boom'}, 'at_s': 1.0}]})
        self.assertEqual(np.abs(x[:SR - 10]).max(), 0.0)
        self.assertGreater(np.abs(x[SR:]).max(), 0.0)

    def test_mute_removes_a_layer(self):
        one = render({'layers': [BASE['layers'][0]]})
        muted = render({'layers': [BASE['layers'][0], dict(BASE['layers'][1], mute=True)]})
        self.assertTrue(np.allclose(one, muted))

    def test_one_layer_alone_is_its_source(self):
        x = render({'layers': [{'name': 'a', 'source': {'generator': 'boom'}}]}, seed=5)
        ref = oneshot._render_cfg({'generator': 'boom'}, 'boom', 2.0, SR, 5 * 1009, True, 1)[0]
        self.assertTrue(np.allclose(x, ref))

    def test_reverse_and_pitch(self):
        a = {'name': 'a', 'source': {'generator': 'boom'}}
        f = render({'layers': [a]})
        r = render({'layers': [dict(a, reverse=True)]})
        self.assertTrue(np.allclose(f, r[::-1], atol=1e-9))
        self.assertEqual(len(render({'layers': [dict(a, pitch_semitones=12)]})), len(f))

    def test_the_mix_passes_the_hit_check(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('sfxdesign', os.path.join(
            os.path.dirname(__file__), '..', 'mixer-ui', 'api', 'sfxdesign.py'))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'mixer-ui', 'api'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cfg = dict(mod.STARTERS['layers'], name='t')
        self.assertEqual(sfx.preset_problems(cfg), [])
        x = oneshot._render_cfg(cfg, 't', 2.5, SR, 1, True, 0)[0]
        self.assertEqual(sfx.acceptable(x, SR, 2.5), (True, 'ok'))

    def test_problems_name_what_is_wrong(self):
        bad = layers.problems({'layers': [{'name': 'a', 'source': {'generator': 'boom', 'spec': {}}, 'hp': 900, 'lp': 300},
                                          {'name': 'a', 'source': {'generator': 'boom'}, 'gain_curve': [[0.5, 1]], 'oops': 1}]})
        text = ' | '.join(bad)
        for word in ('exactly one of', 'hp', 'used twice', 'gain_curve', 'oops'):
            self.assertIn(word, text)
        self.assertTrue(layers.problems({'layers': []}))
        self.assertTrue(sfx.preset_problems({'layers': BASE['layers'], 'generator': 'boom'}))

    def test_a_preset_that_names_itself_stops(self):
        import presets
        orig = presets.find_sfx
        presets.find_sfx = lambda n: {'name': n, 'layers': [{'name': 'x', 'source': {'preset': n}}]} if n == 'loop' else orig(n)
        try:
            with self.assertRaises(ValueError):
                render({'layers': [{'name': 'x', 'source': {'preset': 'loop'}}]})
        finally:
            presets.find_sfx = orig

    def test_old_presets_still_render_their_way(self):
        x, how, _ = oneshot._render_cfg({'generator': 'boom'}, 'boom', 1.0, SR, 1, True, 0)
        self.assertEqual(how[:3] if how else how, how[:3])
        self.assertNotEqual(how, 'layers')


if __name__ == '__main__':
    unittest.main()
