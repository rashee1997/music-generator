"""The routing graph (phase 2, scripts/render_plan.py): sends into any bus, buses sending to buses, effects keyed by a
part or a bus, loops refused across every edge, and an older score compiled and mixed exactly as before."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import render_plan as rp  # noqa: E402

N = 64
PARTS = ('kick', 'snare', 'pad', 'vox')


def score(buses=None, routing=None):
    s = {'tracks': [{'name': n} for n in PARTS]}
    if buses is not None:
        s['buses'] = buses
    if routing is not None:
        s['routing'] = routing
    return s


def parts(**levels):
    return {k: np.full((N, 2), v, np.float32) for k, v in levels.items()}


def db(x):
    return 10 ** (x / 20)


class GraphRulesTest(unittest.TestCase):
    def test_send_into_a_group_and_bus_sends_are_fine(self):
        s = score([{'name': 'Verb', 'kind': 'aux', 'sends': [{'bus': 'Grp', 'level_db': -6, 'pre': True}]},
                   {'name': 'Grp', 'kind': 'submix'}],
                  {'vox': {'sends': [{'bus': 'Grp', 'level_db': -3}, {'bus': 'Verb'}]}})
        self.assertEqual(rp.problems(s), [])

    def test_send_to_a_vca_or_itself_or_its_own_out(self):
        s = score([{'name': 'V', 'kind': 'vca'}, {'name': 'G', 'kind': 'submix', 'sends': [{'bus': 'G'}, {'bus': 'V'}]}],
                  {'pad': {'out': 'G', 'sends': [{'bus': 'G'}]}})
        bad = rp.problems(s)
        self.assertTrue(any('cannot send to itself' in b for b in bad), bad)
        self.assertTrue(any('"V"' not in b or 'not an aux or a submix' in b for b in bad), bad)
        self.assertTrue(any('already its out' in b for b in bad), bad)

    def test_loops_through_sends_and_keys(self):
        bad = rp.problems(score([{'name': 'A', 'kind': 'aux', 'sends': [{'bus': 'B'}]},
                                 {'name': 'B', 'kind': 'aux', 'sends': [{'bus': 'A'}]}]))
        self.assertTrue(any('a loop through' in b for b in bad), bad)
        # B keys from A, and A takes B's output: B must run before A and after A at once
        bad = rp.problems(score([{'name': 'A', 'kind': 'aux', 'sends': [{'bus': 'B'}]},
                                 {'name': 'B', 'kind': 'submix', 'fx': [{'type': 'gate', 'sidechain': 'C'}]},
                                 {'name': 'C', 'kind': 'aux', 'fx': [{'type': 'compressor', 'sidechain': 'B'}]}]))
        self.assertTrue(any('a loop through' in b for b in bad), bad)

    def test_key_names(self):
        bad = rp.problems(score([{'name': 'G', 'kind': 'submix', 'fx': [
            {'type': 'compressor', 'sidechain': 'ghost'}, {'type': 'reverb', 'sidechain': 'G'},
            {'type': 'delay', 'sidechain': 'kick', 'sidechain_db': 5}]}]))
        self.assertEqual(len(bad), 3, bad)
        self.assertIn('not a part or a bus', bad[0])
        self.assertIn('cannot key its own', bad[1])
        self.assertIn('-40..0', bad[2])

    def test_order_follows_keys_and_sends(self):
        s = score([{'name': 'Late', 'kind': 'submix', 'fx': [{'type': 'compressor', 'sidechain': 'Early'}]},
                   {'name': 'Mid', 'kind': 'aux', 'sends': [{'bus': 'Late'}]},
                   {'name': 'Early', 'kind': 'aux'}])
        plan = rp.compile_plan(s, PARTS)
        o = plan.order
        self.assertLess(o.index('Early'), o.index('Late'))
        self.assertLess(o.index('Mid'), o.index('Late'))
        g = plan.graph()
        self.assertIn({'from': 'Early', 'to': 'Late', 'kind': 'key'}, g['edges'])

    def test_old_scores_keep_their_order(self):
        # outs only: the same depth-first order the plan always had (so the same sums, in the same order)
        s = score([{'name': 'Fx', 'kind': 'aux', 'out': 'Grp'}, {'name': 'Grp'}, {'name': 'Top', 'kind': 'submix'}],
                  {'kick': {'out': 'Grp'}})
        self.assertEqual(rp.compile_plan(s, PARTS).order, ['Fx', 'Grp', 'Top'])


class GraphRunTest(unittest.TestCase):
    def test_part_send_into_a_group(self):
        s = score([{'name': 'Grp', 'kind': 'submix', 'gain_db': -6}], {'vox': {'sends': [{'bus': 'Grp', 'level_db': -6}]}})
        plan = rp.compile_plan(s, PARTS)
        m, outs = rp.run(plan, parts(vox=1.0), N)
        np.testing.assert_allclose(outs['Grp'][0], [db(-12)] * 2, rtol=1e-5)
        np.testing.assert_allclose(m[0], [1 + db(-12)] * 2, rtol=1e-5)

    def test_bus_sends_pre_and_post(self):
        s = score([{'name': 'A', 'kind': 'submix', 'gain_db': -6,
                    'sends': [{'bus': 'Post', 'level_db': 0}, {'bus': 'Pre', 'level_db': 0, 'pre': True}]},
                   {'name': 'Post', 'kind': 'aux'}, {'name': 'Pre', 'kind': 'aux'}],
                  {'pad': {'out': 'A'}})
        plan = rp.compile_plan(s, PARTS)
        _m, outs = rp.run(plan, parts(pad=1.0), N)
        np.testing.assert_allclose(outs['Post'][0, 0], db(-6), rtol=1e-5)
        np.testing.assert_allclose(outs['Pre'][0, 0], 1.0, rtol=1e-5)

    def test_muted_bus_sends_nothing(self):
        s = score([{'name': 'A', 'kind': 'submix', 'mute': True, 'sends': [{'bus': 'B', 'pre': True}]},
                   {'name': 'B', 'kind': 'aux'}], {'pad': {'out': 'A'}})
        _m, outs = rp.run(rp.compile_plan(s, PARTS), parts(pad=1.0), N)
        self.assertFalse(outs['B'].any())

    def test_keys_reach_the_bus_effects(self):
        s = score([{'name': 'Early', 'kind': 'aux', 'gain_db': -6},
                   {'name': 'G', 'kind': 'submix', 'fx': [{'type': 'compressor', 'sidechain': 'kick'},
                                                          {'type': 'gate', 'sidechain': 'Early'}]}],
                  {'pad': {'out': 'G'}, 'snare': {'sends': [{'bus': 'Early'}]}})
        heard = {}

        def process(b, x, key_of=None):
            if key_of is not None:
                heard[b['name']] = {k: float(key_of(k)[0, 0]) for k in rp.fx_keys(b['fx'])}
            return x
        rp.run(rp.compile_plan(s, PARTS), parts(pad=1.0, kick=0.5, snare=1.0), N, process_bus=process)
        self.assertEqual(heard['G']['kick'], 0.5)
        self.assertAlmostEqual(heard['G']['Early'], db(-6), places=5)

    def test_two_argument_process_bus_still_works(self):
        s = score([{'name': 'G', 'kind': 'submix', 'fx': [{'type': 'reverb'}]}], {'pad': {'out': 'G'}})
        rp.run(rp.compile_plan(s, PARTS), parts(pad=1.0), N, process_bus=lambda b, x: x * 0.5)


@unittest.skipUnless(importlib.util.find_spec('scipy'), 'fx_engine needs scipy')
class KeyedEffectsTest(unittest.TestCase):
    def test_compressor_hears_its_key(self):
        import fx_engine
        sr = 8000
        x = np.full((sr, 2), 0.25, np.float32)
        key = np.zeros((sr, 2), np.float32)
        key[sr // 2:] = 1.0
        y = fx_engine.apply(x, sr, [{'type': 'compressor', 'threshold_db': -20, 'ratio': 10, 'makeup_db': 0,
                                     'sidechain': 'kick'}], keys={'kick': key})
        self.assertAlmostEqual(float(y[sr // 4, 0]), 0.25, places=3)       # key silent: untouched (x is under nothing)
        self.assertLess(float(y[-sr // 8, 0]), 0.1)                        # key loud: pulled down (inside the edges)

    def test_other_effects_duck_their_wet(self):
        import fx_engine
        sr = 8000
        x = np.random.default_rng(1).standard_normal((sr, 2)).astype(np.float32) * 0.1
        key = np.zeros((sr, 2), np.float32)
        key[sr // 2:] = 1.0
        dry_wet = fx_engine.apply(x, sr, [{'type': 'stereo_width', 'sidechain': 'kick', 'sidechain_db': -40}],
                                  keys={'kick': key})
        tail = slice(sr - sr // 4, sr - sr // 8)
        np.testing.assert_allclose(dry_wet[tail], x[tail], atol=2e-3)       # ducked to -40 dB of wet: the dry signal

    def test_missing_key_is_an_error(self):
        import fx_engine
        with self.assertRaises(ValueError):
            fx_engine.apply(np.zeros((100, 2), np.float32), 8000, [{'type': 'compressor', 'sidechain': 'kick'}])



class PageGraphTest(unittest.TestCase):
    """The page's copy of the rules and the graph the WASM preview runs (mixer-ui/web/js/routing.js)."""

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_page_rules_and_preview_graph(self):
        res = subprocess.run(['node', 'tests/js/unit_routing_graph.mjs'], cwd=ROOT, capture_output=True, text=True,
                             timeout=60)
        line = [x for x in res.stdout.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, res.stdout + res.stderr)
        rep = json.loads(line[-1][len('@@REPORT@@'):])
        self.assertEqual(rep['bad'], {})
        self.assertGreaterEqual(len(rep['ok']), 18)


if __name__ == '__main__':
    unittest.main()
