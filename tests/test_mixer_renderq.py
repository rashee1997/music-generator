"""The render window's queue (mixer-ui/api/renderq.py): requests checked and named, files cut to a range, the mix given
one gain toward a loudness target that stops at the true-peak ceiling, roles summed, the WAV formats read back, and
the queue running requests one at a time in the background. A small project with synthetic stems is built in a
temporary folder, so the test needs no engine render."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)
import common  # noqa: E402,F401  (puts scripts/ on sys.path)
import renderq  # noqa: E402

SR = 48000


def tone(hz, amp, seconds, ch=2):
    t = np.arange(int(SR * seconds)) / SR
    x = amp * np.sin(2 * np.pi * hz * t)
    return np.stack([x] * ch, 1)


class RenderQueueTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.pdir = os.path.join(self.dir, 'demo')
        os.makedirs(os.path.join(self.pdir, 'stems'))
        renderq.write_wav(os.path.join(self.pdir, 'stems', 'bass.wav'), tone(110, 0.2, 4), SR, 32)
        renderq.write_wav(os.path.join(self.pdir, 'stems', 'kick.wav'), tone(60, 0.2, 4), SR, 24)
        renderq.write_wav(os.path.join(self.pdir, 'stems', 'pad.wav'), tone(440, 0.1, 3, ch=1), SR, 16)
        self.parts = [dict(name='bass', role='bass'), dict(name='kick', role='drums'), dict(name='pad', role='chord'),
                      dict(name='ghost', role='drums')]
        self._pd = renderq.project_dir
        renderq.project_dir = lambda pid: self.pdir

    def tearDown(self):
        renderq.project_dir = self._pd
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_now(self, body):
        req = renderq.clean_request(body)
        item = dict(id='t', pid='p', path=self.pdir, request=req, cancel=False, log=[], version=1, progress=0.0, proc=None,
                    planned=[dict(kind=k, stem=s, name=n) for k, s, n in renderq.plan(req, self.pdir, 1)])
        renderq.run(item)
        return item

    def test_wav_round_trip(self):
        x = tone(1000, 0.5, 0.5)
        for bits, tol in ((16, 1e-4), (24, 1e-6), (32, 1e-7)):
            p = os.path.join(self.dir, f'r{bits}.wav')
            renderq.write_wav(p, x, SR, bits)
            y, rate = renderq.read_wav(p)
            self.assertEqual(rate, SR)
            self.assertEqual(y.shape, x.shape)
            self.assertLess(float(np.max(np.abs(y - x))), tol, bits)

    def test_loudness_reference(self):
        # EBU Tech 3341: a 1 kHz stereo sine at -20 dBFS reads -20 LUFS
        self.assertAlmostEqual(renderq.integrated_lufs(tone(1000, 0.1, 5), SR), -20.0, delta=0.1)
        self.assertEqual(renderq.integrated_lufs(np.zeros((SR, 2)), SR), -70.0)
        self.assertAlmostEqual(renderq.true_peak_db(tone(997, 0.5, 1)), -6.02, delta=0.1)

    def test_request_checks(self):
        with self.assertRaises(ValueError):
            renderq.clean_request(dict(outputs=dict(mix=False)))
        with self.assertRaises(ValueError):
            renderq.clean_request(dict(pattern='{project}_{nope}'))
        with self.assertRaises(ValueError):
            renderq.clean_request(dict(range=dict(a=2, b=1)))
        with self.assertRaises(ValueError):
            renderq.clean_request(dict(bits=20))
        r = renderq.clean_request({})
        self.assertEqual((r['bits'], r['loudness']['ceiling_dbtp'], r['outputs']['mix']), (24, -1.0, True))

    def test_names(self):
        req = renderq.clean_request(dict(parts=self.parts, outputs=dict(mix=True, tracks='all', roles=['drums']),
                                         pattern='{project}_{kind}_{stem}_{version}', range=dict(a=1, b=2.5)))
        names = [n for _k, _s, n in renderq.plan(req, self.pdir, 3)]
        self.assertEqual(names[0], 'demo_mix_mix_v03.wav')
        self.assertIn('demo_track_bass_v03.wav', names)
        self.assertEqual(names[-1], 'demo_role_drums_v03.wav')
        same = renderq.clean_request(dict(parts=self.parts, outputs=dict(mix=False, tracks='all'), pattern='{project}'))
        names = [n for _k, _s, n in renderq.plan(same, self.pdir, 1)]
        self.assertEqual(len(set(names)), len(names), 'clashing names are numbered')
        rng = renderq.clean_request(dict(pattern='{range}', range=dict(a=1, b=2.5)))
        self.assertEqual(renderq.plan(rng, self.pdir, 1)[0][2], '1s-2.5s.wav')

    def test_range_roles_and_loudness(self):
        item = self.run_now(dict(parts=self.parts, outputs=dict(mix=True, tracks=['bass', 'ghost'], roles=['drums']),
                                 range=dict(a=1.0, b=2.5), bits=24,
                                 loudness=dict(target_lufs=-16, ceiling_dbtp=-1, stems_follow=True)))
        files = {f['name']: f for f in item['files']}
        folder = os.path.join(self.pdir, 'out', 'renders', item['folder'])
        mix = files['demo_mix_v01.wav']
        self.assertAlmostEqual(mix['seconds'], 1.5, places=3)
        self.assertAlmostEqual(mix['lufs'], -16.0, delta=0.2)
        self.assertLessEqual(mix['true_peak_dbtp'], -1.0 + 0.05)
        self.assertIn('skipped', files['demo_ghost_v01.wav'])           # no stem on disk: said, not invented
        drums, _ = renderq.read_wav(os.path.join(folder, 'demo_drums_v01.wav'))
        kick, _ = renderq.read_wav(os.path.join(folder, 'demo_bass_v01.wav'))
        self.assertEqual(len(drums), int(1.5 * SR))
        self.assertAlmostEqual(files['demo_bass_v01.wav']['gain_db'], mix['gain_db'], places=2)   # stems follow the mix
        meta = json.load(open(os.path.join(folder, 'render.json')))
        self.assertEqual(meta['source']['kind'], 'parts summed')
        self.assertEqual(len(meta['files']), 4)
        self.assertTrue(len(kick))

    def test_ceiling_holds(self):
        item = self.run_now(dict(parts=self.parts, outputs=dict(mix=True), loudness=dict(target_lufs=-3, ceiling_dbtp=-1)))
        mix = item['files'][0]
        self.assertLessEqual(mix['true_peak_dbtp'], -0.95)
        self.assertIn('short of the target', item['note'])

    def test_mix_from_out(self):
        os.makedirs(os.path.join(self.pdir, 'out'))
        renderq.write_wav(os.path.join(self.pdir, 'out', 'demo.wav'), tone(220, 0.3, 2), SR, 24)
        item = self.run_now(dict(parts=self.parts, outputs=dict(mix=True), pattern='{stem}'))
        self.assertAlmostEqual(item['files'][0]['seconds'], 2.0, places=3)
        meta = json.load(open(os.path.join(self.pdir, 'out', 'renders', item['folder'], 'render.json')))
        self.assertEqual(meta['source']['kind'], 'file')

    def test_queue_runs_in_background(self):
        a = renderq.submit('p', dict(parts=self.parts, outputs=dict(mix=True, tracks='all'), pattern='{stem}_{version}'))
        b = renderq.submit('p', dict(parts=self.parts, outputs=dict(roles='all'), pattern='{stem}_{version}'))
        self.assertNotEqual(a['version'], b['version'])
        c = renderq.submit('p', dict(parts=self.parts, outputs=dict(mix=True)))
        renderq.cancel('p', dict(id=c['id']))
        deadline = time.time() + 30
        while time.time() < deadline:
            states = {i['id']: i['state'] for i in renderq.listing('p')['queue']}
            if states.get(a['id']) == 'done' and states.get(b['id']) == 'done':
                break
            time.sleep(0.1)
        lst = renderq.listing('p')
        states = {i['id']: i['state'] for i in lst['queue']}
        self.assertEqual((states[a['id']], states[b['id']], states[c['id']]), ('done', 'done', 'cancelled'))
        self.assertEqual(len(lst['renders']), 2)
        done = lst['renders'][0]
        p = renderq.file_path('p', done['folder'], done['files'][0]['name'])
        self.assertTrue(os.path.isfile(p))
        with self.assertRaises(KeyError):
            renderq.file_path('p', '..', 'render.json')


if __name__ == '__main__':
    unittest.main()
