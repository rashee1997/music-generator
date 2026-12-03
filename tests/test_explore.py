"""explore.py: different takes on one brief, each inside what the brief's emotion allows."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'helpers'))
import compose  # noqa: E402
import explore  # noqa: E402

BRIEF = {'emotion': 'melancholy', 'genre': 'piano', 'duration_s': 40, 'seed': 7}


class Explore(unittest.TestCase):
    def test_baseline_is_composes_own_answer(self):
        b, levers = explore.draw(BRIEF, 0, 1.0, 7)
        self.assertEqual(levers, {})
        self.assertEqual(compose.compose(b)['key'], compose.compose(dict(BRIEF, seed=7))['key'])

    def test_levers_stay_inside_the_emotions_own_sets(self):
        E = compose.EMOTIONS['melancholy']
        for i in range(1, 25):
            _, lv = explore.draw(BRIEF, i, 1.0, 7)
            if 'mode' in lv:
                self.assertIn(lv['mode'], E['modes'])
            if 'bpm' in lv:
                self.assertTrue(E['bpm'][0] <= lv['bpm'] <= E['bpm'][1])
            if 'key' in lv:
                self.assertIn(lv['key'], E['keys'])
            if 'beats_per_bar' in lv:
                self.assertIn(lv['beats_per_bar'], explore.BARS)

    def test_zero_boldness_changes_only_the_seed_and_variation(self):
        for i in range(1, 6):
            _, lv = explore.draw(BRIEF, i, 0.0, 7)
            self.assertEqual(set(lv), {'variation'})

    def test_draw_is_reproducible(self):
        self.assertEqual(explore.draw(BRIEF, 3, 0.7, 7), explore.draw(BRIEF, 3, 0.7, 7))

    def test_takes_differ_and_every_kept_take_is_measured_valid(self):
        kept, _ = explore.explore(BRIEF, n=5, boldness=0.8)
        self.assertGreaterEqual(len(kept), 3)
        self.assertGreater(len({(c['facts']['bpm'], c['facts']['mode'], tuple(c['facts']['ts'])) for c in kept}), 2)
        for c in kept:
            self.assertIsNone(explore.verdict(c['m']))

    def test_an_unknown_mood_is_refused_not_guessed(self):
        with self.assertRaises(ValueError):
            explore.draw({'emotion': 'qqqq', 'genre': 'piano'}, 1, 0.5, 7)

    def test_verdict_drops_a_drone_and_a_loop(self):
        base = dict(notes=20, entropy=3.0, range=10, identical=0.1, warns=0, fails=0)
        self.assertIsNone(explore.verdict(base))
        self.assertIn('semitones', explore.verdict(dict(base, range=2)))
        self.assertIn('repeat', explore.verdict(dict(base, identical=0.9)))
        self.assertIn('FAIL', explore.verdict(dict(base, fails=1)))

    def test_a_modelled_lead_must_cover_the_melody_and_respect_avoid_sounds(self):
        score = compose.compose(dict(BRIEF, seed=11))
        tr = explore._figure_track(score)
        lo, hi = min(n['p'] for n in tr['notes']), max(n['p'] for n in tr['notes'])
        from instrument_engine import preset as ip
        opts = explore.lead_options(score)
        self.assertTrue(opts)
        for name in opts:
            r = ip.list_presets()[name]['range']
            self.assertTrue(r[0] <= lo and hi <= r[1], name)
        self.assertNotIn('flute', explore.lead_options(score, avoid=['flute']))

    def test_palette_swaps_only_the_figure_and_names_what_it_replaced(self):
        score = compose.compose(dict(BRIEF, seed=11))
        before = {t['name']: t['instrument'] for t in score['tracks']}
        opt = explore.lead_options(score)[0]
        was = explore.apply_lead(score, opt)
        after = {t['name']: t['instrument'] for t in score['tracks']}
        changed = [k for k in before if before[k] != after[k]]
        self.assertEqual(len(changed), 1)
        self.assertEqual(after[changed[0]], f'synth:{opt}')
        self.assertEqual(was, before[changed[0]])
        self.assertEqual(score['meta']['lead_was'], was)

    def test_no_palette_keeps_every_lead_the_engines_own(self):
        kept, _ = explore.explore(BRIEF, n=5, boldness=1.0, palette=False)
        self.assertTrue(all(not c['facts']['lead'].startswith('synth:') for c in kept))


if __name__ == '__main__':
    unittest.main()
