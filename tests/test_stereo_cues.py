"""Stereo cues: the height band and object size on the plain pan route, and crosstalk cancellation for a speaker pair."""
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import mix_schema  # noqa: E402
from mix_engine import stereo_cues as sc  # noqa: E402

SR = 48000
XTC = {'speaker_deg': 30.0, 'head_radius_m': 0.0875, 'far_gain': 0.85, 'shadow_hz': 1500.0,
       'max_gain_db': 9.0, 'low_hz': 200.0, 'high_hz': 6000.0}


def _noise(seconds=2.0, seed=0, ch=2):
    return (np.random.default_rng(seed).standard_normal((int(seconds * SR), ch)) * 0.1).astype(np.float32)


def _band_db(x, lo, hi):
    f, p = signal.welch(np.asarray(x, np.float64), SR, nperseg=4096, axis=0)
    sel = (f >= lo) & (f <= hi)
    return 10.0 * np.log10(np.sum(p[sel]))


def _ears(feeds, cfg):
    """What the two ears get from two speakers under the same head model the filters invert."""
    n = len(feeds)
    F = np.fft.rfft(feeds, 2 * n, axis=0)
    far = sc.head_paths(np.fft.rfftfreq(2 * n, 1.0 / SR), cfg)
    left = F[:, 0] + far * F[:, 1]
    right = F[:, 1] + far * F[:, 0]
    return np.fft.irfft(np.stack([left, right], axis=1), 2 * n, axis=0)[:n]


class HeightCue(unittest.TestCase):
    def test_level_and_above_only(self):
        x = _noise()
        np.testing.assert_array_equal(sc.height_cue(x, 0.0, SR, {}), x)
        np.testing.assert_array_equal(sc.height_cue(x, -20.0, SR, {}), x)
        up = sc.height_cue(x, 90.0, SR, {'height_db': 3.0})
        self.assertAlmostEqual(_band_db(up[:, 0], 7000, 8000) - _band_db(x[:, 0], 7000, 8000), 3.0, delta=0.5)
        self.assertLess(abs(_band_db(up[:, 0], 200, 2000) - _band_db(x[:, 0], 200, 2000)), 0.2)
        half = sc.height_cue(x, 30.0, SR, {'height_db': 3.0})            # sin(30) = 0.5
        self.assertAlmostEqual(_band_db(half[:, 0], 7300, 7700) - _band_db(x[:, 0], 7300, 7700), 1.5, delta=0.3)

    def test_object_size(self):
        self.assertEqual(sc.object_size(None), (0.0, 0.0))
        self.assertEqual(sc.object_size({'width_deg': 90, 'diffuse': 0.4}), (0.5, 0.4))
        self.assertEqual(sc.object_size({'width_deg': 360}), (1.0, 0.0))

    def test_defaults_are_off_and_valid(self):
        cues = mix_schema.section({}, 'stereo_cues')
        self.assertFalse(cues['enabled'])
        self.assertEqual(mix_schema.validate({'stereo_cues': {'enabled': True, 'height_db': 4.0}}), [])
        self.assertTrue(mix_schema.validate({'stereo_cues': {'nope': 1}}))


class Placement(unittest.TestCase):
    def _place(self, mx, spatial):
        from mix_engine import placement
        x = _noise(1.0, 3)
        return placement._place('t', x.copy(), {'name': 't', 'spatial': spatial}, mx, SR)

    def test_off_changes_nothing_and_on_lifts_height(self):
        sp = {'azimuth': 20.0, 'elevation': 40.0, 'distance': 1.0, 'binaural': False}
        plain = self._place({}, dict(sp))
        off = self._place({'stereo_cues': {'enabled': False}}, dict(sp))
        np.testing.assert_array_equal(plain, off)
        on = self._place({'stereo_cues': {'enabled': True}}, dict(sp))
        self.assertGreater(_band_db(on.sum(axis=1), 7000, 8000) - _band_db(plain.sum(axis=1), 7000, 8000), 1.0)


class Crosstalk(unittest.TestCase):
    def test_far_ear_is_cancelled_in_band(self):
        x = _noise(3.0, 5)
        x[:, 1] = 0.0                                    # a sound meant for the left ear only
        plain, cancelled = _ears(x, XTC), _ears(sc.xtc(x, SR, XTC), XTC)
        leak_plain = _band_db(plain[:, 1], 500, 4000) - _band_db(plain[:, 0], 500, 4000)
        leak_xtc = _band_db(cancelled[:, 1], 500, 4000) - _band_db(cancelled[:, 0], 500, 4000)
        self.assertLess(leak_xtc, leak_plain - 10.0)

    def test_outside_the_band_is_left_alone_and_gain_is_bounded(self):
        x = _noise(3.0, 6)
        y = sc.xtc(x, SR, XTC)
        self.assertLess(abs(_band_db(y[:, 0], 12000, 16000) - _band_db(x[:, 0], 12000, 16000)), 0.5)
        hs, hd, _ = sc.xtc_filters(SR, XTC)
        for h in (hs, hd):
            self.assertLess(20 * np.log10(np.max(np.abs(np.fft.rfft(h)))), XTC['max_gain_db'] + 0.5)

    def test_a_centred_mono_source_keeps_its_place(self):
        x = _noise(2.0, 7, ch=1).repeat(2, axis=1)
        y = sc.xtc(x, SR, XTC)
        np.testing.assert_allclose(y[:, 0], y[:, 1], atol=1e-6)


if __name__ == '__main__':
    unittest.main()
