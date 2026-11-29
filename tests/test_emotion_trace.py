# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""emotion_trace.py and `arc_report.py --emotion`: the persisted traces, the six flags, the project's emotion arc, and that nothing else moved.

Each flag is driven with a positive control (a trace that must raise it) and a negative control (one that must not), and with
the declaration that turns it into `matches declaration`. A flag that cannot fire is not a flag.
"""
import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import shutil
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts', 'helpers'))
sys.path.insert(0, HERE)

import arc_report  # noqa: E402
import chem_rows  # noqa: E402
import emotion_trace as et  # noqa: E402
from test_chem_gate import BPM, BARS, HIT_S, score_for, sheet_for  # noqa: E402

SR = 22050


def _wav(path, kind='build', seconds=None):
    """A deterministic master: a pulse of clicks over a tone whose level steps up at the hit (`build`), or constant (`flat`)."""
    seconds = seconds or BARS * 4 * 60.0 / BPM
    n = int(seconds * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    level = np.where(t < HIT_S, 0.05, 0.35) if kind == 'build' else np.full(n, 0.2)
    x = level * np.sin(2 * np.pi * 220.0 * t) + 0.02 * rng.standard_normal(n)
    for c in np.arange(0.0, seconds - 0.1, 0.5):
        i = int(c * SR)
        x[i:i + 200] += level[i] * 2.0 * np.hanning(200)
    sf.write(path, np.column_stack([x, x]).astype(np.float32), SR, subtype='FLOAT')


def _project(tmp, kind='build'):
    """A project folder with a score, a direction sheet and a master; returns (project, score_path, wav, score, sheet)."""
    score, sheet = score_for('resolved'), sheet_for('resolved')
    score['plan'] = dict(sections=[dict(name=s['name'], start_s=s['start_s'], end_s=s['end_s'], energy=s['energy'])
                                   for s in sheet['sections']])
    os.makedirs(os.path.join(tmp, 'scores'))
    os.makedirs(os.path.join(tmp, 'direction'))
    os.makedirs(os.path.join(tmp, 'out'))
    score_path = os.path.join(tmp, 'scores', 'p_score.json')
    json.dump(score, open(score_path, 'w'))
    json.dump(sheet, open(os.path.join(tmp, 'direction', 'direction_p.json'), 'w'))
    wav = os.path.join(tmp, 'out', 'p.wav')
    _wav(wav, kind)
    return tmp, score_path, wav, score, sheet


def stub(**over):
    """A hand-built trace: a 60 s piece with four 15 s plan sections, a 4 Hz proxy and a 10 Hz loudness series."""
    n4, n10 = 240, 600
    t4 = np.arange(n4) * 0.25
    proxy = np.where(t4 < 30, -1.0, 1.0) + 0.0 * t4
    mom = np.where(np.arange(n10) * 0.1 < 30, -30.0, -20.0)
    tr = dict(schema=et.SCHEMA,
              source=dict(wav='x.wav', audio_sha1='0', duration_s=60.0, sr=22050, piece_type='p', focus='melody'),
              loudness=dict(integrated_lufs=-25.0, lra_lu=10.0, momentary_hop_s=0.1, momentary_lufs=mom.tolist(),
                            short_hop_s=0.5, short_term_lufs=np.where(np.arange(120) * 0.5 < 30, -30.0, -20.0).tolist()),
              chem=dict(step_s=0.25, proxy=proxy.tolist(), pools={}, measured={},
                        arrivals=[dict(at_s=30.0, declared=True, strength=1.0)]),
              affect=dict(names=['a', 'b', 'c', 'd'], arousal=[-1.0, -0.8, 0.8, 1.0], valence=[0.3, 0.3, 0.4, 0.4],
                          spans=[], target_valence=0.5),
              plan=[dict(name=n, start_s=15.0 * i, end_s=15.0 * (i + 1), energy=e)
                    for i, (n, e) in enumerate(zip('abcd', (0.2, 0.3, 0.8, 0.9)))],
              onsets_s=[0.5 * i for i in range(120)], ear={}, hits=[])
    for k, v in over.items():
        tr[k] = v
    return tr


def flag(res, name):
    return next(f for f in res['flags'] if f['id'] == name)


class Preset(unittest.TestCase):
    def test_the_shipped_preset_loads_and_every_block_says_why(self):
        cfg = et.config()
        for b in et.BLOCKS:
            self.assertTrue(cfg[b]['why'].strip(), b)

    def test_an_unknown_block_or_a_non_number_in_a_project_is_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'presets', 'gate', 'chem'))
            p = os.path.join(d, 'presets', 'gate', 'chem', 'emotion_trace.json')
            json.dump({'hitt': {'min_rise': 1.0}}, open(p, 'w'))
            with self.assertRaises(et.EmotionTraceError):
                et.config(d)
            json.dump({'hit': {'min_rise': 'big', 'why': 'x'}}, open(p, 'w'))
            with self.assertRaises(et.EmotionTraceError):
                et.config(d)
            json.dump({'hit': {'min_rise': 2.0, 'why': 'a measured reason'}}, open(p, 'w'))
            self.assertEqual(et.config(d)['hit']['min_rise'], 2.0)
            self.assertEqual(et.config()['hit']['min_rise'], 0.5)       # the shipped file is untouched


class Novelty(unittest.TestCase):
    def test_it_peaks_at_the_boundary_between_two_blocks(self):
        f = np.vstack([np.tile([1.0, 0.0], (30, 1)), np.tile([0.0, 1.0], (30, 1))])
        v = et.novelty(f, 1.0, 8.0, 0.25)
        self.assertLessEqual(abs(int(np.argmax(v)) - 30), 1)
        self.assertGreater(float(v.max()), 0.3)

    def test_a_constant_feature_has_no_novelty(self):
        v = et.novelty(np.tile([1.0, 1.0], (60, 1)), 1.0, 8.0, 0.25)
        self.assertLess(float(np.max(np.abs(v))), 1e-9)

    def test_a_series_shorter_than_the_kernel_is_not_measured(self):
        self.assertIsNone(et.novelty(np.ones((10, 2)), 1.0, 8.0, 0.25))


class Flags(unittest.TestCase):
    def test_a_piece_that_moves_raises_no_flag(self):
        res = et.analyse(stub())
        self.assertEqual([f['status'] for f in res['flags'] if f['status'] == 'FLAG'], [])
        self.assertEqual(flag(res, 'flat_arousal')['status'], 'ok')
        self.assertEqual(flag(res, 'hit_response')['status'], 'ok')
        self.assertEqual(flag(res, 'valence_sign')['status'], 'ok')
        self.assertGreater(res['rho'], 0.9)

    def test_flat_arousal_fires_when_the_plan_asks_for_range_and_the_loudness_does_not_move(self):
        tr = stub()
        tr['loudness']['short_term_lufs'] = [-25.0] * 120
        res = et.analyse(tr)
        self.assertEqual(flag(res, 'flat_arousal')['status'], 'FLAG')

    def test_flat_arousal_matches_a_declared_flat_plan(self):
        tr = stub()
        tr['loudness']['short_term_lufs'] = [-25.0] * 120
        for s in tr['plan']:
            s['energy'] = 0.3
        self.assertEqual(flag(et.analyse(tr), 'flat_arousal')['status'], 'matches declaration')

    def test_a_hit_with_no_rise_is_flagged_and_a_declared_silence_is_not(self):
        tr = stub()
        tr['chem']['proxy'] = [0.0] * 240
        self.assertEqual(flag(et.analyse(tr), 'hit_response')['status'], 'FLAG')
        tr['hits'] = [dict(t=30.0, kind='cut', silence_after_s=2.0)]
        self.assertEqual(flag(et.analyse(tr), 'hit_response')['status'], 'matches declaration')

    def test_no_declared_hit_is_not_measured_not_ok(self):
        tr = stub()
        tr['chem']['arrivals'] = []
        self.assertEqual(flag(et.analyse(tr), 'hit_response')['status'], 'not measured')

    def test_hit_response_reads_the_rise_and_the_lag(self):
        res = et.analyse(stub())
        h = res['hits'][0]
        self.assertAlmostEqual(h['rise'], 2.0, places=1)       # from -1 to +1 in z units
        self.assertLessEqual(h['lag_s'], 0.5)

    def test_a_valence_that_never_takes_the_asked_sign_is_flagged_and_a_neutral_ask_is_not(self):
        tr = stub()
        tr['affect']['valence'] = [-0.3, -0.2, -0.4, -0.5]
        self.assertEqual(flag(et.analyse(tr), 'valence_sign')['status'], 'FLAG')
        tr['affect']['target_valence'] = 0.0
        self.assertEqual(flag(et.analyse(tr), 'valence_sign')['status'], 'matches declaration')
        tr['affect']['target_valence'] = None
        self.assertEqual(flag(et.analyse(tr), 'valence_sign')['status'], 'not measured')

    def test_a_periodic_arousal_trace_with_no_boundary_is_flagged_as_repeating(self):
        tr = stub()
        t4 = np.arange(240) * 0.25
        tr['chem']['proxy'] = np.sin(2 * np.pi * t4 / 10.0).tolist()           # 20 s is two whole periods
        tr['loudness']['momentary_lufs'] = [-25.0] * 600
        res = et.analyse(tr)
        self.assertEqual(flag(res, 'habituation')['status'], 'FLAG', flag(res, 'habituation')['detail'])

    def test_a_trace_with_one_clear_boundary_is_not_a_repeat(self):
        res = et.analyse(stub())
        self.assertEqual(flag(res, 'habituation')['status'], 'ok', flag(res, 'habituation')['detail'])
        self.assertIn('largest novelty', flag(res, 'habituation')['detail'])

    def test_a_loop_whose_period_misses_a_single_lag_is_still_found(self):
        tr = stub()
        t4 = np.arange(240) * 0.25
        tr['chem']['proxy'] = np.sin(2 * np.pi * t4 / 8.0 + 1.0).tolist()      # 8 s loop: 16 and 24 s repeat, 20 s does not
        self.assertEqual(flag(et.analyse(tr), 'habituation')['status'], 'FLAG')

    def test_noise_is_not_a_repeat(self):
        tr = stub()
        tr['chem']['proxy'] = np.random.default_rng(3).standard_normal(240).tolist()
        self.assertEqual(flag(et.analyse(tr), 'habituation')['status'], 'ok')

    def test_a_short_piece_is_not_measured_for_habituation(self):
        tr = stub()
        tr['chem']['proxy'] = tr['chem']['proxy'][:40]
        self.assertEqual(flag(et.analyse(tr), 'habituation')['status'], 'not measured')

    def test_groove_lock_flags_a_section_with_no_pulse_only_for_a_groove_piece(self):
        tr = stub()
        tr['source']['focus'] = 'groove'
        tr['onsets_s'] = [0.5 * i for i in range(60)]                          # a pulse for the first 30 s only
        res = et.analyse(tr)
        g = flag(res, 'groove_lock')
        self.assertEqual(g['status'], 'FLAG')
        self.assertIn('c', g['detail'])
        tr['source']['focus'] = 'melody'
        self.assertEqual(flag(et.analyse(tr), 'groove_lock')['status'], 'not measured')

    def test_groove_lock_passes_a_steady_pulse(self):
        tr = stub()
        tr['source']['focus'] = 'groove'
        self.assertEqual(flag(et.analyse(tr), 'groove_lock')['status'], 'ok')

    def test_the_analysis_is_deterministic(self):
        a, b = et.analyse(stub()), et.analyse(copy.deepcopy(stub()))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_a_flag_is_one_of_four_statuses(self):
        for f in et.analyse(stub())['flags']:
            self.assertIn(f['status'], ('ok', 'FLAG', 'matches declaration', 'not measured'))
        self.assertEqual([f['id'] for f in et.analyse(stub())['flags']],
                         ['flat_arousal', 'hit_response', 'habituation', 'valence_sign', 'groove_lock', 'section_emotion'])


def arc_for(names, valences, arousals):
    return dict(sections=[dict(section=n, emotions=['x'], valence=v, arousal=a, why='w') for n, v, a in zip(names, valences, arousals)])


def write_arc(project, sections, **top):
    d = os.path.join(project, 'presets', 'gate', 'chem')
    os.makedirs(d, exist_ok=True)
    body = dict(name='emotion_arc', brief='happy upbeat', research=['knowledgebase/sound-design/valence-arousal.md'], sections=sections)
    body.update(top)
    json.dump({k: v for k, v in body.items() if v is not None}, open(os.path.join(d, 'emotion_arc.json'), 'w'))


PLAN = [dict(name=n) for n in ('build', 'hit', 'tail')]


class EmotionArc(unittest.TestCase):
    def test_a_project_without_an_arc_has_none_and_the_flag_says_not_measured(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(et.load_arc(d))
        self.assertEqual(flag(et.analyse(stub()), 'section_emotion')['status'], 'not measured')

    def test_the_coordinates_come_from_the_vocabulary_and_are_averaged_not_typed(self):
        import presets
        co = presets.load('intent')['valence_arousal']['emotions']
        with tempfile.TemporaryDirectory() as d:
            write_arc(d, [dict(section='build', emotions=['calm', 'hopeful'], why='w')])
            s = et.load_arc(d, PLAN)['sections'][0]
            self.assertEqual(s['emotions'], ['calm', 'hopeful'])
            self.assertAlmostEqual(s['valence'], (co['calm']['valence'] + co['hopeful']['valence']) / 2)
            self.assertAlmostEqual(s['arousal'], (co['calm']['arousal'] + co['hopeful']['arousal']) / 2)

    def test_a_synonym_resolves_to_its_emotion(self):
        with tempfile.TemporaryDirectory() as d:
            write_arc(d, [dict(section='build', emotions=['Joyful'], why='w')])       # case and spacing are the vocabulary's business
            self.assertEqual(et.load_arc(d, PLAN)['sections'][0]['emotions'], ['joyful'])

    def test_every_malformed_arc_is_an_error_not_a_default(self):
        ok = dict(section='build', emotions=['calm'], why='w')
        cases = {
            'unknown top key': lambda d: write_arc(d, [ok], mood='x'),
            'unknown section key': lambda d: write_arc(d, [dict(ok, valence=0.5)]),
            'a word that is no emotion': lambda d: write_arc(d, [dict(ok, emotions=['zzzz'])]),
            'a word that is a scene, not an emotion': lambda d: write_arc(d, [dict(ok, emotions=['arrival'])]),
            'no why': lambda d: write_arc(d, [dict(ok, why=' ')]),
            'no words': lambda d: write_arc(d, [dict(ok, emotions=[])]),
            'a section the plan lacks': lambda d: write_arc(d, [dict(ok, section='coda')]),
            'a section twice': lambda d: write_arc(d, [ok, ok]),
            'no sections': lambda d: write_arc(d, []),
            'no brief': lambda d: write_arc(d, [ok], brief=''),
            'a brief of spaces': lambda d: write_arc(d, [ok], brief='   '),
            'no research key': lambda d: write_arc(d, [ok], research=None),
            'empty research': lambda d: write_arc(d, [ok], research=[]),
            'research that does not exist': lambda d: write_arc(d, [ok], research=['reports/research_nothing.md']),
        }
        for name, make in cases.items():
            with tempfile.TemporaryDirectory() as d:
                make(d)
                with self.assertRaises(et.EmotionTraceError, msg=name):
                    et.load_arc(d, PLAN)

    def test_research_may_be_a_project_note_or_a_repository_note(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'reports'))
            open(os.path.join(d, 'reports', 'research_x.md'), 'w').write('# note\n')
            write_arc(d, [dict(section='build', emotions=['calm'], why='w')],
                      research=['reports/research_x.md', 'knowledgebase/sound-design/valence-arousal.md'])
            self.assertEqual(len(et.load_arc(d, PLAN)['research']), 2)

    def test_the_arc_carries_the_brief_and_the_research_it_was_loaded_with(self):
        with tempfile.TemporaryDirectory() as d:
            write_arc(d, [dict(section='build', emotions=['calm'], why='w')], brief='happy upbeat')
            a = et.load_arc(d, PLAN)
            self.assertEqual(a['brief'], 'happy upbeat')
            self.assertEqual(a['research'], ['knowledgebase/sound-design/valence-arousal.md'])

    def test_the_template_a_new_project_gets_is_refused_until_it_is_filled(self):
        tpl = os.path.join(HERE, '..', 'templates', 'emotion_arc.json')
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, 'presets', 'gate', 'chem')
            os.makedirs(dest)
            shutil.copy(tpl, os.path.join(dest, 'emotion_arc.json'))
            with self.assertRaises(et.EmotionTraceError):
                et.load_arc(d, PLAN)

    def test_a_project_threshold_override_needs_its_own_reason(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'presets', 'gate', 'chem'))
            p = os.path.join(d, 'presets', 'gate', 'chem', 'emotion_trace.json')
            json.dump({'hit': {'min_rise': 0.9}}, open(p, 'w'))               # the shipped reason must not be inherited
            with self.assertRaises(et.EmotionTraceError):
                et.config(d)
            json.dump({'hit': {'min_rise': 0.9, 'why': 'research_x.md: a 0.9 z rise is the smallest the sheet calls an arrival'}}, open(p, 'w'))
            self.assertEqual(et.config(d)['hit']['min_rise'], 0.9)

    def test_an_arc_that_the_measurement_follows_raises_no_flag(self):
        arc = arc_for('abcd', [0.5, 0.6, 0.7, 0.6], [-0.25, -0.1, 0.55, 0.75])
        res = et.analyse(stub(), arc=arc)
        self.assertEqual(flag(res, 'section_emotion')['status'], 'ok', flag(res, 'section_emotion')['detail'])
        self.assertGreater(res['arc_rho'], 0.6)
        self.assertEqual(res['sections'][0]['want_valence'], 0.5)

    def test_a_section_whose_valence_has_the_opposite_sign_is_flagged_and_named(self):
        arc = arc_for('abcd', [-0.6, 0.6, 0.7, 0.6], [-0.25, -0.1, 0.55, 0.75])
        f = flag(et.analyse(stub(), arc=arc), 'section_emotion')
        self.assertEqual(f['status'], 'FLAG')
        self.assertIn('a (', f['detail'])

    def test_an_arousal_order_the_music_does_not_follow_is_flagged(self):
        arc = arc_for('abcd', [0.5, 0.6, 0.7, 0.6], [0.75, 0.55, -0.1, -0.25])
        res = et.analyse(stub(), arc=arc)
        self.assertLess(res['arc_rho'], 0)
        self.assertEqual(flag(res, 'section_emotion')['status'], 'FLAG')

    def test_a_valence_inside_the_neutral_floor_is_not_an_opposite(self):
        tr = stub()
        tr['affect']['valence'] = [-0.01, 0.3, 0.4, 0.4]
        arc = arc_for('abcd', [0.6, 0.6, 0.7, 0.6], [-0.25, -0.1, 0.55, 0.75])
        self.assertEqual(flag(et.analyse(tr, arc=arc), 'section_emotion')['status'], 'ok')

    def test_the_arc_report_prints_what_each_section_asks_and_reads_the_project_file(self):
        with tempfile.TemporaryDirectory() as d:
            project, score_path, wav, _, _ = _project(d)
            write_arc(project, [dict(section='build', emotions=['calm'], why='w'),
                                dict(section='hit', emotions=['energetic'], why='w'),
                                dict(section='tail', emotions=['tender'], why='w')])
            text = run([wav, '--score', score_path, '--emotion', '--no-save'])
            self.assertIn('asks A', text)
            self.assertIn('calm', text)
            self.assertIn('section_emotion', text)
            self.assertIn('rank correlation of the arousal the emotion words ask for', text)

    def test_run_passes_the_project_arc_to_the_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, _ = _project(d)
            write_arc(project, [dict(section='build', emotions=['calm'], why='w'),
                                dict(section='hit', emotions=['energetic'], why='w'),
                                dict(section='tail', emotions=['tender'], why='w')])
            _, res = et.run(score, wav, project)
            self.assertNotEqual(flag(res, 'section_emotion')['status'], 'not measured')
            self.assertEqual(res['sections'][1]['emotions'], ['energetic'])


class Scaffold(unittest.TestCase):
    def test_a_new_project_gets_the_arc_template_and_the_pipeline_refuses_it_until_filled(self):
        import setup_project
        with tempfile.TemporaryDirectory() as d:
            proj = os.path.join(d, 'p')
            with contextlib.redirect_stdout(io.StringIO()):
                setup_project.scaffold_project(proj, 'Scaffold Check')
            made = os.path.join(proj, 'presets', 'gate', 'chem', 'emotion_arc.json')
            self.assertTrue(os.path.isfile(made))
            self.assertEqual(open(made).read(), open(os.path.join(HERE, '..', 'templates', 'emotion_arc.json')).read())
            with self.assertRaises(et.EmotionTraceError):
                et.load_arc(proj)


class IndoAfroSunrise(unittest.TestCase):
    """The shipped project's own arc must stay valid against its own plan and sheet."""

    def test_its_arc_loads_against_its_plan_and_every_section_has_one(self):
        root = os.path.join(HERE, '..', 'projects', 'indo_afro_sunrise')
        score = json.load(open(os.path.join(root, 'scores', 'indo_afro_sunrise_score.json')))
        plan = et.plan_sections(score)
        arc = et.load_arc(root, plan)
        self.assertEqual([s['section'] for s in arc['sections']], [s['name'] for s in plan])
        sheet = json.load(open(os.path.join(root, 'direction', 'direction_indo_afro_sunrise.json')))
        self.assertEqual([s['name'] for s in sheet['sections']], [s['name'] for s in plan])
        asked = [s['arousal'] for s in arc['sections']]
        energy = [s['energy'] for s in plan]
        from scipy.stats import spearmanr
        self.assertEqual(float(spearmanr(asked, energy)[0]), 1.0, 'the words ask for the order the plan promises')


