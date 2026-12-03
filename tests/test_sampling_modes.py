"""Both ways a sampled part can play (scripts/sampling.py): the recorded library through the native sampler, or the
part's General MIDI program. One decision is shared by the renderer, the stem cache, the project gate and stage 2."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import presets    # noqa: E402
import sampling   # noqa: E402
import sfz_libs   # noqa: E402

SR = 44100


def write_json(path, doc):
    with open(path, 'w') as fh:
        json.dump(doc, fh)


def write_text(path, text):
    with open(path, 'w') as fh:
        fh.write(text)


class Fixture(unittest.TestCase):
    """A project with a registered library `testlib` (installed or not) and a preset `samp_violin` that plays it, with a
    GM fallback program."""

    def setUp(self):
        self.roots = list(presets.PROJECT_ROOTS)
        presets.PROJECT_ROOTS.clear()
        self.env = os.environ.pop(sampling.ENV, None)
        self.proj = tempfile.mkdtemp(prefix='sampling_')
        for d in ('presets/sfzlib', 'presets/instruments'):
            os.makedirs(os.path.join(self.proj, d))
        entry = {'name': 'testlib', 'character': 'a library for tests', 'type': 'library', 'licence': 'CC0',
                 'share_alike': False, 'attribution': 'tests', 'source': {'kind': 'manual'}, 'entry': '.',
                 'parts': {'all': {'what': 'everything', 'manual': 'https://example.invalid/'}}, 'default_parts': ['all']}
        write_json(os.path.join(self.proj, 'presets', 'sfzlib', 'testlib.json'), entry)
        self.preset = {'name': 'samp_violin', 'character': 'a sampled violin for tests', 'gm': 'violin', 'family': 'bowed',
                       'sfz': {'library': 'testlib', 'patch': 'Violin', 'engine': 'native'},
                       # the GM-only emulation a two-way preset carries for its GM side (ignored by the recorded side)
                       'velocity_timbre': {'points': [[25, 1800], [127, 9000]], 'bands': 2}}
        write_json(os.path.join(self.proj, 'presets', 'instruments', 'samp_violin.json'), self.preset)
        presets.add_project(self.proj)
        sampling._SCORE_MODE[0] = None

    def tearDown(self):
        presets.PROJECT_ROOTS[:] = self.roots
        if self.env is not None:
            os.environ[sampling.ENV] = self.env
        else:
            os.environ.pop(sampling.ENV, None)
        sampling._SCORE_MODE[0] = None
        shutil.rmtree(self.proj, ignore_errors=True)

    def install(self):
        lib = os.path.join(self.proj, 'libs', 'sfz', 'testlib')
        os.makedirs(lib, exist_ok=True)
        t = np.arange(int(1.5 * SR)) / SR
        y = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        sf.write(os.path.join(lib, 'a4.wav'), np.stack([y, y], 1), SR, subtype='PCM_24')
        write_text(os.path.join(lib, 'Violin.sfz'), '<region> sample=a4.wav lokey=55 hikey=100 pitch_keycenter=69\n')

    def track(self):
        return {'name': 'vln', 'instrument': 'samp_violin', 'role': 'melody',
                'notes': [{'t': 0, 'd': 1, 'p': 69, 'v': 90}, {'t': 1, 'd': 1, 'p': 72, 'v': 70}]}


class TestDecision(Fixture):
    def test_auto_plays_the_library_when_it_is_installed(self):
        self.install()
        d = sampling.decide(self.track(), score={'sampling': 'auto'}, project=self.proj)
        self.assertEqual(d['play'], 'recorded')

    def test_auto_falls_back_to_gm_and_says_why(self):
        d = sampling.decide(self.track(), score={'sampling': 'auto'}, project=self.proj)
        self.assertEqual(d['play'], 'gm')
        self.assertIn('not installed', d['reason'])

    def test_gm_mode_ignores_an_installed_library(self):
        self.install()
        self.assertEqual(sampling.decide(self.track(), score={'sampling': 'gm'}, project=self.proj)['play'], 'gm')

    def test_recorded_mode_does_not_fall_back(self):
        self.assertEqual(sampling.decide(self.track(), score={'sampling': 'recorded'}, project=self.proj)['play'], 'recorded')
        tr = self.track()
        tr['sfz'] = dict(self.preset['sfz'], fallback='gm')
        self.assertEqual(sampling.decide(tr, score={'sampling': 'recorded'}, project=self.proj)['play'], 'gm')

    def test_environment_wins_and_a_bad_mode_is_an_error(self):
        self.install()
        os.environ[sampling.ENV] = 'gm'
        self.assertEqual(sampling.decide(self.track(), score={'sampling': 'recorded'}, project=self.proj)['play'], 'gm')
        os.environ[sampling.ENV] = 'fluid'
        with self.assertRaises(ValueError):
            sampling.mode({})

    def test_a_wrong_patch_in_an_installed_library_is_an_error_not_a_fallback(self):
        self.install()
        tr = self.track()
        tr['sfz'] = dict(self.preset['sfz'], patch='Violinn')
        d = sampling.decide(tr, score={'sampling': 'auto'}, project=self.proj)
        self.assertEqual(d['play'], 'recorded')
        self.assertIn('patch not found', d['reason'])

    def test_a_part_without_a_block_is_not_decided(self):
        tr = {'name': 'p', 'instrument': 'piano', 'notes': []}
        self.assertIsNone(sampling.decide(tr, score={}, project=self.proj)['play'])


class TestGate(Fixture):
    def score(self, mode):
        return {'sampling': mode, 'tracks': [self.track()]}

    def test_a_missing_library_blocks_only_in_recorded_mode(self):
        self.assertEqual([p for p in sfz_libs.sfz_problems(self.score('auto'), self.proj) if 'testlib' in p], [])
        self.assertEqual([p for p in sfz_libs.sfz_problems(self.score('gm'), self.proj) if 'testlib' in p], [])
        self.assertTrue([p for p in sfz_libs.sfz_problems(self.score('recorded'), self.proj) if 'testlib' in p])

    def test_auto_fallback_is_a_warning(self):
        w = sfz_libs.sfz_warnings(self.score('auto'), self.proj)
        self.assertTrue(any('GM' in x and 'vln' in x for x in w), w)

    def test_preflight_names_the_engine_of_every_sampled_part(self):
        import preflight_lint
        rows = preflight_lint.sampling_rows(self.score('auto'), self.proj)
        self.assertEqual([r[0] for r in rows], ['WARN'])
        self.install()
        rows = preflight_lint.sampling_rows(self.score('auto'), self.proj)
        self.assertEqual([r[0] for r in rows], ['PASS'])

    def test_a_sampled_part_with_no_gm_program_fails_when_it_would_fall_back(self):
        import preflight_lint
        p = dict(self.preset)
        p.pop('gm')
        write_json(os.path.join(self.proj, 'presets', 'instruments', 'samp_violin.json'), p)
        rows = preflight_lint.sampling_rows(self.score('gm'), self.proj)
        self.assertEqual([r[0] for r in rows], ['FAIL'])


class TestRender(Fixture):
    """The renderer plays both ways from the same score, and the stem cache keeps the two apart."""

    def render(self, mode):
        import render_natural as rn
        import soundbank
        try:
            soundbank.ensure_soundfont()
        except Exception as ex:                     # no SoundFont on this machine: the GM half cannot be heard
            self.skipTest(f'no SoundFont: {ex}')
        score = {'bpm': 120, 'ts': [4, 4], 'sampling': mode, 'seed': 3, 'tracks': [self.track()]}
        stems = rn.build_stems(score, verbose=False)[0]
        return stems['vln'], dict(rn.REPORT.get('vln', {}))

    def test_both_modes_render_and_the_report_says_which_played(self):
        self.install()
        rec, rep_rec = self.render('recorded')
        gm, rep_gm = self.render('gm')
        self.assertGreater(float(np.abs(rec).max()), 1e-3)
        self.assertGreater(float(np.abs(gm).max()), 1e-3)
        self.assertIn('testlib', str(rep_rec.get('sfz', '')))
        self.assertEqual(rep_gm.get('sampling'), 'gm')
        n = min(len(rec), len(gm))
        self.assertFalse(np.allclose(rec[:n], gm[:n]))         # two different sources, not one cached stem

    def test_auto_without_the_library_renders_on_gm(self):
        gm, rep = self.render('auto')
        self.assertGreater(float(np.abs(gm).max()), 1e-3)
        self.assertEqual(rep.get('sampling'), 'gm')
        self.assertIn('not installed', rep.get('sampling_reason', ''))

    def test_cache_identity_differs_between_modes(self):
        import render_natural as rn
        self.install()
        sampling.use_score({'sampling': 'recorded'})
        a = rn._sfz_patch_id(self.track())
        sampling.use_score({'sampling': 'gm'})
        b = rn._sfz_patch_id(self.track())
        self.assertNotEqual(a, b)


if __name__ == '__main__':
    unittest.main()


class TestVelocityTimbreGuard(Fixture):
    def test_a_model_or_effect_part_still_refuses_the_gm_emulation(self):
        import render_natural as rn
        for inst in ('synth:handpan', 'sfx:impact_cinematic', 'clone:x'):
            with self.assertRaises(ValueError):
                rn._velocity_timbre({'name': 't', 'instrument': inst, 'velocity_timbre': {'points': [[1, 500], [127, 8000]]}})

    def test_a_two_way_part_uses_it_only_on_its_gm_side(self):
        import render_natural as rn
        self.install()
        sampling.use_score({'sampling': 'recorded'})
        self.assertIsNone(rn._velocity_timbre(self.track()))
        sampling.use_score({'sampling': 'gm'})
        self.assertEqual(rn._velocity_timbre(self.track())['bands'], 2)


class TestPedalAndLegatoReachTheRenderer(Fixture):
    """The recorded path follows the same pedal rule as the GM path, and the block's `legato` reaches the sampler."""

    def render_stem(self, preset_gm, **blk):
        import render_natural as rn
        self.install()
        p = dict(self.preset, gm=preset_gm)
        p['sfz'] = dict(p['sfz'], **blk)
        write_json(os.path.join(self.proj, 'presets', 'instruments', 'samp_violin.json'), p)
        tr = {'name': 'vln', 'instrument': 'samp_violin', 'role': 'arp',
              'notes': [{'t': 0, 'd': 0.4, 'p': 69, 'v': 90}, {'t': 2.0, 'd': 0.4, 'p': 72, 'v': 90}]}
        score = {'bpm': 120, 'ts': [4, 4], 'sampling': 'recorded', 'seed': 3, 'tracks': [tr]}
        stems = rn.build_stems(score, verbose=False)[0]
        return stems['vln'], dict(rn.REPORT.get('vln', {}))

    def test_a_piano_part_is_pedalled_like_the_gm_path(self):
        pedalled, rep = self.render_stem('piano')
        dry, rep2 = self.render_stem('violin')
        self.assertGreater(rep.get('pedal', 0), 0)
        self.assertNotIn('pedal', rep2)
        seg = slice(int(0.5 * SR), int(0.7 * SR))          # the first note ends at 0.2 s, the second starts at 1.0 s
        self.assertLess(float(np.abs(dry[seg]).max()), 1e-3)
        self.assertGreater(float(np.abs(pedalled[seg]).max()), 0.05)             # held by the pedal until the harmony changes

    def test_the_legato_key_is_accepted_in_a_block(self):
        stem, _ = self.render_stem('violin', legato={'crossfade_s': 0.05})
        self.assertGreater(float(np.abs(stem).max()), 1e-3)
