"""Track modifiers and mix macros (scripts/modifiers.py), and the page's copy of the same rules
(mixer-ui/web/js/modifiers.js), which must give the same curve the render plays."""
import json
import os
import shutil
import subprocess
import sys
import unittest

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import modifiers  # noqa: E402


class FakeTempo:
    """120 bpm: a beat is half a second."""
    def sec(self, b):
        return np.asarray(b, dtype=np.float64) * 0.5 if not np.isscalar(b) else float(b) * 0.5

    def beat(self, s):
        return float(s) * 2.0


def score(mods=None, macros=None):
    s = {'tracks': [{'name': 'pad', 'notes': [{'t': 0, 'd': 4, 'p': 48, 'v': 0.8}, {'t': 4, 'd': 4, 'p': 72, 'v': 0.4}]},
                    {'name': 'kick', 'notes': [{'t': b, 'd': 0.25, 'p': 36, 'v': 1.0} for b in range(8)]}]}
    if mods is not None:
        s['modifiers'] = mods
    if macros is not None:
        s['macros'] = macros
    return s


class RulesTest(unittest.TestCase):
    def test_rates(self):
        self.assertEqual(modifiers.rate_beats('1/4'), 1.0)
        self.assertAlmostEqual(modifiers.rate_beats('1/8d'), 0.75)
        self.assertAlmostEqual(modifiers.rate_beats('1/8t'), 1 / 3)
        self.assertEqual(modifiers.rate_beats('1'), 4.0)
        self.assertEqual(modifiers.rate_beats('2'), 8.0)
        with self.assertRaises(ValueError):
            modifiers.rate_beats('often')

    def test_hash_is_fixed(self):
        # the page and the render draw the same random values from the same seed
        got = [round(modifiers.hash01(7, i), 6) for i in range(4)]
        self.assertEqual(got, [0.567755, 0.492749, 0.266929, 0.471366])

    def test_defaults(self):
        m = modifiers.clean({'type': 'follower', 'targets': [{'param': 'gain_db', 'amount': -6}]})
        self.assertFalse(m['bipolar'])
        self.assertEqual((m['attack_ms'], m['release_ms']), (10.0, 200.0))
        m = modifiers.clean({'type': 'lfo', 'targets': []})
        self.assertTrue(m['bipolar'])
        self.assertEqual(m['wave'], 'sine')

    def test_problems(self):
        self.assertEqual(modifiers.problems(score({'pad': [{'type': 'lfo', 'targets': [{'param': 'pan', 'amount': 0.5}]}]})), [])
        bad = modifiers.problems(score({'pad': [{'type': 'lfo', 'rate': 'often', 'targets': []}],
                                        'nope': [{'type': 'lfo'}]},
                                       [{'name': 'M', 'value': 2, 'targets': [{'track': 'ghost', 'param': 'pan', 'amount': 1}]}]))
        text = ' '.join(bad)
        self.assertIn('often', text)
        self.assertIn('nope', text)
        self.assertIn('value', text)
        ghost = modifiers.problems(score(None, [{'name': 'M', 'value': 0.5, 'targets': [{'track': 'ghost', 'param': 'pan', 'amount': 1}]}]))
        self.assertIn('ghost', ' '.join(ghost))
        self.assertTrue(modifiers.problems(score({'pad': [{'type': 'lfo', 'targets': [{'param': 'gain_db', 'amount': 999}]}]})))
        self.assertTrue(modifiers.problems(score({'pad': [{'type': 'follower', 'source': 'ghost', 'targets': []}]})))

    def test_apply_lfo_and_macro(self):
        sc = score({'pad': [{'id': 'w', 'type': 'lfo', 'rate': '1', 'targets': [{'param': 'pan', 'amount': 0.5}]}]},
                   [{'name': 'Lift', 'value': 0.5, 'targets': [{'track': 'kick', 'param': 'gain_db', 'amount': -6}]}])
        lanes, notes = modifiers.apply(sc, FakeTempo(), {}, {'pad': {'pan': 0.0}}, 8.0)
        pan = np.array([p[1] for p in lanes['pad']['pan']])
        self.assertLessEqual(pan.max(), 0.5 + 1e-9)
        self.assertGreater(pan.max(), 0.49)
        self.assertLess(pan.min(), -0.49)
        # one cycle a bar (4 beats, 2 s): a quarter of the way in, the sine is at its top
        t = np.array([p[0] for p in lanes['pad']['pan']])
        self.assertAlmostEqual(float(np.interp(0.5, t, pan)), 0.5, places=3)
        self.assertEqual({p[1] for p in lanes['kick']['gain_db']}, {-3.0})

    def test_clamped_to_range(self):
        sc = score({'pad': [{'type': 'lfo', 'rate': '1/4', 'targets': [{'param': 'send', 'amount': 2}]}]})
        lanes, _ = modifiers.apply(sc, FakeTempo(), {}, {}, 4.0)
        v = np.array([p[1] for p in lanes['pad']['send']])
        self.assertGreaterEqual(v.min(), 0.0)
        self.assertLessEqual(v.max(), 2.0)

    def test_follower_ducks_under_the_kick(self):
        sr = 8000
        x = np.zeros(sr * 4)
        for b in range(8):                                  # a click every half second
            i = int(b * 0.5 * sr)
            x[i:i + 400] = 0.9
        sc = score({'pad': [{'type': 'follower', 'source': 'kick', 'attack_ms': 2, 'release_ms': 120,
                             'targets': [{'param': 'gain_db', 'amount': -8}]}]})
        lanes, notes = modifiers.apply(sc, FakeTempo(), {}, {}, 4.0, stems={'kick': x}, sr=sr)
        g = lanes['pad']['gain_db']
        t = np.array([p[0] for p in g])
        v = np.array([p[1] for p in g])
        self.assertLess(float(np.interp(0.02, t, v)), -6.0)       # under the hit
        self.assertGreater(float(np.interp(0.45, t, v)), -2.0)    # back up before the next one

    def test_follower_without_audio_rests(self):
        sc = score({'pad': [{'type': 'follower', 'source': 'kick', 'targets': [{'param': 'gain_db', 'amount': -8}]}]})
        lanes, notes = modifiers.apply(sc, FakeTempo(), {}, {}, 4.0, stems={})
        self.assertTrue(notes)
        self.assertEqual({p[1] for p in lanes['pad']['gain_db']}, {0.0})

    def test_nothing_to_do(self):
        lanes = {'pad': {'pan': [[0, 0.2, 'linear']]}}
        out, notes = modifiers.apply(score(), FakeTempo(), lanes, {}, 4.0)
        self.assertIs(out, lanes)
        self.assertEqual(notes, [])


