"""Tests for ambience/SFX component telemetry, single-room session/catalog visibility, and wg_string_f64 parity."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / 'mixer-ui' / 'api'
SCRIPTS = ROOT / 'scripts'
for p in (str(API), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)


class AmbienceRoomTelemetryTests(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = Path(tempfile.mkdtemp())
        self.pdir = self.tmp / 'proj'
        (self.pdir / 'scores').mkdir(parents=True)
        (self.pdir / 'presets' / 'spaces').mkdir(parents=True)
        (self.pdir / 'stems' / 'components').mkdir(parents=True)

        # Single room JSON file, NOT referenced in score['space']
        (self.pdir / 'presets' / 'spaces' / 'stone_hall.json').write_text(
            json.dumps({'name': 'stone_hall', 'character': 'Single room test', 'room': {'rt60': 1.9}}),
            encoding='utf-8',
        )
        (self.pdir / 'scores' / 's.json').write_text(
            json.dumps({
                'bpm': 100,
                'tracks': [
                    {'name': 'rain', 'role': 'environment', 'instrument': 'env:forest', 'notes': []},
                ],
            }),
            encoding='utf-8',
        )

        import soundfile as sf
        sr = 44100
        sf.write(str(self.pdir / 'stems' / 'rain.wav'), np.ones((sr, 2), np.float32) * 0.05, sr, subtype='FLOAT')
        sf.write(str(self.pdir / 'stems' / 'components' / 'rain__wind.wav'), np.ones((sr, 2), np.float32) * 0.03, sr, subtype='FLOAT')
        (self.pdir / 'stems' / 'stems.json').write_text(
            json.dumps({'rain': {'start_s': 0.0, 'length_s': 1.0, 'timeline_s': 1.0, 'stem_hash': 'abc'}}),
            encoding='utf-8',
        )
        (self.pdir / 'stems' / 'components' / 'components.json').write_text(
            json.dumps({'rain__wind': {'track': 'rain', 'part': 'wind', 'kind': 'layer', 'start_s': 0.0, 'length_s': 1.0, 'spatial': {'azimuth': 30.0}}}),
            encoding='utf-8',
        )

        self.pid = projects.project_id(str(self.pdir))
        projects.project_manifest.create(str(self.pdir), 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = str(self.pdir)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_component_telemetry_and_session_visibility(self):
        import rooms
        import session
        import stem_telemetry

        tel, _ = stem_telemetry.build(str(self.pdir))
        self.assertIn('rain', tel['stems'])
        self.assertIn('rain__wind', tel['components'])
        self.assertEqual(tel['components']['rain__wind']['track'], 'rain')
        self.assertEqual(tel['components']['rain__wind']['part'], 'wind')

        sess = session.session(self.pid)
        self.assertEqual(sess['space']['name'], 'stone_hall')
        self.assertTrue(len(sess['space']['scenes']) >= 1)
        tr = sess['tracks'][0]
        self.assertEqual(len(tr['components']), 1)
        self.assertEqual(tr['components'][0]['part'], 'wind')
        self.assertTrue(len(tr['notes']) >= 1)

        cat = rooms.catalog(self.pid)
        self.assertEqual(cat['score_space'], 'stone_hall')

    def test_wg_string_f64_parity(self):
        import sound_model
        from spatial_hrtf import _rust_ops
        self.assertTrue(_rust_ops.have('wg_string_f64'))

        rng = np.random.default_rng(77)
        x = rng.standard_normal(512) * 0.2
        rs = _rust_ops.wg_string_f64(x, 220.0, 44100.0, 0.5, -0.02, 0.7, 0.995, 15.0, 0.05, 4096)
        py = sound_model._waveguide_string_jit.py_func(x, 220.0, 44100.0, 0.5, -0.02, 0.7, 0.995, 15.0, 0.05, 4096)
        self.assertLess(float(np.max(np.abs(rs - py))), 1e-10)


if __name__ == '__main__':
    unittest.main()
