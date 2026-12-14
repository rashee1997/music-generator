"""Tests for PR 4: Modular DSP Grid (Rust VM, Python topological compiler, gridview.js)."""
import os
import subprocess
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import grid_engine  # noqa: E402
import schema_check  # noqa: E402


class ModularGridTest(unittest.TestCase):
    def test_compile_and_render_grid_graph(self):
        graph = {
            'nodes': [
                {'id': 'osc1', 'type': 'osc_saw', 'p0': 220.0, 'p1': 0.0},
                {'id': 'drv', 'type': 'tanh', 'p0': 2.0},
                {'id': 'out1', 'type': 'out'},
            ],
            'edges': [
                {'from': 'osc1', 'to': 'drv', 'port': 0},
                {'from': 'drv', 'to': 'out1', 'port': 0},
            ],
        }
        prog = grid_engine.compile_graph(graph)
        self.assertEqual(prog['n_regs'], 3)
        y = grid_engine.render_grid(graph, n=4096, sr=44100.0)
        self.assertEqual(len(y), 4096)
        self.assertGreater(float(np.max(np.abs(y))), 0.2)

    def test_cycle_without_z1_is_refused(self):
        bad = {
            'nodes': [{'id': 'a', 'type': 'add'}, {'id': 'b', 'type': 'add'}],
            'edges': [{'from': 'a', 'to': 'b', 'port': 0}, {'from': 'b', 'to': 'a', 'port': 0}],
        }
        with self.assertRaises(ValueError):
            grid_engine.compile_graph(bad)

    def test_gridview_js_syntax(self):
        p = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'gridview.js')
        r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
