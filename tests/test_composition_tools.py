"""Composition tools: the phrase language (phrase.py), the idiom library with per-repeat variation (idioms.py), the
candidate generator and scorer (candidates.py) and the composer brief check (composer_brief.py)."""
import copy
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import candidates     # noqa: E402
import composer_brief  # noqa: E402
import idioms         # noqa: E402
import phrase         # noqa: E402

SPEC = {
    'key': 'D', 'mode': 'minor', 'ts': [4, 4],
    'motifs': {'cell': {'degrees': [1, 5, 3, 6], 'rhythm': [2, 2, 2, 2], 'octave': 4}},
    'tracks': {
        'horn': [
            {'at_bar': 1, 'motif': 'cell', 'dyn': [0.5, 0.8], 'art': 'legato'},
            {'at_bar': 3, 'motif': 'cell', 'ops': [['transpose', {'degrees': 2}]], 'dyn': [0.6, 0.9]},
            {'at_bar': 5, 'motif': 'cell', 'ops': [['invert', {}], ['augment', {'factor': 1.5}]]},
        ],
        'strings': [{'at_bar': 1, 'bars': 8, 'idiom': 'string_ostinato_drive', 'chords': 'i i VI VI iv iv V V',
                     'dyn': [0.45, 0.85], 'seed': 3}],
    },
}


class TestPhrase(unittest.TestCase):
    def test_motif_lands_on_the_scale_and_the_bar(self):
        out = phrase.compile_spec(SPEC)
        horn = out['horn']
        first = [n for n in horn if n['t'] < 8]
        self.assertEqual([n['p'] for n in first], [62, 69, 65, 70])         # D4 A4 F4 Bb4 in D minor
        self.assertEqual([n['t'] for n in first], [0, 2, 4, 6])
        self.assertTrue(all(n.get('art') == 'legato' for n in first))

    def test_operations_develop_rather_than_copy(self):
        horn = phrase.compile_spec(SPEC)['horn']
        second = [n['p'] for n in horn if 8 <= n['t'] < 16]
        self.assertEqual(second, [65, 72, 69, 74])                          # up two scale degrees: F A... in key
        third = [n for n in horn if n['t'] >= 16]
        self.assertAlmostEqual(sum(n['d'] for n in third), 12.0, places=3)  # augmented by 1.5
        self.assertNotEqual([n['p'] for n in third][:2], [62, 69])          # inverted

    def test_dynamic_line_rises_with_a_phrase_arch(self):
        horn = phrase.compile_spec(SPEC)['horn']
        first = [n['v'] for n in horn if n['t'] < 8]
        self.assertGreater(first[-1], first[0])
        self.assertTrue(all(0.0 < v <= 1.0 for v in first))

    def test_unknown_operation_and_key_are_errors(self):
        bad = copy.deepcopy(SPEC)
        bad['tracks']['horn'][1]['ops'] = [['wobble', {}]]
        with self.assertRaises(ValueError):
            phrase.compile_spec(bad)
        bad = copy.deepcopy(SPEC)
        bad['tracks']['horn'][0]['loudness'] = 3
        with self.assertRaises(ValueError):
            phrase.compile_spec(bad)

    def test_apply_to_score_replaces_named_tracks_only(self):
        score = {'bpm': 64, 'ts': [4, 4], 'tracks': [{'name': 'horn', 'instrument': 'horn_theme', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 0.5}]},
                                                    {'name': 'piano', 'instrument': 'piano', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 0.5}]}]}
        out = phrase.apply_to_score(score, SPEC)
        names = {t['name']: t for t in out['tracks']}
        self.assertEqual(len(names['piano']['notes']), 1)
        self.assertGreater(len(names['horn']['notes']), 4)
        self.assertIn('strings', names)                                       # a track the spec names is added
        self.assertEqual(score['tracks'][0]['notes'][0]['p'], 60)             # the input is not mutated


