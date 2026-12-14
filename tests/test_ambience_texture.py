"""Recorded and ethereal ambience (texture.py): the FDN decays as asked and is linear, a recorded bed has no repeated
segment and keeps its stereo, events and grains land where they should; the ambience, biome, sound-effect and vocal
engines read them; the Ambience designer keeps uploads in sounds/ambience/<environment>/ with their terms."""
import io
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

SR = 44100


def _t60(ir, sr):
    """Schroeder backward integration, slope between -5 and -35 dB, extrapolated to 60 dB."""
    e = np.cumsum((np.atleast_2d(ir.T).T ** 2).sum(axis=1)[::-1])[::-1]
    edc = 10 * np.log10(e / e[0])
    return (np.argmax(edc < -35) - np.argmax(edc < -5)) / sr * 2.0


def _stereo_wav(path, seconds=6.0, sr=48000, seed=3):
    import soundfile as sf
    rng = np.random.default_rng(seed)
    from scipy import signal
    x = signal.sosfilt(signal.butter(2, [100, 4000], btype='band', fs=sr, output='sos'), rng.standard_normal((int(seconds * sr), 2)), axis=0)
    x[:, 1] *= 0.5                                        # an asymmetric pair, so kept stereo can be told apart
    sf.write(path, (x / np.abs(x).max() * 0.3).astype(np.float32), sr)
    with open(path, 'rb') as fh:
        return fh.read()


class Texture(unittest.TestCase):
    def test_fdn_decays_in_the_asked_time(self):
        import texture
        imp = np.zeros(SR * 5)
        imp[0] = 1.0
        for t60 in (1.0, 2.5):
            self.assertAlmostEqual(_t60(texture.fdn(imp, SR, rt60_s=t60, hf_ratio=1.0), SR), t60, delta=0.1 * t60)

    def test_hf_ratio_shortens_the_top(self):
        import texture
        from scipy import signal
        imp = np.zeros(SR * 4)
        imp[0] = 1.0
        ir = texture.fdn(imp, SR, rt60_s=2.0, hf_ratio=0.4)
        hi = signal.sosfilt(signal.butter(4, 6000, btype='high', fs=SR, output='sos'), ir, axis=0)
        lo = signal.sosfilt(signal.butter(4, 300, btype='low', fs=SR, output='sos'), ir, axis=0)
        self.assertLess(_t60(hi, SR), 0.75 * _t60(lo, SR))

    def test_delays_are_distinct_primes(self):
        import texture
        for size in (0.25, 1.0, 4.0):
            d = texture._delays(size, SR)
            self.assertEqual(len(set(d)), 8)
            self.assertTrue(all(texture._is_prime(x) for x in d))

    def test_space_is_linear_and_shimmer_adds_the_octave(self):
        import texture
        rng = np.random.default_rng(1)
        a, b = rng.standard_normal((SR * 2, 2)) * 0.1, rng.standard_normal((SR * 2, 2)) * 0.1
        cfg = dict(rt60_s=1.5, mix=0.5, shimmer_semitones=12, shimmer_feedback=0.5)
        np.testing.assert_allclose(texture.space(a, SR, cfg) + texture.space(b, SR, cfg), texture.space(a + b, SR, cfg), atol=1e-5)
        t = np.arange(SR * 3) / SR
        tone = np.sin(2 * np.pi * 440 * t) * (t < 0.5)
        dry = texture.space(tone, SR, dict(rt60_s=3, mix=1.0))
        shim = texture.space(tone, SR, dict(rt60_s=3, mix=1.0, shimmer_semitones=12, shimmer_feedback=0.6))
        f = np.fft.rfftfreq(len(t), 1 / SR)
        at = lambda x, hz: float(np.abs(np.fft.rfft(x))[np.argmin(np.abs(f - hz))])   # noqa: E731
        self.assertEqual(dry.ndim, 1, 'mono in, mono out')
        self.assertGreater(at(shim, 880) / at(shim, 440), 5 * at(dry, 880) / max(at(dry, 440), 1e-9))

    def test_space_problems(self):
        import texture
        self.assertEqual(texture.space_problems(dict(rt60_s=4, mix=0.3)), [])
        bad = texture.space_problems(dict(rt60_s=200, wet=1))
        self.assertTrue(any('wet' in p for p in bad) and any('rt60_s' in p for p in bad))

    def test_texture_stream_never_plays_a_slot_twice_in_a_row_and_keeps_level(self):
        import texture
        rng = np.random.default_rng(2)
        src = rng.standard_normal((SR * 10, 2)).astype(np.float32) * 0.1
        st = texture.TextureStream([src], SR, rng, segment_s=(1.0, 2.0), crossfade_s=0.3)
        seen = []
        orig = st.bag.next
        st.bag.next = lambda: seen.append(orig()) or seen[-1]
        y = st.take(SR * 40)
        self.assertEqual(y.shape, (SR * 40, 2))
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))
        rms = np.sqrt(np.mean(y.reshape(40, SR, 2) ** 2, axis=(1, 2)))
        self.assertLess(rms.max() / rms.min(), 1.25, 'equal-power joins hold the level of uncorrelated material')

    def test_scatter_and_granulate(self):
        import texture
        rng = np.random.default_rng(4)
        hit = np.hanning(2000).astype(np.float32)
        y = texture.scatter([hit], 30.0, SR, rng, rate_per_min=20, pan=(1.0, 1.0), distance_m=(5, 5))
        self.assertLess(np.abs(y[:, 0]).max(), 1e-6, 'panned hard right')
        self.assertGreater(np.abs(y[:, 1]).max(), 0.1)
        g = texture.granulate(texture.band_noise(4, SR, rng), 5.0, SR, rng, spread=0.0)
        self.assertEqual(g.shape, (SR * 5, 2))
        np.testing.assert_allclose(g[:, 0], g[:, 1], atol=1e-6)
        d = texture.drone(3.0, SR, rng, root_hz=100, ratios=(1.0,), voices=1, harmonics=1, drift_cents=0, breathe_depth=0)
        f = np.fft.rfftfreq(len(d), 1 / SR)
        self.assertAlmostEqual(f[np.argmax(np.abs(np.fft.rfft(d[:, 0])))], 100.0, delta=1.0)


