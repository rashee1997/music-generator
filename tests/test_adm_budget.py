"""An ADM output's object budget: past `max_objects`, the least important objects fold into the stereo bed.

Without a budget, or within it, the bus is left exactly as it was."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from spatial_engine import adm  # noqa: E402

SR = 48000
N = 4800


def _bus(max_objects=None):
    """Five objects: a stereo pad pair, a lead, and a counter line and a loud bass with low declared importance."""
    rng = np.random.default_rng(0)
    bus = adm.AdmBus(SR, {}, {}, max_objects=max_objects)
    for name, level, az, dist in (('pad L', 0.1, -30.0, 2.0), ('pad R', 0.1, 30.0, 2.0), ('lead', 0.2, 0.0, 1.0),
                                  ('counter', 0.05, 60.0, 1.0), ('bass', 0.4, 0.0, 1.0)):
        bus.objects.append((name, (rng.standard_normal(N) * level).astype(np.float32), az, 0.0, dist, None, 'x'))
    bus.meta = {2: {'importance': 9}, 3: {'importance': 3}, 4: {'importance': 2}}
    return bus


class Budget(unittest.TestCase):
    def test_no_budget_changes_nothing(self):
        for limit in (None, 0, 5, 8):
            plain, bus = _bus(), _bus(limit)
            np.testing.assert_array_equal(bus.result(), plain.result())
            self.assertEqual(bus.folded, [])
            self.assertIsNone(bus.bed)

    def test_least_important_fold_into_the_bed(self):
        bus = _bus(3)
        out = bus.result()
        names = [o[0] for o in bus.objects]
        self.assertEqual(names, ['pad L', 'pad R', 'lead'])         # the pair (10, the ADM default) and the lead (9) stay
        self.assertEqual(sorted(bus.folded), ['bass', 'counter'])
        self.assertEqual(out.shape, (N, 11))                         # three objects and the 8-channel room bed
        self.assertEqual(bus.meta, {2: {'importance': 9}})

    def test_a_pair_stays_together(self):
        bus = _bus(2)
        bus.result()
        names = [o[0] for o in bus.objects]
        self.assertTrue(names == ['pad L', 'pad R'] or ('pad L' not in names and 'pad R' not in names), names)

    def test_folded_power_reaches_the_bed(self):
        plain, bus = _bus(), _bus(3)
        bus.result()
        want = sum(float(np.sum(np.square(o[1], dtype=np.float64))) / max(o[4], 1.0) ** 2
                   for o in plain.objects if o[0] in ('bass', 'counter'))
        got = float(np.sum(np.square(bus.bed, dtype=np.float64)))
        self.assertAlmostEqual(got / want, 1.0, delta=0.1)          # constant-power pan; the two are uncorrelated

    def test_existing_bed_is_kept_and_added_to(self):
        bus = _bus(3)
        ret = np.full((N, 2), 0.01, np.float32)
        bus.add_reverb(ret)
        bus.result()
        self.assertEqual(bus.bed.shape, (N, 8))                     # the room bed: 4 ear-level + 4 height speakers
        self.assertGreater(float(np.abs(bus.bed - adm.spread_return(ret, SR)).max()), 0.0)   # the folded objects added

    def test_the_file_still_validates_and_reports_the_fold(self):
        bus = _bus(3)
        out = bus.result()
        problems = adm.validate_adm(bus.xml(len(out), SR), bus.chna(), sr=SR, channels=out.shape[1])
        self.assertEqual(problems, [])
        self.assertEqual(sorted(bus.report(len(out), SR)['folded_into_bed']), ['bass', 'counter'])
        self.assertEqual(bus.channel_count(), 11)


if __name__ == '__main__':
    unittest.main()
