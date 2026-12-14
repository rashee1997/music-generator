# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Tests for PR 3: Trailer sound kit (manifest, schema, 4-layer render, sfx.trailer_weight gate)."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import gate_profiles as gp_mod  # noqa: E402
import quality_gate as qg  # noqa: E402
import sfx  # noqa: E402
import trailer_fetch  # noqa: E402
from sfx_engine import trailer_kit  # noqa: E402


class TrailerKitTest(unittest.TestCase):
    def test_manifest_entries_are_cc0_or_ccby_and_allowed_hosts(self):
        sources = trailer_fetch.load_manifest()
        self.assertGreaterEqual(len(sources), 4)
        for entry in sources:
            self.assertEqual(trailer_fetch.validate_entry(entry), [], entry)
        bad = {'id': 'x', 'licence': 'proprietary', 'credit': '', 'url': 'https://evil.example.com/a.wav'}
        self.assertEqual(len(trailer_fetch.validate_entry(bad)), 3)

    def test_shipped_trailer_presets_pass_schema_and_sfx_check(self):
        for name in ('trailer_hit', 'trailer_braam', 'trailer_riser', 'trailer_whoosh'):
            path = os.path.join(ROOT, 'references', 'data', 'presets', 'sfx', f'{name}.json')
            with open(path, encoding='utf-8') as fh:
                cfg = json.load(fh)
            self.assertEqual(sfx.preset_problems(cfg), [], name)

    def test_render_trailer_4_layers_and_gate_weight(self):
        sr = 44100
        with tempfile.TemporaryDirectory() as td:
            t_dir = os.path.join(td, 'sounds', 'sfx', 'trailer')
            os.makedirs(t_dir, exist_ok=True)
            t = np.arange(sr, dtype=np.float32) / sr
            # sub: 50 Hz drop
            sf.write(os.path.join(t_dir, 'sub_subdrop_cc0.wav'),
                     (0.8 * np.sin(2 * np.pi * 50.0 * t) * np.exp(-2.5 * t)).astype(np.float32), sr)
            # body: 140 Hz punch
            sf.write(os.path.join(t_dir, 'body_taiko_slam_cc0.wav'),
                     (0.6 * np.sin(2 * np.pi * 140.0 * t) * np.exp(-4.0 * t)).astype(np.float32), sr)
            # transient: sharp 2 kHz click
            tr_sig = np.zeros(sr, dtype=np.float32)
            tr_sig[:int(0.01 * sr)] = (0.95 * np.sin(2 * np.pi * 2000.0 * t[:int(0.01 * sr)])
                                       * np.exp(-300.0 * t[:int(0.01 * sr)]))
            sf.write(os.path.join(t_dir, 'transient_anvil_crack_cc0.wav'), tr_sig, sr)
            # tail: 350 Hz decay
            sf.write(os.path.join(t_dir, 'tail_cavern_bloom_cc0.wav'),
                     (0.3 * np.sin(2 * np.pi * 350.0 * t) * np.exp(-1.5 * t)).astype(np.float32), sr)

            cfg_path = os.path.join(ROOT, 'references', 'data', 'presets', 'sfx', 'trailer_hit.json')
            with open(cfg_path, encoding='utf-8') as fh:
                cfg = json.load(fh)
            audio = trailer_kit.render_trailer(cfg['trailer'], seconds=2.0, sr=sr, project_dirs=(td,))
            m = trailer_kit.measure_trailer_weight(audio, sr=sr)
            self.assertGreater(m['crest_db'], 8.0)
            self.assertGreater(m['low_ratio'], 0.12)

            score = {'tracks': [{'name': 'boom', 'instrument': 'sfx:trailer_hit', 'notes': []}]}
            gp = gp_mod.resolve(score)
            rows_ok = []
            qg.trailer_kit_rows(score, {'boom': np.column_stack([audio, audio])}, gp, rows_ok, sr=sr)
            self.assertEqual(rows_ok[0][0], 'PASS', rows_ok)

            # Flat high-frequency sine should FAIL sfx.trailer_weight
            flat_hi = (0.3 * np.sin(2 * np.pi * 3000.0 * np.arange(sr, dtype=np.float32) / sr))
            rows_bad = []
            qg.trailer_kit_rows(score, {'boom': np.column_stack([flat_hi, flat_hi])}, gp, rows_bad, sr=sr)
            self.assertEqual(rows_bad[0][0], 'FAIL', rows_bad)


if __name__ == '__main__':
    unittest.main()
