# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import numpy as np
import directivity  # noqa: E402


class DirectivityTests(unittest.TestCase):
    def test_trumpet_front_gt_back_high(self):
        d = directivity.load('trumpet')
        self.assertIsNotNone(d)
        front = d['directions']['front']
        back = d['directions']['back']
        # above 2 kHz (index 4..) front > back
        self.assertGreater(front[5], back[5])

    def test_horn_room_send_more_highs_than_front(self):
        rg = directivity.room_send_gains('horn')
        self.assertIsNotNone(rg)
        freqs, gains = rg
        # high band (last) room gain > front high gain
        front_high = directivity.front_gain('horn', -1)
        self.assertGreater(gains[-1], front_high)

    def test_false_gives_flat(self):
        # unknown family -> None -> no EQ; apply returns input unchanged
        x = np.ones(256, dtype=np.float32)
        out = directivity.apply_room_send(x, 'nonexistent_family', 22050)
        np.testing.assert_allclose(out, x, atol=1e-6)

    def test_load_all_families(self):
        for fam in ['violin', 'horn', 'trumpet', 'timpani', 'tuba']:
            self.assertIsNotNone(directivity.load(fam))


if __name__ == '__main__':
    unittest.main()
