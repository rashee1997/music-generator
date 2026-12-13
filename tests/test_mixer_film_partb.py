"""Film Part B in the mixer: the Spotting tab's cue sheet (mixer-ui/api/spotting.py), hits spotted by hand
(the cue sheet's `hits`, placed as spotted by video_direction.plan_hits), the reel built from the sheet, and the
program bus the page listens through (mixer-ui/api/program.py curves, preview_dsp.wasm's program_* calls)."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
VMIX = os.path.join(ROOT, 'video-mixer')
for p in (API, SCRIPTS, VMIX, os.path.join(VMIX, 'deliver')):
    if p not in sys.path:
        sys.path.insert(0, p)

import film_layout  # noqa: E402

WASM = os.path.join(ROOT, 'mixer-ui', 'web', 'wasm', 'preview_dsp.wasm')
HAVE_NODE = bool(shutil.which('node'))


def _scaffold(fdir, cues, fps=24):
    subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-film', fdir, '--title', 'Test Film',
                    '--fps', str(fps), '--cues', ','.join(cues)], check=True, stdout=subprocess.DEVNULL, cwd=ROOT)


def _sheet(fdir):
    return json.load(open(os.path.join(fdir, 'spotting', 'cuesheet.json'), encoding='utf-8'))


def _set_film(fdir, **kw):
    path = os.path.join(fdir, 'film.json')
    data = json.load(open(path, encoding='utf-8'))
    data.update(kw)
    json.dump(data, open(path, 'w', encoding='utf-8'), indent=2)


class _FilmCase(unittest.TestCase):
    """A two-cue film registered with the mixer's project list."""

    def setUp(self):
        import projects
        self.projects = projects
        self.tmp = tempfile.mkdtemp()
        self.fdir = os.path.join(self.tmp, 'film')
        _scaffold(self.fdir, ['1m1', '1m2'])
        _set_film(self.fdir, duration_s=120.0)
        self.saved = (list(projects.SCAN_ROOTS), list(projects.OPENED), projects.STATE_PATH, dict(projects.REGISTRY))
        projects.SCAN_ROOTS[:] = [self.tmp]
        projects.OPENED[:] = []
        projects.STATE_PATH = os.path.join(self.tmp, 'state.json')
        projects.REGISTRY.clear()
        self.cue1 = os.path.join(self.fdir, 'cues', '1m1')
        self.cue2 = os.path.join(self.fdir, 'cues', '1m2')
        self.pid1, self.pid2 = projects.project_id(self.cue1), projects.project_id(self.cue2)

    def tearDown(self):
        p = self.projects
        p.SCAN_ROOTS[:], p.OPENED[:], p.STATE_PATH = self.saved[:3]
        p.REGISTRY.clear()
        p.REGISTRY.update(self.saved[3])
        shutil.rmtree(self.tmp, ignore_errors=True)


