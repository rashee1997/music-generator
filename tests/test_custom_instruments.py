"""Custom-instrument realism: expressive vibrato (rate and depth that wander, amplitude coupled to the vibrato), the body
resonator stage (a statistical dense body or a measured body IR), and the spectral-modelling engine (`spectral/1`:
partial and noise envelopes analysed from recordings at several dynamics, resynthesised on the CPU)."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import sound_model                              # noqa: E402
import spectral_model as sm                      # noqa: E402
from instrument_engine import excite, schema, render as ie_render   # noqa: E402

SR = 44100


def inst_rate(mult, step=0.01):
    """Instantaneous vibrato rate (Hz) from a pitch-multiplier curve sampled every `step` s: upward zero crossings."""
    x = np.log2(np.asarray(mult)) - np.mean(np.log2(np.asarray(mult)))
    up = np.where((x[:-1] < 0) & (x[1:] >= 0))[0]
    return 1.0 / (np.diff(up) * step)


class TestVibrato(unittest.TestCase):
    base = {'hz': 5.5, 'cents': 20.0, 'delay_s': 0.0, 'ease_s': 0.01}

    def curve(self, vib, seed=1, sec=8.0):
        rng = np.random.default_rng(seed)
        return np.array([m for _t, m in excite.vibrato_curve(vib, sec, SR, rng=rng)])

    def test_plain_vibrato_is_unchanged(self):
        old = np.array([m for _t, m in excite.vibrato_curve(self.base, 8.0, SR)])
        new = self.curve(self.base)
        self.assertTrue(np.allclose(old, new))
        r = inst_rate(new)
        self.assertLess(np.std(r), 0.3)                                  # a fixed rate, as before

    def test_rate_and_depth_wander_around_the_declared_values(self):
        vib = dict(self.base, rate_jitter=0.12, depth_jitter=0.3, jitter_s=0.6)
        m = self.curve(vib)
        r = inst_rate(m)
        self.assertGreater(np.std(r), 0.25)
        self.assertAlmostEqual(float(np.median(r)), 5.5, delta=0.5)
        cents = 1200 * np.log2(m)
        peaks = [np.max(np.abs(cents[i:i + 30])) for i in range(0, len(cents) - 30, 30)]
        self.assertGreater(np.std(peaks) / np.mean(peaks), 0.08)           # the depth changes from cycle to cycle

    def test_deterministic_per_seed(self):
        vib = dict(self.base, rate_jitter=0.12, depth_jitter=0.3)
        self.assertTrue(np.allclose(self.curve(vib, 3), self.curve(vib, 3)))
        self.assertFalse(np.allclose(self.curve(vib, 3), self.curve(vib, 4)))

    def test_amplitude_follows_the_vibrato(self):
        vib = dict(self.base, am_db=3.0)
        g = excite.vibrato_gain(vib, 4.0, SR, rng=np.random.default_rng(1))
        db = 20 * np.log10(g[SR // 2:])
        self.assertAlmostEqual(float(db.max() - db.min()), 6.0, delta=0.6)
        spec = np.abs(np.fft.rfft(db - db.mean()))
        f = np.fft.rfftfreq(len(db), 1.0 / SR)
        self.assertAlmostEqual(float(f[np.argmax(spec)]), 5.5, delta=0.3)

    def test_schema_accepts_new_keys_with_ranges(self):
        voice = {'name': 'v', 'excite': {'kind': 'periodic', 'f0': 'note'}, 'events': {'kind': 'continuous'},
                 'resonators': [{'kind': 'none'}], 'vibrato': dict(self.base, rate_jitter=0.1, depth_jitter=0.3,
                                                                  jitter_s=0.5, am_db=2.0)}
        self.assertEqual(schema.voice_problems(voice, [40, 90], 'v'), [])
        bad = dict(voice, vibrato=dict(self.base, rate_jitter=0.9))
        self.assertTrue(any('rate_jitter' in p for p in schema.voice_problems(bad, [40, 90], 'v')))


class TestBody(unittest.TestCase):
    def body(self, **kw):
        rs = {'kind': 'body', 'modes_per_khz': 40.0, 'band': [200.0, 6000.0], 'q': 30.0, 'tilt_db_per_oct': -3.0,
              'seed': 5, 'mix': 1.0}
        rs.update(kw)
        return rs

    def ir(self, **kw):
        x = np.zeros(SR // 2)
        x[0] = 1.0
        return sound_model.resonate(x, self.body(**kw), SR, np.random.default_rng(0))

    def test_dense_resonances(self):
        y = self.ir()
        spec = 20 * np.log10(np.abs(np.fft.rfft(y, n=1 << 16)) + 1e-12)
        f = np.fft.rfftfreq(1 << 16, 1.0 / SR)
        band = spec[(f > 300) & (f < 4000)]
        peaks = np.sum((band[1:-1] > band[:-2]) & (band[1:-1] > band[2:]) & (band[1:-1] > np.median(band) + 3))
        # 148 modes fall in 300-4000 Hz; at Q 30 neighbours overlap above ~1.5 kHz (as in a real body), so fewer resolve
        self.assertGreater(peaks, 20)
        x = np.zeros(SR // 2)
        x[0] = 1.0
        fm = sound_model.resonate(x, {'kind': 'formant', 'formants': [[290, 300, 1.0], [900, 2500, 0.55], [3000, 2200, 0.95]]},
                                  SR, np.random.default_rng(0))
        s2 = 20 * np.log10(np.abs(np.fft.rfft(fm, n=1 << 16)) + 1e-12)[(f > 300) & (f < 4000)]
        p2 = np.sum((s2[1:-1] > s2[:-2]) & (s2[1:-1] > s2[2:]) & (s2[1:-1] > np.median(s2) + 3))
        self.assertLessEqual(p2, 3)                                       # the stage it replaces: three humps at most

    def test_deterministic_and_seeded(self):
        self.assertTrue(np.allclose(self.ir(), self.ir()))
        self.assertFalse(np.allclose(self.ir(), self.ir(seed=6)))

    def test_mix_zero_is_identity_and_level_is_kept(self):
        rng = np.random.default_rng(1)
        x = rng.standard_normal(SR)
        self.assertTrue(np.allclose(sound_model.resonate(x, self.body(mix=0.0), SR, rng), x))
        y = sound_model.resonate(x, self.body(), SR, rng)
        self.assertLess(abs(20 * np.log10(np.std(y) / np.std(x))), 3.0)

    def test_measured_body_needs_provenance(self):
        d = tempfile.mkdtemp()
        import soundfile as sf
        p = os.path.join(d, 'body.wav')
        sf.write(p, np.r_[1.0, np.zeros(999)] * 0.5, SR)
        y = sound_model.resonate(np.r_[1.0, np.zeros(2000)], {'kind': 'body', 'file': p, 'source': 'test', 'licence': 'CC0', 'mix': 1.0},
                                 SR, np.random.default_rng(0))
        self.assertGreater(float(np.abs(y).max()), 0.0)
        with self.assertRaises(ValueError):
            sound_model.resonate(np.zeros(10), {'kind': 'body', 'file': p, 'mix': 1.0}, SR, np.random.default_rng(0))

    def test_schema_knows_the_body_stage(self):
        voice = {'name': 'v', 'excite': {'kind': 'periodic', 'f0': 'note'}, 'events': {'kind': 'continuous'},
                 'resonators': [self.body()]}
        self.assertEqual(schema.voice_problems(voice, [40, 90], 'v'), [])
        bad = {'name': 'v', 'excite': {'kind': 'periodic', 'f0': 'note'}, 'events': {'kind': 'continuous'},
               'resonators': [self.body(wobble=1)]}
        self.assertTrue(schema.voice_problems(bad, [40, 90], 'v'))


def recording(f0, sec, tilt_db, formant_hz=1500.0, noise_db=-50.0, seed=0, sr=SR):
    """A synthetic 'recorded' note: partials under a formant envelope, a spectral tilt that is the dynamic, an attack,
    a sustain and a little breath noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(sec * sr)) / sr
    y = np.zeros(len(t))
    for h in range(1, 40):
        f = f0 * h
        if f > sr / 2 - 1000:
            break
        db = tilt_db * np.log2(h) + 12.0 * np.exp(-0.5 * ((f - formant_hz) / 250.0) ** 2)
        y += 10 ** (db / 20.0) * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
    env = np.minimum(t / 0.08, 1.0) * np.where(t > sec - 0.2, np.maximum((sec - t) / 0.2, 0.0), 1.0)
    y = y / np.abs(y).max() * 0.3 * env
    y += rng.standard_normal(len(t)) * 10 ** (noise_db / 20.0) * env
    return y


