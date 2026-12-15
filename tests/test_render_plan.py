"""Buses, submix groups, VCAs and sends (scripts/render_plan.py): the routing is checked as the mix compiles it, and
the plan sums exactly what it says."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import render_plan as rp  # noqa: E402

N = 64


def score(buses=None, routing=None):
    s = {'tracks': [{'name': n} for n in ('kick', 'snare', 'viola', 'pad')]}
    if buses is not None:
        s['buses'] = buses
    if routing is not None:
        s['routing'] = routing
    return s


def parts(**levels):
    return {k: np.full((N, 2), v, np.float32) for k, v in levels.items()}


def db(x):
    return 10 ** (x / 20)


class ProblemsTest(unittest.TestCase):
    def test_empty_is_fine(self):
        self.assertEqual(rp.problems(score()), [])
        self.assertEqual(rp.problems(score([], {})), [])

    def test_bus_rules(self):
        bad = rp.problems(score([{'name': 'master'}, {'name': 'A', 'kind': 'nope'}, {'name': ''},
                                 {'name': 'kick'}, {'name': 'B', 'gain_db': 40}]))
        self.assertEqual(len(bad), 5, bad)
        self.assertIn('kept for the master', bad[0])
        self.assertIn('kind "nope"', bad[1])
        self.assertIn('name of a part', bad[3])
        self.assertIn('-60..12', bad[4])

    def test_duplicate_and_limit(self):
        bad = rp.problems(score([{'name': 'A'}, {'name': 'A'}]))
        self.assertTrue(any('used twice' in b for b in bad))
        bad = rp.problems(score([{'name': f'B{i}'} for i in range(rp.MAX_BUSES + 1)]))
        self.assertTrue(any(f'at most {rp.MAX_BUSES}' in b for b in bad))
        self.assertEqual(rp.problems(score([{'name': f'B{i}'} for i in range(9)])), [])   # 8 is no longer a cap

    def test_outs_and_cycles(self):
        bad = rp.problems(score([{'name': 'A', 'out': 'B'}, {'name': 'B', 'out': 'A'}]))
        self.assertEqual(sum('comes back to itself' in b for b in bad), 2, bad)
        bad = rp.problems(score([{'name': 'A', 'out': 'Fx'}, {'name': 'Fx', 'kind': 'aux'}]))
        self.assertTrue(any('not the master or a submix' in b for b in bad), bad)
        bad = rp.problems(score([{'name': 'V', 'kind': 'vca', 'vca': 'W'}, {'name': 'W', 'kind': 'vca', 'vca': 'V'}]))
        self.assertEqual(sum('comes back to itself' in b for b in bad), 2, bad)

    def test_routing_rules(self):
        buses = [{'name': 'Grp'}, {'name': 'Fx', 'kind': 'aux'}, {'name': 'V', 'kind': 'vca'}]
        bad = rp.problems(score(buses, {'ghost': {}, 'kick': {'out': 'Fx'}, 'snare': {'vca': 'Grp'},
                                        'viola': {'sends': [{'bus': 'V'}, {'bus': 'Fx', 'level_db': 99}]},
                                        'pad': {'sends': [{'bus': 'Fx'}, {'bus': 'Fx'}]}}))
        self.assertEqual(len(bad), 6, bad)
        self.assertIn('not a part', bad[0])
        self.assertIn('is not the master or a submix', bad[1])
        self.assertIn('is not a VCA', bad[2])
        self.assertIn('not an aux or a submix', bad[3])
        self.assertIn('-60..12', bad[4])
        self.assertIn('a second send', bad[5])

    def test_duck_rules(self):
        self.assertEqual(rp.problems(score(None, {'pad': {'duck': {'by': 'kick', 'db': -8}}, 'viola': {'duck': False}})), [])
        bad = rp.problems(score(None, {'pad': {'duck': {'by': 'pad'}}, 'viola': {'duck': {'by': 'kick', 'db': 3}},
                                       'snare': {'duck': 'kick'}}))
        self.assertEqual(len(bad), 3, bad)

    def test_compile_refuses(self):
        with self.assertRaises(ValueError):
            rp.compile_plan(score([{'name': 'A', 'out': 'nowhere'}]), ['kick'])


class RunTest(unittest.TestCase):
    def test_no_buses_is_the_plain_sum(self):
        plan = rp.compile_plan(score(), ['kick', 'pad'])
        self.assertFalse(plan.active)
        master, outs = rp.run(plan, parts(kick=0.5, pad=0.25), N)
        np.testing.assert_allclose(master, 0.75)
        self.assertEqual(outs, {})

    def test_submix_and_aux(self):
        s = score([{'name': 'Drums', 'gain_db': -6}, {'name': 'Fx', 'kind': 'aux', 'gain_db': 0, 'out': 'Drums'}],
                  {'kick': {'out': 'Drums'}, 'snare': {'out': 'Drums', 'sends': [{'bus': 'Fx', 'level_db': -6}]},
                   'pad': {'sends': [{'bus': 'Fx', 'level_db': 0, 'pre': True}]}})
        plan = rp.compile_plan(s, ['kick', 'snare', 'pad'])
        self.assertEqual(plan.order.index('Fx') < plan.order.index('Drums'), True)
        seen = []

        def proc(b, x):
            seen.append(b['name'])
            return x * 2                                 # a stand-in effect: doubles what it gets
        p = parts(kick=0.1, snare=0.2, pad=0.3)
        master, outs = rp.run(plan, p, N, pre_of=lambda n: p[n] * 10, process_bus=proc)
        fx_in = 0.2 * db(-6) + 3.0                       # snare after its fader, pad before (x10 here)
        fx_out = fx_in * 2
        drums = (0.1 + 0.2 + fx_out) * 2 * db(-6)
        np.testing.assert_allclose(outs['Fx'][0], fx_out, rtol=1e-5)
        np.testing.assert_allclose(master[0], drums + 0.3, rtol=1e-5)
        self.assertEqual(seen, ['Fx', 'Drums'])

    def test_mute_and_vca(self):
        s = score([{'name': 'G', 'mute': True}, {'name': 'V', 'kind': 'vca', 'gain_db': -6, 'vca': 'W'},
                   {'name': 'W', 'kind': 'vca', 'gain_db': -6}],
                  {'kick': {'out': 'G'}, 'viola': {'vca': 'V'}})
        plan = rp.compile_plan(s, ['kick', 'viola', 'pad'])
        self.assertAlmostEqual(plan.vca_gain('viola'), db(-12), places=6)
        self.assertEqual(plan.fold_gain('kick'), 0.0)
        master, _ = rp.run(plan, parts(kick=1.0, viola=0.5, pad=0.25), N)
        np.testing.assert_allclose(master[0], 0.75, rtol=1e-6)   # the VCA is applied to parts before run, not by it

    def test_nested_submix_gains(self):
        s = score([{'name': 'A', 'out': 'B', 'gain_db': -6}, {'name': 'B', 'gain_db': 6}], {'kick': {'out': 'A'}})
        plan = rp.compile_plan(s, ['kick'])
        self.assertAlmostEqual(plan.submix_gain('kick'), 1.0, places=6)
        self.assertAlmostEqual(plan.bus_out_gain('A'), db(6), places=6)
        master, _ = rp.run(plan, parts(kick=0.5), N)
        np.testing.assert_allclose(master[0], 0.5, rtol=1e-5)

    def test_ducks(self):
        plan = rp.compile_plan(score(None, {'pad': {'duck': {'by': 'kick', 'db': -9}}, 'viola': {'duck': False}}),
                               ['kick', 'pad', 'viola'])
        specs = {'pad': {}, 'viola': {'duck_by': 'kick', 'duck_db': -6}}
        plan.apply_ducks(specs)
        self.assertEqual(specs['pad'], {'duck_by': 'kick', 'duck_db': -9.0})
        self.assertNotIn('duck_by', specs['viola'])
        self.assertFalse(plan.active)


class PreflightTest(unittest.TestCase):
    def test_rows(self):
        import preflight_lint as pl
        self.assertEqual(pl.routing_rows(score()), [])
        rows = pl.routing_rows(score([{'name': 'Empty', 'kind': 'aux'}], {}))
        self.assertEqual([r[0] for r in rows], ['WARN', 'PASS'])
        rows = pl.routing_rows(score([{'name': 'A', 'out': 'A'}]))
        self.assertEqual(rows[0][0], 'FAIL')


if __name__ == '__main__':
    unittest.main()