class SpottedHitsTests(_FilmCase):
    def test_no_hits_key_is_none_and_hits_come_back_in_cue_time_inside_the_window(self):
        entry = dict(id='1m2', in_s=10.0, out_s=20.0)
        self.assertIsNone(film_layout.spotted_hits(entry, 10.0, 20.0))
        entry['hits'] = [dict(t=15.0, **{'class': 'reaction'}, offset_s=0.3, kind='cut'), dict(t=12.0, kind='motion'),
                         dict(t=25.0)]
        got = film_layout.spotted_hits(entry, 10.0, 20.0)
        self.assertEqual([h['t'] for h in got], [2.0, 5.0])         # sorted, cue time, the one past the out is gone
        self.assertEqual((got[0]['class'], got[0]['kind']), ('dead_on', 'motion'))
        self.assertEqual((got[1]['class'], got[1]['offset_s']), ('reaction', 0.3))
        self.assertEqual(film_layout.spotted_hits(dict(hits=[]), 0, 5), [])   # spotted as none is not "not spotted"

    def test_cue_window_carries_the_spotted_hits(self):
        sheet = _sheet(self.fdir)
        for c in sheet['cues']:
            if c['id'] == '1m2':
                c.update(in_s=30.0, out_s=40.0, hits=[dict(t=31.5, kind='cut')])
        json.dump(sheet, open(os.path.join(self.fdir, 'spotting', 'cuesheet.json'), 'w'), indent=2)
        w = film_layout.cue_window(self.cue2)
        self.assertEqual([h['t'] for h in w['hits']], [1.5])
        self.assertIsNone(film_layout.cue_window(self.cue1)['hits'])

    def test_plan_hits_places_spotted_hits_as_spotted_without_gap_or_budget(self):
        import presets
        import video_direction as vd
        presets.reset_projects()
        cfg = {'hits': presets.get('film', 'hits')}
        rep = dict(cuts=[dict(t=1.0), dict(t=1.1)], motion_hits=[], spotted_hits=[
            dict(t=2.0, kind='cut'), dict(t=2.05, kind='motion', **{'class': 'reaction'}, offset_s=0.2)])
        kept, dropped = vd.plan_hits(rep, cfg, 120, 10.0)
        self.assertEqual(dropped, [])
        self.assertEqual([k['t_s'] for k in kept], [2.0, 2.05])     # 50 ms apart: no min gap for spotted hits
        self.assertTrue(all(k['spotted'] for k in kept))
        self.assertEqual((kept[0]['sync'], kept[1]['sync']), ('hard', 'soft'))
        self.assertEqual(vd.class_shift(kept[1], cfg['hits']), ('reaction', 0.2))
        after = (cfg['hits'].get('classes') or {}).get('reaction', {}).get('after_s', 0.0)
        self.assertEqual(vd.class_shift(dict(kept[1], offset_s=None), cfg['hits']), ('reaction', float(after)))
        self.assertEqual(vd.plan_hits(dict(rep, spotted_hits=[]), cfg, 120, 10.0), ([], []))

    def test_the_reel_cli_takes_the_reel_as_text(self):
        import reel
        sheet = dict(cues=[dict(id='a', reel=1, in_s=0, out_s=5), dict(id='b', reel=2, in_s=0, out_s=5)])
        self.assertEqual([c['id'] for c in reel.planned_placements(sheet, '1')], ['a'])
        self.assertEqual([c['id'] for c in reel.planned_placements(sheet, 2)], ['b'])
        self.assertEqual(len(reel.planned_placements(sheet)), 2)


