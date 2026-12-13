"""Step 6 of the immersive plan: the pre-impact dip, device dynamics profiles and realism.hit_contrast."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import loudness                         # noqa: E402
import mix_schema                       # noqa: E402
import plan                             # noqa: E402
import realism_cinema as rc             # noqa: E402
import realism_report as rr             # noqa: E402
import render_targets                   # noqa: E402
from mix_engine import device_dynamics, impact   # noqa: E402

SR = 44100


def _noise(seconds, db, seed=0):
    return (10.0 ** (db / 20.0) * np.random.default_rng(seed).standard_normal((int(seconds * SR), 2))).astype(np.float32)


def _score(hits, tracks=()):
    return {'plan': {'hits': hits}, 'tracks': list(tracks)}


class HitTimes(unittest.TestCase):
    def test_only_the_named_types_sorted(self):
        s = _score([dict(type='impact', t=3.0), dict(type='silence', t=1.0), dict(type='impact', t=1.5), dict(type='impact')])
        self.assertEqual(plan.hit_times(s), [1.5, 3.0])
        self.assertEqual(plan.hit_times(s, ('silence',)), [1.0])
        self.assertEqual(plan.hit_times({}), [])


class Dip(unittest.TestCase):
    cfg = dict(dip_db=4.0, lead_ms=250.0, fall_ms=40.0, rise_ms=30.0)

    def test_the_curve_dips_only_before_the_hit(self):
        g = impact.dip_curve(3 * SR, SR, [2.0], self.cfg)
        db = 20 * np.log10(g)
        self.assertAlmostEqual(float(db[int(1.0 * SR)]), 0.0, places=6)            # well before
        self.assertAlmostEqual(float(db[int(1.9 * SR)]), -4.0, places=4)           # inside the lead
        self.assertAlmostEqual(float(db[int(2.05 * SR)]), 0.0, places=6)           # after the rise
        self.assertLess(float(db[int(2.0 * SR)]), -3.9)                             # the hit lands into the returning bed
        self.assertAlmostEqual(float(db[int(1.74 * SR)]), 0.0, places=1)           # the fall starts lead_ms before

    def test_no_hits_or_no_depth_is_unity(self):
        self.assertTrue(np.all(impact.dip_curve(SR, SR, [], self.cfg) == 1.0))
        self.assertTrue(np.all(impact.dip_curve(SR, SR, [0.5], dict(self.cfg, dip_db=0.0)) == 1.0))

    def test_the_hit_track_is_left_alone_and_off_means_untouched(self):
        score = _score([dict(type='impact', t=1.0)])
        specs = {'hit': dict(role='drum'), 'bed': dict(role='pad')}
        base = {'hit': _noise(2, -20, 1), 'bed': _noise(2, -20, 2)}
        off = {k: v.copy() for k, v in base.items()}
        self.assertEqual(impact.apply_dip(score, off, specs, mix_schema.with_defaults({}), SR), [])
        for k in base:
            np.testing.assert_array_equal(off[k], base[k])
        on = {k: v.copy() for k, v in base.items()}
        mx = mix_schema.with_defaults({'impact': {'enabled': True}})
        self.assertEqual(impact.apply_dip(score, on, specs, mx, SR), [1.0])
        np.testing.assert_array_equal(on['hit'], base['hit'])
        i = int(0.9 * SR)
        self.assertAlmostEqual(float(on['bed'][i, 0] / base['bed'][i, 0]), 10 ** (-4 / 20), places=5)

    def test_the_section_is_valid_and_off_by_default(self):
        self.assertFalse(mix_schema.DEFAULTS['impact']['enabled'])
        self.assertEqual([p for p in mix_schema.validate({'impact': {'dip_db': 20.0}}) if 'impact' in p] != [], True)


class HitContrast(unittest.TestCase):
    def _master(self, dip):
        bed = _noise(6, -26, 3)
        hit = np.zeros_like(bed)
        times = [2.0, 4.0]
        for t in times:
            i = int(t * SR)
            hit[i:i + int(0.3 * SR)] = _noise(0.3, -24, int(t))
        if dip:
            bed = bed * impact.dip_curve(len(bed), SR, times, dict(dip_db=6.0, lead_ms=400.0))[:, None]
        return bed + hit, _score([dict(type='impact', t=t) for t in times])

    def test_the_dip_widens_the_contrast(self):
        plain, score = self._master(False)
        dipped, _ = self._master(True)
        a, b = rc.hit_contrast(plain, SR, score), rc.hit_contrast(dipped, SR, score)
        self.assertEqual(a['hits'], 2)
        self.assertGreater(b['value'], a['value'] + 3.0)
        self.assertEqual(b['verdict'], 'PASS')

    def test_no_planned_hit_is_not_measured(self):
        self.assertEqual(rc.hit_contrast(_noise(3, -20), SR, {})['verdict'], 'N/A')

    def test_the_report_carries_it(self):
        m, score = self._master(True)
        r = rr.analyse(m, SR, stems={}, score=score)
        self.assertIn('19_hit_contrast', r)
        self.assertIn('realism.hit_contrast', [n for _, n, _ in rr.rows_from(r)])


class DeviceProfiles(unittest.TestCase):
    @staticmethod
    def programme():
        rng = np.random.default_rng(7)
        levels = [-30, -24, -18, -14, -26, -12, -28, -20, -16]
        return np.concatenate([(10 ** (db / 20) * 0.3 * rng.standard_normal((8 * SR, 2))).astype(np.float32) for db in levels])

    def test_each_profile_lands_in_its_range_at_the_same_loudness(self):
        x = self.programme()
        lra_in = loudness.Blocks(x, SR).lra()
        self.assertGreater(lra_in, 12.0)
        for name in ('stereo_mobile', 'stereo_night'):
            cfg = render_targets.get(name)['dynamics']
            y, rep = device_dynamics.render(x, SR, cfg)
            self.assertLessEqual(loudness.Blocks(y, SR).lra(), cfg['lra_max_lu'] + 0.05, name)
            self.assertAlmostEqual(loudness.integrated(y, SR), loudness.integrated(x, SR), delta=0.1)
            self.assertEqual(rep['profile'], cfg['profile'])

    def test_a_programme_already_in_range_is_untouched(self):
        x = _noise(20, -20, 4)
        y, rep = device_dynamics.render(x, SR, dict(lra_max_lu=9.0))
        np.testing.assert_allclose(y, x, atol=1e-6)
        self.assertEqual(rep['ratio'], 1.0)

    def test_silence_is_never_lifted(self):
        x = self.programme()
        x[20 * SR:28 * SR] = 0.0
        y, _ = device_dynamics.render(x, SR, dict(lra_max_lu=6.0, max_boost_db=12.0))
        self.assertEqual(float(np.abs(y[21 * SR:27 * SR]).max()), 0.0)

    def test_virtual_bass_adds_harmonics_of_the_low_band_only(self):
        t = np.arange(2 * SR) / SR
        low = np.stack([0.2 * np.sin(2 * np.pi * 60 * t)] * 2, 1).astype(np.float32)
        y = device_dynamics.virtual_bass(low, SR, dict(cutoff_hz=150.0))
        spec = np.abs(np.fft.rfft(y[:, 0] - low[:, 0]))
        hz = np.fft.rfftfreq(len(y), 1 / SR)
        at = lambda f: float(spec[np.argmin(np.abs(hz - f))])
        self.assertGreater(at(240.0), 10 * at(210.0))                 # a half-wave rectifier adds the even harmonics of 60 Hz
        np.testing.assert_allclose(y[:, 0], y[:, 1])
        mid = np.stack([0.2 * np.sin(2 * np.pi * 1000 * t)] * 2, 1).astype(np.float32)
        out = device_dynamics.virtual_bass(mid, SR, dict(cutoff_hz=150.0))
        body = slice(SR // 2, 3 * SR // 2)                            # past the filters' start-up
        self.assertLess(float(np.abs(out - mid)[body].max()), 1e-3)

    def test_the_presets_name_their_profiles(self):
        self.assertEqual(render_targets.get('stereo_mobile')['dynamics']['profile'], 'mobile')
        self.assertEqual(render_targets.get('stereo_night')['dynamics']['profile'], 'night')
        self.assertNotIn('dynamics', render_targets.get('stereo'))


if __name__ == '__main__':
    unittest.main()


class ThroughTheMixer(unittest.TestCase):
    def test_the_bed_steps_back_before_a_planned_hit(self):
        import mix_context
        import mixer
        bed = _noise(4.0, -20, 11)
        hit = np.zeros_like(bed)
        hit[int(2.0 * SR):int(2.0 * SR) + int(0.3 * SR)] = _noise(0.3, -14, 12)
        score = {'bpm': 90, 'room': 'none', 'space': 'none', 'output_targets': ['stereo'], 'master': {},
                 'plan': {'hits': [dict(type='impact', t=2.0)]},
                 'tracks': [dict(name='hit', role='drum', instrument='timpani', chain='none', notes=[{'t': 0, 'd': 8, 'p': 60}]),
                            dict(name='bed', role='pad', instrument='strings', chain='none', notes=[{'t': 0, 'd': 8, 'p': 60}])]}
        stems = {'hit': hit, 'bed': bed}
        ctx = lambda mx: mix_context.MixContext(mix_schema.with_defaults(mx), {}, name='test')
        off = mixer.mix_stems(score, stems, SR, ctx=ctx({}))
        on = mixer.mix_stems(score, stems, SR, ctx=ctx({'impact': {'enabled': True}}))
        a, b = rc.hit_contrast(off, SR, score)['value'], rc.hit_contrast(on, SR, score)['value']
        self.assertGreater(b, a + 1.0)
        i = int(1.9 * SR)
        self.assertAlmostEqual(float(20 * np.log10(np.std(on[i:i + 2000]) / np.std(off[i:i + 2000]))), -4.0, places=2)
        early = slice(int(0.5 * SR), int(1.5 * SR))
        np.testing.assert_allclose(on[early], off[early], atol=1e-6)
