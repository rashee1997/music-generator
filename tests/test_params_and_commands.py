"""Phase 1 of the freedom plan: every setting has one path (scripts/params.py) and can be automated, the old hard caps
are render-cost warnings (scripts/render_budget.py), and the page's command schema (mixer-ui/web/js/wiring/command-schema.json)
matches the handlers that register it (paramcmds.js)."""
import json
import os
import re
import sys
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import automation      # noqa: E402
import modifiers       # noqa: E402
import params as reg   # noqa: E402
import render_budget   # noqa: E402
import render_plan     # noqa: E402

WIRING = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'wiring')


def score(**kw):
    s = {'bpm': 120, 'tracks': [{'name': 'Lead', 'instrument': 'synth:glass', 'fx': [{'type': 'tape_stop'}], 'notes': []},
                                {'name': 'Pad', 'instrument': 'sf2:pad', 'notes': []}],
         'buses': [{'name': 'Verb', 'kind': 'aux', 'fx': [{'type': 'reverb'}]}, {'name': 'Strings', 'kind': 'vca'}]}
    s.update(kw)
    return s


class Registry(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(reg.split('part.Lead.fx.0.dur_s'), ('Lead', 'fx.0.dur_s'))
        self.assertEqual(reg.split('bus.Verb.gain_db'), ('bus:Verb', 'gain_db'))
        self.assertEqual(reg.split('master.gain_db'), ('master', 'gain_db'))
        self.assertEqual(reg.owner('bus:Verb'), ('bus', 'Verb'))

    def test_info(self):
        self.assertEqual(reg.info('Lead', 'mute')['high'], 1)
        self.assertEqual(reg.info('bus:Verb', 'gain_db')['low'], -60)
        with self.assertRaises(ValueError):
            reg.info('master', 'pan')
        with self.assertRaises(ValueError):
            reg.info('Lead', 'wobble')

    def test_catalog_has_every_owner(self):
        paths = {r['path'] for r in reg.catalog(score())}
        for p in ('part.Lead.gain_db', 'part.Lead.mute', 'part.Lead.send.Verb', 'bus.Verb.gain_db', 'master.gain_db'):
            self.assertIn(p, paths)


class Automation(unittest.TestCase):
    def test_new_owners_and_params_are_good(self):
        s = score(automation={'Lead': {'mute': [[0, 0], [4, 1, 'step']], 'send.Verb': [[0, -12], [8, 0]], 'fx.0.dur_s': [[0, 0.5], [8, 2]]},
                              'bus:Verb': {'gain_db': [[0, 0], [8, -6]]}, 'master': {'gain_db': [[0, 0], [16, -1]]}})
        self.assertEqual(automation.problems(s), [])

    def test_bad_owner_and_range(self):
        s = score(automation={'bus:Nope': {'gain_db': [[0, 0]]}, 'Lead': {'mute': [[0, 2]]}, 'master': {'pan': [[0, 0]]}})
        bad = ' | '.join(automation.problems(s))
        self.assertIn('no bus "Nope"', bad)
        self.assertIn('outside', bad)
        self.assertIn('master.pan', bad)

    def test_inst_lane_on_synth(self):
        s = score(automation={'Lead': {'inst.macro.brightness': [[0, 0.1], [4, 0.9]]}})
        self.assertEqual(automation.problems(s), [])
        tr = reg.with_inst_lanes(s['tracks'][0], s, 'Lead')
        self.assertIn('_inst_lanes', tr)


class Caps(unittest.TestCase):
    def test_many_buses_and_mods_are_allowed(self):
        many = [{'name': f'B{i}', 'kind': 'aux'} for i in range(12)]
        self.assertFalse(render_plan.problems(score(buses=many)))
        mods = {'Lead': [{'id': f'lfo{i}', 'type': 'lfo', 'rate': '1/4', 'targets': [{'param': 'gain_db', 'amount': -1}]} for i in range(12)]}
        self.assertFalse(modifiers.problems(score(modifiers=mods)))
        rows = render_budget.rows(score(buses=many, modifiers=mods))
        self.assertEqual(rows[0][0], 'WARN')
        self.assertIn('12 buses', rows[0][2])
        self.assertIn('12 modifiers', rows[0][2])

    def test_budget_pass_and_inst_warning(self):
        self.assertEqual(render_budget.rows(score())[0][0], 'PASS')
        rows = render_budget.rows(score(automation={'Pad': {'inst.macro.x': [[0, 0]]}}))
        self.assertIn('synth: parts only', rows[0][2])

    def test_modifier_can_move_an_effect_value(self):
        mods = {'Lead': [{'id': 'lfo1', 'type': 'lfo', 'rate': '1/4', 'targets': [{'param': 'fx.0.dur_s', 'amount': 0.5}]}]}
        self.assertFalse(modifiers.problems(score(modifiers=mods)))


class Lanes(unittest.TestCase):
    def test_bus_gain_and_send_lanes(self):
        sr, n = 1000, 1000
        s = score(routing={'Lead': {'sends': [{'bus': 'Verb', 'level_db': 0.0}]}})
        plan = render_plan.compile_plan(s, ['Lead', 'Pad'])
        parts = {'Lead': np.ones((n, 2)), 'Pad': np.zeros((n, 2))}
        flat, _ = render_plan.run(plan, parts, n, sr=sr)
        lanes = {'bus': {'Verb': {'gain_db': [(0.0, 0.0), (1.0, -120.0)]}}}
        moved, _ = render_plan.run(plan, parts, n, lanes=lanes, sr=sr)
        self.assertLess(np.abs(moved[-10:]).max(), np.abs(flat[-10:]).max())
        sent, _ = render_plan.run(plan, parts, n, lanes={'send': {'Lead': {'Verb': [(0.0, -120.0), (1.0, -120.0)]}}}, sr=sr)
        self.assertLess(np.abs(sent).max(), np.abs(flat).max())
        g = render_plan.lane_gain({'gain_db': [(0.0, 0.0), (1.0, -6.0)], 'mute': [(0.0, 0.0), (0.5, 1.0, 'step')]}, n, sr)
        self.assertAlmostEqual(g[0], 1.0, places=3)
        self.assertEqual(g[-1], 0.0)


class Schema(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(WIRING, 'command-schema.json'), encoding='utf-8') as f:
            self.schema = json.load(f)
        with open(os.path.join(WIRING, 'paramcmds.js'), encoding='utf-8') as f:
            self.js = f.read()

    def test_every_schema_command_has_a_handler_and_back(self):
        handlers = set(re.findall(r"^    '([a-z]+\.[a-z_]+)':", self.js, re.M))
        self.assertEqual(handlers, set(self.schema['commands']))

    def test_args_are_typed(self):
        for name, spec in self.schema['commands'].items():
            self.assertRegex(name, r'^[a-z][\w]*(\.[a-z][\w-]*)+$')
            for arg, a in (spec.get('args') or {}).items():
                self.assertIn(a.get('type'), ('string', 'number', 'boolean', 'object', 'array', 'any'), f'{name}.{arg}')

    def test_old_commands_cover_the_page(self):
        with open(os.path.join(WIRING, 'commands.js'), encoding='utf-8') as f:
            old = set(re.findall(r"command\('([a-z][\w.]+)'", f.read()))
        self.assertFalse(old & set(self.schema['commands']), 'a command is registered in two places')
        for need in ('track.set', 'bus.fx.add', 'mod.add', 'transport.play', 'project.save'):
            self.assertIn(need, old)

    def test_bridge_serves_it(self):
        sys.path.insert(0, os.path.join(ROOT, 'mixer-ui', 'api'))
        import uibridge
        self.assertEqual(set(uibridge.get(['schema'], {})['commands']), set(self.schema['commands']))


if __name__ == '__main__':
    unittest.main()
