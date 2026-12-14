"""Mixer API for MGP plugins: the listing, a plugin's own files and nothing else, and an analyzer's report on a
deliverable in out/ (mixer-ui/api/plugins.py)."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class PluginApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer

        import server
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 'piece.json'), 'w') as fh:     # what makes a folder a project
            json.dump({'title': 'probe'}, fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, path, body=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=30)
        c.request(method, path, json.dumps(body) if body is not None else None, {'Content-Type': 'application/json'})
        r = c.getresponse()
        data = r.read()
        return r.status, (json.loads(data) if r.getheader('Content-Type', '').startswith('application/json') else data)

    def test_listing_files_and_analyze(self):
        import soundfile as sf
        st, doc = self.call('GET', '/api/plugins')
        self.assertEqual(st, 200)
        self.assertEqual((doc['format'], doc['wasm_abi']), ('mgp', 1))
        ids = {p['id']: p for p in doc['plugins']}
        self.assertEqual(ids['meter']['panel'], 'panel.html')
        st, lib = self.call('GET', '/api/fx-library')
        self.assertIn('plugin:tilt', lib['effects'])
        self.assertNotIn('plugin:meter', lib['effects'])                 # an analyzer is not an effect
        st, page = self.call('GET', '/api/plugins/meter/file/panel.html')
        self.assertEqual(st, 200)
        self.assertIn(b'mixer.run', page)
        for bad in ('/api/plugins/meter/file/plugin.py', '/api/plugins/meter/file/..%2Fplugin.json', '/api/plugins/nope/file/panel.html'):
            self.assertIn(self.call('GET', bad)[0], (400, 404), bad)
        st, err = self.call('POST', f'/api/project/{self.pid}/plugins/meter/analyze', {})
        self.assertEqual(st, 400)
        self.assertIn('no WAV', err['error'])
        os.makedirs(os.path.join(self.pdir, 'out'))
        sf.write(os.path.join(self.pdir, 'out', 'mix.wav'), np.full((4800, 2), 0.5, np.float32), 48000, subtype='FLOAT')
        st, r = self.call('POST', f'/api/project/{self.pid}/plugins/meter/analyze', {})
        self.assertEqual(st, 200, r)
        self.assertEqual(r['file'], 'mix.wav')
        self.assertAlmostEqual(r['report']['channels'][0]['peak_dbfs'], -6.02, places=1)
        self.assertEqual(self.call('POST', f'/api/project/{self.pid}/plugins/tilt/analyze', {})[0], 400)
        self.assertEqual(self.call('POST', f'/api/project/{self.pid}/plugins/meter/analyze', {'file': '../scores/x.wav'})[0], 400)


if __name__ == '__main__':
    unittest.main()
