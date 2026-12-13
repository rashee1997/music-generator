"""Mixer UI project settings: deliverables and the immersive block saved through the engine's checks; documents
written with a backup and checked by the pipeline's own functions."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SRC = os.path.join(ROOT, 'projects', 'redline_apex')
if API not in sys.path:
    sys.path.insert(0, API)


@unittest.skipUnless(os.path.isdir(os.path.join(SRC, 'scores')), 'needs projects/redline_apex')
class ProjectDocs(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('scores', 'presets', 'direction', 'reports'):
            if os.path.isdir(os.path.join(SRC, d)):
                shutil.copytree(os.path.join(SRC, d), os.path.join(self.pdir, d))
        self.pid = projects.project_id(self.pdir)
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_spatial_round_trip_keeps_the_whole_block(self):
        import projectdocs as P
        s = P.spatial(self.pid)
        imm = s['immersive']
        imm['hrtf']['symmetrise'] = True
        r = P.spatial_save(self.pid, dict(targets=['stereo', 'binaural'], immersive=imm))
        self.assertTrue(r['ok'], r)
        mix = json.load(open(os.path.join(self.pdir, s['mix_preset'])))['immersive']
        self.assertTrue(mix['hrtf']['symmetrise'])
        self.assertIn('f_trans_hz', mix['hrtf'])          # a nested block is written whole
        self.assertIn('max_elevation', mix)               # project_gate asks the project's own block for it
        self.assertEqual(P.spatial(self.pid)['requested'], ['stereo', 'binaural'])
        self.assertTrue(r['backup'])

    def test_unknown_target_and_bad_enum_are_not_written(self):
        import projectdocs as P
        s = P.spatial(self.pid)
        before = open(os.path.join(self.pdir, s['mix_preset'])).read()
        self.assertFalse(P.spatial_save(self.pid, dict(targets=['cassette']))['ok'])
        imm = s['immersive']
        imm['engine'] = 'warp_drive'
        self.assertFalse(P.spatial_save(self.pid, dict(immersive=imm))['ok'])
        self.assertEqual(open(os.path.join(self.pdir, s['mix_preset'])).read(), before)

    def test_headphone_filters_are_the_pieces_own_decoder(self):
        from unittest import mock
        import numpy as np
        import projectdocs as P
        from spatial_hrtf import binaural, io
        with mock.patch.object(binaural, '_load_hrirs', lambda sr=44100: io.load_hrirs(sr, 'dummy')):
            data, meta = P.headphone_filters(self.pid, dict(sr=48000))
            self.assertEqual((meta['order'], meta['channels'], meta['sr']), (3, 16, 48000))
            dec = np.frombuffer(data, '<f4').reshape(2, 16, meta['taps'])
            self.assertTrue(np.isfinite(dec).all() and np.abs(dec).max() > 0)
            # at 44.1 kHz the filters are the engine's own, untouched
            data44, meta44 = P.headphone_filters(self.pid, dict(sr=44100))
            np.testing.assert_allclose(np.frombuffer(data44, '<f4').reshape(2, 16, -1),
                                       np.asarray(binaural.magls(3), np.float32), atol=1e-6)
        self.assertEqual(binaural._dataset['name'], 'fabian')     # the request leaves the engine's head set alone
        with self.assertRaises(ValueError):
            P.headphone_filters(self.pid, dict(sr=96000))
        with self.assertRaises(ValueError):
            P.headphone_filters(self.pid, dict(order=5))

    def test_documents(self):
        import projectdocs as P
        kinds = {k['kind']: k for k in P.docs(self.pid)['kinds']}
        self.assertIn('direction/composer_brief.json', kinds['composer_brief']['files'])
        r = P.doc_get(self.pid, 'composer_brief')
        self.assertEqual(r['problems'], [])
        r['data']['idea'] = ''
        res = P.doc_save(self.pid, dict(kind='composer_brief', file=r['file'], data=r['data']))
        self.assertTrue(any('idea' in p['text'] for p in res['problems']))
        perf = P.doc_save(self.pid, dict(kind='performance', create='alt_takes'))
        self.assertEqual(perf['file'], 'presets/performance/alt_takes.json')
        self.assertEqual([p for p in perf['problems'] if p['level'] == 'FAIL'], [])
        with self.assertRaises(KeyError):
            P.doc_get(self.pid, 'performance', '../../etc/passwd')
