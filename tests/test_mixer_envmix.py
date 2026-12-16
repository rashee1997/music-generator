"""An environment part heard from its components (mixer-ui/api/envmix.py): the layers summed with unsaved gain/mute/solo
edits, laid out like the bed. No edit gives the sum of the parts; a mute removes a part; a solo keeps one."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (os.path.join(ROOT, 'mixer-ui', 'api'), os.path.join(ROOT, 'scripts')):
    if p not in sys.path:
        sys.path.insert(0, p)

SR = 8000


class EnvMix(unittest.TestCase):
    def setUp(self):
        import envmix
        self.m = envmix
        self.tmp = tempfile.mkdtemp()
        cd = os.path.join(self.tmp, 'stems', 'components')
        os.makedirs(cd)
        self.a, self.b = np.full((SR, 2), 0.1, np.float32), np.full((SR, 2), 0.2, np.float32)
        sf.write(os.path.join(cd, 'env__a.wav'), self.a, SR, subtype='FLOAT')
        sf.write(os.path.join(cd, 'env__b.wav'), self.b, SR, subtype='FLOAT')
        sf.write(os.path.join(self.tmp, 'stems', 'env.wav'), self.a + self.b, SR, subtype='FLOAT')
        json.dump({'env__a': dict(track='env', part='a', start_s=0.0, length_s=1.0),
                   'env__b': dict(track='env', part='b', start_s=0.0, length_s=1.0)},
                  open(os.path.join(self.tmp, 'stems', 'components.json'), 'w'))
        self._pd = envmix.project_dir
        envmix.project_dir = lambda pid: self.tmp

    def tearDown(self):
        self.m.project_dir = self._pd
        shutil.rmtree(self.tmp, ignore_errors=True)

    def mix(self, **kw):
        wav, meta = self.m.mix('p', dict(track='env', **kw))
        x, fs = sf.read(io.BytesIO(wav), dtype='float32')
        return x, meta

    def test_no_edit_is_the_bed(self):
        x, meta = self.mix(edits={})
        self.assertTrue(meta['exact'])
        np.testing.assert_allclose(x, self.a + self.b, atol=1e-6)

    def test_mute_gain_solo(self):
        x, meta = self.mix(edits={'a': {'mute': True}})
        self.assertFalse(meta['exact'])
        np.testing.assert_allclose(x, self.b, atol=1e-6)
        x, _ = self.mix(edits={'b': {'gain_db': -6.0206}})
        np.testing.assert_allclose(x, self.a + self.b * 0.5, atol=1e-4)
        x, _ = self.mix(edits={}, solo=['a'])
        np.testing.assert_allclose(x, self.a, atol=1e-6)

    def test_bad_gain_and_unknown_track(self):
        with self.assertRaises(ValueError):
            self.mix(edits={'a': {'gain_db': 99}})
        with self.assertRaises(KeyError):
            self.m.mix('p', dict(track='nope', edits={}))


if __name__ == '__main__':
    unittest.main()


class PagePrint(unittest.TestCase):
    """live_fx.print_file: a part the page rendered, through the engine's effects, into a file the caller owns."""

    def test_empty_chain_copies_and_bad_chain_refuses(self):
        import live_fx
        tmp = tempfile.mkdtemp()
        try:
            src, dst = os.path.join(tmp, 'in.wav'), os.path.join(tmp, 'out.wav')
            x = (np.random.RandomState(1).randn(SR, 2) * 0.1).astype(np.float32)
            sf.write(src, x, SR, subtype='FLOAT')
            r = live_fx.print_file(tmp, src, dst, [])
            self.assertEqual((r['effects'], r['sr']), (0, SR))
            y, _ = sf.read(dst, dtype='float32')
            np.testing.assert_allclose(y, x, atol=1e-7)
            with self.assertRaises(ValueError):
                live_fx.print_file(tmp, src, dst, [{'type': 'no_such_effect'}])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
