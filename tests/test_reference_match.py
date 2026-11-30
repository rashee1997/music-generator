"""Reference matching: a tilted mix is measured as tilted, and the proposal is bounded and never applied."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import reference_match  # noqa: E402

SR = 48000


def noise(seconds=5.0, seed=3):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((int(SR * seconds), 2)) * 0.05
    return x


class Analysis(unittest.TestCase):
    def test_a_low_tilt_is_seen_in_the_high_bands(self):
        from scipy import signal
        x = noise()
        sos = signal.butter(2, 800, 'low', fs=SR, output='sos')
        dark = signal.sosfilt(sos, x, axis=0)
        m = reference_match.analyse((x, SR))
        r = reference_match.analyse((dark, SR))
        d = reference_match.compare(m, r)
        self.assertGreater(d['bands']['8000-16000'], 6.0)

    def test_the_proposal_is_capped_and_not_applied(self):
        from scipy import signal
        x = noise()
        sos = signal.butter(2, 800, 'low', fs=SR, output='sos')
        d = reference_match.compare(reference_match.analyse((x, SR)),
                                    reference_match.analyse((signal.sosfilt(sos, x, axis=0), SR)))
        p = reference_match.propose(d, max_db=4.0)
        self.assertFalse(p['applied'])
        self.assertTrue(p['moves'])
        self.assertLessEqual(max(abs(m['gain_db']) for m in p['moves']), 4.0)

    def test_true_peak_reads_full_scale(self):
        t = np.arange(SR * 3) / SR
        x = (0.999 * np.sin(2 * np.pi * 997 * t))[:, None]
        a = reference_match.analyse((x, SR))
        self.assertGreater(a['true_peak_db'], -0.5)
        self.assertLess(a['true_peak_db'], 0.5)

    def test_too_short_is_refused(self):
        with self.assertRaises(ValueError):
            reference_match.analyse((np.zeros((1000, 1)), SR))


if __name__ == '__main__':
    unittest.main()
