"""Voice tracks (references/instruments-and-vocals/voice-tracks.md): the repair plugins do what they say, the measurements
read a voice in words, the duck keeps speech over the music, a dropped file finds its lane, the script is agreed before it
is placed, and the plan, licence and gate rows see the voice."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
from scipy import signal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import schema_check                                            # noqa: E402
import voice_gate                                              # noqa: E402
import voice_script                                            # noqa: E402
from voice_engine import classify, detect, duck, measure, ops, preset as voice_preset   # noqa: E402

SR = 48000


def speechlike(sr=SR, sec=8.0, seed=0, f0=120.0, noise_db=-70.0, pops=False):
    """Syllable-sized vowels through three formants with pauses between: enough of a voice for the detectors."""
    rng = np.random.default_rng(seed)
    n = int(sr * sec)
    t = np.arange(n) / sr
    out = np.zeros(n)
    pos = 0.3
    while pos < sec - 0.6:
        dur = rng.uniform(0.25, 0.6)
        a, b = int(pos * sr), int((pos + dur) * sr)
        tt = t[a:b] - t[a]
        ph = 2 * np.pi * np.cumsum(f0 * (1 + 0.1 * np.sin(2 * np.pi * 3 * tt))) / sr
        src = signal.sawtooth(ph)
        for fc, bw, g in ((700, 120, 1.0), (1200, 150, 0.6), (2600, 200, 0.3)):
            bb, aa = signal.iirpeak(fc, fc / bw, fs=sr)
            out[a:b] += g * signal.lfilter(bb, aa, src)
        out[a:b] *= np.hanning(b - a)
        pos += dur + rng.uniform(0.08, 0.2)
    out /= np.max(np.abs(out)) * 2
    out += rng.standard_normal(n) * 10 ** (noise_db / 20)
    if pops:
        for p0 in (1.0, 3.0, 5.0):
            a, s = int(p0 * sr), int(0.04 * sr)
            out[a:a + s] += 0.6 * np.sin(2 * np.pi * 60 * np.arange(s) / sr) * np.hanning(s)
    return np.stack([out, out], axis=1)


class Presets(unittest.TestCase):
    def test_every_preset_is_valid_and_cites_its_target(self):
        names = voice_preset.load_all()
        self.assertGreaterEqual(len(names), 9)
        for name, p in names.items():
            doc = dict({k: v for k, v in p.items() if not k.startswith('_')}, name=name)
            self.assertEqual(schema_check.validate(doc, schema_check.load('voice_preset')), [], name)
            self.assertEqual(voice_preset.problems(p), [], name)
            self.assertTrue(p['target']['source'].strip(), name)

    def test_the_script_template_is_valid(self):
        with open(os.path.join(ROOT, 'templates', 'script.json'), encoding='utf-8') as f:
            self.assertEqual(schema_check.validate(json.load(f), schema_check.load('voice_script')), [])


class Repair(unittest.TestCase):
    def test_denoise_lowers_the_noise_floor(self):
        x = speechlike(noise_db=-45)
        y = ops.denoise(x, SR, reduction_db=12)
        self.assertLess(detect.noise_floor_db(y, SR), detect.noise_floor_db(x, SR) - 4)

    def test_de_plosive_softens_pops(self):
        x = speechlike(pops=True)
        self.assertGreater(len(detect.plosives(x, SR)), 0)
        y = ops.de_plosive(x, SR)
        self.assertLess(len(detect.plosives(y, SR)), len(detect.plosives(x, SR)))

    def test_level_reaches_the_target(self):
        y, _gain = ops.level(speechlike(), SR, target_lufs=-16.0, ceiling_db=-1.0)
        self.assertAlmostEqual(ops.measured_lufs(y, SR), -16.0, delta=1.0)


class Measure(unittest.TestCase):
    def test_the_report_reads_in_words_and_fails_a_buried_voice(self):
        v = speechlike() * 0.3
        music = np.random.default_rng(1).standard_normal(v.shape) * 0.1
        rep = measure.report(v, SR, music=music)
        ids = {c['id']: c for c in rep['checks']}
        self.assertIn('voice.music_difference', ids)
        self.assertFalse(ids['voice.music_difference']['passed'])
        self.assertTrue(any('LU' in s for s in rep['words_out']))

    def test_the_duck_keeps_speech_over_the_music(self):
        v = speechlike()
        music = np.random.default_rng(1).standard_normal(v.shape) * 0.1
        ducked, info = duck.apply(v, music, SR, dict(target_lu=12, max_depth_db=15))
        self.assertLess(info['max_db'], -3)
        self.assertLess(np.sqrt(np.mean(ducked ** 2)), np.sqrt(np.mean(music ** 2)))


class Lanes(unittest.TestCase):
    def test_speech_goes_to_the_voice_lane(self):
        r = classify.classify(speechlike(), SR, name='take.wav')
        self.assertEqual(r['lane'], 'voice')

    def test_noise_and_a_hit_are_not_voice(self):
        rng = np.random.default_rng(2)
        self.assertEqual(classify.classify(rng.standard_normal((SR * 8, 2)) * 0.1, SR)['lane'], 'ambience')
        n = int(0.5 * SR)
        hit = rng.standard_normal(n) * np.exp(-np.arange(n) / (0.05 * SR))
        self.assertEqual(classify.classify(np.stack([hit, hit], 1), SR)['lane'], 'sfx')

    def test_a_name_and_a_sidecar_count(self):
        x = np.random.default_rng(3).standard_normal((SR * 2, 2)) * 0.05
        self.assertGreater(classify.classify(x, SR, name='host_vo.wav')['scores']['voice'],
                           classify.classify(x, SR, name='take.wav')['scores']['voice'])
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'x.wav')
            with open(p + '.json', 'w') as f:
                json.dump({'lane': 'sfx'}, f)
            self.assertEqual(classify.sidecar_kind(p), 'sfx')
        finally:
            shutil.rmtree(d)

    def test_the_person_s_lane_wins(self):
        r = classify.classify(speechlike(), SR, lane='music')
        self.assertEqual((r['lane'], r['confidence']), ('music', 1.0))


class Script(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, 'takes'))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def _doc(self):
        doc = voice_script.new(self.dir, kind='speech', title='Ad')
        doc['voices'] = {'host': {'track': 'host', 'preset': 'radio_ad', 'release': 'own voice'}}
        doc['lines'] = [{'id': 'L1', 'voice': 'host', 'text': 'Fresh bread every morning.'},
                        {'id': 'L2', 'voice': 'host', 'text': 'Come in and taste the difference today.'}]
        voice_script.save(self.dir, doc)
        return doc

    def test_a_script_is_approved_before_it_is_placed(self):
        self._doc()
        self.assertEqual(voice_script.status(voice_script.load(self.dir)), 'draft')
        with self.assertRaises(Exception):
            voice_script.place(self.dir, {'tracks': []}, 'host')
        voice_script.approve(self.dir, 'yes, the script is good')
        self.assertEqual(voice_script.status(voice_script.load(self.dir)), 'approved')
        doc = voice_script.load(self.dir)
        doc['lines'][0]['text'] = 'Stale bread.'
        voice_script.save(self.dir, doc)
        self.assertEqual(voice_script.status(voice_script.load(self.dir)), 'changed')

    def test_lines_are_aligned_placed_and_pass_the_gate(self):
        import soundfile as sf
        self._doc()
        voice_script.approve(self.dir, 'yes, go ahead')
        sf.write(os.path.join(self.dir, 'takes', 'host.wav'), speechlike(sec=6.0), SR)
        voice_script.align(self.dir, 'host', 'takes/host.wav')
        score = {'tempo': 120, 'tracks': []}
        voice_script.place(self.dir, score, 'host')
        tr = next(t for t in score['tracks'] if t['name'] == 'host')
        self.assertTrue(tr['instrument'].startswith('voice:'))
        self.assertEqual(len(tr['notes']), 2)
        rows = voice_script.gate_rows(self.dir, score)
        self.assertEqual([r[0] for r in rows], ['PASS'])

    def test_a_voice_without_a_release_warns(self):
        doc = self._doc()
        doc['voices']['host']['release'] = ''
        self.assertIn('WARN', [lvl for lvl, _ in voice_script.problems(doc)])


class PlanLicenceGate(unittest.TestCase):
    def test_plan_voice_none_fails_with_a_voice_part(self):
        from unittest import mock
        import plan_gate
        score = {'tracks': [{'name': 'vo', 'instrument': 'voice:vo', 'voice': 'podcast_host', 'notes': [[0, 4, 60]]}]}
        with mock.patch.object(plan_gate, 'status', lambda doc: 'approved'):
            self._both(plan_gate, score)

    def _both(self, plan_gate, score):
        self.assertEqual(plan_gate.voice_rows({'plan': {'voice': 'none'}}, score)[0][0], 'FAIL')
        self.assertEqual(plan_gate.voice_rows({'plan': {'voice': 'spoken words'}}, score)[0][0], 'PASS')

    def test_a_voice_part_with_no_release_warns_in_the_licence_row(self):
        import output_license
        d = tempfile.mkdtemp()
        try:
            rows = output_license.voice_releases(d, {'tracks': [{'name': 'vo', 'instrument': 'voice:vo'}]})
            self.assertEqual(rows[0][0], 'WARN')
        finally:
            shutil.rmtree(d)

    def test_the_gate_reads_the_voice_against_its_preset(self):
        v = speechlike(sr=44100) * 0.3
        m = np.random.default_rng(4).standard_normal(v.shape) * 0.1
        score = {'tracks': [{'name': 'vo', 'instrument': 'voice:vo', 'voice': 'podcast_host'},
                            {'name': 'pad', 'instrument': 'synth:pad'}]}
        rows = voice_gate.rows(score, {'vo': v, 'pad': m}, None, 44100)
        ids = {r[1] for r in rows}
        self.assertTrue({'voice.loudness', 'voice.true_peak', 'voice.music_difference', 'voice.report'} <= ids)
        self.assertEqual(next(r for r in rows if r[1] == 'voice.loudness')[0], 'FAIL')
        rows_json = os.path.join(ROOT, 'references', 'data', 'presets', 'gate', 'data', 'rows.json')
        with open(rows_json, encoding='utf-8') as f:
            known = set(json.load(f)['rows'])
        self.assertTrue(ids <= known, ids - known)


class MixerLanes(unittest.TestCase):
    def test_a_recording_moves_between_lanes_and_keeps_the_person_s_choice(self):
        from unittest import mock
        sys.path.insert(0, os.path.join(ROOT, 'mixer-ui', 'api'))
        import voicepanel
        d = tempfile.mkdtemp()
        try:
            sp = os.path.join(d, 'score.json')
            with open(sp, 'w') as f:
                json.dump({'tracks': [{'name': 'take', 'instrument': 'audio:take', 'notes': []}]}, f)
            with mock.patch.object(voicepanel, 'project_dir', lambda pid: d), \
                    mock.patch.object(voicepanel, 'pick_score', lambda pdir, s=None: (sp, None)):
                r = voicepanel.lane('p', {'track': 'take', 'lane': 'voice'})
                self.assertTrue(r['ok'], r)
                t = json.load(open(sp))['tracks'][0]
                self.assertEqual((t['instrument'], t['lane'], t['lane_by'], t['role']), ('voice:take', 'voice', 'person', 'vocal'))
                voicepanel.lane('p', {'track': 'take', 'lane': 'sfx'})
                t = json.load(open(sp))['tracks'][0]
                self.assertEqual((t['instrument'], t['role']), ('audio:take', 'fx'))
                self.assertNotIn('voice', t)
                self.assertFalse(voicepanel.lane('p', {'track': 'take', 'lane': 'choir'})['ok'])
        finally:
            shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main()