class SpottingApiTests(_FilmCase):
    def test_the_sheet_lists_every_cue_with_its_reel_layout_gaps_and_overlaps(self):
        import spotting
        res = spotting.spotting(self.pid2)
        self.assertEqual([c['id'] for c in res['cues']], ['1m1', '1m2'])
        self.assertTrue(res['cues'][1]['open'] and not res['cues'][0]['open'])
        self.assertEqual(res['cues'][0]['pid'], self.pid1)
        spotting.save_spotting(self.pid2, dict(cues=[dict(id='1m1', in_s=0, out_s=30), dict(id='1m2', in_s=25, out_s=50)]))
        reel = spotting.spotting(self.pid2)['reels'][0]
        self.assertEqual(len(reel['overlaps']), 1)
        spotting.save_spotting(self.pid2, dict(cues=[dict(id='1m2', in_s=40, out_s=50)]))
        reel = spotting.spotting(self.pid2)['reels'][0]
        self.assertEqual(reel['overlaps'], [])
        self.assertTrue(any(abs(g[0] - 30) < 1e-6 and abs(g[1] - 40) < 1e-6 for g in
                            [(x['start_s'], x['end_s']) if isinstance(x, dict) else x for x in reel['gaps']]), reel['gaps'])

    def test_save_snaps_to_frames_and_refuses_a_bad_window(self):
        import spotting
        spotting.save_spotting(self.pid1, dict(cues=[dict(id='1m1', in_s=1.01, out_s=5.0, no_music=[[2, 3]], title='Opening')]))
        e = next(c for c in _sheet(self.fdir)['cues'] if c['id'] == '1m1')
        self.assertAlmostEqual(e['in_s'], round(1.01 * 24) / 24, places=4)
        self.assertEqual((e['title'], e['no_music']), ('Opening', [[2.0, 3.0]]))
        for bad in (dict(id='1m1', in_s=5, out_s=4), dict(id='1m1', in_s=0, out_s=500), dict(id='nope', in_s=0, out_s=1),
                    dict(id='1m1', in_s=0, out_s=5, no_music=[[4, 9]])):
            with self.assertRaises(ValueError, msg=bad):
                spotting.save_spotting(self.pid1, dict(cues=[bad]))

    def test_add_cue_scaffolds_a_project_and_its_sheet_entry(self):
        import projects
        import spotting
        res = spotting.add_cue(self.pid1, dict(id='1m3', title='Chase', in_s=60, out_s=75))
        cdir = os.path.join(self.fdir, 'cues', '1m3')
        self.assertTrue(projects.is_project(cdir))
        self.assertEqual(res['added']['pid'], projects.project_id(cdir))
        self.assertEqual(projects.project_dir(res['added']['pid']), os.path.abspath(cdir))
        self.assertIn('1m3', [c['id'] for c in _sheet(self.fdir)['cues']])
        with self.assertRaises(ValueError):
            spotting.add_cue(self.pid1, dict(id='1m3', in_s=80, out_s=90))
        with self.assertRaises(ValueError):
            spotting.add_cue(self.pid1, dict(id='../x', in_s=80, out_s=90))

    def test_hits_round_trip_between_cue_time_and_reel_time(self):
        import film
        import spotting
        spotting.save_spotting(self.pid2, dict(cues=[dict(id='1m2', in_s=30, out_s=40)]))
        spotting.save_hits(self.pid2, dict(hits=[dict(t=2.5, **{'class': 'reaction'}, offset_s=0.25, kind='cut')]))
        e = next(c for c in _sheet(self.fdir)['cues'] if c['id'] == '1m2')
        self.assertEqual(e['hits'][0]['t'], 32.5)                      # stored in reel time
        hits = film._hits(self.cue2, {}, film_layout.cue_window(self.cue2))
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0]['event_t'], hits[0]['t'], hits[0]['cls'], hits[0]['spotted']), (2.5, 2.75, 'reaction', True))
        spotting.save_hits(self.pid2, dict(hits=None))
        self.assertNotIn('hits', next(c for c in _sheet(self.fdir)['cues'] if c['id'] == '1m2'))


