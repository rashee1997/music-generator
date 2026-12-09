"""sfizz as the default SFZ engine, SFZ as the secondary source, and hybrids whose layers may be SFZ patches (SSO) beside SoundFont and model layers.

Run: python -m pytest tests/test_sfizz_hybrid.py
"""
import copy
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import hybrid          # noqa: E402
import part_profile    # noqa: E402
import presets         # noqa: E402
import sfz_libs        # noqa: E402
import sfz_render      # noqa: E402

SR = 22050


def sfz_hybrid():
    """A valid SSO + SF2 hybrid (the library need not be installed: only a patch that is installed is checked)."""
    return dict(
        name='t_strings', character='A recorded section with a SoundFont ensemble on top.', sustain=True, range=[55, 96],
        layers=[dict(name='bow', source='sfz', library='sso', patch='Strings - Notation/1st Violins Legato', gain_db=-2.0, fallback='violin',
                     job='body', why='the recorded bow, with a legato transition'),
                dict(name='air', source='sf2', instrument='string_ensemble', gain_db=-11.0, hpf_hz=500, delay_ms=14, job='air',
                     why='a wide ensemble above 500 Hz, a little late')],
        sources=['Sonatina Symphonic Orchestra (CC Sampling Plus 1.0)', 'General MIDI string ensemble'])


