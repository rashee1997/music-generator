"""Regression tests for Stage A: stems_only refresh, track filtering, and .wasm MIME serving."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
for p in (API, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)


class StemsOnlyAndWasmMimeTests(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        self.score_path = os.path.join(self.pdir, 'scores', 's.json')
        with open(self.score_path, 'w', encoding='utf-8') as fh:
            json.dump({'bpm': 100, 'tracks': [
                {'name': 'lead', 'role': 'lead', 'instrument': 'synth:sine', 'notes': [{'t': 0.0, 'd': 0.5, 'midi': 60, 'v': 80}]},
                {'name': 'pad', 'role': 'pad', 'instrument': 'synth:sine', 'notes': [{'t': 0.0, 'd': 0.5, 'midi': 48, 'v': 70}]},
            ]}, fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_start_render_stems_only_and_full_flags(self):
        import jobs

        captured = {}

        def fake_popen(cmd, **kwargs):
            captured['cmd'] = cmd
            m = mock.MagicMock()
            m.pid = 12345
            m.stdout = iter(['ok\n'])
            m.wait.return_value = 0
            return m

        with mock.patch('jobs.subprocess.Popen', side_effect=fake_popen), \
             mock.patch('jobs.threading.Thread') as mock_thread:
            def run_sync(target=None, args=(), **kw):
                t = mock.MagicMock()
                t.start.side_effect = lambda: target(*args)
                return t
            mock_thread.side_effect = run_sync

            with mock.patch('stem_telemetry.build', return_value=({'stems': {}}, os.path.join(self.pdir, 'stems', 'telemetry.json'))):
                job = jobs.start_render(self.pid, {'stems_only': True, 'tracks': ['lead'], 'draft': True})
            self.assertIn('--stems-only', captured['cmd'])
            self.assertIn('--tracks', captured['cmd'])
            idx = captured['cmd'].index('--tracks')
            self.assertEqual(captured['cmd'][idx + 1], 'lead')
            self.assertTrue(job['stems_only'])
            self.assertEqual(job['tracks'], ['lead'])

            captured.clear()
            with mock.patch('stem_telemetry.build', return_value=({'stems': {}}, os.path.join(self.pdir, 'stems', 'telemetry.json'))):
                job_full = jobs.start_render(self.pid, {'draft': True})
            self.assertNotIn('--stems-only', captured['cmd'])
            self.assertNotIn('--tracks', captured['cmd'])
            self.assertFalse(job_full['stems_only'])

    def test_pipeline_stems_only_skips_stage5_and_updates_stems(self):
        import pipeline
        import soundfile as sf

        stems_dir = os.path.join(self.pdir, 'stems')
        os.makedirs(stems_dir, exist_ok=True)
        # Seed an existing stem & manifest to verify merge when tracks=['lead']
        sf.write(os.path.join(stems_dir, 'pad.wav'), np.zeros((1000, 2), np.float32), 44100, subtype='FLOAT')
        with open(os.path.join(stems_dir, 'stems.json'), 'w', encoding='utf-8') as fh:
            json.dump({'pad': {'start_s': 0.0, 'length_s': 0.0227, 'timeline_s': 0.5, 'stem_hash': 'seed'}}, fh)

        pipe = pipeline.MusicPipeline(verbose=False)
        fake_stems = {'lead': np.ones((22050, 2), np.float32) * 0.1}

        with mock.patch('pipeline.project_gate.warnings', return_value=[]), \
             mock.patch('pipeline.project_gate.problems', return_value=[]), \
             mock.patch('pipeline.plan_gate.render_problems', return_value=[]), \
             mock.patch.object(pipe, 'adopt_presets', side_effect=lambda s, **kw: s), \
             mock.patch.object(pipe, 'with_cut_windows', side_effect=lambda s, *a: s), \
             mock.patch.object(pipe, 'stage2_preflight_lint'), \
             mock.patch.object(pipe, 'stage3_humanize'), \
             mock.patch('pipeline.rn.build_stems', return_value=(fake_stems, None)) as mock_build, \
             mock.patch('env_parts.write_components', return_value={}), \
             mock.patch('pipeline.stem_gate.run_stem_gate', return_value=([('PASS', 'dummy', 'ok')], {'fails': 0, 'warns': 0, 'total_ms': 1.0, 'workers': 1})), \
             mock.patch.object(pipe, 'stage5_mix_and_master') as mock_stage5:
            rep = pipe.execute(
                self.score_path,
                project=self.pdir,
                draft=True,
                stems_only=True,
                tracks=['lead'],
            )

        mock_stage5.assert_not_called()
        mock_build.assert_called_once()
        self.assertEqual(mock_build.call_args.kwargs.get('tracks'), ['lead'])
        self.assertTrue(rep.get('stems_only'))
        self.assertEqual(rep['status'], 'PASSED')
        self.assertTrue(os.path.isfile(os.path.join(stems_dir, 'lead.wav')))
        man = json.loads(open(os.path.join(stems_dir, 'stems.json'), encoding='utf-8').read())
        self.assertIn('lead', man)
        self.assertIn('pad', man)

    def test_server_serves_wasm_mime_and_isolates_every_file(self):
        import server

        web_dir = os.path.join(self.tmp, 'web')
        wasm_dir = os.path.join(web_dir, 'wasm')
        os.makedirs(wasm_dir, exist_ok=True)
        with open(os.path.join(wasm_dir, 'preview_dsp.wasm'), 'wb') as fh:
            fh.write(b'\x00asm\x01\x00\x00\x00')
        os.makedirs(os.path.join(web_dir, 'js'), exist_ok=True)
        with open(os.path.join(web_dir, 'js', 'render-worker.js'), 'w') as fh:
            fh.write('postMessage(1)')
        with open(os.path.join(web_dir, 'index.html'), 'w') as fh:
            fh.write('<!doctype html><title>x</title>')

        old_web = server.WEB['dir']
        server.WEB['dir'] = web_dir
        srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            port = srv.server_address[1]
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            conn.request('GET', '/wasm/preview_dsp.wasm')
            resp = conn.getresponse()
            body = resp.read()
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.getheader('Content-Type'), 'application/wasm')
            # COEP is on every file: a worker script served without it is blocked by the isolated page; COOP is the page's
            self.assertIsNone(resp.getheader('Cross-Origin-Opener-Policy'))
            self.assertEqual(resp.getheader('Cross-Origin-Embedder-Policy'), 'require-corp')
            self.assertEqual(body, b'\x00asm\x01\x00\x00\x00')
            for path, coop in (('/js/render-worker.js', None), ('/', 'same-origin')):
                conn.request('GET', path, headers={'Accept-Encoding': 'identity'})
                r = conn.getresponse(); r.read()
                self.assertEqual(r.status, 200, path)
                self.assertEqual(r.getheader('Cross-Origin-Embedder-Policy'), 'require-corp', path)
                self.assertEqual(r.getheader('Cross-Origin-Resource-Policy'), 'cross-origin', path)
                self.assertEqual(r.getheader('Cross-Origin-Opener-Policy'), coop, path)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()
            server.WEB['dir'] = old_web


if __name__ == '__main__':
    unittest.main()