class ProgramCurvesTests(_FilmCase):
    @classmethod
    def setUpClass(cls):
        try:
            import scipy  # noqa: F401
            import soundfile  # noqa: F401
            import pyloudnorm  # noqa: F401
        except ImportError as e:
            raise unittest.SkipTest(f'program curves need {e.name}')

    def _dialogue(self, seconds=6.0, sr=44100):
        """Speech-like bursts: 300 Hz with harmonics, 1 s on, 1 s off."""
        import soundfile as sf
        t = np.arange(int(seconds * sr)) / sr
        voice = sum(np.sin(2 * np.pi * 300 * k * t) / k for k in range(1, 6)) * 0.1
        voice *= (np.floor(t) % 2 == 0)
        os.makedirs(os.path.join(self.cue1, 'out'), exist_ok=True)
        sf.write(os.path.join(self.cue1, 'out', 'dialogue.wav'), np.stack([voice, voice], 1).astype(np.float32), sr)

    def test_curves_are_the_renders_duck_sampled_at_the_control_rate(self):
        import program
        import soundfile as sf
        self._dialogue()
        res = program.curves(self.pid1, '48000')
        n = len(res['rest'])
        self.assertEqual(n, len(res['band']))
        self.assertEqual(n, len(res['shape']))
        self.assertAlmostEqual(n, math.ceil(res['duration_s'] * program.CONTROL_HZ) + 1, delta=1)
        rest, band, shape = (np.array(res[k]) for k in ('rest', 'band', 'shape'))
        self.assertTrue(np.all(band <= rest + 1e-9))                     # the speech band ducks deeper
        self.assertLess(rest.min(), 0.9)                                 # it ducks under the bursts ...
        self.assertTrue(np.all((shape >= 0) & (shape <= 1 + 1e-9)))
        self.assertTrue(res['differences'])                              # ... and says what it leaves out
        self.assertEqual(res['target']['lufs'], res['target']['lufs'])   # a number
        guide, sr = sf.read(os.path.join(self.cue1, 'analysis', 'picture', 'program_voice.wav'))
        self.assertEqual(sr, 48000)
        self.assertAlmostEqual(len(guide) / sr, res['duration_s'], delta=0.01)
        self.assertEqual(program.curves(self.pid1, '48000')['key'], res['key'])      # cached
        with self.assertRaises(ValueError):
            program.curves(self.pid1, '1000')

        # sample for sample against the render's own duck: the control-rate curve, interpolated, stays within 0.5 dB
        vpm = program._vpm()
        cfg, _prof = program._config(self.cue1)
        v = vpm.load(os.path.join(self.cue1, 'analysis', 'picture', 'program_voice.wav'), vpm.SR)
        full = vpm.duck_curve(v, len(v), vpm.speech_mask(v, cfg, vpm.SR), cfg, vpm.SR)
        x = np.arange(len(full)) / vpm.SR * program.CONTROL_HZ
        live = np.interp(x, np.arange(n), rest)
        err = np.abs(20 * np.log10(np.maximum(live, 1e-4)) - 20 * np.log10(np.maximum(full, 1e-4)))
        self.assertLess(np.percentile(err, 99), 0.5)

    def test_a_cue_with_no_sound_says_so(self):
        import program
        with self.assertRaises(ValueError):
            program.curves(self.pid1, '48000')


NODE_RUN = r"""
const fs = require('fs');
const [wasmPath, cfgPath, inPath, outPath] = process.argv.slice(2);
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
WebAssembly.instantiate(fs.readFileSync(wasmPath), {}).then(({ instance }) => {
  const e = instance.exports;
  if (e.abi_version() !== 6) throw new Error('abi ' + e.abi_version());
  if (e.program_init(cfg.sr) !== 0) throw new Error('init');
  const f64 = (s) => [s[0], s[1], s[2], s[4], s[5]];
  e.program_sos_clear(0); e.program_sos_clear(1);
  for (const s of cfg.pre) e.program_sos_push(0, ...f64(s));
  for (const s of cfg.split) e.program_sos_push(1, ...f64(s));
  e.program_curves_alloc(cfg.rest.length, cfg.hz);
  ['rest', 'band', 'shape'].forEach((k, i) => new Float32Array(e.memory.buffer, e.program_curve_ptr(i), cfg.rest.length).set(cfg[k]));
  if (cfg.guide) {
    const g = Int16Array.from(cfg.guide);
    e.program_guide_begin(g.length, 1, cfg.guide_scale);
    for (let o = 0; o < g.length; o += 16384) {
      const part = g.subarray(o, o + 16384);
      new Int16Array(e.memory.buffer, e.program_chunk_ptr(), part.length).set(part);
      e.program_guide_append(part.length);
    }
    e.program_guide_end();
  }
  e.program_set(1, 1, 1);
  e.program_seek(0);
  const x = new Float32Array(fs.readFileSync(inPath).buffer.slice(0));
  const out = new Float32Array(x.length * 2);
  for (let k = 0; k + 128 <= x.length; k += 128) {
    new Float32Array(e.memory.buffer, e.program_in_left_ptr(), 128).set(x.subarray(k, k + 128));
    new Float32Array(e.memory.buffer, e.program_in_right_ptr(), 128).set(x.subarray(k, k + 128));
    e.program_render_128(1);
    out.set(new Float32Array(e.memory.buffer, e.program_out_left_ptr(), 128), k);
    out.set(new Float32Array(e.memory.buffer, e.program_out_right_ptr(), 128), x.length + k);
  }
  fs.writeFileSync(outPath, Buffer.from(out.buffer));
  fs.writeFileSync(outPath + '.meters.json', JSON.stringify(Array.from(new Float32Array(e.memory.buffer, e.program_meters_ptr(), 8))));
});
"""


