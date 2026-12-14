"""Planning with the person and the musical checks: the plan gate (plan_gate.py), the piano sketch (sketch.py), the
musical critique (music_critique.py), the raga data and check (raga.py), the person's taste file (taste.py), the
composer's page the co-pilot loads, and lyrics on the sheet music (notation_export.py)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import music_critique  # noqa: E402
import plan_gate       # noqa: E402
import raga            # noqa: E402
import sketch          # noqa: E402
import taste           # noqa: E402


def filled_plan(request='a calm piece for a temple scene at dawn'):
    doc = plan_gate.template()
    doc['request'] = request
    doc['questions'] = [dict(q='How long?', answer='about a minute', **{'from': 'user'}),
                        dict(q='Singing?', answer='no singing', **{'from': 'assumed'})]
    doc['plan'].update(in_one_sentence='A slow flute tune rises over a held drone as the sun comes up.',
                       where_it_plays='under the opening shot', length_s=60,
                       feel_start='still, a little lonely', feel_end='warm and open',
                       what_happens=[dict(at='0:00', what='the drone alone'),
                                     dict(at='0:15', what='the flute enters with the tune'),
                                     dict(at='0:45', what='strings join and it opens up')],
                       tune_carried_by='bamboo flute', sound_like='quiet, outdoors, morning', avoid='drums',
                       singing='none', experiment='balanced', output_license='all_rights_reserved')
    return doc


class TestPlanGate(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='plan_')

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def rows(self):
        return [r[0] for r in plan_gate.preflight_rows(self.d)]

    def test_missing_plan_is_a_failure(self):
        # nothing is composed or rendered without a plan the person agreed to
        self.assertEqual(self.rows(), ['FAIL'])

    def test_draft_fails_and_cannot_be_approved_while_incomplete(self):
        plan_gate.new(self.d, 'make me something sad')
        self.assertEqual(self.rows(), ['FAIL'])
        with self.assertRaises(ValueError):
            plan_gate.approve(self.d, 'yes')

    def test_approve_needs_the_persons_words(self):
        plan_gate.save(self.d, filled_plan())
        with self.assertRaises(ValueError):
            plan_gate.approve(self.d, '   ')

    def test_approve_then_edit_is_changed_until_approved_again(self):
        plan_gate.save(self.d, filled_plan())
        self.assertEqual(plan_gate.problems(plan_gate.load(self.d)), [])
        plan_gate.approve(self.d, 'yes, that is it')
        self.assertEqual(plan_gate.status(plan_gate.load(self.d)), 'approved')
        self.assertIn('WARN', self.rows())                 # no sketch heard yet
        doc = plan_gate.load(self.d)
        doc['plan']['length_s'] = 90
        plan_gate.save(self.d, doc)
        self.assertEqual(plan_gate.status(plan_gate.load(self.d)), 'changed')
        self.assertEqual(self.rows(), ['FAIL'])
        plan_gate.approve(self.d, 'longer is fine')
        plan_gate.record_sketch(self.d, 'go', 'yes, that is the tune')
        self.assertEqual(self.rows(), ['PASS'])

    def test_a_sketch_change_is_a_warning(self):
        plan_gate.save(self.d, filled_plan())
        plan_gate.approve(self.d, 'yes')
        plan_gate.record_sketch(self.d, 'change', 'make the tune go higher')
        self.assertEqual(self.rows(), ['WARN'])
        with self.assertRaises(ValueError):
            plan_gate.record_sketch(self.d, 'maybe', 'hm')

    def test_skip_needs_words_and_passes(self):
        with self.assertRaises(ValueError):
            plan_gate.skip(self.d, '')
        plan_gate.skip(self.d, 'just make it', request='a short sting')
        self.assertEqual(self.rows(), ['PASS'])

    def test_theory_words_the_person_did_not_use_are_flagged(self):
        doc = filled_plan()
        doc['plan']['feel_start'] = 'a dorian melody'
        self.assertTrue(any(lvl == 'WARN' and 'dorian' in m for lvl, m in plan_gate.problems(doc)))
        doc['request'] = 'something in dorian for the dawn'
        self.assertFalse(any('dorian' in m for _, m in plan_gate.problems(doc)))

    def test_readable_lists_the_guesses(self):
        text = plan_gate.readable(filled_plan())
        self.assertIn('I guessed these', text)
        self.assertIn('Singing', text)
        self.assertIn('Length: about 1:00', text)


def score():
    beat = lambda b: b * 4                                                       # noqa: E731
    tune = [dict(t=beat(0) + i, d=1, p=p, v=0.6) for i, p in enumerate([62, 64, 66, 69])]
    tune += [dict(t=beat(2) + i, d=1, p=p, v=0.7) for i, p in enumerate([64, 66, 69, 71])]
    tune += [dict(t=beat(4) + i, d=1, p=p, v=0.9) for i, p in enumerate([66, 69, 71, 74])]
    tune += [dict(t=beat(6), d=4, p=62, v=0.5)]
    bass = [dict(t=beat(b), d=4, p=p, v=0.5) for b, p in enumerate([38, 43, 45, 38, 43, 45, 50, 38])]
    return {'title': 'dawn', 'key': 'D', 'mode': 'raga_mohanam', 'bpm': 72, 'ts': [4, 4],
            'tracks': [{'name': 'flute', 'instrument': 'flute', 'role': 'melody', 'notes': tune},
                       {'name': 'bass', 'instrument': 'cello', 'role': 'bass', 'notes': bass},
                       {'name': 'drums', 'instrument': 'drums', 'role': 'drum', 'notes': [dict(t=0, d=0.5, p='dum', v=0.8)]}]}


class TestSketch(unittest.TestCase):
    def test_keeps_tune_and_bass_on_piano_and_leaves_drums(self):
        out, left = sketch.sketch(score())
        names = [t['name'] for t in out['tracks']]
        self.assertEqual(names, ['flute', 'bass'])
        self.assertTrue(all(t['instrument'] == 'piano' for t in out['tracks']))
        self.assertIn('drums', [n for n, _ in left])
        self.assertEqual(out['output_targets'], ['stereo'])

    def test_bars_window_starts_at_zero(self):
        out, _ = sketch.sketch(score(), bars='3:4')
        flute = [t for t in out['tracks'] if t['name'] == 'flute'][0]
        self.assertEqual(min(n['t'] for n in flute['notes']), 0)
        self.assertTrue(all(n['t'] < 8 for n in flute['notes']))


class TestCritique(unittest.TestCase):
    def test_rows_are_advice_never_fail(self):
        rows = music_critique.critique(score())
        names = {r[1] for r in rows}
        for n in ('critique.hook', 'critique.peak', 'critique.bass', 'critique.ending'):
            self.assertIn(n, names)
        self.assertNotIn('FAIL', {r[0] for r in rows})

    def test_a_bass_on_one_note_is_flagged(self):
        s = score()
        s['tracks'][1]['notes'] = [dict(t=b * 2, d=2, p=38, v=0.5) for b in range(16)]
        bass = [r for r in music_critique.critique(s) if r[1] == 'critique.bass']
        self.assertEqual(bass[0][0], 'WARN')

    def test_drum_names_do_not_break_it(self):
        s = score()
        s['tracks'][0]['notes'].append(dict(t=1, d=1, p='tak', v=0.5))
        music_critique.critique(s)


class TestRaga(unittest.TestCase):
    def test_every_shipped_raga_is_whole_and_marked_for_review(self):
        lib = raga.library()
        self.assertGreaterEqual(len(lib), 8)
        for name, r in lib.items():
            self.assertEqual(raga.problems(r), [], name)
            self.assertIn("musician's check", r.get('review', ''), name)

    def test_scales_agree_with_theory_modes(self):
        import theory
        for name, r in raga.library().items():
            mode = theory.MODES.get(f'raga_{name}')
            if mode is None:
                continue
            want = {x % 12 for x in mode}
            self.assertEqual(raga.pcs(r, 'arohanam') | raga.pcs(r, 'avarohanam'), want, name)

    def test_check_finds_a_note_outside_the_raga(self):
        s = score()
        r = raga.for_score(s)
        self.assertIsNotNone(r)
        rows = raga.check(s, r)
        self.assertIn(('PASS', 'raga.notes'), [(x[0], x[1]) for x in rows])
        s['tracks'][0]['notes'].append(dict(t=31, d=1, p=63, v=0.5))   # E flat: not in mohanam on D
        self.assertIn(('WARN', 'raga.notes'), [(x[0], x[1]) for x in raga.check(s, r)])

    def test_ornament_leaves_sa_and_pa_plain(self):
        r = raga.library()['kalyani']
        notes = [dict(t=0, d=2, p=62, v=0.5), dict(t=2, d=2, p=69, v=0.5)]   # Sa and Pa on D
        self.assertEqual(raga.ornament(notes, r, 2), notes)


class TestTaste(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='taste_')
        self.old = os.environ.get('MUSICGEN_TASTE')
        os.environ['MUSICGEN_TASTE'] = os.path.join(self.d, 'taste.json')

    def tearDown(self):
        if self.old is None:
            os.environ.pop('MUSICGEN_TASTE', None)
        else:
            os.environ['MUSICGEN_TASTE'] = self.old
        shutil.rmtree(self.d, ignore_errors=True)

    def test_add_show_forget(self):
        self.assertEqual(taste.load()['entries'], [])
        taste.add('like', 'strings answering the flute', project='/x/dawn')
        _, new = taste.add('like', 'Strings answering the flute')
        self.assertFalse(new)
        taste.add('dislike', 'synth pads')
        self.assertIn('2. dislikes: synth pads', taste.readable(taste.load()))
        taste.forget(1)
        self.assertEqual([e['words'] for e in taste.load()['entries']], ['synth pads'])
        with self.assertRaises(ValueError):
            taste.add('like', '  ')


class TestCopilotPrompt(unittest.TestCase):
    def test_composer_page_and_plan_steps_are_in_the_prompt(self):
        sys.path.insert(0, os.path.join(ROOT, 'mixer-ui', 'api'))
        import copilot
        copilot._PROMPT = None
        p = copilot.system_prompt()
        self.assertIn('The composer\'s page', p)
        self.assertIn('Is this the tune?', p)
        self.assertNotIn('load_when:', p)                   # the page's front matter is stripped


class TestLyrics(unittest.TestCase):
    def test_lyric_syllables_are_written(self):
        import notation_export
        import xml.etree.ElementTree as ET
        el = ET.Element('note')
        notation_export._lyric_xml(el, 'ka-')
        self.assertEqual(el.find('lyric/syllabic').text, 'begin')
        self.assertEqual(el.find('lyric/text').text, 'ka')


if __name__ == '__main__':
    unittest.main()
