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

"""Tests for PR 1: 48 kHz / 24-bit BWF film delivery and dialogue-safe un-ducked stems."""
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

import bwf  # noqa: E402
import gate_profiles as gp_mod  # noqa: E402
import mix_engine.bus as mix_bus  # noqa: E402
import mix_engine.core as mix_core  # noqa: E402
import quality_gate as qg  # noqa: E402
import render_natural as rn  # noqa: E402
import schema_check  # noqa: E402


class Film48kDeliveryTest(unittest.TestCase):
    def test_resolve_sample_rate_for_film_and_default(self):
        self.assertEqual(rn.resolve_sample_rate({'tracks': []}), 44100)
        self.assertEqual(rn.resolve_sample_rate({'video': {'enabled': True}}), 48000)
        self.assertEqual(rn.resolve_sample_rate({'delivery': {'sample_rate': 48000}}), 48000)

    def test_bwf_write_and_read_bext_timecode(self):
        sr = 48000
        t = np.arange(sr // 2, dtype=np.float32) / sr
        audio = np.column_stack([0.25 * np.sin(2 * np.pi * 440.0 * t),
                                 0.25 * np.sin(2 * np.pi * 440.0 * t)])
        tref = bwf.timecode_to_samples('01:00:00:00', fps=25.0, sr=sr)
        self.assertEqual(tref, 3600 * 48000)
        with tempfile.TemporaryDirectory() as td:
            wav = os.path.join(td, 'cue_48k.wav')
            bwf.write_bwf(wav, audio, sr=sr, bit_depth=24, time_reference=tref, description='M01:cue')
            info = sf.info(wav)
            self.assertEqual(info.samplerate, 48000)
            self.assertEqual(info.subtype, 'PCM_24')
            bext = bwf.read_bext(wav)
            self.assertIsNotNone(bext)
            self.assertEqual(bext['time_reference'], tref)
            self.assertEqual(bext['originator'], 'music-generator')
            self.assertIn('M01:cue', bext['description'])

    def test_unducked_stems_sum_and_speech_band_control(self):
        sr = 48000
        n = sr  # 1 second
        t = np.arange(n, dtype=np.float32) / sr
        # Bass (100 Hz) + bright pad with 2 kHz speech-band energy
        s_bass = np.column_stack([0.4 * np.sin(2 * np.pi * 100.0 * t),
                                  0.4 * np.sin(2 * np.pi * 100.0 * t)])
        s_pad = np.column_stack([0.15 * np.sin(2 * np.pi * 2000.0 * t) + 0.25 * np.sin(2 * np.pi * 250.0 * t),
                                 0.15 * np.sin(2 * np.pi * 2000.0 * t) + 0.25 * np.sin(2 * np.pi * 250.0 * t)])
        score = {
            'title': 'Film Cue',
            'bpm': 120,
            'space': 'none',
            'video': {'enabled': True},
            'delivery': {'sample_rate': 48000, 'bit_depth': 24, 'bwf_timecode': True, 'dialogue_safe_stems': True},
            'tracks': [
                {'name': 'bass', 'role': 'bass', 'instrument': 'cello', 'notes': [{'t': 0, 'd': 2, 'p': 40, 'v': 90}]},
                {'name': 'pad', 'role': 'pad', 'instrument': 'strings', 'notes': [{'t': 0, 'd': 2, 'p': 60, 'v': 80}]},
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            out_wav = os.path.join(td, 'master.wav')
            mix_bus.mix_and_master(score, {'bass': s_bass, 'pad': s_pad}, out_wav, master=False, sr=sr, report=False)
            delivered = mix_core.STATE.get('delivered_stems')
            unducked_mix = mix_core.STATE.get('unducked_mix')
            self.assertIsNotNone(delivered)
            self.assertIsNotNone(unducked_mix)
            gp = gp_mod.resolve(score)
            rows = []
            qg.film_stem_delivery_rows(score, out_wav, gp, rows)
            by_name = {r[1]: r for r in rows}
            self.assertEqual(by_name['delivery.stem_sum'][0], 'PASS', by_name['delivery.stem_sum'])
            self.assertEqual(by_name['delivery.speech_band'][0], 'PASS', by_name['delivery.speech_band'])

    def test_project_manifest_schema_accepts_delivery(self):
        doc = {
            'format': 'music-generator.project',
            'format_version': 1,
            'id': '11111111-1111-4111-8111-111111111111',
            'kind': 'cue',
            'title': 'Cue 1',
            'created_at': '2026-12-14T12:00:00Z',
            'updated_at': '2026-12-14T12:00:00Z',
            'engine': {'name': 'music-generator', 'version': '1.0'},
            'metadata': {},
            'output': {'license': 'all_rights_reserved'},
            'delivery': {
                'sample_rate': 48000,
                'bit_depth': 24,
                'bwf_timecode': True,
                'dialogue_safe_stems': True,
            },
        }
        schema_path = os.path.join(ROOT, 'references', 'schemas', 'project.mgproj.schema.json')
        problems = schema_check.validate(doc, schema_path)
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