class TestIdioms(unittest.TestCase):
    def test_library_loads_and_every_idiom_is_valid(self):
        lib = idioms.library()
        self.assertGreaterEqual(len(lib), 8)
        for name, d in lib.items():
            self.assertEqual(idioms.problems(d), [], name)

    def test_repeats_vary_but_stay_on_the_chord(self):
        import theory
        key = theory.Key('D', 'minor')
        chords = ['i'] * 8
        notes = idioms.realise('string_ostinato_drive', chords, key, bars=8, bb=4, seed=2)
        share = candidates.bar_copy_share(notes, 4)
        self.assertLess(share, 0.35)                                           # not a copy-paste loop
        pcs = set(key.chord('i')['pcs']) if isinstance(key.chord('i'), dict) else None
        tones = {n['p'] % 12 for n in notes}
        scale = set(key.pcs())
        self.assertTrue(tones <= scale)                                        # variations stay in the key

    def test_deterministic(self):
        import theory
        key = theory.Key('D', 'minor')
        a = idioms.realise('harp_ripple', ['i', 'VI'], key, bars=2, bb=4, seed=5)
        b = idioms.realise('harp_ripple', ['i', 'VI'], key, bars=2, bb=4, seed=5)
        self.assertEqual(a, b)

    def test_dynamics_follow_the_line(self):
        import theory
        key = theory.Key('D', 'minor')
        notes = idioms.realise('cello_pulse_8ths', ['i'] * 8, key, bars=8, bb=4, seed=1, dyn=(0.3, 0.9))
        early = [n['v'] for n in notes if n['t'] < 8]
        late = [n['v'] for n in notes if n['t'] >= 24]
        self.assertGreater(sum(late) / len(late), sum(early) / len(early) + 0.25)


class TestCandidates(unittest.TestCase):
    motif = [dict(t=0, d=2, p=62, v=0.6), dict(t=2, d=2, p=69, v=0.6), dict(t=4, d=2, p=65, v=0.6), dict(t=6, d=2, p=70, v=0.6)]

    def test_bar_copy_share(self):
        loop = [dict(n, t=n['t'] + 8 * k) for k in range(4) for n in self.motif]
        self.assertAlmostEqual(candidates.bar_copy_share(loop, 4), 0.75, places=2)
        self.assertEqual(candidates.bar_copy_share(self.motif, 4), 0.0)

    def test_generate_is_seeded_and_related(self):
        import theory
        key = theory.Key('D', 'minor')
        a = candidates.generate(self.motif, key, n=8, seed=4)
        b = candidates.generate(self.motif, key, n=8, seed=4)
        self.assertEqual([c['ops'] for c in a], [c['ops'] for c in b])
        self.assertEqual(len(a), 8)
        self.assertTrue(all(c['notes'] for c in a))

    def test_ranking_prefers_development_over_a_copy(self):
        copy_ = [dict(n, t=n['t'] + 8) for n in self.motif]
        import motivic
        dev = motivic.transform(motivic.transform(self.motif, 'invert'), 'displace', beats=0.5)
        dev = [dict(n, t=n['t'] + 8) for n in dev]
        s_copy = candidates.score(copy_, ref=self.motif)
        s_dev = candidates.score(dev, ref=self.motif)
        self.assertGreater(s_dev['total'], s_copy['total'])
        self.assertIn('relation', s_dev)


class TestBrief(unittest.TestCase):
    def brief(self):
        return {
            'idea': 'A lone horn theme is pulled out of an organ drone until the whole orchestra carries it, then cut.',
            'hook': {'track': 'horn', 'at_bar': 1, 'shape': 'rise a fifth, fall to the third, leap a sixth'},
            'form': ['statement', 'sequence up', 'inversion over a pulse', 'cut to silence'],
            'orchestration': ['horn carries the hook at mf', 'strings pulse under it', 'organ holds the floor'],
            'bold_choices': [
                {'choice': 'the theme enters inverted at the climax', 'why': 'the peak turns the opening upside down', 'evidence': 'horn bar 5 invert'},
                {'choice': 'the cue ends on a hard cut, not a fade', 'why': 'leave the listener in the void', 'evidence': 'last bar rest'},
                {'choice': 'a glass harmonica doubles the horn an octave up', 'why': 'an unearthly halo', 'evidence': 'glass track'},
            ],
            'generic_version': 'a string pad, a piano arpeggio and a big drum hit every four bars',
        }

    def test_complete_brief_passes(self):
        self.assertEqual(composer_brief.problems(self.brief()), [])

    def test_missing_or_placeholder_fields_fail(self):
        b = self.brief()
        b['idea'] = 'TODO'
        b['bold_choices'] = []
        p = composer_brief.problems(b)
        self.assertTrue(any('idea' in x for x in p))
        self.assertTrue(any('bold_choices' in x for x in p))

    def test_one_to_three_bold_choices(self):
        b = self.brief()
        b['bold_choices'] = b['bold_choices'][:1]
        self.assertEqual(composer_brief.problems(b), [])
        b['bold_choices'] = self.brief()['bold_choices'] + [dict(choice='a fourth idea', why='because it is there',
                                                                 evidence='bar 9 of the horn')]
        self.assertTrue(any('bold_choices' in x for x in composer_brief.problems(b)))

    def test_realisation_check_finds_the_hook_and_flags_copies(self):
        score = {'ts': [4, 4], 'tracks': [{'name': 'horn', 'notes': phrase.compile_spec(SPEC)['horn']},
                                          {'name': 'loop', 'notes': [dict(t=4 * k, d=1, p=60, v=0.5) for k in range(16)]}]}
        rep = composer_brief.realised(self.brief(), score)
        self.assertTrue(rep['hook_found'])
        self.assertIn('loop', rep['copy_heavy'])
        self.assertNotIn('horn', rep['copy_heavy'])


