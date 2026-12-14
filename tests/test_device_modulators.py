"""Tests for PR 1 (Bitwig parity): device-chain modulators, containers, WASM set_stem_mod, and UI."""
import os
import subprocess
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import fx_engine  # noqa: E402
from fx_engine import containers, modulators  # noqa: E402
import schema_check  # noqa: E402


class DeviceModulatorsTest(unittest.TestCase):
    def test_modulators_and_containers_run_cleanly(self):
        sr = 44100
        n = sr // 2
        t = np.arange(n, dtype=np.float32) / sr
        x = np.column_stack([
            0.3 * np.sin(2 * np.pi * 100.0 * t) + 0.2 * np.sin(2 * np.pi * 4000.0 * t),
            0.3 * np.sin(2 * np.pi * 100.0 * t) - 0.1 * np.sin(2 * np.pi * 4000.0 * t),
        ]).astype(np.float32)

        # Envelope follower + LFO + math modulator
        m_env = modulators.eval_modulator({'type': 'follower', 'attack_ms': 5, 'release_ms': 80}, n, sr, audio=x)
        self.assertEqual(len(m_env), n)
        self.assertGreater(float(m_env.max()), 0.1)

        # Multiband + Mid-Side containers
        chain = [
            {'type': 'multiband', 'crossovers_hz': [300.0, 2500.0], 'chains': [[], [{'type': 'saturator', 'drive_db': 4.0, 'modulators': [{'type': 'lfo', 'hz': 2.0, 'targets': [{'param': 'mix', 'depth': 0.2, 'min': 0.0, 'max': 1.0}]}]}], []]},
            {'type': 'mid_side', 'mid': [], 'side': [{'type': 'tilt_eq', 'tilt_db': -2.0}]},
        ]
        y = fx_engine.apply(x, sr, chain, seed=1)
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(np.isfinite(y).all())

    def test_fx_chain_schema_validates(self):
        schema_path = os.path.join(ROOT, 'references', 'schemas', 'fx_chain.schema.json')
        doc = {'name': 'test', 'chain': [{'type': 'gain', 'modulators': [{'type': 'lfo', 'hz': 2.0, 'targets': [{'param': 'mix', 'depth': 0.5}]}]}]}
        self.assertEqual(schema_check.validate(doc, schema_path), [])

    def test_devicechain_js_syntax(self):
        p = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'devicechain.js')
        r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