class PreflightTest(unittest.TestCase):
    def test_rows(self):
        import preflight_lint
        self.assertEqual(preflight_lint.modifier_rows(score()), [])
        ok = preflight_lint.modifier_rows(score({'pad': [{'type': 'lfo', 'targets': [{'param': 'pan', 'amount': 0.3}]}]}))
        self.assertEqual([r[0] for r in ok], ['PASS'])
        selfduck = preflight_lint.modifier_rows(score({'pad': [{'type': 'follower', 'targets': [{'param': 'gain_db', 'amount': -6}]}]}))
        self.assertEqual([r[0] for r in selfduck], ['WARN', 'PASS'])
        bad = preflight_lint.modifier_rows(score({'pad': [{'type': 'lfo', 'rate': 'often'}]}))
        self.assertEqual(bad[0][0], 'FAIL')


NODE = shutil.which('node')


@unittest.skipUnless(NODE, 'node is not installed')
class ParityTest(unittest.TestCase):
    """The page's preview and the render compute the same w(t)."""

    CASES = [
        {'type': 'lfo', 'wave': 'sine', 'rate': '1/4', 'targets': []},
        {'type': 'lfo', 'wave': 'triangle', 'rate': '1/8d', 'phase': 0.25, 'depth': 0.7, 'targets': []},
        {'type': 'lfo', 'wave': 'saw', 'rate': '1', 'bipolar': False, 'targets': []},
        {'type': 'lfo', 'wave': 'square', 'sync': 'free', 'rate_hz': 3, 'targets': []},
        {'type': 'step', 'rate': '1/16', 'steps': [1, 0, 0.6, -0.4], 'bipolar': False, 'targets': []},
        {'type': 'random', 'rate': '1/8', 'seed': 42, 'targets': []},
        {'type': 'random', 'rate': '1/4t', 'seed': 9, 'smooth': True, 'targets': []},
        {'type': 'breakpoint', 'rate': '1', 'points': [[0, -1], [0.25, 1], [0.7, 0.2]], 'targets': []},
        {'type': 'lfo', 'sync': 'note', 'rate': '1/2', 'targets': []},
        {'type': 'tracker', 'mode': 'pitch', 'low': 40, 'high': 80, 'targets': []},
        {'type': 'tracker', 'mode': 'velocity', 'targets': []},
    ]

    def test_same_curve(self):
        beats = [round(0.137 * k, 4) for k in range(60)]
        secs = [b * 0.5 for b in beats]
        notes = [[0.0, 48, 0.8], [2.5, 60, 0.5], [4.0, 72, 0.25]]
        starts = [n[0] for n in notes]
        js_mod = os.path.abspath(os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'modifiers.js'))
        src = ("import * as M from 'file://%s';\n"
               "const d = JSON.parse(process.argv[1]);\n"
               "const out = d.cases.map((m) => { const x = M.withDefaults(m); return d.beats.map((b, i) => M.signal(x, d.secs[i], b, { starts: d.starts, notes: d.notes })); });\n"
               "console.log(JSON.stringify(out));\n") % js_mod
        arg = json.dumps({'cases': self.CASES, 'beats': beats, 'secs': secs, 'starts': starts, 'notes': notes})
        r = subprocess.run([NODE, '--input-type=module', '-e', src, arg], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        js = json.loads(r.stdout)
        for case, got in zip(self.CASES, js):
            m = modifiers.clean(case)
            py = modifiers.signal(m, secs, beats, note_starts=starts, notes=notes)
            np.testing.assert_allclose(got, py, atol=1e-9, err_msg=json.dumps(case))


if __name__ == '__main__':
    unittest.main()
