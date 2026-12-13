"""The ambisonic renderer acting on `spatial.object`: extent, divergence and the diffuse share.

A sound without the block (or with only keys the renderer does not use) renders exactly as before; a wide, split
or diffuse sound keeps the power of the point it replaces."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from spatial_engine import hoa  # noqa: E402
from spatial_engine import objects as O  # noqa: E402
from spatial_hrtf import binaural as H  # noqa: E402

SR = 48000
ORDER = 5


def _field(obj, azimuth=30.0, trajectory=None, seconds=1.0):
    """The ambisonic field of one noise source rendered alone (no room), through the renderer's own source path."""
    bus = hoa.HoaBus(SR, ORDER, 'ambix')
    n = int(seconds * SR)
    x = (np.random.default_rng(0).standard_normal((n, 1)) * 0.1).astype(np.float32)
    sp = {'azimuth': azimuth, 'elevation': 0.0, 'distance': 1.0}
    if obj is not None:
        sp['object'] = obj
    if trajectory is not None:
        sp['trajectory'] = trajectory
    field = np.zeros((n, (ORDER + 1) ** 2), np.float32)
    bus._source(field, np.zeros((n, 2), np.float32), {}, 'src', x, {'name': 'src', 'spatial': sp}, [])
    return field.astype(np.float64)


def _energy(f):
    return float((f ** 2).sum())


class ObjectGains(unittest.TestCase):
    def test_no_size_is_the_point(self):
        for meta in ({}, {'importance': 9}, {'depth': 0.5}):
            np.testing.assert_array_equal(O.object_gains(H.gains, ORDER, 20.0, 10.0, meta), H.gains(ORDER, 20.0, 10.0))

    def test_extent_keeps_a_points_power(self):
        point = np.linalg.norm(H.gains(ORDER, 20.0, 10.0))
        for meta in ({'width_deg': 30}, {'width_deg': 120, 'height_deg': 40}, {'width_deg': 360, 'height_deg': 180},
                     {'divergence': 0.5, 'divergence_range_deg': 60}):
            g = O.object_gains(H.gains, ORDER, 20.0, 10.0, meta)
            self.assertAlmostEqual(float(np.linalg.norm(g)), float(point), places=5, msg=str(meta))

    def test_wider_means_less_direction(self):
        share = []
        for w in (0, 60, 180, 360):
            g = O.object_gains(H.gains, ORDER, 0.0, 0.0, {'width_deg': w} if w else {})[0]
            share.append(g[0] ** 2 / float(g @ g))
        self.assertEqual(share, sorted(share))
        ring = [O.object_gains(H.gains, ORDER, az, 0.0, {'width_deg': 360})[0] for az in (0.0, 90.0, -137.0)]
        for g in ring[1:]:                               # a full ring has no azimuth left: the same field from anywhere
            np.testing.assert_allclose(g, ring[0], atol=1e-6)

    def test_divergence_is_symmetric(self):
        g = O.object_gains(H.gains, ORDER, 0.0, 0.0, {'divergence': 1.0, 'divergence_range_deg': 90})[0]
        mirror = O.object_gains(H.gains, ORDER, 0.0, 0.0, {})[0]
        left_right = H.gains(1, 90.0, 0.0)[0] - H.gains(1, -90.0, 0.0)[0]   # the harmonic that tells left from right
        k = int(np.argmax(np.abs(left_right)))
        self.assertAlmostEqual(float(g[k]), 0.0, places=6)
        self.assertFalse(np.allclose(g, mirror))

    def test_moving_source_gains_keep_their_shape(self):
        az = np.linspace(-60, 60, 7)
        g = O.object_gains(H.gains, ORDER, az, np.zeros(7), {'width_deg': 40})
        self.assertEqual(g.shape, (7, (ORDER + 1) ** 2))


class DiffuseFeed(unittest.TestCase):
    def test_power_and_decorrelation(self):
        x = np.random.default_rng(1).standard_normal(SR * 3)
        f = O.diffuse_feed(x, SR).astype(np.float64)
        self.assertEqual(f.shape, (len(x), len(O.DIFFUSE_DIRECTIONS)))
        self.assertAlmostEqual(_energy(f) / _energy(x), 1.0, delta=0.02)
        c = np.abs(np.corrcoef(f.T) - np.eye(f.shape[1]))
        self.assertLess(float(c.sum() / (c.size - f.shape[1])), 0.5)


class Render(unittest.TestCase):
    def test_without_the_block_the_field_is_unchanged(self):
        np.testing.assert_array_equal(_field(None), _field({'importance': 7, 'depth': 0.3}))

    def test_wide_sound_keeps_its_level(self):
        point, wide = _field(None), _field({'width_deg': 120, 'height_deg': 40})
        self.assertAlmostEqual(_energy(wide) / _energy(point), 1.0, places=4)
        self.assertGreater(_energy(wide[:, :1]) / _energy(wide), _energy(point[:, :1]) / _energy(point))

    def test_diffuse_share_moves_power_off_the_direction(self):
        point, half, full = _field(None), _field({'diffuse': 0.5}), _field({'diffuse': 1.0})
        for f in (half, full):                           # within 1 dB: the copies are not fully uncorrelated
            self.assertLess(abs(10 * np.log10(_energy(f) / _energy(point))), 1.0)
        on_axis = H.gains(ORDER, 30.0, 0.0)[0]
        def aim(f):
            return float(np.mean((f @ on_axis) ** 2) / np.mean((point @ on_axis) ** 2))
        self.assertGreater(aim(point), aim(half))
        self.assertGreater(aim(half), aim(full))

    def test_moving_source_with_extent_renders(self):
        traj = {'type': 'line', 'from': {'azimuth': -60}, 'to': {'azimuth': 60}}
        f = _field({'width_deg': 60, 'diffuse': 0.2}, trajectory=traj)
        self.assertTrue(np.isfinite(f).all())
        self.assertGreater(_energy(f), 0.0)


if __name__ == '__main__':
    unittest.main()