class Engines(unittest.TestCase):
    def setUp(self):
        import presets
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('presets/environments', 'presets/sfx', 'sounds/ambience/creek', 'sounds/sfx/hum', 'scores'):
            os.makedirs(os.path.join(self.pdir, d))
        _stereo_wav(os.path.join(self.pdir, 'sounds/ambience/creek/take.wav'))
        self.file = 'sounds/ambience/creek/take.wav'
        presets.add_project(self.pdir)

    def tearDown(self):
        import presets
        presets.reset_projects()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _env(self, name, cfg):
        with open(os.path.join(self.pdir, 'presets/environments', name + '.json'), 'w') as fh:
            json.dump(dict(cfg, name=name), fh)

    def test_layers_preset_with_recordings_and_a_shared_space(self):
        import environment as E
        import presets
        terms = dict(files=[self.file], source='own recording', licence='own')
        self._env('creek', dict(character='a creek', layers=[
            dict(name='bed', primitive='recorded_bed', kind='bed', gain_db=-20, **terms),
            dict(name='splash', primitive='recorded_events', rate_per_min=12, gain_db=-12, **terms),
            dict(name='halo', primitive='granular_texture', gain_db=-30, pitch_semitones=[0, 12], **terms),
            dict(name='drone', primitive='drone_pad', gain_db=-30, space=dict(rt60_s=3, mix=0.5))],
            blending=dict(overall_gain_db=-6, space=dict(rt60_s=2, mix=0.3))))
        cfg = presets.find_environment('creek')
        self.assertEqual(E.preset_problems(cfg), [])
        self.assertTrue(E.preset_is_bed(cfg))
        parts = E.render_environment_parts('creek', duration_s=8)
        self.assertEqual(list(parts), ['bed', 'splash', 'halo', 'drone'])
        bed = E.render_environment_preset('creek', duration_s=8)
        np.testing.assert_allclose(sum(p['audio'] for p in parts.values()), bed, atol=1e-6, err_msg='the parts sum to the bed')
        b = parts['bed']['audio']
        self.assertGreater(np.sqrt(np.mean(b[:, 0] ** 2)) / np.sqrt(np.mean(b[:, 1] ** 2)), 1.5, 'the recording keeps its stereo')

    def test_a_recording_needs_its_terms_and_its_file(self):
        import environment as E
        bad = E.preset_problems(dict(layers=[dict(name='x', primitive='recorded_bed', files=['sounds/nope.wav'])]))
        self.assertTrue(any('source' in p for p in bad) and any('licence' in p for p in bad) and any('not found' in p for p in bad))
        self.assertEqual(E.preset_problems(dict(layers=[dict(name='air', primitive='granular_texture')])), [],
                         'a granular cloud of band noise needs no recording')

    def test_shipped_ethereal_preset(self):
        import environment as E
        import presets
        cfg = presets.find_environment('ethereal_veil')
        self.assertEqual(E.preset_problems(cfg), [])
        self.assertIn('shimmer_semitones', cfg['blending']['space'])
        y = E.render_environment_preset('ethereal_veil', duration_s=4)
        self.assertEqual(y.shape, (SR * 4, 2))
        self.assertTrue(np.isfinite(y).all() and np.abs(y).max() > 0)

    def test_biome_recorded_source(self):
        import environment as E
        import presets
        with open(os.path.join(ROOT, 'references/data/presets/environments/western_ghats_monsoon.json')) as fh:
            b = json.load(fh)
        b.pop('fauna', None)
        b.pop('ecology', None)
        b['generators'] = [dict(name='creek', kind='recorded', files=[self.file], source='own', licence='own',
                                level_db_spl=60, spatial=dict(azimuth=-30, distance=4))]
        self._env('creek_world', b)
        cfg = presets.find_environment('creek_world')
        self.assertEqual(E.preset_problems(cfg), [])
        loud = np.sqrt(np.mean(E.render_environment_preset('creek_world', duration_s=4) ** 2))
        cfg2 = json.loads(json.dumps({k: v for k, v in cfg.items()}))
        cfg2['generators'][0]['level_db_spl'] = 40
        quiet = np.sqrt(np.mean(E.render_environment_preset(cfg2, duration_s=4) ** 2))
        self.assertAlmostEqual(20 * np.log10(loud / quiet), 20.0, delta=0.5, msg='level_db_spl sets the level')
        no_level = dict(cfg2)
        no_level['generators'] = [{k: v for k, v in cfg2['generators'][0].items() if k not in ('level_db_spl', 'licence')}]
        probs = E.preset_problems(no_level)
        self.assertTrue(any('level_db_spl' in p for p in probs) and any('licence' in p for p in probs))

    def test_sfx_loop_and_space(self):
        import presets
        import sfx
        import soundfile as sf
        from sfx_engine import oneshot
        t = np.arange(SR) / SR
        sf.write(os.path.join(self.pdir, 'sounds/sfx/hum/hum.wav'), (0.2 * np.sin(2 * np.pi * 120 * t)).astype(np.float32), SR)
        p = dict(name='hum', character='a hum', recorded=dict(files=['sounds/sfx/hum/hum.wav'], source='own', licence='own', loop=True),
                 space=dict(rt60_s=1.5, mix=0.3))
        with open(os.path.join(self.pdir, 'presets/sfx/hum.json'), 'w') as fh:
            json.dump(p, fh)
        self.assertEqual(sfx.preset_problems(presets.find_sfx('hum')), [])
        y, how, note = oneshot.make('hum', seconds=4, sr=SR, seed=1)
        self.assertEqual((len(y), how), (SR * 4, 'recorded'))
        self.assertIn('space', note)
        self.assertGreater(np.sqrt(np.mean(y[SR * 3:] ** 2)), 0.1 * np.sqrt(np.mean(y[:SR] ** 2)), 'the loop fills the last second')
        p['space'] = dict(rt60_s=-1)
        self.assertTrue(sfx.preset_problems(p))

    def test_vocal_space(self):
        import vocals
        from vocal_engine import config
        ev = [dict(t=0.1, dur=0.8, p=60, v=80)]
        dry = vocals.render_choir(ev, voices=1, seed=2)
        wet, info = vocals.render_choir(ev, voices=1, seed=2, config=dict(dsp=dict(space=dict(mix=0.5, rt60_s=2.0))), return_stems=True)
        self.assertGreaterEqual(len(wet), len(dry) + SR * 2 - 1, 'the stem keeps room for the tail')
        self.assertIn('space', info['report'])
        off = vocals.render_choir(ev, voices=1, seed=2, config=dict(dsp=dict(space=dict(rt60_s=2.0))))
        self.assertEqual(len(off), len(dry), 'the default mix is 0: off')
        self.assertTrue(config.validate(dict(dsp=dict(space=dict(mix=3)))))


