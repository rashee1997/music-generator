"""The notes plan (direction/notes.json): parsing, building, device phrases, the range and tension checks, and the
gates that read a declared tense section (harmony_fit keeps its clashes; cochlear_roughness does not judge it).

Run: python -m unittest tests.test_notes_plan
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import notes_plan  # noqa: E402


def _plan(tense_notes, tense=0.85):
    return {
        'score': {'title': 'fixture', 'bpm': 120, 'ts': [4, 4], 'key': 'D', 'mode': 'minor'},
        'sections': [{'name': 'calm', 'from_bar': 1, 'to_bar': 2, 'tension': 0.2},
                     {'name': 'peril', 'from_bar': 3, 'to_bar': 4, 'tension': tense, 'devices': ['semitone_cluster']}],
        'parts': [
            {'name': 'low', 'role': 'bass', 'writing': 'celli',
             'phrases': [{'bar': 1, 'notes': 'D2:4:60 A2:4:64'}, {'bar': 3, 'notes': 'D2:8:90'}]},
            {'name': 'high', 'role': 'pad', 'writing': 'violins',
             'phrases': [{'bar': 1, 'notes': 'D4+F4+A4:8:58'}, {'bar': 3, 'notes': tense_notes}]}]}


class Parsing(unittest.TestCase):
    def test_pitch_names_and_numbers(self):
        self.assertEqual(notes_plan.pitch('C4'), 60)
        self.assertEqual(notes_plan.pitch('Bb3'), 58)
        self.assertEqual(notes_plan.pitch('F#2'), 42)
        self.assertEqual(notes_plan.pitch('64'), 64)
        with self.assertRaises(ValueError):
            notes_plan.pitch('H2')

    def test_tokens_chords_rests_fractions(self):
        toks = notes_plan.tokens('D2+A2:3/2:90:spiccato r:1/2 E2:1', 70, None)
        self.assertEqual(toks[0], ([38, 45], 1.5, 90, 'spiccato'))
        self.assertEqual(toks[1][0], None)
        self.assertEqual(toks[2], ([40], 1.0, 70, None))

    def test_repeat_develops_with_transpose_and_velocity(self):
        part = {'name': 'x', 'phrases': [{'bar': 1, 'notes': 'D2:1:80 E2:1:80', 'repeat': 3, 'transpose': [0, 3, 6],
                                          'vel_step': [0, 5, 10]}]}
        n = notes_plan.part_notes(part, {'ts': [4, 4]}, notes_plan.data())
        self.assertEqual([x['p'] for x in n], [38, 40, 41, 43, 44, 46])
        self.assertEqual([x['v'] for x in n], [80, 80, 85, 85, 90, 90])
        self.assertEqual([x['t'] for x in n], [0, 1, 2, 3, 4, 5])

    def test_bars_follow_the_time_signature(self):
        part = {'name': 'x', 'phrases': [{'bar': 3, 'beat': 0.5, 'notes': 'C4:1'}]}
        n = notes_plan.part_notes(part, {'ts': [7, 8]}, notes_plan.data())
        self.assertAlmostEqual(n[0]['t'], 2 * 3.5 + 0.5)

    def test_device_phrase_builds_a_staggered_cluster(self):
        part = {'name': 'x', 'phrases': [{'bar': 1, 'device': 'semitone_cluster', 'root': 'A4', 'beats': 8, 'v': 60,
                                          'art': 'tremolo', 'stagger': 1}]}
        n = notes_plan.part_notes(part, {'ts': [4, 4]}, notes_plan.data())
        self.assertEqual(sorted(x['p'] for x in n), [69, 70, 71, 72])
        self.assertEqual(sorted(x['t'] for x in n), [0, 1, 2, 3])
        self.assertTrue(all(x['t'] + x['d'] == 8 for x in n))
        self.assertTrue(all(x['art'] == 'tremolo' for x in n))


class Checks(unittest.TestCase):
    def test_a_tense_section_written_as_a_triad_fails(self):
        rows = notes_plan.problems(_plan('D4+F4+A4:8:80'))
        self.assertTrue(any(l == 'FAIL' and 'written consonant' in m for l, m in rows), rows)

    def test_a_cluster_in_the_tense_section_passes(self):
        rows = notes_plan.problems(_plan('A4+Bb4+B4+C5:8:80'))
        self.assertFalse([r for r in rows if r[0] == 'FAIL'], rows)

    def test_a_minor_ninth_over_the_bass_counts_as_tense(self):
        rows = notes_plan.problems(_plan('Eb4:8:80'))    # D2 against Eb4: a minor ninth plus octaves
        self.assertFalse([r for r in rows if r[0] == 'FAIL'], rows)

    def test_a_calm_section_is_not_forced_to_clash(self):
        rows = notes_plan.problems(_plan('D4+F4+A4:8:80', tense=0.3))
        self.assertFalse([r for r in rows if r[0] == 'FAIL'], rows)

    def test_out_of_range_pitch_fails(self):
        p = _plan('A4+Bb4+B4+C5:8:80')
        p['parts'][0]['phrases'][0]['notes'] = 'C1:4:60 A2:4:64'    # celli sample down to C2 only
        rows = notes_plan.problems(p)
        self.assertTrue(any(l == 'FAIL' and 'outside' in m for l, m in rows), rows)

    def test_a_copied_repeat_and_a_flat_velocity_warn(self):
        p = _plan('A4+Bb4+B4+C5:8:80')
        p['parts'][0]['phrases'].append({'bar': 5, 'notes': ' '.join(['D2:1/2:80'] * 10), 'repeat': 2})
        rows = notes_plan.problems(p)
        msgs = ' '.join(m for l, m in rows if l == 'WARN')
        self.assertIn('a copy, not a development', msgs)
        self.assertIn('at one velocity', msgs)

    def test_unknown_keys_and_devices_fail(self):
        p = _plan('A4+Bb4+B4+C5:8:80')
        p['sections'][1]['devices'] = ['scary_chord']
        p['parts'][0]['colour'] = 'red'
        rows = notes_plan.problems(p)
        self.assertTrue(any('unknown device' in m for l, m in rows))
        self.assertTrue(any('unknown key "colour"' in m for l, m in rows))

    def test_build_keeps_other_tracks_and_carries_the_sections(self):
        base = {'bpm': 100, 'tracks': [{'name': 'voice', 'role': 'vocal', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 70}]},
                                       {'name': 'low', 'notes': []}]}
        s = notes_plan.build(_plan('A4+Bb4+B4+C5:8:80'), base=base)
        self.assertEqual([t['name'] for t in s['tracks']], ['voice', 'low', 'high'])
        self.assertEqual(s['bpm'], 120)
        self.assertEqual(len(s['notes_plan_sections']), 2)
        self.assertTrue(s['tracks'][1]['notes'])

    def test_preflight_rows_read_the_project_file(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / 'direction').mkdir()
            plan = _plan('A4+Bb4+B4+C5:8:80')
            (Path(td) / 'direction' / 'notes.json').write_text(json.dumps(plan))
            score = notes_plan.build(plan)
            rows = notes_plan.preflight_rows(score, td)
            self.assertEqual(rows[-1][0], 'PASS', rows)
            # the score edited back to a triad after the build: the plan still holds it to the cluster
            score['tracks'][1]['notes'] = [n for n in score['tracks'][1]['notes'] if n['t'] < 8] + \
                [{'t': 8.0, 'd': 8.0, 'p': p, 'v': 80} for p in (62, 65, 69)]
            rows = notes_plan.preflight_rows(score, td)
            self.assertTrue(any(r[0] == 'FAIL' and 'sounds consonant' in r[2] for r in rows), rows)
        self.assertEqual(notes_plan.preflight_rows({}, None), [])


class Gates(unittest.TestCase):
    def test_harmony_fit_keeps_a_clash_inside_a_tense_section(self):
        import harmony_fit
        score = {'key': 'C', 'mode': 'major', 'ts': [4, 4],
                 'notes_plan_sections': [{'name': 'p', 'from_bar': 2, 'to_bar': 2, 'tension': 0.9}],
                 'tracks': [{'name': 'pad', 'role': 'pad', 'notes': [{'t': 0, 'd': 8, 'p': 60}, {'t': 0, 'd': 8, 'p': 64}]},
                            {'name': 'mel', 'role': 'melody', 'notes': [{'t': 0, 'd': 1, 'p': 61}, {'t': 4, 'd': 1, 'p': 61}]}]}
        out, moved = harmony_fit.fit(score, 'mel', [(0, 8)])
        ps = [n['p'] for n in out['tracks'][1]['notes']]
        self.assertEqual(moved, 1)
        self.assertNotEqual(ps[0], 61)        # calm bar 1: the clash is fitted
        self.assertEqual(ps[1], 61)           # tense bar 2: kept
        out2, moved2 = harmony_fit.fit(score, 'mel', [(0, 8)], keep=[])
        self.assertEqual(moved2, 2)

    def test_roughness_frames_in_a_tense_section_are_not_judged(self):
        import naturalness_check
        sr = 22050
        t = np.arange(int(sr * 8)) / sr
        y = 0.2 * (np.sin(2 * np.pi * 440 * t) + np.sin(2 * np.pi * 466.16 * t))   # a held minor second
        x = np.column_stack([y, y]).astype(np.float32)
        score = {'bpm': 60, 'ts': [4, 4], 'notes_plan_sections': [
            {'name': 'all', 'from_bar': 1, 'to_bar': 2, 'tension': 0.9}]}
        rows, _ = naturalness_check.cochlear_roughness_check(x, sr=sr, score=score)
        text = ' '.join(r[2] for r in rows)
        self.assertFalse(any(r[0] == 'FAIL' and 'chronically' in r[2] for r in rows), rows)
        self.assertTrue('declares tense' in text or any(r[0] == 'INFO' for r in rows), rows)
        self.assertEqual(naturalness_check._tense_windows_s(score), [(0.0, 8.0)])

    def test_resolution_rule_does_not_judge_a_tense_section(self):
        import pattern_audit
        pad = [{'t': float(b), 'd': 1.0, 'p': p} for b in range(16) for p in (60, 64, 67)]
        mel = [{'t': float(b), 'd': 1.0, 'p': 61 if b % 2 == 0 else 68} for b in range(16)]   # C# leaping away, every other beat
        score = {'key': 'C major', 'bpm': 120, 'ts': [4, 4],
                 'tracks': [{'name': 'pad', 'role': 'pad', 'notes': pad}, {'name': 'lead', 'role': 'lead', 'notes': mel}]}
        fails = lambda s: [r for r in pattern_audit.harmonic_resolution_feel(s) if r[0] == 'FAIL']
        self.assertTrue(fails(score))
        score['notes_plan_sections'] = [{'name': 'peril', 'from_bar': 1, 'to_bar': 4, 'tension': 0.9}]
        self.assertFalse(fails(score))

    def test_a_sung_track_is_not_checked_as_a_bank(self):
        import preflight_lint
        self.assertTrue(preflight_lint._sung({'synthesis': 'formant'}, {}, 'x'))
        self.assertTrue(preflight_lint._sung({}, {}, 'vocal_choir_cinematic'))     # a shipped vocal preset
        self.assertFalse(preflight_lint._sung({}, {'gm': 'piano'}, 'piano'))


class MeterAndBase(unittest.TestCase):
    """A plan follows the score's meter_plan, and a plan built into a base score is heard with the base's parts."""

    def test_bars_follow_the_meter_plan(self):
        score = {'ts': [4, 4], 'meter_plan': [{'at_beat': 0.0, 'num': 4, 'den': 4}, {'at_beat': 8.0, 'num': 7, 'den': 8},
                                               {'at_beat': 15.0, 'num': 3, 'den': 4}]}
        self.assertEqual([notes_plan.bar_start(score, b) for b in (1, 3, 4, 5, 6, 7)], [0.0, 8.0, 11.5, 15.0, 18.0, 21.0])
        part = {'name': 'x', 'phrases': [{'bar': 4, 'beat': 0.5, 'notes': 'C4:1'}]}
        self.assertAlmostEqual(notes_plan.part_notes(part, score, notes_plan.data())[0]['t'], 12.0)

    def test_tension_is_measured_with_the_base_score(self):
        base = {'bpm': 120, 'ts': [4, 4], 'key': 'D', 'tracks': [
            {'name': 'pedal', 'role': 'drone', 'notes': [{'t': 0, 'd': 16, 'p': 38, 'v': 60}]}]}
        plan = {'score': {'bpm': 120, 'key': 'D'},
                'sections': [{'name': 'calm', 'from_bar': 1, 'to_bar': 2, 'tension': 0.1},
                             {'name': 'unease', 'from_bar': 3, 'to_bar': 4, 'tension': 0.7, 'devices': ['tritone_pedal']}],
                'parts': [{'name': 'cl', 'role': 'counter', 'writing': 'clarinet',
                           'phrases': [{'bar': 1, 'notes': 'A3:8:50'}, {'bar': 3, 'notes': 'G#3:8:50'}]}]}
        alone = notes_plan.problems(plan)
        self.assertTrue(any(l == 'FAIL' for l, _ in alone), alone)          # one voice alone: nothing to clash with
        with_base = notes_plan.problems(plan, base=base)
        self.assertFalse([r for r in with_base if r[0] == 'FAIL'], with_base)   # G#3 a tritone over the base's D2
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'scores').mkdir()
            Path(d, 'scores', 'base.json').write_text(json.dumps(base))
            got = notes_plan.base_score(dict(plan, into='scores/base.json'), d)
            self.assertEqual(got['tracks'][0]['name'], 'pedal')
            with self.assertRaises(ValueError):
                notes_plan.base_score(dict(plan, into='scores/missing.json'), d)
            built = notes_plan.build(plan, base=got)
            self.assertEqual([t['name'] for t in built['tracks']], ['pedal', 'cl'])


if __name__ == '__main__':
    unittest.main()
