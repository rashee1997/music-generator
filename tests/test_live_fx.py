"""Print for preview (scripts/live_fx.py, docs/LIVE-PLUGINS.md): the server knows which effects the page passes dry
(kept equal to fx.js), a print is keyed by the stem and the chain, and a changed chain makes the print out of date."""
import os
import re
import shutil
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import live_fx  # noqa: E402

try:
    import soundfile as sf
except ImportError:
    sf = None


class LiveFx(unittest.TestCase):
    def test_offline_list_matches_page(self):
        js = open(os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'fx.js')).read()
        block = js[js.index('export const SUPPORT'):js.index('};', js.index('export const SUPPORT'))]
        page = set(re.findall(r"(\w+): 'offline'", block))
        self.assertEqual(page, set(live_fx.OFFLINE))

    def test_what_needs_a_print(self):
        self.assertEqual(live_fx.page_cannot_play([{'type': 'delay'}]), [])
        self.assertEqual(live_fx.page_cannot_play([{'type': 'external', 'path': 'x.vst3'}, {'type': 'delay'}]), ['external'])
        self.assertEqual(live_fx.page_cannot_play([{'type': 'shimmer', '_bypass': True}]), [])
        self.assertIn('plugin:auto_filter', live_fx.page_cannot_play([{'type': 'plugin:auto_filter'}]))   # Python only
        self.assertEqual(live_fx.page_cannot_play([{'type': 'plugin:haas_widen'}]),
                         [] if os.path.isfile(os.path.join(ROOT, 'plugins', 'haas_widen', 'haas_widen.wasm')) else ['plugin:haas_widen'])

    def test_key_follows_stem_and_chain(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, 'stems'))
            stem = os.path.join(tmp, 'stems', 'pad.wav')
            open(stem, 'wb').write(b'RIFF0000')
            chain = [{'type': 'shimmer', 'mix': 0.3}]
            wav, meta = live_fx.paths(tmp, 'pad')
            os.makedirs(os.path.dirname(wav))
            open(wav, 'wb').write(b'x')
            open(meta, 'w').write('{"key": "%s"}' % live_fx.key(stem, chain))
            self.assertTrue(live_fx.state(tmp, 'pad', chain, 'u')['current'])
            self.assertTrue(live_fx.state(tmp, 'pad', chain + [{'type': 'delay', '_bypass': True}], 'u')['current'])
            self.assertFalse(live_fx.state(tmp, 'pad', [{'type': 'shimmer', 'mix': 0.4}], 'u')['current'])
            open(stem, 'ab').write(b'more')                       # a new render of the stem
            self.assertFalse(live_fx.state(tmp, 'pad', chain, 'u')['current'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipIf(sf is None, 'needs soundfile')
    def test_print_and_staleness(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, 'stems'))
            sf.write(os.path.join(tmp, 'stems', 'pad.wav'), np.zeros((4800, 2), np.float32), 48000)
            chain = [{'type': 'shimmer', 'mix': 0.3}]
            self.assertFalse(live_fx.state(tmp, 'pad', chain, 'u')['printed'])
            res = live_fx.print_part(tmp, 'pad', chain, apply=lambda x, sr, c, seed=0: x * 0.5)
            self.assertEqual(res['effects'], 1)
            s = live_fx.state(tmp, 'pad', chain, 'u')
            self.assertTrue(s['printed'] and s['current'] and s['needed'])
            self.assertFalse(live_fx.state(tmp, 'pad', [{'type': 'shimmer', 'mix': 0.4}], 'u')['current'])
            live_fx.clear(tmp, 'pad')
            self.assertFalse(live_fx.state(tmp, 'pad', chain, 'u')['printed'])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
