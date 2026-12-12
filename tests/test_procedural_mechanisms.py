"""The procedural kernels (Rust and numpy agree), the new physical mechanisms (their laws are audible in the numbers),
moving sources, control curves and the shipped presets that use them."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

from phys_core import controls, kernels, mechanisms, motion, scene  # noqa: E402

SR = 44100


def _peak_hz(x, sr=SR, lo=20.0, hi=None):
    X = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    m = (f >= lo) & (f <= (hi or sr / 2))
    return float(f[m][np.argmax(X[m])])


def _numpy_only(fn, *a, **k):
    saved = kernels._rs
    kernels._rs = None
    try:
        return fn(*a, **k)
    finally:
        kernels._rs = saved


@unittest.skipIf(kernels.backend() != 'rust', 'musicgen_dsp_rs is not built')
class KernelParity(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(5)

    def test_sos_cascade_matches_sosfilt(self):
        from scipy import signal
        x = self.rng.standard_normal(20000)
        x[5000:15000] = 0.0                                    # a silent stretch: where subnormals used to appear
        sos = [signal.butter(4, 0.2, output='sos'), signal.butter(2, [0.1, 0.3], btype='band', output='sos')]
        a = kernels.sos_cascade(x, sos)
        b = _numpy_only(kernels.sos_cascade, x, sos)
        self.assertLess(np.abs(a - b).max(), 1e-12)

    def test_schroeder_and_fdn_match_the_block_reference(self):
        x = self.rng.standard_normal((8000, 2))
        np.testing.assert_allclose(kernels.schroeder_ap(x, 207, 0.6), _numpy_only(kernels.schroeder_ap, x, 207, 0.6),
                                   atol=1e-12)
        import texture
        d = texture._delays(1.0, SR)
        g = [10.0 ** (-3.0 * m / (2.0 * SR)) for m in d]
        p = [0.3] * 8
        bi = np.ones((8, 2)) * 0.5
        co = np.ones((8, 2)) / np.sqrt(8)
        H = texture._hadamard8()
        np.testing.assert_allclose(kernels.fdn8(x, d, g, p, bi, co, H), _numpy_only(kernels.fdn8, x, d, g, p, bi, co, H),
                                   atol=1e-10)

    def test_event_banks_match_numpy(self):
        n = 30000
        start = np.array([10, 4000, 12000, 29990])
        amp = np.array([1.0, 0.5, 0.25, 1.0])
        tau = np.array([0.001, 0.0005, 0.002, 0.001])
        length = np.array([2000, 3000, 1500, 500])
        rows = [np.array([[800.0, 40.0, 1.0], [2100.0, 90.0, 0.4]])] * 4
        np.testing.assert_allclose(kernels.modal_events(n, SR, start, amp, tau, length, rows),
                                   _numpy_only(kernels.modal_events, n, SR, start, amp, tau, length, rows), atol=1e-12)
        f0 = np.array([3000.0, 800.0, 12000.0, 500.0])
        d = np.array([300.0, 80.0, 900.0, 50.0])
        rise = np.full(4, 0.1)
        np.testing.assert_allclose(kernels.bubble_events(n, SR, start, amp, f0, d, rise, length),
                                   _numpy_only(kernels.bubble_events, n, SR, start, amp, f0, d, rise, length), atol=1e-12)

    def test_tv_resonator_matches_numpy(self):
        x = self.rng.standard_normal(3000)
        f = np.linspace(300, 3000, 3000)
        np.testing.assert_allclose(kernels.tv_resonator(x, f, f * 0.05, SR),
                                   _numpy_only(kernels.tv_resonator, x, f, f * 0.05, SR), atol=1e-12)


class Laws(unittest.TestCase):
    def test_minnaert_pitch_of_a_one_millimetre_bubble(self):
        f0, d = mechanisms.bubble_law(1e-3)
        self.assertAlmostEqual(float(f0), 3260.0, delta=60.0)     # f ~ 3.26 / r in water at 1 atm
        self.assertGreater(float(d), 100.0)

    def test_a_bubble_cloud_sits_at_its_minnaert_pitch(self):
        sc = {'seconds': 2.0, 'calibration': {'normalize': 'peak'},
              'timeline': [{'interaction': 'bubbles', 'rate_hz': 200, 'radius_mm': {'median': 2.0, 'sigma': 0.05}}]}
        x, _ = scene.render_scene(sc, SR, 1)
        self.assertAlmostEqual(_peak_hz(x, lo=300), 1630.0, delta=220.0)

    def test_aeolian_tone_follows_strouhal(self):
        sc = {'seconds': 2.0, 'calibration': {'normalize': 'peak'},
              'timeline': [{'interaction': 'aeolian', 'speed_m_s': 10.0, 'diameter_m': 0.004, 'strouhal': 0.2}]}
        x, _ = scene.render_scene(sc, SR, 1)
        self.assertAlmostEqual(_peak_hz(x, lo=100), 500.0, delta=60.0)      # St u / d

    def test_aeolian_is_louder_and_higher_when_faster(self):
        def render(u):
            sc = {'seconds': 1.0, 'timeline': [{'interaction': 'aeolian', 'speed_m_s': u, 'diameter_m': 0.004}]}
            return scene.render_scene(sc, SR, 1)[0]
        slow, fast = render(8.0), render(16.0)
        self.assertGreater(np.std(fast), 4.0 * np.std(slow))          # p ~ u^3: twice the speed, ~18 dB
        self.assertGreater(_peak_hz(fast, lo=100), 1.6 * _peak_hz(slow, lo=100))

    def test_engine_firing_frequency(self):
        sc = {'seconds': 3.0, 'calibration': {'normalize': 'peak'},
              'timeline': [{'interaction': 'engine', 'rpm': 1800, 'cylinders': 4, 'jitter': 0.0, 'uneven': 0.0,
                            'mech': 0.0, 'intake': 0.0}]}
        x, _ = scene.render_scene(sc, SR, 1)
        X = np.abs(np.fft.rfft(x))
        f = np.fft.rfftfreq(len(x), 1.0 / SR)
        line = X[np.abs(f - 60.0) < 1.0].max()                 # 1800 / 60 x 4 / 2: the firing order is a line
        floor = np.median(X[(f > 35) & (f < 55)])
        self.assertGreater(line, 20.0 * floor)

    def test_thunder_rumbles_for_its_channel_and_a_blast_is_short(self):
        sc = {'seconds': 14.0, 'calibration': {'normalize': 'peak'},
              'timeline': [{'interaction': 'thunder', 'distance_m': 2000.0, 'cloud_run_m': 4000.0}]}
        x, _ = scene.render_scene(sc, SR, 2)
        w = int(0.5 * SR)
        loud = [np.sqrt(np.mean(x[i:i + w] ** 2)) for i in range(0, len(x) - w, w)]
        self.assertGreaterEqual(sum(v > 0.03 * max(loud) for v in loud), 6)   # at least three seconds of rumble
        b, _ = scene.render_scene({'seconds': 4.0, 'calibration': {'normalize': 'peak'},
                                   'timeline': [{'interaction': 'blast', 'charge_kg': 1.0, 'distance_m': 100.0}]}, SR, 1)
        self.assertLess(int(np.argmax(np.abs(b))), int(0.05 * SR))

    def test_rain_rate_curve_makes_it_louder(self):
        sc = {'seconds': 6.0, 'timeline': [{'interaction': 'rain', 'rate_mm_h': {'curve': [[0, 1], [6, 40]]}}]}
        x, _ = scene.render_scene(sc, SR, 3)
        self.assertGreater(np.std(x[-SR:]), 2.0 * np.std(x[:SR]))


class MovingSource(unittest.TestCase):
    def test_pass_by_doppler_ratio(self):
        n = 8 * SR
        tone = np.sin(2 * np.pi * 1000.0 * np.arange(n) / SR)
        v, c = 30.0, 343.0
        y, az = motion.apply(tone, SR, {'pass_by': {'speed_m_s': v, 'closest_m': 3.0, 'at_s': 4.0}, 'air': False}, c=c)
        early = _peak_hz(y[int(0.5 * SR):int(2.0 * SR)], lo=500)
        late = _peak_hz(y[int(6.0 * SR):int(7.5 * SR)], lo=500)
        self.assertAlmostEqual(early / late, (c + v) / (c - v), delta=0.03)
        self.assertLess(az[SR], 0.0)
        self.assertGreater(az[7 * SR], 0.0)

    def test_scene_with_motion_renders_stereo_that_moves(self):
        sc = {'seconds': 6.0, 'motion': {'pass_by': {'speed_m_s': 20.0, 'closest_m': 5.0, 'at_s': 3.0}},
              'timeline': [{'interaction': 'engine', 'rpm': 2500}]}
        st, rep = scene.render_stereo(sc, SR, 1)
        self.assertEqual(st.shape[1], 2)
        first, last = st[SR // 2:SR], st[-SR:-SR // 2]
        self.assertGreater(np.std(first[:, 0]), np.std(first[:, 1]))
        self.assertGreater(np.std(last[:, 1]), np.std(last[:, 0]))


class Controls(unittest.TestCase):
    def test_curve_ou_and_validation(self):
        rng = np.random.default_rng(1)
        y = controls.series({'curve': [[0, 1], [1, 3]]}, SR, SR, rng)
        self.assertAlmostEqual(y[SR // 2], 2.0, places=3)
        z = controls.series({'ou': {'mean': 5, 'sigma': 1, 'tau_s': 0.5}}, 10 * SR, SR, rng)
        self.assertAlmostEqual(float(np.mean(z)), 5.0, delta=0.7)
        self.assertTrue(controls.problems({'curve': 3}, 'x'))
        bad = scene.problems({'seconds': 1, 'timeline': [{'interaction': 'fire', 'intensity': {'curve': 'up'}}]})
        self.assertTrue(any('intensity' in p for p in bad), bad)

    def test_level_db_curve_fades_any_interaction(self):
        sc = {'seconds': 2.0, 'timeline': [{'interaction': 'bubbles', 'rate_hz': 300,
                                            'level_db': {'curve': [[0, 0], [2, -40]]}}]}
        x, _ = scene.render_scene(sc, SR, 1)
        self.assertGreater(np.std(x[:SR // 4]), 10 * np.std(x[-SR // 4:]))

    def test_same_seed_same_sound(self):
        sc = {'seconds': 2.0, 'timeline': [{'interaction': 'fire', 'intensity': {'ou': {'mean': 1, 'sigma': 0.2, 'tau_s': 1}}}]}
        a, _ = scene.render_scene(sc, SR, 9)
        b, _ = scene.render_scene(sc, SR, 9)
        np.testing.assert_array_equal(a, b)


class ShippedPresets(unittest.TestCase):
    def test_new_presets_render(self):
        import presets
        from env_engine import render as envr
        from sfx_engine import oneshot
        for name in ('rain_tin_roof', 'campfire_night', 'bubbling_stream', 'wind_in_wires', 'thunderstorm_distant',
                     'methane_sea_titan'):
            cfg = presets.find_environment(name)
            self.assertTrue(envr.is_bed(cfg), name)
            x = envr.render_preset(name, 8.0, seed=1)
            self.assertEqual(x.shape, (8 * SR, 2))
            self.assertTrue(np.isfinite(x).all() and np.abs(x).max() > 1e-4, name)
        for name in ('sword_swing_aeolian', 'explosion_blast', 'thunder_strike', 'car_pass_doppler', 'engine_rev'):
            x, how, _ = oneshot.make(name, 3.0)
            self.assertEqual(how, 'scene')
            self.assertAlmostEqual(float(np.abs(x).max()), 0.9, places=3)

    def test_surreal_medium_moves_the_bubble_pitch(self):
        earth, _ = mechanisms.bubble_law(5e-3)
        titan, _ = mechanisms.bubble_law(5e-3, liquid_density=450.0, pressure_pa=146700.0)
        self.assertGreater(float(titan), float(earth))          # lighter liquid, higher pressure: a higher bubble


if __name__ == '__main__':
    unittest.main()
