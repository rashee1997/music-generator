"""The mixer page's side of the immersive work (plan step 7): a `spatial.object` block saved from the part panel is
checked by spatial_engine/objects.py and lands in the preset, and the browser's speaker preview (preview_dsp.wasm,
ABI 6) hears the stereo height cue exactly as mix_engine/stereo_cues.height_cue renders it."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
for p in (API, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

SRC = os.path.join(ROOT, 'projects', 'redline_apex')
SCORE = 'main_score.json'
WASM = os.path.join(ROOT, 'mixer-ui', 'web', 'wasm', 'preview_dsp.wasm')
WASM_SRC = os.path.join(ROOT, 'scripts', 'rust_engine', 'wasm_preview', 'src', 'lib.rs')
JS = os.path.join(ROOT, 'mixer-ui', 'web', 'js')
HAVE_NODE = bool(shutil.which('node'))


class ObjectSave(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('scores', 'presets'):
            shutil.copytree(os.path.join(SRC, d), os.path.join(self.pdir, d))
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _save(self, spatial, **kw):
        import edits
        return edits.save(self.pid, dict(score=SCORE, tracks={'flute_melody': {'spatial': spatial}}, **kw))

    def _spatial(self):
        with open(os.path.join(self.pdir, 'presets', 'instruments', 'lead_flute.json')) as fh:
            return json.load(fh).get('spatial') or {}

    def test_an_object_block_lands_beside_the_place(self):
        r = self._save({'azimuth': 20, 'elevation': 30, 'object': {'importance': 8, 'width_deg': 45.25,
                                                                    'divergence': 0.5, 'divergence_range_deg': 30}})
        self.assertTrue(r['ok'], r)
        sp = self._spatial()
        self.assertEqual(sp['azimuth'], 20)
        self.assertEqual(sp['object'], {'importance': 8, 'width_deg': 45.25, 'divergence': 0.5,
                                        'divergence_range_deg': 30.0})
        from spatial_engine import objects
        self.assertEqual(objects.problems(sp['object']), [])

    def test_a_bad_block_is_refused_with_the_engines_reason(self):
        for block, word in (({'width_deg': 400}, 'outside'), ({'importance': 2.5}, 'whole number'),
                            ({'spin': 1}, 'unknown key'), ({'divergence_range_deg': 20}, 'without divergence')):
            r = self._save({'object': block}, dry_run=True)
            self.assertFalse(r['ok'], block)
            self.assertTrue(any(word in p for p in r['problems']), (block, r['problems']))

    def test_an_empty_block_clears_it_and_keeps_the_place(self):
        self.assertTrue(self._save({'azimuth': -40, 'object': {'diffuse': 0.4}})['ok'])
        self.assertEqual(self._spatial()['object'], {'diffuse': 0.4})
        r = self._save({'azimuth': -40, 'object': {}})
        self.assertTrue(r['ok'], r)
        sp = self._spatial()
        self.assertNotIn('object', sp)
        self.assertEqual(sp['azimuth'], -40)

    def test_the_session_hands_the_page_the_stereo_cues(self):
        import session
        src = open(session.__file__).read()
        self.assertIn("stereo_cues=dict(mix_resolved.get('stereo_cues')", src)


class Abi(unittest.TestCase):
    def test_both_worklets_speak_the_engines_abi(self):
        src = open(WASM_SRC).read()
        abi = int(re.search(r'fn\s+abi_version\s*\(\s*\)\s*->\s*u32\s*\{\s*(\d+)', src).group(1))
        self.assertGreaterEqual(abi, 6)
        for name in ('preview-worklet.js', 'program-worklet.js'):
            js = open(os.path.join(JS, name)).read()
            self.assertEqual(int(re.search(r'const\s+ABI\s*=\s*(\d+)', js).group(1)), abi, name)
        self.assertIn('set_height_cue', open(os.path.join(JS, 'preview-worklet.js')).read())


NODE_RUN = r"""
const fs = require('fs');
const [wasmPath, cfgPath, inPath, outPath] = process.argv.slice(2);
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
WebAssembly.instantiate(fs.readFileSync(wasmPath), {}).then(({ instance }) => {
  const e = instance.exports;
  if (e.abi_version() !== 6) throw new Error('abi ' + e.abi_version());
  if (e.init(cfg.sr, 1, 0) !== 0) throw new Error('init');
  e.set_room_external(1);
  const x = new Int16Array(fs.readFileSync(inPath).buffer.slice(0));
  e.stem_begin(0, 0, x.length, 1, cfg.scale);
  const step = e.chunk_frames();
  for (let o = 0; o < x.length; o += step) {
    const part = x.subarray(o, o + step);
    new Int16Array(e.memory.buffer, e.stem_chunk_ptr(), part.length).set(part);
    e.stem_append(0, part.length);
  }
  e.stem_end(0);
  if (cfg.cue) e.set_height_cue(cfg.cue[0], cfg.cue[1], cfg.cue[2]);
  e.set_stem_pose(0, 0, cfg.el, 1.0, 1.0, 0, 0);
  e.seek(0);
  const out = new Float32Array(x.length * 2);
  for (let k = 0; k + 128 <= x.length; k += 128) {
    e.render_128(1);
    out.set(new Float32Array(e.memory.buffer, e.out_left_ptr(), 128), k);
    out.set(new Float32Array(e.memory.buffer, e.out_right_ptr(), 128), x.length + k);
  }
  fs.writeFileSync(outPath, Buffer.from(out.buffer));
});
"""


@unittest.skipUnless(HAVE_NODE and os.path.isfile(WASM), 'needs node and a built mixer-ui/web/wasm/preview_dsp.wasm')
class HeightCueWasmParity(unittest.TestCase):
    """The page's speaker preview against stereo_cues.height_cue: a centred part at 60 degrees, the same samples."""
    SR = 48000

    def _run(self, el_deg, cue):
        rng = np.random.default_rng(7)
        x = (rng.standard_normal(self.SR) * 0.2).astype(np.float32)
        peak = float(np.max(np.abs(x)))
        q = np.round(x / (peak / 32767.0)).clip(-32767, 32767).astype(np.int16)
        with tempfile.TemporaryDirectory() as d:
            js, cp, ip, op = (os.path.join(d, n) for n in ('run.js', 'cfg.json', 'in.bin', 'out.bin'))
            open(js, 'w').write(NODE_RUN)
            json.dump(dict(sr=self.SR, scale=peak / 32767.0, el=float(np.radians(el_deg)), cue=cue), open(cp, 'w'))
            q.tofile(ip)
            subprocess.run(['node', js, WASM, cp, ip, op], check=True, timeout=120)
            out = np.fromfile(op, np.float32).reshape(2, -1).T
        return q.astype(np.float32) * np.float32(peak / 32767.0), out

    def test_the_preview_filters_as_the_render_does(self):
        from mix_engine import stereo_cues
        cfg = dict(height_db=3.0, height_hz=7500.0, height_q=1.0)
        x, out = self._run(60.0, [cfg['height_db'], cfg['height_hz'], cfg['height_q']])
        ref = stereo_cues.height_cue(x[:, None], 60.0, self.SR, cfg)[:, 0]
        body = slice(int(0.25 * self.SR), len(ref) - 128)        # after the 15 ms gain glide has settled
        for ch in (0, 1):                                        # centred: unity balance pan on both sides
            err = np.max(np.abs(out[body, ch] - ref[body]))
            self.assertLess(err, 2e-5 * np.max(np.abs(ref)), f'channel {ch}: {err}')
        # and it is a real change: the preview without the cue is the dry part
        _, dry = self._run(60.0, None)
        self.assertLess(np.max(np.abs(dry[body, 0] - x[body])), 2e-5 * np.max(np.abs(x)))
        self.assertGreater(np.max(np.abs(out[body, 0] - dry[body, 0])), 0.01 * np.max(np.abs(x)))


if __name__ == '__main__':
    unittest.main()