class BackendOrder(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.pop('MUSICGEN_SFZ_BACKEND', None)

    def tearDown(self):
        os.environ.pop('MUSICGEN_SFZ_BACKEND', None)
        if self._env is not None:
            os.environ['MUSICGEN_SFZ_BACKEND'] = self._env

    def test_sfizz_is_first_and_the_builtin_renderer_is_last(self):
        self.assertEqual(sfz_render.backend_order({}), ('sfizz_render', 'libsfizz', 'builtin'))
        self.assertEqual(sfz_render.backend_order(None)[-1], 'builtin')

    def test_a_block_or_the_environment_narrows_the_order(self):
        self.assertEqual(sfz_render.backend_order({'backend': 'sfizz'}), ('sfizz_render', 'libsfizz'))   # never the built-in
        self.assertEqual(sfz_render.backend_order({'backend': 'builtin'}), ('builtin',))
        os.environ['MUSICGEN_SFZ_BACKEND'] = 'libsfizz'
        self.assertEqual(sfz_render.backend_order({}), ('libsfizz',))
        self.assertEqual(sfz_render.backend_order({'backend': 'sfizz_render'}), ('sfizz_render',))        # the block wins

    def test_an_unknown_backend_is_an_error_that_lists_the_choices(self):
        with self.assertRaises(sfz_render.SfzUnavailable) as cm:
            sfz_render.backend_order({'backend': 'wat'})
        self.assertIn('sfizz_render', str(cm.exception))

    def test_a_missing_engine_passes_the_part_to_the_next_and_says_so(self):
        calls = []

        def make(name, fail):
            def play(*a):
                calls.append(name)
                if fail:
                    raise sfz_render.SfzUnavailable(f'{name} cannot play this')
                return np.zeros((10, 2), np.float32)
            return play
        saved = (dict(sfz_render._PLAYERS), sfz_render.backend_available, sfz_libs.effective_block)
        try:
            sfz_render._PLAYERS.update(sfizz_render=make('sfizz_render', True), libsfizz=make('libsfizz', False), builtin=make('builtin', False))
            sfz_render.backend_available = lambda name, project=None: (True, '')
            sfz_libs.effective_block = lambda blk, project=None: dict(blk, library='x', patch='y')
            rep = {}
            sfz_render.render([], [], None, {'library': 'x', 'patch': 'y'}, lambda t: 1.0, SR, report=rep)
            self.assertEqual(calls, ['sfizz_render', 'libsfizz'])
            self.assertEqual(rep['backend'], 'libsfizz')
            self.assertIn('sfizz_render', rep['skipped'])
            calls.clear()                                  # a narrowed order never reaches the built-in renderer
            with self.assertRaises(sfz_render.SfzUnavailable):
                sfz_render.render([], [], None, {'library': 'x', 'patch': 'y', 'backend': 'sfizz_render'}, lambda t: 1.0, SR)
            self.assertEqual(calls, ['sfizz_render'])
        finally:
            sfz_render._PLAYERS.clear()
            sfz_render._PLAYERS.update(saved[0])
            sfz_render.backend_available, sfz_libs.effective_block = saved[1], saved[2]

    def test_a_bug_in_an_engine_is_not_hidden_by_the_next_one(self):
        saved = (dict(sfz_render._PLAYERS), sfz_render.backend_available, sfz_libs.effective_block)
        try:
            def boom(*a):
                raise KeyError('a bug')
            sfz_render._PLAYERS.update(sfizz_render=boom)
            sfz_render.backend_available = lambda name, project=None: (True, '')
            sfz_libs.effective_block = lambda blk, project=None: dict(blk)
            with self.assertRaises(KeyError):
                sfz_render.render([], [], None, {'library': 'x', 'patch': 'y'}, lambda t: 1.0, SR)
        finally:
            sfz_render._PLAYERS.clear()
            sfz_render._PLAYERS.update(saved[0])
            sfz_render.backend_available, sfz_libs.effective_block = saved[1], saved[2]


class EnginePreset(unittest.TestCase):
    def test_the_sfizz_preset_documents_the_build_and_the_order(self):
        e = presets.exact('sfzlib', 'sfizz')
        self.assertEqual(sfz_libs.entry_problems('sfizz', e), [])
        self.assertTrue(e['build']['ref'][0].isdigit() and e['build']['repo'].startswith('https://'))
        self.assertEqual(e['build']['cmake']['SFIZZ_RENDER'], 'ON')
        self.assertEqual(sfz_libs.problems(), [])

    def test_a_build_recipe_must_pin_a_ref(self):
        e = copy.deepcopy(presets.exact('sfzlib', 'sfizz'))
        e['build']['ref'] = ''
        self.assertTrue(any('pinned' in x for x in sfz_libs.entry_problems('sfizz', e)))

    def test_engine_summary_names_the_engine_a_render_would_use(self):
        got = sfz_libs.engine_summary()
        self.assertIn(got['playing'], ('sfizz_render', 'libsfizz', 'builtin', None))
        self.assertEqual(set(got['backends']), {'sfizz_render', 'libsfizz', 'builtin'})


class SfzLayers(unittest.TestCase):
    def test_sso_plus_sf2_is_a_valid_hybrid(self):
        self.assertEqual(hybrid.problems(sfz_hybrid()), [])
        self.assertEqual(hybrid.combo(sfz_hybrid()), 'sfz+sf2')

    def test_one_source_is_not_a_hybrid(self):
        p = sfz_hybrid()
        p['layers'][1] = dict(p['layers'][0], name='two')
        self.assertTrue(any('at least two different sources' in x for x in hybrid.problems(p)))

    def test_model_sf2_and_sfz_can_all_meet_in_one_instrument(self):
        p = sfz_hybrid()
        p['layers'].append(dict(name='drop', source='model', instrument='timpani', gain_db=-10.0, why='a modelled membrane for the sub'))
        self.assertEqual(hybrid.problems(p), [])
        self.assertEqual(hybrid.combo(p), 'sfz+sf2+model')

    def test_a_bad_sfz_layer_is_refused_with_the_reason(self):
        def broken(mut):
            p = sfz_hybrid()
            mut(p['layers'][0])
            return hybrid.problems(p)
        self.assertTrue(any('not in the sfzlib registry' in x for x in broken(lambda ly: ly.update(library='no_such_lib'))))
        self.assertTrue(any('"library"' in x for x in broken(lambda ly: ly.pop('library'))))
        self.assertTrue(any('"patch"' in x for x in broken(lambda ly: ly.update(patch=''))))
        self.assertTrue(any('instrument' in x for x in broken(lambda ly: ly.update(instrument='violin'))))
        self.assertTrue(any('fallback' in x for x in broken(lambda ly: ly.update(fallback='no_such_gm'))))
        self.assertTrue(any('backend' in x for x in broken(lambda ly: ly.update(sfz={'backend': 'wat'}))))
        self.assertTrue(any('job' in x for x in broken(lambda ly: ly.update(job='sparkle_fairy'))))
        self.assertTrue(any('belong to an sfz layer' in x for x in hybrid.problems(dict(sfz_hybrid(), layers=[
            dict(sfz_hybrid()['layers'][1], library='sso'), sfz_hybrid()['layers'][0]]))))

    def test_the_layer_track_plays_the_renderers_sfz_shorthand_with_its_fallback(self):
        tr = dict(name='x', instrument='hybrid:t_strings', role='melody', notes=[dict(t=0, d=1, p=70, v=90)], sfz={'cc': 'volume'})
        sub = hybrid.layer_track(tr, sfz_hybrid()['layers'][0])
        self.assertEqual(sub['instrument'], 'sfz:sso/Strings - Notation/1st Violins Legato')
        self.assertEqual(sub['sfz']['fallback'], 'gm')
        self.assertEqual(sub['sfz']['fallback_gm'], 'violin')
        self.assertNotIn('cc', sub['sfz'])                       # the hybrid track's own block is not inherited by a layer
        blk = sfz_render.block_of(sub['instrument'], sub, None)
        self.assertEqual((blk['library'], blk['patch']), ('sso', 'Strings - Notation/1st Violins Legato'))

    def test_every_sso_recipe_of_the_notes_is_a_valid_hybrid(self):
        import instrument_notes
        doc = instrument_notes.load()
        self.assertEqual(instrument_notes.problems(doc), [])
        kinds = {hybrid.combo(instrument_notes.build_preset(k, r)) for k, r in instrument_notes.recipes(doc)}
        self.assertIn('sfz+sf2', kinds)

    def test_every_instrument_of_the_notes_says_what_to_write_and_how_it_plays(self):
        import instrument_notes
        for k, v in instrument_notes.load()['instruments'].items():
            self.assertGreaterEqual(len(v['musical_notes']), 3, k)
            for key in ('job', 'dynamics', 'articulation', 'in_a_chase', 'ending'):
                self.assertTrue(v['hollywood'].get(key), f'{k}.hollywood.{key}')
            self.assertTrue(all(v['sso_vs_sf2'].get(x) for x in ('sso_gives', 'sf2_gives', 'pair_when')), k)


class ProjectWiring(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.dir = self._td.name
        os.makedirs(os.path.join(self.dir, 'presets', 'hybrids'))
        with open(os.path.join(self.dir, 'presets', 'hybrids', 't_strings.json'), 'w', encoding='utf-8') as fh:
            json.dump(sfz_hybrid(), fh)
        presets.add_project(self.dir)
        self.score = dict(tracks=[dict(name='violins', instrument='hybrid:t_strings', role='melody', notes=[dict(t=0, d=1, p=70, v=90)]),
                                  dict(name='plain', instrument='cello', role='bass', notes=[dict(t=0, d=1, p=40, v=90)])])

    def tearDown(self):
        presets.remove_project(self.dir) if hasattr(presets, 'remove_project') else None
        self._td.cleanup()

    def test_the_catalogue_sees_the_sfz_layers_of_a_hybrid(self):
        names = [t for t, _ in sfz_libs.score_blocks(self.score)]
        self.assertEqual(names, ['violins.bow'])
        self.assertEqual([r[:2] for r in sfz_libs.score_refs(self.score)], [('violins.bow', 'sso')])

    def test_a_layer_with_a_fallback_is_a_warning_not_a_failure_when_the_library_is_absent(self):
        def absent(*a, **k):                                           # the library is a download: pretend this host has none
            raise LookupError('library "sso" is not installed in this project')
        saved = (sfz_libs.find_patch, sfz_libs.effective_block)
        sfz_libs.find_patch = sfz_libs.effective_block = absent
        try:
            probs = sfz_libs.sfz_problems(self.score, self.dir)
            warns = sfz_libs.sfz_warnings(self.score, self.dir)
        finally:
            sfz_libs.find_patch, sfz_libs.effective_block = saved
        self.assertFalse([p for p in probs if 'violins.bow' in p], probs)
        self.assertTrue(any('violins.bow' in w and 'General MIDI "violin"' in w for w in warns), warns)

    def test_the_part_profile_follows_the_share_of_the_recording(self):
        tr = self.score['tracks'][0]
        wet = part_profile.resolve(tr, presets.find_instrument('hybrid:t_strings'))
        self.assertEqual(wet['mode'], part_profile.MODE_WET)           # -2 dB against -11 dB: the recording carries the stem
        p = sfz_hybrid()
        p['layers'][0]['gain_db'], p['layers'][1]['gain_db'] = -14.0, -1.0
        dry = part_profile.resolve(tr, p)
        self.assertEqual(dry['mode'], part_profile.MODE_DRY)
        p['library_profile'] = 'recorded_wet'                          # an explicit answer always wins
        self.assertEqual(part_profile.resolve(tr, p)['mode'], part_profile.MODE_WET)
        self.assertIsNone(part_profile._hybrid_share(dict(instrument='cello'), None))

    def test_the_render_schedules_a_hybrid_with_an_sfz_layer_with_the_sfz_tracks(self):
        import render_natural as rn
        self.assertTrue(rn._is_sfz_track(self.score['tracks'][0]))
        self.assertFalse(rn._is_sfz_track(self.score['tracks'][1]))
        self.assertFalse(rn._is_sfz_track(dict(instrument='hybrid:glass_cello')))

    def test_the_cache_key_holds_each_layer_patch_and_engine(self):
        import render_natural as rn
        got = rn._sfz_patch_id(self.score['tracks'][0])
        self.assertEqual(got[0][0], 'bow')
        self.assertIn(got[0][2], ('sfizz_render', 'libsfizz', 'builtin', None))


class Palette(unittest.TestCase):
    def test_a_bare_sfz_part_is_flagged_unless_the_user_asked_and_a_hybrid_layer_is_not(self):
        import palette
        score = dict(tracks=[dict(name='a', instrument='sfz:sso/Strings - Notation/Celli Sustain', notes=[dict(t=0, d=1, p=40, v=90)]),
                             dict(name='b', instrument='hybrid:glass_cello', notes=[dict(t=0, d=1, p=70, v=90)]),
                             dict(name='c', instrument='synth:flute', notes=[dict(t=0, d=1, p=70, v=90)])])
        flags = palette.report(score)['flags']
        self.assertTrue(any('secondary source' in f for f in flags))
        asked = palette.report(score, sheet=dict(instrumentation=dict(sfz_requested='the user asked for a real orchestra library', parts=[])))
        self.assertFalse(any('secondary source' in f for f in asked['flags']))
        self.assertFalse(any('secondary source' in f for f in palette.report(dict(tracks=score['tracks'][1:]))['flags']))

    def test_suggest_offers_sso_sf2_recipes_after_the_custom_colours(self):
        import palette
        got = palette.suggest('a tense storm chase with fast flute runs')
        self.assertTrue(got['sfz_layers'])
        self.assertTrue(all(it['backend'].startswith('hybrid:') for it in got['sfz_layers']))


class Scaffold(unittest.TestCase):
    def test_scaffold_writes_a_valid_hybrid_preset_into_the_project(self):
        import instrument_notes
        with tempfile.TemporaryDirectory() as td:
            path = instrument_notes.scaffold(instrument_notes.load(), 'violins/bowed_silk', td)
            with open(path, encoding='utf-8') as fh:
                p = json.load(fh)
            self.assertEqual(hybrid.problems(p), [])
            with self.assertRaises(SystemExit):                       # never overwrites silently
                instrument_notes.scaffold(instrument_notes.load(), 'violins/bowed_silk', td)
            with self.assertRaises(SystemExit):
                instrument_notes.scaffold(instrument_notes.load(), 'violins/no_such', td)


class SetupProject(unittest.TestCase):
    def test_new_project_creates_the_hybrids_folder_and_copies_recipes(self):
        import setup_project
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, 'p')
            setup_project.scaffold_project(proj, title='T', hybrids=['horns/siren_horns', 'timpani/thunder_timpani'])
            got = sorted(os.listdir(os.path.join(proj, 'presets', 'hybrids')))
            self.assertEqual(got, ['siren_horns.json', 'thunder_timpani.json'])
            with open(os.path.join(proj, 'presets', 'hybrids', 'thunder_timpani.json'), encoding='utf-8') as fh:
                self.assertEqual(hybrid.problems(json.load(fh)), [])
            with open(os.path.join(proj, 'STATUS.md'), encoding='utf-8') as fh:
                status = fh.read()
            for word in ('instrument_notes.py', 'secondary', 'sfizz_render', '--sfz-engine'):
                self.assertIn(word, status.lower() if word == 'secondary' else status)

    def test_the_skill_folder_is_searched_for_the_engine(self):
        with tempfile.TemporaryDirectory() as td:
            exe = os.path.join(td, 'libs', 'engine', 'sfizz', 'bin', sfz_libs.engine_name())
            os.makedirs(os.path.dirname(exe))
            open(exe, 'w').close()
            old = os.environ.pop('SFIZZ_RENDER', None)
            try:
                from unittest import mock
                with mock.patch.object(sfz_libs, '__file__', os.path.join(td, 'scripts', 'sfz_libs.py')), \
                     mock.patch('shutil.which', return_value=None):
                    self.assertEqual(str(sfz_libs.find_engine(os.path.join(td, 'elsewhere'))), exe)
            finally:
                if old:
                    os.environ['SFIZZ_RENDER'] = old


@unittest.skipUnless(sfz_libs.find_engine(), 'sfizz_render is not installed on this host (python scripts/sfz_libs.py engine --project <dir>)')
class RealSfizz(unittest.TestCase):
    """A one-region patch played by the real sfizz_render: a CC11 curve must change the level (the libsfizz path cannot do this)."""

    def test_the_dynamics_curve_reaches_the_engine_as_a_controller(self):
        import soundfile as sf
        with tempfile.TemporaryDirectory() as td:
            t = np.arange(SR) / SR
            sf.write(os.path.join(td, 'tone.wav'), (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), SR)
            sfz = os.path.join(td, 'p.sfz')
            with open(sfz, 'w', encoding='utf-8') as fh:
                fh.write('<region> sample=tone.wav key=57 pitch_keycenter=57 lokey=0 hikey=127 loop_mode=loop_continuous\n')
            ev = [dict(t=0.0, p=57, v=100, dur=2.0)]
            blk = dict(library='x', patch='y', cc='expression', note_dyn=False)
            pm_loud = sfz_render.midi_for(ev, [2.0], blk, lambda tt: 1.0, 'p.sfz')
            pm_swell = sfz_render.midi_for(ev, [2.0], blk, lambda tt: 0.1 if tt < 1.0 else 1.0, 'p.sfz')
            levels = [{c.value for c in pm.instruments[0].control_changes if c.number == 11} for pm in (pm_loud, pm_swell)]
            self.assertEqual(levels[0], {127})
            self.assertEqual(levels[1], {13, 127})                          # the curve goes out as CC11 steps (0.1 * 127 = 13)
            # and the engine obeys it: the swelling note is quiet in its first half and loud in its second
            import subprocess
            mid, wav = os.path.join(td, 'swell.mid'), os.path.join(td, 'swell.wav')
            pm_swell.write(mid)
            subprocess.run([str(sfz_libs.find_engine()), '--sfz', sfz, '--midi', mid, '--wav', wav, '-s', str(SR), '-q', '1', '--use-eot'],
                           cwd=td, capture_output=True, check=True, timeout=120)
            x, _ = sf.read(wav, dtype='float32', always_2d=True)
            first = float(np.sqrt(np.mean(x[int(0.2 * SR):int(0.8 * SR)] ** 2)))
            second = float(np.sqrt(np.mean(x[int(1.2 * SR):int(1.8 * SR)] ** 2)))
            self.assertGreater(second, 3.0 * first)


if __name__ == '__main__':
    unittest.main()
