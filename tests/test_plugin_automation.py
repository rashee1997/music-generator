"""Automatable MGP plugins (docs/PLUGINS.md): the four shipped automatable processors load and do what they say, an
`automate` block on a plugin moves its parameter per sample (not by slices), and a parameter the manifest does not mark
automatable is refused by the chain check and by the score's automation lanes."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import plugin_host  # noqa: E402

try:                                                  # the chain engine needs scipy; the plugins themselves do not
    import fx_engine  # noqa: E402
    from fx_engine import spec  # noqa: E402
except ImportError:
    fx_engine = spec = None
ENGINE = unittest.skipIf(fx_engine is None, 'fx_engine needs scipy')

SR = 48000


def tone(f, sec=1.0, amp=0.3):
    t = np.arange(int(sec * SR)) / SR
    s = (amp * np.sin(2 * np.pi * f * t)).astype(np.float32)
    return np.stack([s, s], 1)


def run(pid, x, **params):
    return plugin_host.get(pid).process(x, SR, params)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-12)


class AutomatablePlugins(unittest.TestCase):
    def test_manifests_load_and_mark_automatable(self):
        found = plugin_host.discover()
        for pid, moving in (('auto_filter', 'cutoff_hz'), ('auto_pan', 'center'), ('rhythm_gate', 'depth'),
                            ('transient_shaper', 'attack_db')):
            self.assertIn(pid, found)
            self.assertIn(moving, found[pid].automatable())
            self.assertTrue(found[pid].summary()['changelog'])

    def test_filter_cuts_highs(self):
        hi = tone(8000)
        y = run('auto_filter', hi, cutoff_hz=300)
        self.assertLess(rms(y[SR // 4:]), rms(hi) * 0.1)

    def test_pan_moves_image(self):
        y = run('auto_pan', tone(440), center=-1, depth=0)
        self.assertLess(rms(y[:, 1]), 1e-3)
        self.assertGreater(rms(y[:, 0]), 0.3)

    def test_gate_follows_pattern(self):
        y = run('rhythm_gate', tone(440, 2.0), pattern=1, length=2, division='1/4', bpm=120)
        q = SR // 2                                            # 1/4 at 120 bpm is half a second
        self.assertGreater(rms(y[q // 4: q - q // 4]), 0.15)
        self.assertLess(rms(y[q + q // 4: 2 * q - q // 4]), 0.01)

    def test_transient_shaper_lifts_attack(self):
        x = np.zeros((SR, 2), np.float32)
        x[SR // 2:] = tone(200, 0.5)
        y = run('transient_shaper', x, attack_db=12)
        on = slice(SR // 2, SR // 2 + 480)
        self.assertGreater(rms(y[on]), rms(x[on]) * 1.3)

    def test_curves_are_sample_accurate(self):
        x = tone(440)
        y = plugin_host.get('auto_pan').process_automated(x, SR, {'depth': 0}, {'center': np.linspace(0, 1, len(x))})
        left = np.abs(y[:, 0]).reshape(-1, 480).max(1)
        steps = np.diff(left)
        self.assertLess(float(np.max(np.abs(steps))), 0.02)    # a smooth sweep, no slice steps
        self.assertLess(left[-1], left[0])

    def test_non_automatable_curve_refused(self):
        with self.assertRaises(ValueError):
            plugin_host.get('auto_filter').process_automated(tone(440), SR, {}, {'env_release_ms': np.ones(SR)})

    @ENGINE
    def test_chain_automate_moves_plugin(self):
        x = tone(440)
        y = fx_engine.apply(x, SR, [{'type': 'plugin:auto_pan', 'depth': 0, 'automate': {'center': [[0, -1], [1, 1]]}}])
        self.assertGreater(rms(y[:SR // 10, 0]), rms(y[:SR // 10, 1]))
        self.assertLess(rms(y[-SR // 10:, 0]), rms(y[-SR // 10:, 1]))
        self.assertTrue(spec.problems([{'type': 'plugin:auto_filter', 'automate': {'env_release_ms': [[0, 5], [1, 50]]}}]))


if __name__ == '__main__':
    unittest.main()
