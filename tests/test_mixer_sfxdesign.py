"""Effects as stems and the SFX designer: every hit of an sfx: track is its own component (at its onset, with the
note, the effect and the label), a DAW export puts a part's hits on one track as clips, and the mixer's SFX designer
renders a hit through the engine, checks it, and places it in the score with a backup."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
for p in (API, os.path.join(ROOT, 'scripts')):
    if p not in sys.path:
        sys.path.insert(0, p)


class SfxHitComponents(unittest.TestCase):
    def setUp(self):
        import env_parts
        env_parts.clear()

    def tearDown(self):
        import env_parts
        env_parts.clear()

    def test_every_hit_is_a_component_at_its_onset(self):
        import env_parts
        import render_natural
        score = dict(bpm=120, ts=[4, 4], tracks=[dict(name='booms', instrument='sfx:boom', role='fx', notes=[
            dict(t=0, d=2, p=60, v=0.8, label='first'), dict(t=8, d=2, p=60, v=0.8)])])
        render_natural.build_stems(score, seed=3, verbose=False)
        self.assertIn('booms', env_parts.REGISTRY, 'an effects track registers its hits')
        with tempfile.TemporaryDirectory() as d:
            man = env_parts.write_components(d)
            self.assertEqual(sorted(k for k in man if k.startswith('booms__')), ['booms__hit01', 'booms__hit02'])
            first, second = man['booms__hit01'], man['booms__hit02']
            self.assertEqual(first['kind'], 'sfx_hit')
            self.assertEqual((first['note_index'], first['sfx'], first['label']), (0, 'boom', 'first'))
            self.assertGreaterEqual(second['start_s'], 4.0 - 1e-6, 'beat 8 at 120 bpm is 4 s; a trim only moves it later')
            self.assertLess(second['start_s'], 4.5)
            self.assertTrue(os.path.isfile(os.path.join(d, 'components', 'booms__hit02.wav')))
            full = env_parts.write_components(d, full=True)
            self.assertEqual(full['booms__hit02']['start_s'], 0.0, 'a full-length component starts at 0 and holds its lead-in')

    def test_a_daw_export_puts_the_hits_on_one_track(self):
        import daw_session
        import env_parts
        from scipy.io import wavfile
        with tempfile.TemporaryDirectory() as d:
            comp = os.path.join(d, 'stems', 'components')
            os.makedirs(comp)
            man = {}
            for i, at in enumerate((0.5, 2.0)):
                stem = f'booms__hit{i + 1:02d}'
                wavfile.write(os.path.join(comp, stem + '.wav'), 44100, np.zeros((4410, 2), np.int16))
                man[stem] = dict(track='booms', part=f'hit{i + 1:02d}', start_s=at, length_s=0.1, kind='sfx_hit', sfx='boom')
            with open(os.path.join(comp, 'components.json'), 'w') as fh:
                json.dump(man, fh)
            sess = daw_session.build(d)
            hits = [t for t in sess['tracks'] if t['name'] == 'booms - hits']
            self.assertEqual(len(hits), 1)
            self.assertEqual([a['start_s'] for a in hits[0]['audio']], [0.5, 2.0])
            self.assertEqual(hits[0]['instrument'], 'sfx:boom')
        env_parts.clear()


class SfxDesigner(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 's.json'), 'w') as fh:
            json.dump(dict(bpm=96, tracks=[dict(name='booms', instrument='sfx:boom', role='fx', notes=[])]), fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_catalog_names_the_ways_and_the_parts(self):
        import sfxdesign
        cat = sfxdesign.catalog(self.pid)
        self.assertEqual(cat['used'], {'boom': ['booms']})
        self.assertEqual(set(cat['starters']), {'layers', 'recorded', 'trailer', 'scene', 'model', 'spec', 'generator'})
        self.assertEqual(cat['sounds_dir'], 'sounds/sfx')
        self.assertIn('impact', cat['interactions'])
        self.assertIn('oak', cat['materials'])
        self.assertIn('whoosh', cat['generators'])
        self.assertTrue(all(it['way'] for it in cat['items']))

    def test_every_starter_renders_and_passes_the_hit_check(self):
        import sfxdesign
        for way, p in sfxdesign.STARTERS.items():
            if way == 'recorded':                    # no file until one is brought in: nothing to play, and it says so
                with self.assertRaises(Exception):
                    sfxdesign.render(self.pid, dict(preset=p, seed=2))
                continue
            wav, meta = sfxdesign.render(self.pid, dict(preset=p, seed=2))
            self.assertEqual(wav[:4], b'RIFF', way)
            self.assertTrue(meta['ok'], (way, meta))
            self.assertNotIn('mixer_preset_', meta['note'], 'the staging path is not shown')
            json.dumps(meta)

    def test_a_take_is_a_seed(self):
        import sfxdesign
        p = json.loads(json.dumps(sfxdesign.STARTERS['spec']))
        a = sfxdesign.render(self.pid, dict(preset=p, seed=1))[0]
        b = sfxdesign.render(self.pid, dict(preset=p, seed=1))[0]
        c = sfxdesign.render(self.pid, dict(preset=p, seed=2))[0]
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_a_hit_is_out_of_range(self):
        import common
        import sfxdesign
        with self.assertRaises(ValueError):
            sfxdesign.render(self.pid, dict(preset=dict(sfxdesign.STARTERS['spec'], seconds=common.TEST_SECONDS[2] + 1)))
        sfxdesign.render(self.pid, dict(preset=dict(sfxdesign.STARTERS['spec'], seconds=min(60, common.TEST_SECONDS[2]))))

    def test_place_writes_a_new_part_with_a_backup(self):
        import sfxdesign
        r = sfxdesign.place(self.pid, dict(sfx='boom', at_beats=4, d_beats=2))
        self.assertEqual(r['part'], 'sfx_boom')
        self.assertTrue(r['backup'])
        s = json.load(open(os.path.join(self.pdir, 'scores', 's.json')))
        t = [x for x in s['tracks'] if x['name'] == 'sfx_boom'][0]
        self.assertEqual(t['instrument'], 'sfx:boom')
        self.assertEqual(t['notes'], [dict(t=4.0, d=2.0, p=60, v=0.8)])
        self.assertEqual(sfxdesign.place(self.pid, dict(sfx='boom', at_beats=0))['part'], 'sfx_boom_2')
        with self.assertRaises(ValueError):
            sfxdesign.place(self.pid, dict(sfx='no_such_effect', at_beats=0))


def _wav(path, freq, seconds=0.8, sr=48000, ch=2):
    import soundfile as sf
    t = np.arange(int(seconds * sr)) / sr
    x = np.exp(-t * 8) * np.sin(2 * np.pi * freq * t)
    sf.write(path, np.stack([x] * ch, 1).astype(np.float32), sr, subtype='PCM_24')
    with open(path, 'rb') as fh:
        return fh.read()


class RecordedEffect(unittest.TestCase):
    """A WAV from a library or a recording: uploaded into sounds/sfx/<effect>/ with its source and licence, played
    round robin as takes, rendered as a stem with a component per hit."""
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 's.json'), 'w') as fh:
            json.dump(dict(bpm=120, tracks=[]), fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir
        self.q = dict(effect='door_hits', source='a test pack', licence='CC0')
        self.a = _wav(os.path.join(self.tmp, 'a.wav'), 180)
        self.b = _wav(os.path.join(self.tmp, 'b.wav'), 320, ch=1)

    def tearDown(self):
        import env_parts
        import presets
        presets.reset_projects()
        env_parts.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _preset(self):
        import sfxdesign
        f1 = sfxdesign.upload(self.pid, self.a, dict(self.q, filename='Hit 01.wav'))['file']
        f2 = sfxdesign.upload(self.pid, self.b, dict(self.q, filename='Hit 02.wav'))['file']
        return dict(seconds=1.0, character='two door hits', recorded=dict(files=[f1, f2], source='a test pack', licence='CC0'))

    def test_upload_keeps_the_file_in_the_project_and_never_overwrites(self):
        import sfxdesign
        r = sfxdesign.upload(self.pid, self.a, dict(self.q, filename='Hit 01.wav'))
        self.assertEqual(r['file'], 'sounds/sfx/door_hits/hit_01.wav')
        self.assertTrue(os.path.isfile(os.path.join(self.pdir, r['file'])))
        self.assertEqual((r['channels'], r['rate'], r['seconds']), (2, 48000, 0.8))
        again = sfxdesign.upload(self.pid, self.a, dict(self.q, filename='Hit 01.wav'))
        self.assertEqual(again['file'], 'sounds/sfx/door_hits/hit_01_2.wav')
        odd = sfxdesign.upload(self.pid, self.a, dict(self.q, filename='../../evil.wav'))
        self.assertEqual(odd['file'], 'sounds/sfx/door_hits/evil.wav', 'a file name cannot leave the folder')

    def test_upload_refuses_without_terms_or_audio(self):
        import sfxdesign
        for bad in (dict(self.q, licence=''), dict(self.q, source=''), dict(self.q, effect='../x')):
            with self.assertRaises(ValueError):
                sfxdesign.upload(self.pid, self.a, dict(bad, filename='h.wav'))
        with self.assertRaises(ValueError):
            sfxdesign.upload(self.pid, b'not audio', dict(self.q, filename='h.wav'))
        self.assertFalse(os.path.isdir(os.path.join(self.pdir, 'sounds', 'sfx', 'x')))

    def test_takes_play_round_robin_and_pass_the_hit_check(self):
        import sfxdesign
        p = self._preset()
        metas = [sfxdesign.render(self.pid, dict(preset=p, seed=s, name='door_hits'))[1] for s in (1, 2, 3)]
        self.assertTrue(all(m['ok'] and m['source'] == 'recorded' and m['length_s'] == 1.0 for m in metas), metas)
        self.assertIn('hit_01', metas[0]['note'])
        self.assertIn('hit_02', metas[1]['note'])
        self.assertIn('hit_01', metas[2]['note'], 'the third hit comes back to the first file')
        self.assertLess(metas[0]['centroid_hz'], metas[1]['centroid_hz'])

    def test_the_engine_check_wants_files_source_and_licence(self):
        import presetlib
        p = self._preset()
        self.assertEqual(presetlib.check(self.pid, dict(kind='sfx', name='door_hits', preset=p))['problems'], [])
        no_terms = dict(p, recorded=dict(p['recorded'], licence=''))
        self.assertTrue(any('licence' in x for x in presetlib.check(self.pid, dict(kind='sfx', name='door_hits', preset=no_terms))['problems']))
        gone = dict(p, recorded=dict(p['recorded'], files=['sounds/sfx/door_hits/missing.wav']))
        self.assertTrue(any('does not exist' in x for x in presetlib.check(self.pid, dict(kind='sfx', name='door_hits', preset=gone))['problems']))

    def test_a_score_renders_it_as_a_stem_with_a_component_per_hit(self):
        import env_parts
        import presetlib
        import presets
        import render_natural
        presetlib.save(self.pid, dict(kind='sfx', name='door_hits', preset=self._preset()))
        presets.reset_projects()
        presets.add_project(self.pdir)
        score = dict(bpm=120, ts=[4, 4], tracks=[dict(name='doors', instrument='sfx:door_hits', role='fx', notes=[
            dict(t=0, d=2, p=60, v=0.8), dict(t=4, d=2, p=60, v=0.8), dict(t=8, d=1, p=60, v=0.8)])])
        stems = render_natural.build_stems(score, seed=1, verbose=False)[0]
        self.assertGreater(float(np.abs(stems['doors']).max()), 0.01)
        with tempfile.TemporaryDirectory() as d:
            man = env_parts.write_components(d)
        self.assertEqual(sorted(man), ['doors__hit01', 'doors__hit02', 'doors__hit03'])
        self.assertTrue(all(v['sfx'] == 'door_hits' for v in man.values()))


if __name__ == '__main__':
    unittest.main()
