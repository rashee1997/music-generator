"""The plugin pack (plugins/, docs/PLUGINS.md): the shipped processors do what they say, the analyzers report what is
there, the QC and compare plugins load, the plugin manager's switches and folders hold, a plugin that stands for a
corrective law takes that law's place in treatment, the mixer API serves the manager, and each processor's WebAssembly
build is heard by the page exactly as its Python twin is heard by the render."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)

import plugin_host  # noqa: E402

SR = 48000
PROCESSORS = ('dyn_eq', 'haas_widen', 'harmonic_enhancer', 'slew_clip', 'texture_noise', 'spectral', 'formant_shift',
              'voice_denoise', 'voice_eq', 'voice_de_breath', 'voice_de_plosive', 'voice_de_click', 'voice_de_reverb')
ANALYZERS = ('loudness_report', 'spectral_balance', 'phase_mono', 'masking', 'loop_seam', 'qc', 'voice_check')


def tone(f, sec=1.0, amp=0.3, sr=SR, phase=0.0):
    t = np.arange(int(sec * sr)) / sr
    return (amp * np.sin(2 * np.pi * f * t + phase)).astype(np.float32)


def stereo(left, right=None):
    return np.stack([left, left if right is None else right], 1).astype(np.float32)


def noise(sec=1.0, amp=0.1, seed=1, ch=2):
    return (np.random.default_rng(seed).standard_normal((int(sec * SR), ch)) * amp).astype(np.float32)


def rms_db(x):
    return 10 * np.log10(np.mean(np.square(x, dtype=np.float64)) + 1e-20)


def band_db(x, lo, hi, sr=SR):
    spec = np.abs(np.fft.rfft(x[:, 0] if x.ndim == 2 else x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / sr)
    return 10 * np.log10(spec[(f >= lo) & (f < hi)].sum() + 1e-20)


class Isolated(unittest.TestCase):
    """Every test reads the shipped plugins with a manager state file of its own, never the person's."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='mgp_pack_')
        self.saved = {k: os.environ.get(k) for k in ('MUSICGEN_PLUGIN_STATE', 'MUSICGEN_PLUGIN_PATH')}
        os.environ['MUSICGEN_PLUGIN_STATE'] = os.path.join(self.tmp, 'state.json')
        os.environ.pop('MUSICGEN_PLUGIN_PATH', None)
        plugin_host.rescan()

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)
        plugin_host.rescan()

    def plug(self, pid):
        return plugin_host.get(pid)


class Shipped(Isolated):
    def test_every_new_plugin_is_clean_and_on(self):
        found = plugin_host.discover()
        for pid in PROCESSORS + ANALYZERS + ('compare',):
            self.assertIn(pid, found)
            self.assertEqual(found[pid].problems(), [], pid)
            self.assertTrue(found[pid].enabled, pid)
            self.assertEqual(found[pid].source, 'repo', pid)
        self.assertEqual(found['compare'].kind, 'panel')
        self.assertEqual(found['masking'].m['input'], 'stems')
        self.assertEqual(found['harmonic_enhancer'].m['corrective_law'], 'brightness')
        self.assertEqual(found['spectral'].m['latency_samples'], 1024)

    def test_every_processor_keeps_shape_and_stays_finite(self):
        x = noise(0.5, 0.2)
        for pid in PROCESSORS:
            y = self.plug(pid).process(x, SR, {})
            self.assertEqual(y.shape, x.shape, pid)
            self.assertTrue(np.all(np.isfinite(y)), pid)