if __name__ == '__main__':
    unittest.main()


class TestBriefPreflight(unittest.TestCase):
    """stage 2 reads the brief: none is a WARN, an incomplete one or an unplayed hook is a FAIL, copies are a WARN."""

    def project(self, brief=None):
        d = tempfile.mkdtemp(prefix='briefproj_')
        os.makedirs(os.path.join(d, 'direction'))
        if brief is not None:
            with open(os.path.join(d, 'direction', 'composer_brief.json'), 'w') as fh:
                json.dump(brief, fh)
        return d

    def score(self):
        return {'ts': [4, 4], 'tracks': [{'name': 'horn', 'instrument': 'horn', 'notes': phrase.compile_spec(SPEC)['horn']},
                                         {'name': 'loop', 'instrument': 'piano', 'notes': [dict(t=4 * k, d=1, p=60, v=0.5) for k in range(16)]}]}

    def states(self, rows):
        return [r[0] for r in rows if r[1] == 'preflight.composer_brief']

    def test_no_brief_is_a_warning(self):
        import preflight_lint
        self.assertEqual(self.states(preflight_lint.brief_rows(self.score(), self.project())), ['WARN'])

    def test_complete_brief_passes_and_names_the_copy(self):
        import preflight_lint
        rows = preflight_lint.brief_rows(self.score(), self.project(TestBrief().brief()))
        st = self.states(rows)
        self.assertNotIn('FAIL', st)
        self.assertIn('PASS', st)
        self.assertTrue(any(r[0] == 'WARN' and 'loop' in r[2] for r in rows))

    def test_incomplete_brief_or_missing_hook_fails(self):
        import preflight_lint
        b = TestBrief().brief()
        b['bold_choices'] = []                       # one to three are allowed; none is incomplete
        self.assertIn('FAIL', self.states(preflight_lint.brief_rows(self.score(), self.project(b))))
        b = TestBrief().brief()
        b['hook']['at_bar'] = 30
        self.assertIn('FAIL', self.states(preflight_lint.brief_rows(self.score(), self.project(b))))

    def test_no_project_no_row(self):
        import preflight_lint
        self.assertEqual(preflight_lint.brief_rows(self.score(), None), [])


class TestHarmonyFit(unittest.TestCase):
    """harmony_fit.py: a note in a declared window that sits a semitone from the sounding harmony moves to the nearest
    scale pitch that does not; notes outside the windows and notes that do not clash stay."""

    def score(self):
        pad = [dict(t=0, d=8, p=p, v=60) for p in (50, 53, 57)]                    # D minor, D F A
        lead = [dict(t=0, d=2, p=62, v=80), dict(t=2, d=2, p=64, v=80),          # D (fits), E (a step from D and F)
                dict(t=4, d=2, p=70, v=80), dict(t=6, d=2, p=64, v=80)]          # Bb (a semitone over A), E again
        return {'key': 'D', 'mode': 'minor', 'ts': [4, 4],
                'tracks': [{'name': 'pad', 'role': 'pad', 'notes': pad}, {'name': 'lead', 'role': 'lead', 'notes': lead}]}

    def test_only_clashing_notes_inside_the_windows_move(self):
        import harmony_fit
        s, moved = harmony_fit.fit(self.score(), 'lead', [(0.0, 6.0)])
        lead = [n['p'] for n in s['tracks'][1]['notes']]
        self.assertEqual(lead[0], 62)                     # a chord tone stays
        self.assertNotIn(lead[1] % 12, (4,))              # E (semitone from F) moved
        self.assertEqual(lead[3], 64)                     # outside the window: untouched
        self.assertEqual(moved, 2)
        for p in lead[:3]:
            self.assertFalse(harmony_fit.clashes(p, {2, 5, 9}))

    def test_moves_stay_in_the_key(self):
        import harmony_fit, theory
        s, _ = harmony_fit.fit(self.score(), 'lead', [(0.0, 8.0)])
        scale = theory.Key('D', 'minor').pcs()
        self.assertTrue(all(n['p'] % 12 in scale for n in s['tracks'][1]['notes']))

    def test_unknown_track_is_an_error(self):
        import harmony_fit
        with self.assertRaises(ValueError):
            harmony_fit.fit(self.score(), 'horn', [(0.0, 8.0)])