class Persistence(unittest.TestCase):
    def test_build_is_deterministic_and_the_file_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            a = et.build(score, wav, sheet)
            b = et.build(score, wav, sheet)
            self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
            pa = et.save(project, a)
            first = open(pa, 'rb').read()
            et.save(project, b)
            self.assertEqual(first, open(pa, 'rb').read())
            self.assertTrue(pa.endswith(os.path.join('presets', 'gate', 'data', 'emotion.json')))

    def test_the_trace_holds_what_the_readers_need(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            t = et.build(score, wav, sheet)
            self.assertEqual(t['schema'], et.SCHEMA)
            self.assertEqual([s['name'] for s in t['plan']], ['build', 'hit', 'tail'])
            self.assertEqual(t['plan'][1]['energy'], 0.9)
            self.assertEqual(len(t['chem']['proxy']), len(t['chem']['pools']['DA_ant']))
            self.assertGreater(len(t['loudness']['momentary_lufs']), len(t['loudness']['short_term_lufs']))
            self.assertTrue(any(a['declared'] for a in t['chem']['arrivals']))
            self.assertEqual(t['affect']['names'], ['build', 'hit', 'tail'])
            self.assertEqual(t['ear'], {})                      # no ear summary was given: said, not invented
            json.dumps(t)

    def test_load_returns_the_trace_only_for_the_file_it_was_measured_on(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            self.assertIsNone(et.load(project))
            et.save(project, et.build(score, wav, sheet))
            self.assertIsNotNone(et.load(project, wav))
            _wav(wav, 'flat')                                      # a re-render: same length, other content
            self.assertIsNone(et.load(project, wav))

    def test_a_copy_of_the_master_under_another_name_reads_the_same_trace(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            draft = os.path.join(os.path.dirname(wav), '_draft_p.wav')
            shutil.copy(wav, draft)
            et.save(project, et.build(score, draft, sheet))             # the pipeline measures the draft ...
            self.assertIsNotNone(et.load(project, wav))                  # ... and publishes it as out/<project>.wav

    def test_a_tagged_copy_of_the_same_audio_reads_the_same_trace_and_other_audio_does_not(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            et.save(project, et.build(score, wav, sheet))
            tagged = os.path.join(d, 'tagged.wav')
            shutil.copy(wav, tagged)
            with open(tagged, 'ab') as fh:              # bytes appended after the audio chunk, as a tag writer does
                fh.write(b'LIST\x04\x00\x00\x00abcd')
            self.assertNotEqual(open(wav, 'rb').read(), open(tagged, 'rb').read())
            self.assertIsNotNone(et.load(project, tagged))
            other = os.path.join(d, 'other.wav')
            _wav(other, 'flat')
            self.assertIsNone(et.load(project, other))

    def test_run_is_what_the_pipeline_calls_and_it_writes_the_file_with_the_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            trace, res = et.run(score, wav, project)
            self.assertTrue(os.path.isfile(et.path_for(project)))
            self.assertTrue(any(a['declared'] for a in trace['chem']['arrivals']), 'the sheet reached the model')
            self.assertIn('frame_s', trace['ear'])                       # and so did the ear model
            self.assertTrue(et.summary_lines(res)[0].startswith('section energy'))

    def test_a_trace_of_another_schema_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.dirname(et.path_for(d)))
            json.dump({'schema': 999}, open(et.path_for(d), 'w'))
            self.assertIsNone(et.load(d))

    def test_a_round_trip_through_the_file_gives_the_same_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            t = et.build(score, wav, sheet)
            et.save(project, t)
            a = json.dumps(et.analyse(t), sort_keys=True)
            b = json.dumps(et.analyse(et.load(project, wav)), sort_keys=True)
            self.assertEqual(a, b)

    def test_the_gate_pass_writes_the_trace_and_a_failed_write_changes_no_row(self):
        with tempfile.TemporaryDirectory() as d:
            project, _, wav, score, sheet = _project(d)
            rows = chem_rows.rows(score, wav, project_dir=project)
            self.assertTrue(os.path.isfile(et.path_for(project)))
            with mock.patch.object(et, 'save', side_effect=OSError('disk full')), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                again = chem_rows.rows(score, wav, project_dir=project)
            self.assertEqual(rows, again)
            self.assertIn('emotion.json not written', err.getvalue())

    def test_no_project_means_no_file(self):
        with tempfile.TemporaryDirectory() as d:
            _, _, wav, score, sheet = _project(d)
            before = sorted(os.listdir(d))
            chem_rows.rows(score, wav, project_dir=None)
            self.assertEqual(before, sorted(os.listdir(d)))


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        arc_report.main(argv)
    return out.getvalue()


class ArcReport(unittest.TestCase):
    def test_the_default_output_is_unchanged_and_the_flag_only_appends(self):
        with tempfile.TemporaryDirectory() as d:
            project, score_path, wav, score, sheet = _project(d)
            plain = run([wav, '--score', score_path])
            with_flag = run([wav, '--score', score_path, '--emotion', '--no-save'])
            self.assertNotIn('emotion', plain)
            self.assertTrue(with_flag.startswith(plain), 'the default report must be a byte-identical prefix')
            self.assertIn('pressure share', plain)
            self.assertEqual(plain, run([wav, '--score', score_path]))      # and deterministic
            self.assertFalse(os.path.exists(et.path_for(project)), '--no-save writes nothing')

    def test_the_default_report_function_returns_what_it_always_did(self):
        with tempfile.TemporaryDirectory() as d:
            _, score_path, wav, _, _ = _project(d)
            with contextlib.redirect_stdout(io.StringIO()):
                r = arc_report.report(wav, score_path)
            self.assertEqual(set(r), {'integrated', 'top', 'share', 'sections', 'gaps'})

    def test_emotion_prints_sections_hits_and_all_six_flags(self):
        with tempfile.TemporaryDirectory() as d:
            _, score_path, wav, _, _ = _project(d)
            text = run([wav, '--score', score_path, '--emotion', '--no-save'])
            self.assertIn('emotion arc', text)
            for name in ('build', 'hit', 'tail'):
                self.assertIn(name, text)
            self.assertIn(f'hit {HIT_S:.1f} s', text)
            for f in ('flat_arousal', 'hit_response', 'habituation', 'valence_sign', 'groove_lock', 'section_emotion'):
                self.assertIn(f, text)
            self.assertIn('rank correlation', text)

    def test_the_emotion_run_saves_a_trace_and_the_next_run_reads_it_without_measuring(self):
        with tempfile.TemporaryDirectory() as d:
            project, score_path, wav, _, _ = _project(d)
            first = run([wav, '--score', score_path, '--emotion'])
            self.assertIn('measured now', first)
            self.assertTrue(os.path.isfile(et.path_for(project)))
            with mock.patch.object(et, 'build', side_effect=AssertionError('measured again')):
                second = run([wav, '--score', score_path, '--emotion'])
            self.assertIn('read from presets/gate/data/emotion.json', second)
            self.assertEqual(first.split('\n', 0)[0].split('emotion arc')[0], second.split('emotion arc')[0])

    def test_a_flat_master_against_a_declared_build_is_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            _, score_path, wav, _, _ = _project(d)
            _wav(wav, 'flat')
            text = run([wav, '--score', score_path, '--emotion', '--no-save'])
            line = next(l for l in text.splitlines() if 'flat_arousal' in l)
            self.assertIn('FLAG', line)

    def test_a_master_that_builds_into_the_declared_hit_is_not_flagged_flat(self):
        with tempfile.TemporaryDirectory() as d:
            _, score_path, wav, _, _ = _project(d)
            text = run([wav, '--score', score_path, '--emotion', '--no-save'])
            line = next(l for l in text.splitlines() if 'flat_arousal' in l)
            self.assertNotIn('FLAG', line)


if __name__ == '__main__':
    unittest.main()