class AmbienceDesignerUploads(unittest.TestCase):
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
        self.data = _stereo_wav(os.path.join(self.tmp, 'forest.wav'), seconds=3.0)
        self.q = dict(environment='forest_dawn', source='own field recording', licence='own', filename='Forest Dawn.wav')

    def tearDown(self):
        import presets
        presets.reset_projects()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_upload_lands_in_the_environment_folder_and_is_listed(self):
        import ambience
        r = ambience.upload(self.pid, self.data, self.q)
        self.assertEqual(r['file'], 'sounds/ambience/forest_dawn/forest_dawn.wav')
        self.assertEqual((r['channels'], r['rate']), (2, 48000))
        self.assertEqual(ambience.upload(self.pid, self.data, self.q)['file'], 'sounds/ambience/forest_dawn/forest_dawn_2.wav')
        cat = ambience.catalog(self.pid)
        self.assertIn('sounds/ambience/forest_dawn/forest_dawn.wav', cat['sounds']['forest_dawn'])
        self.assertIn('recorded_bed', cat['recorded'])
        self.assertIn('recorded', cat['biome']['generator_kinds'])
        self.assertIn('shimmer_semitones', cat['space_keys'])
        import soundfile as sf
        x, fs = sf.read(io.BytesIO(ambience.sound(self.pid, r['file'])))
        self.assertEqual((fs, x.shape[1]), (48000, 2))

    def test_upload_refuses_without_terms_and_sound_stays_in_the_project(self):
        import ambience
        with self.assertRaises(ValueError):
            ambience.upload(self.pid, self.data, dict(self.q, licence=''))
        with self.assertRaises(ValueError):
            ambience.upload(self.pid, b'not audio', self.q)
        with self.assertRaises(KeyError):
            ambience.sound(self.pid, '../../etc/passwd')
        with self.assertRaises(KeyError):
            ambience.sound(self.pid, 'scores/s.json')

    def test_a_designer_preset_with_a_recording_renders(self):
        import ambience
        f = ambience.upload(self.pid, self.data, self.q)['file']
        p = dict(name='forest_dawn', character='a forest at dawn', layers=[
            dict(name='bed', primitive='recorded_bed', kind='bed', files=[f], source='own', licence='own', gain_db=-20)])
        chk = ambience.check(self.pid, dict(preset=p))
        self.assertEqual(chk['problems'], [])
        r = ambience.render(self.pid, dict(preset=p, duration_s=3))
        self.assertEqual([x['name'] for x in r['parts']], ['bed'])


if __name__ == '__main__':
    unittest.main()