def partial_db(y, f0, n=12, sr=SR):
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y)), n=1 << 18))
    f = np.fft.rfftfreq(1 << 18, 1.0 / sr)
    out = []
    for h in range(1, n + 1):
        m = (f > f0 * h * 0.97) & (f < f0 * h * 1.03)
        out.append(20 * np.log10(spec[m].max() + 1e-12))
    return np.array(out)


class TestSpectralModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f0 = 220.0
        cls.soft = sm.analyse(recording(cls.f0, 2.0, -12.0), SR, cls.f0)
        cls.loud = sm.analyse(recording(cls.f0, 2.0, -4.0), SR, cls.f0)
        cls.model = {'engine': sm.ENGINE, 'name': 'test_spectral', 'range': [40, 90], 'sustain': True, 'sources': ['test'],
                     'analyses': [dict(cls.soft, midi=57, vel=40), dict(cls.loud, midi=57, vel=110)]}

    def test_analysis_finds_the_partials(self):
        self.assertAlmostEqual(self.soft['f0'], self.f0, delta=0.5)
        self.assertGreaterEqual(len(self.soft['ratios']), 20)
        self.assertTrue(np.allclose(self.soft['ratios'][:10], 1.0, atol=0.005))

    def test_resynthesis_matches_the_recording(self):
        rec = recording(self.f0, 2.0, -12.0)
        y = sm.render_note(self.model, 57, 1.6, 40, SR, seed=1)
        a = partial_db(rec[int(0.4 * SR):int(1.4 * SR)], self.f0)
        b = partial_db(y[int(0.4 * SR):int(1.4 * SR), 0], self.f0)
        self.assertLess(float(np.mean(np.abs((a - a[0]) - (b - b[0])))), 1.5)   # the same spectral shape within 1.5 dB

    def test_velocity_interpolates_between_dynamics(self):
        def tilt(v):
            y = sm.render_note(self.model, 57, 1.2, v, SR, seed=1)[int(0.4 * SR):int(1.0 * SR), 0]
            d = partial_db(y, self.f0)
            return float(d[7] - d[0])
        t_soft, t_mid, t_loud = tilt(40), tilt(75), tilt(110)
        self.assertLess(t_soft, t_mid)
        self.assertLess(t_mid, t_loud)

    def test_transposition_keeps_the_body_formant(self):
        up = 57 + 5
        f0u = 440 * 2 ** ((up - 69) / 12)
        y = sm.render_note(self.model, up, 1.2, 110, SR, seed=1)[int(0.4 * SR):int(1.0 * SR), 0]
        d = partial_db(y, f0u, n=12)
        hmax = int(np.argmax(d - (-4.0) * np.log2(np.arange(1, 13)))) + 1
        self.assertLess(abs(hmax * f0u - 1500.0), 0.6 * f0u)                    # the formant stays near 1.5 kHz

    def test_vibrato_moves_partials_through_the_envelope(self):
        m = dict(self.model, vibrato={'hz': 5.5, 'cents': 60.0, 'delay_s': 0.0, 'ease_s': 0.01})
        y = sm.render_note(m, 57, 2.0, 110, SR, seed=1)[:, 0]
        from scipy.signal import butter, sosfiltfilt, hilbert
        h = 8                                                               # 1760 Hz: on the slope of the 1.5 kHz formant
        sos = butter(4, [self.f0 * h * 0.95, self.f0 * h * 1.05], 'band', fs=SR, output='sos')
        env = np.abs(hilbert(sosfiltfilt(sos, y)))[int(0.5 * SR):int(1.8 * SR)]
        db = 20 * np.log10(env + 1e-9)
        self.assertGreater(float(np.percentile(db, 95) - np.percentile(db, 5)), 1.0)   # spectral vibrato, not only pitch

    def test_held_note_longer_than_the_analysis(self):
        y = sm.render_note(self.model, 57, 5.0, 75, SR, seed=1)[:, 0]
        seg = y[int(0.5 * SR):int(4.8 * SR)]
        rms = np.array([np.sqrt(np.mean(seg[i:i + 4410] ** 2)) for i in range(0, len(seg) - 4410, 4410)])
        self.assertGreater(rms.min(), 0.5 * rms.max())

    def test_json_roundtrip_and_engine_dispatch(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'a.json')
        sm.save(self.soft, p)
        back = sm.load(p)
        self.assertAlmostEqual(back['f0'], self.soft['f0'], places=3)
        self.assertEqual(np.array(back['amp_db']).shape, np.array(self.soft['amp_db']).shape)
        self.assertIn(sm.ENGINE, schema.ENGINES)
        self.assertEqual(schema.problems(self.model), [])
        y = ie_render.render_note(self.model, 57, 0.8, 90, SR)
        self.assertEqual(y.shape[1], 2)
        self.assertGreater(float(np.abs(y).max()), 0.01)


if __name__ == '__main__':
    unittest.main()
