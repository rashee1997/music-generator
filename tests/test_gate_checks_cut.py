"""check_cut: a step that starts below the audible floor is a decay residue, not a cut."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import gate_checks as gc    # noqa: E402
from gate_audio import Signal   # noqa: E402

SR = 44100


def stem(level_db, cut_s=2.0, dur=4.0):
    t = np.arange(int(dur * SR)) / SR
    x = np.sin(2 * np.pi * 220 * t) * 10 ** (level_db / 20)
    x[int(cut_s * SR):] = 0.0
    return Signal(np.stack([x, x], 1), SR)


class AudibleFloor(unittest.TestCase):
    def test_an_audible_cut_is_still_a_cut(self):
        res = gc.check_cut(stem(-30), [2.0], audible_floor_db=-90.0)
        self.assertGreater(res['value'], 12.0)

    def test_a_cut_of_an_inaudible_residue_is_not_counted(self):
        sig = stem(-110)
        self.assertGreater(gc.check_cut(sig, [2.0])['value'], 12.0)             # the old behaviour: a "cut"
        res = gc.check_cut(sig, [2.0], audible_floor_db=-90.0)
        self.assertEqual(res['value'], 0.0)
        self.assertIn('inaudible residue', res['detail'])


if __name__ == '__main__':
    unittest.main()