@unittest.skipUnless(HAVE_NODE and os.path.isfile(WASM), 'needs node and a built mixer-ui/web/wasm/preview_dsp.wasm')
class ProgramBusWasmParityTests(unittest.TestCase):
    """The browser's program bus against a numpy reference of the same path, and its meter against pyloudnorm."""

    def _run(self, cfg, x):
        tmp = tempfile.mkdtemp()
        try:
            js, cp, ip, op = (os.path.join(tmp, n) for n in ('run.js', 'cfg.json', 'in.f32', 'out.f32'))
            open(js, 'w').write(NODE_RUN)
            json.dump(cfg, open(cp, 'w'))
            x.astype(np.float32).tofile(ip)
            subprocess.run(['node', js, WASM, cp, ip, op], check=True, timeout=120)
            out = np.fromfile(op, dtype=np.float32)
            meters = json.load(open(op + '.meters.json'))
            n = len(x) // 128 * 128
            return out[:n], out[len(x):len(x) + n], meters
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_bus_is_the_duck_and_the_band_split_and_its_meter_is_bs1770(self):
        from scipy import signal
        import program
        import pyloudnorm
        sr, hz, secs = 48000, 200.0, 6.0
        rng = np.random.default_rng(7)
        x = (rng.standard_normal(int(sr * secs)) * 0.1).astype(np.float32)
        n_ctrl = int(secs * hz) + 2
        tc = np.arange(n_ctrl) / hz
        rest = (0.5 + 0.5 * (np.sin(2 * np.pi * 0.5 * tc) > 0)).astype(np.float32)
        band = (rest ** 2).astype(np.float32)
        shape = np.clip(tc / 0.5, 0, 1).astype(np.float32)
        cfg = dict(speech_band_hz=[300, 3400], low_end_protect_below_hz=150)
        pre = [program.peak_sos(1800, -3.0, 0.8, sr), program.highpass1_sos(60, sr)]
        split = program.split_sos(cfg, sr)
        guide = np.round(np.sin(2 * np.pi * 220 * np.arange(len(x)) / sr) * 0.05 / (1 / 32767)).astype(np.int16)
        res = dict(sr=sr, hz=hz, pre=pre, split=split, rest=rest.tolist(), band=band.tolist(), shape=shape.tolist(),
                   guide=guide.tolist(), guide_scale=1 / 32767)
        left, right, meters = self._run(res, x)

        m = signal.sosfilt(np.array(pre), x.astype(np.float64))
        b = signal.sosfilt(np.array(split), m)
        xi = (np.arange(len(left)) * np.float32(hz / sr)).astype(np.float32)
        r_at, b_at, s_at = (np.interp(xi, np.arange(n_ctrl), c) for c in (rest, band, shape))
        ref = (m[:len(left)] - b[:len(left)]) * r_at * s_at + b[:len(left)] * b_at * s_at
        ref += guide[:len(left)] * (1 / 32767)
        self.assertLess(np.max(np.abs(left - ref)), 1e-4)
        self.assertLess(np.max(np.abs(right - ref)), 1e-4)

        integrated = pyloudnorm.Meter(sr).integrated_loudness(np.stack([left, right], 1).astype(np.float64))
        self.assertAlmostEqual(meters[2], integrated, delta=0.3)
        self.assertAlmostEqual(meters[3], 20 * np.log10(np.max(np.abs(np.concatenate([left, right])))), delta=0.01)
        self.assertAlmostEqual(meters[7], len(left) / sr, delta=1e-3)


if __name__ == '__main__':
    unittest.main()