class Processors(Isolated):
    def test_dynamic_eq_cuts_its_band_only_when_it_is_loud(self):
        p = self.plug('dyn_eq')
        loud = stereo(tone(3000, amp=0.5) + tone(200, amp=0.5))
        quiet = stereo(tone(3000, amp=0.003) + tone(200, amp=0.003))
        y = p.process(loud, SR, {'threshold_db': -30, 'ratio': 8, 'max_cut_db': 12})
        half = SR // 2
        self.assertLess(band_db(y[half:], 2800, 3200) - band_db(loud[half:], 2800, 3200), -4)
        self.assertGreater(band_db(y[half:], 150, 250) - band_db(loud[half:], 150, 250), -1)
        q = p.process(quiet, SR, {'threshold_db': -30})
        self.assertLess(float(np.max(np.abs(q - quiet))), 1e-3)

    def test_haas_delays_one_side_and_keeps_the_low_end_centred(self):
        x = stereo(noise(1, 0.2, ch=1)[:, 0])
        y = self.plug('haas_widen').process(x, SR, {'delay_ms': 10, 'side': 'right', 'low_hz': 150})
        corr = np.corrcoef(y[:, 0], y[:, 1])[0, 1]
        self.assertLess(corr, 0.9)
        lo = stereo(tone(60, amp=0.4))
        yl = self.plug('haas_widen').process(lo, SR, {'delay_ms': 10, 'low_hz': 150})
        self.assertGreater(np.corrcoef(yl[SR // 4:, 0], yl[SR // 4:, 1])[0, 1], 0.95)

    def test_enhancer_adds_upper_harmonics_and_leaves_the_low_end(self):
        x = stereo(tone(2500, amp=0.4) + tone(100, amp=0.4))
        y = self.plug('harmonic_enhancer').process(x, SR, {'freq_hz': 2000, 'drive': 8, 'amount_db': -6})
        self.assertGreater(band_db(y, 7000, 8000), band_db(x, 7000, 8000) + 20)        # the third harmonic of 2.5 kHz
        self.assertLess(abs(band_db(y, 80, 120) - band_db(x, 80, 120)), 0.5)

    def test_slew_clip_holds_its_ceiling_and_slows_a_click(self):
        p = self.plug('slew_clip')
        x = stereo(tone(200, amp=1.5))
        y = p.process(x, SR, {'mode': 'clip', 'ceiling_db': -3})
        self.assertLessEqual(float(np.max(np.abs(y))), 10 ** (-3 / 20) + 1e-6)
        click = np.zeros((SR // 10, 2), np.float32)
        click[1000:] = 0.8
        z = p.process(click, SR, {'mode': 'slew', 'slew_per_ms': 0.5})
        self.assertLess(float(np.max(np.abs(np.diff(z[:, 0])))), 0.5 / (SR / 1000) * 1.01 + 1e-6)

    def test_texture_is_repeatable_quiet_and_follows_the_part(self):
        p = self.plug('texture_noise')
        x = stereo(tone(440, amp=0.3))
        a = p.process(x, SR, {'kind': 'both', 'level_db': -40, 'variation': 7})
        b = p.process(x, SR, {'kind': 'both', 'level_db': -40, 'variation': 7})
        c = p.process(x, SR, {'kind': 'both', 'level_db': -40, 'variation': 8})
        self.assertEqual(float(np.max(np.abs(a - b))), 0.0)
        self.assertGreater(float(np.max(np.abs(a - c))), 0.0)
        self.assertLess(rms_db(a - x), rms_db(x) - 25)
        silent = p.process(np.zeros_like(x), SR, {'kind': 'hiss', 'follow': 1.0})
        self.assertLess(float(np.max(np.abs(silent))), 1e-4)                         # no bed under silence

    def test_spectral_gate_open_is_the_input_and_freeze_holds(self):
        p = self.plug('spectral')
        x = noise(1, 0.2)
        y = p.process(x, SR, {'mode': 'gate', 'threshold_db': -120})
        self.assertLess(float(np.max(np.abs(y[2048:-2048] - x[2048:-2048]))), 1e-4)  # aligned by the host's rule
        quiet = noise(1, 0.0005, seed=3)
        g = p.process(quiet, SR, {'mode': 'gate', 'threshold_db': -40, 'reduction_db': 30})
        self.assertLess(rms_db(g[SR // 2:]), rms_db(quiet[SR // 2:]) - 15)
        burst = np.concatenate([stereo(tone(1000, 0.5, 0.3)), np.zeros((SR, 2), np.float32)])
        f = p.process(burst, SR, {'mode': 'freeze', 'threshold_db': -50, 'hold_s': 8})
        self.assertGreater(rms_db(f[int(1.0 * SR):int(1.4 * SR)]), -40)              # the tone goes on after it stopped

    def test_formant_shift_moves_the_envelope_not_the_pitch(self):
        p = self.plug('formant_shift')
        rng = np.random.default_rng(2)
        t = np.arange(SR) / SR
        src = sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 40))          # a buzz at 150 Hz
        from scipy.signal import lfilter
        b, a = [1.0], np.poly([0.97 * np.exp(1j * 2 * np.pi * 800 / SR), 0.97 * np.exp(-1j * 2 * np.pi * 800 / SR)]).real
        v = (lfilter(b, a, src) * 0.02 + rng.standard_normal(SR) * 1e-5).astype(np.float32)
        x = stereo(v)
        same = p.process(x, SR, {'shift_st': 0})
        self.assertLess(float(np.max(np.abs(same - x))), 1e-4)

        def centroid(y):
            s = np.abs(np.fft.rfft(y[:, 0])) ** 2
            f = np.fft.rfftfreq(len(y), 1 / SR)
            return float(np.sum(f * s) / np.sum(s))
        up, down = p.process(x, SR, {'shift_st': 5}), p.process(x, SR, {'shift_st': -5})
        self.assertGreater(centroid(up), centroid(x) * 1.1)
        self.assertLess(centroid(down), centroid(x) * 0.95)
        spec = np.abs(np.fft.rfft(up[:, 0]))
        f = np.fft.rfftfreq(SR, 1 / SR)
        low = (f > 100) & (f < 200)
        self.assertAlmostEqual(float(f[low][np.argmax(spec[low])]), 150.0, delta=2)        # the pitch stays


class Analyzers(Isolated):
    def test_loudness_report_reads_level_and_peak_and_judges_them(self):
        x = stereo(tone(1000, 4, 0.1))
        r = self.plug('loudness_report').analyze(x, SR, {})
        self.assertAlmostEqual(r['integrated_lufs'], -20.0, delta=1.5)                  # -20 dBFS sine on two channels
        self.assertAlmostEqual(r['true_peak_dbtp'], -20.0, delta=0.3)
        by = {c['id']: c for c in r['checks']}
        self.assertFalse(by['loudness.lufs']['passed'])                               # -20ish against -16 +- 2.5
        self.assertTrue(by['loudness.true_peak']['passed'])
        json.dumps(r)

    def test_phase_check_flags_a_flipped_side(self):
        x = stereo(tone(300, 2, 0.3), -tone(300, 2, 0.3))
        r = self.plug('phase_mono').analyze(x, SR, {})
        self.assertTrue(r['polarity_flipped'])
        self.assertFalse(r['passed'])
        ok = self.plug('phase_mono').analyze(stereo(tone(300, 2, 0.3)), SR, {})
        self.assertTrue(ok['passed'])

    def test_spectral_balance_gives_every_octave(self):
        r = self.plug('spectral_balance').analyze(noise(3, 0.1), SR, {})
        self.assertGreaterEqual(len(r['bands']), 9)
        self.assertTrue(all(c['advisory'] for c in r['checks']))

    def test_masking_finds_the_pair_that_shares_a_band(self):
        pad = stereo(tone(500, 3, 0.3) + tone(510, 3, 0.2))
        lead = stereo(tone(505, 3, 0.3))
        bass = stereo(tone(60, 3, 0.3))
        r = self.plug('masking').analyze({'pad': pad, 'lead': lead, 'bass': bass}, SR, {})
        names = {(p['a'], p['b']) for p in r['pairs']}
        self.assertTrue(('pad', 'lead') in names or ('lead', 'pad') in names, r['pairs'])
        self.assertFalse(any('bass' in pair for pair in names))
        with self.assertRaises(ValueError):
            self.plug('masking').analyze(pad, SR, {})                              # it reads stems, not a mix

    def test_loop_seam_tells_a_clean_loop_from_a_cut_one(self):
        clean = stereo(tone(250, 2, 0.3))                                             # 500 whole periods
        r = self.plug('loop_seam').analyze(clean, SR, {})
        self.assertTrue(r['passed'])
        self.assertIsNone(r['best_end'])
        cut = stereo(tone(250, 2.0013, 0.3))
        q = self.plug('loop_seam').analyze(cut, SR, {})
        self.assertFalse(q['passed'])
        self.assertIsNotNone(q['best_end'])

    def test_qc_runs_the_analyzers_and_leaves_out_one_that_is_off(self):
        x = stereo(tone(1000, 3, 0.1))
        r = self.plug('qc').analyze(x, SR, {'loop': True})
        self.assertEqual([a['id'] for a in r['ran']], ['loudness_report', 'phase_mono', 'spectral_balance', 'loop_seam'])
        self.assertEqual(r['failed'], sum(1 for c in r['checks'] if not c['passed'] and not c['advisory']))
        self.assertTrue(all('source' in c for c in r['checks']))
        plugin_host.set_enabled('phase_mono', False)
        r = self.plug('qc').analyze(x, SR, {})
        self.assertNotIn('phase_mono', [a['id'] for a in r['ran']])
        self.assertIn('turned off', r['skipped'][0]['why'])
        json.dumps(r)


class Manager(Isolated):
    def _folder(self, pid='extra_gain', kind='processor'):
        d = os.path.join(self.tmp, 'more', pid)
        os.makedirs(d)
        m = dict(format='mgp', format_version=1, id=pid, name='Extra', version='0.1.0', kind=kind,
                 description='a test plugin', params=[], python='plugin.py')
        with open(os.path.join(d, 'plugin.json'), 'w') as fh:
            json.dump(m, fh)
        with open(os.path.join(d, 'plugin.py'), 'w') as fh:
            fh.write('def process(x, sr, p):\n    return x * 0.5\n')
        return os.path.dirname(d)

    def test_a_switched_off_plugin_runs_nothing_and_leaves_the_chain(self):
        plugin_host.set_enabled('dyn_eq', False)
        p = self.plug('dyn_eq')
        self.assertFalse(p.enabled)
        self.assertNotIn('plugin:dyn_eq', plugin_host.effect_entries())
        with self.assertRaises(ValueError):
            p.process(noise(0.1), SR, {})
        with self.assertRaises(ValueError):
            plugin_host.file_path('dyn_eq', 'plugin.wasm')
        from fx_engine import spec
        self.assertIn('turned off in the plugin manager', ' '.join(spec.problems([{'type': 'plugin:dyn_eq'}])))
        plugin_host.set_enabled('dyn_eq', True)
        self.assertIn('plugin:dyn_eq', plugin_host.effect_entries())
        with open(os.environ['MUSICGEN_PLUGIN_STATE']) as fh:
            self.assertEqual(json.load(fh)['switches']['dyn_eq'], True)

    def test_an_added_folder_is_read_in_place_and_its_plugin_starts_off(self):
        base = self._folder()
        r = plugin_host.add_folder(base)
        self.assertEqual(r['plugins'], ['extra_gain'])
        p = self.plug('extra_gain')
        self.assertEqual(p.source, 'added')
        self.assertFalse(p.enabled)
        self.assertNotIn('plugin:extra_gain', plugin_host.effect_entries())
        plugin_host.set_enabled('extra_gain', True)
        y = self.plug('extra_gain').process(np.ones((8, 2), np.float32), SR, {})
        self.assertTrue(np.allclose(y, 0.5))
        self.assertEqual(plugin_host.folders()[0]['plugins'], ['extra_gain'])
        plugin_host.remove_folder(base)
        self.assertNotIn('extra_gain', plugin_host.discover())
        self.assertTrue(os.path.isfile(os.path.join(base, 'extra_gain', 'plugin.json')))   # nothing on disk changed

    def test_a_folder_must_be_absolute_and_hold_a_plugin(self):
        with self.assertRaises(ValueError):
            plugin_host.add_folder('relative/path')
        empty = os.path.join(self.tmp, 'empty')
        os.makedirs(empty)
        with self.assertRaises(ValueError):
            plugin_host.add_folder(empty)


class Laws(Isolated):
    def test_a_brightness_plugin_takes_the_place_of_the_stem_tilt(self):
        import treatment
        tr = {'fx': [{'type': 'plugin:harmonic_enhancer', 'params': {}}]}
        self.assertEqual(treatment.plugin_laws({}, tr), {'brightness': ['harmonic_enhancer']})
        stages, why = treatment.plan('pad', {}, tr)
        self.assertEqual(stages['brightness'], 'off')
        self.assertTrue(any('plugin:harmonic_enhancer' in w for w in why), why)

    def test_two_plugins_for_one_law_conflict(self):
        import treatment
        tr = {'fx': [{'type': 'plugin:harmonic_enhancer'}, {'type': 'plugin:harmonic_enhancer'}]}
        found = treatment.law_conflicts({}, tr)
        self.assertTrue(found)
        self.assertIn('brightness', found[0])
        self.assertEqual(treatment.law_conflicts({}, {'fx': [{'type': 'plugin:harmonic_enhancer'}]}), [])


class Api(Isolated):
    def setUp(self):
        super().setUp()
        import plugins as api_plugins
        self.api = api_plugins
        self.pdir = os.path.join(self.tmp, 'proj')
        self.saved_pd = api_plugins.project_dir
        api_plugins.project_dir = lambda _p: self.pdir
        import soundfile as sf
        for v, stamp in ((1, '20261201-100000'), (2, '20261202-100000')):
            d = os.path.join(self.pdir, 'out', 'renders', f'{stamp}_v{v:02d}')
            os.makedirs(d)
            sf.write(os.path.join(d, 'mix.wav'), stereo(tone(440, 1, 0.1 * v)), SR)
            sf.write(os.path.join(d, 'lead.wav'), stereo(tone(440, 1, 0.05)), SR)
            with open(os.path.join(d, 'render.json'), 'w') as fh:
                json.dump(dict(version=v, files=[dict(kind='mix', stem=None, name='mix.wav'), dict(kind='track', stem='lead', name='lead.wav')],
                               range='full'), fh)
            os.utime(os.path.join(d, 'mix.wav'), (1e9 + v, 1e9 + v))
            os.utime(os.path.join(d, 'lead.wav'), (1e9 + v - 0.5, 1e9 + v - 0.5))
        os.makedirs(os.path.join(self.pdir, 'stems'))
        sf.write(os.path.join(self.pdir, 'stems', 'pad.wav'), stereo(tone(500, 2, 0.3)), SR)
        sf.write(os.path.join(self.pdir, 'stems', 'lead.wav'), stereo(tone(505, 2, 0.3)), SR)

    def tearDown(self):
        self.api.project_dir = self.saved_pd
        super().tearDown()

    def test_files_name_each_render_its_version_and_kind(self):
        r = self.api.files('p')
        self.assertEqual(r['project'], 'p')
        self.assertEqual(r['stems'], ['lead', 'pad'])
        newest = r['files'][0]
        self.assertEqual((newest['version'], newest['kind'], newest['range']), (2, 'mix', 'full'))
        self.assertEqual([f['kind'] for f in r['files']], ['mix', 'track', 'mix', 'track'])

    def test_an_analyzer_reads_a_render_or_the_stems(self):
        r = self.api.analyze('p', 'loudness_report', {})
        self.assertTrue(r['file'].endswith('_v02/mix.wav'))
        m = self.api.analyze('p', 'masking', {})
        self.assertEqual(m['file'], 'stems')
        self.assertEqual(m['stems'], ['lead', 'pad'])
        plugin_host.set_enabled('masking', False)
        with self.assertRaises(ValueError):
            self.api.analyze('p', 'masking', {})

    def test_the_manager_actions_answer_with_the_listing(self):
        r = self.api.post(['tilt', 'enable'], {'on': False})
        self.assertFalse(next(p for p in r['plugins'] if p['id'] == 'tilt')['enabled'])
        with self.assertRaises(ValueError):
            self.api.post(['tilt', 'enable'], {'on': 'yes'})
        more = os.path.join(self.tmp, 'more', 'xp')
        os.makedirs(more)
        with open(os.path.join(more, 'plugin.json'), 'w') as fh:
            json.dump(dict(format='mgp', format_version=1, id='xp', name='X', version='1.0.0', kind='panel',
                           description='x', params=[], panel='p.html'), fh)
        with open(os.path.join(more, 'p.html'), 'w') as fh:
            fh.write('<!doctype html>')
        r = self.api.post(['folders'], {'add': os.path.dirname(more)})
        self.assertEqual(r['folders'][0]['plugins'], ['xp'])
        self.assertFalse(next(p for p in r['plugins'] if p['id'] == 'xp')['enabled'])
        r = self.api.post(['folders'], {'remove': os.path.dirname(more)})
        self.assertEqual(r['folders'], [])
        self.assertIn('plugins', self.api.post(['rescan'], {}))
        with self.assertRaises(KeyError):
            self.api.post(['nope'], {})


def _wasm(pid):
    plug = plugin_host.discover()[pid]
    if not os.path.isfile(plug.wasm_path() or ''):
        res = plugin_host.build(pid, log=lambda *_: None)
        if not str(res.get(pid, '')).startswith('built'):
            raise unittest.SkipTest(f'{pid} did not build: {res}')
    return plug


@unittest.skipUnless(shutil.which('node') and shutil.which('cargo'), 'needs node and cargo')
class WasmParity(Isolated):
    """Each processor's WebAssembly, run by the page's own worklet in blocks of 128, against its Python twin."""
    CASES = [
        ('dyn_eq', {}), ('dyn_eq', {'threshold_db': -40, 'ratio': 10, 'listen': True}),
        ('haas_widen', {}), ('haas_widen', {'side': 'left', 'delay_ms': 30, 'amount': 0.5}),
        ('harmonic_enhancer', {}), ('harmonic_enhancer', {'drive': 16, 'even': 0.9, 'amount_db': -3}),
        ('slew_clip', {'mode': 'both', 'drive_db': 12, 'ceiling_db': -6, 'slew_per_ms': 0.05}),
        ('texture_noise', {'kind': 'both', 'level_db': -30, 'crackle_per_s': 40, 'variation': 99}),
        ('spectral', {'mode': 'gate', 'threshold_db': -30}), ('spectral', {'mode': 'freeze', 'threshold_db': -30, 'hold_s': 1}),
    ]

    def test_page_and_render_hear_the_same(self):
        n = SR * 3 // 2
        t = np.arange(n) / SR
        env = np.where((t % 0.5) < 0.25, 0.8, 0.02)
        rng = np.random.default_rng(1)
        x = np.stack([env * np.sin(2 * np.pi * 3000 * t) + 0.05 * rng.standard_normal(n),
                      env * np.sin(2 * np.pi * 440 * t)], 1).astype(np.float32)
        for pid, values in self.CASES:
            with self.subTest(pid=pid, values=values):
                plug = _wasm(pid)
                shift = int(plug.m.get('latency_samples') or 0)
                with tempfile.TemporaryDirectory() as d:
                    src, dst = os.path.join(d, 'in.f32'), os.path.join(d, 'out.f32')
                    x.tofile(src)
                    r = subprocess.run(['node', os.path.join(ROOT, 'tests', 'js', 'run_plugin_worklet.mjs'), plug.wasm_path(), src, dst,
                                        str(SR), str(n), json.dumps(plug.numeric(plug.values(values)))], capture_output=True, text=True, timeout=120)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(json.loads(r.stdout)['errors'], [])
                    page = np.fromfile(dst, np.float32).reshape(n, 2)
                render = plug.process(x, SR, values)
                page, render = page[shift:], render[:n - shift]
                self.assertLess(float(np.max(np.abs(page - render))), 1e-4)
                self.assertGreater(float(np.max(np.abs(render - x[:n - shift]))), 1e-3)


if __name__ == '__main__':
    unittest.main()
