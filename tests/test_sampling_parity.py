"""scripts/helpers/sampling_parity.py: a recorded part compared with the same part on the GM program, on the two things the
ear caught (notes that do not connect, notes that restart with a bow burst)."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts', 'helpers'))
import sampling_parity as sp   # noqa: E402

SR = 44100


def tones(spans, gaps=(), burst=False, sr=SR, total=6.0):
    """A 440 Hz part sounding over `spans` seconds; `gaps` are silent holes inside them; `burst` puts bow noise on each onset."""
    t = np.arange(int(total * sr)) / sr
    y = np.zeros_like(t)
    rng = np.random.default_rng(0)
    for a, b in spans:
        m = (t >= a) & (t < b)
        y[m] = 0.3 * np.sin(2 * np.pi * 440 * t[m])
        if burst:
            nb = (t >= a) & (t < a + 0.04)
            y[nb] += 0.5 * rng.standard_normal(nb.sum())
    for a, b in gaps:
        y[(t >= a) & (t < b)] = 0.0
    return y


class TestParity(unittest.TestCase):
    spans = [(0.5, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 4.5)]

    def test_silent_share_sees_holes_inside_written_notes(self):
        full = tones(self.spans)
        holed = tones(self.spans, gaps=[(1.4, 1.6), (2.4, 2.6), (3.4, 3.6)])
        a = sp.silent_share(full, SR, self.spans)
        b = sp.silent_share(holed, SR, self.spans)
        self.assertLess(a, 1.0)
        self.assertGreater(b, 8.0)

    def test_a_rest_the_score_writes_is_not_a_gap(self):
        spans = [(0.5, 1.5), (3.5, 4.5)]                            # a written rest between them
        self.assertLess(sp.silent_share(tones(spans), SR, spans), 1.0)

    def test_onset_burst_sees_bow_noise(self):
        smooth = sp.onset_bursts(tones(self.spans), SR, [1.5, 2.5, 3.5])
        bowed = sp.onset_bursts(tones(self.spans, burst=True), SR, [1.5, 2.5, 3.5])
        self.assertLess(float(np.median(smooth)), 0.0)
        self.assertGreater(float(np.median(bowed)), 6.0)

    def test_flags_name_the_part_and_the_measure(self):
        good = dict(silent=1.0, burst=-2.0)
        bad = dict(silent=15.0, burst=8.0)
        self.assertEqual(sp.flags('cello', good, good), [])
        f = sp.flags('cello', good, bad)
        self.assertEqual(len(f), 2)
        self.assertTrue(all(x.startswith('FLAG cello') for x in f))
        self.assertTrue(any('silent' in x for x in f) and any('burst' in x for x in f))


if __name__ == '__main__':
    unittest.main()
