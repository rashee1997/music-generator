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

"""Track A, PR A0: the opcode report, the schema registration, the guides rows and the analytic fixtures.

Run: python -m unittest tests.test_sfz_conformance
"""
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import sfz_conformance
import sfz_py
import sfz_render


class TestUnreadReport(unittest.TestCase):
    def _patch(self, text):
        d = Path(tempfile.mkdtemp(prefix='a0_'))
        # A playable sample: the parser only counts opcodes, but keep the region real.
        import soundfile as sf
        sf.write(str(d / 'a.wav'), np.zeros(22050, np.float32), 22050)
        p = d / 'p.sfz'
        p.write_text(text.replace('$D', str(d).replace('\\', '/')))
        return p

    def test_counts_per_region(self):
        p = self._patch('<group> eg01_time1=1 lfo01_freqcc21=5\n'
                        '<region> sample=$D/a.wav key=60\n'
                        '<region> sample=$D/a.wav key=61 eg01_time1=1 xfin_locc1=0\n')
        patch = sfz_py.parse_patch(p)
        self.assertEqual(patch.unread.get('eg01_time1'), 2)   # group value, region 2 overrides: still one per region
        self.assertEqual(patch.unread.get('lfoN_freqcc21'), 2)   # group value inherited by both regions (unplayed smoothcc form)
        self.assertNotIn('xfin_locc', patch.unread)

    def test_a1_filter_opcodes_are_read(self):
        p = self._patch('<region> sample=$D/a.wav key=60 cutoff=1000 fil_veltrack=4800 fil_keycenter=72 '
                        'cutoff_oncc1=1200 fil_gain=3 fil2_type=hpf_2p cutoff2=200 cutoff2_cc1=600\n')
        patch = sfz_py.parse_patch(p)
        self.assertEqual(patch.unread, {})
        r = patch.regions[0]
        self.assertEqual(r['fil_veltrack'], 4800.0)
        self.assertEqual(r['fil_keycenter'], 72.0)
        self.assertEqual(r['cutoff_cc'], {1: 1200.0})
        self.assertEqual(r['fil2_type'], 'hpf_2p')
        self.assertEqual(r['cutoff2_cc'], {1: 600.0})

    def test_a3_envelope_opcodes_are_read(self):
        p = self._patch('<region> sample=$D/a.wav key=60 ampeg_start=20 ampeg_vel2decay=-0.5 ampeg_dynamic=1 '
                        'ampeg_attack_oncc1=1 ampeg_attack_shape=2 fileg_depth=2400 fileg_attack=0.5 '
                        'fileg_vel2depth=100 fileg_depth_oncc1=600 pitcheg_depth=100 pitcheg_decay=0.2\n')
        patch = sfz_py.parse_patch(p)
        self.assertEqual(patch.unread, {})
        r = patch.regions[0]
        self.assertEqual(r['ampeg_start'], 20.0)
        self.assertEqual(r['ampeg_vel2decay'], -0.5)
        self.assertTrue(r['ampeg_dynamic'])
        self.assertEqual(r['ampeg_attack_oncc'], {1: 1.0})
        self.assertEqual(r['ampeg_attack_shape'], 2.0)
        self.assertEqual(r['fileg_depth'], 2400.0)
        self.assertEqual(r['fileg_vel2depth'], 100.0)
        self.assertEqual(r['fileg_depth_oncc'], {1: 600.0})
        self.assertEqual(r['pitcheg_depth'], 100.0)
        self.assertIn(1, patch.cc_used)   # the envelope CCs join the track's driven controllers

    def test_unknown_filter_type_is_reported(self):
        p = self._patch('<region> sample=$D/a.wav key=60 cutoff=1000 fil_type=comb\n'
                        '<region> sample=$D/a.wav key=62 cutoff=1000 fil2_type=pink\n')
        patch = sfz_py.parse_patch(p)
        self.assertEqual(patch.unread.get('fil_type=comb'), 1)
        self.assertEqual(patch.unread.get('fil_type=pink'), 1)

    def test_clean_patch_has_empty_report(self):
        p = self._patch('<region> sample=$D/a.wav key=60 volume=-3 cutoff=4000\n')
        self.assertEqual(sfz_py.parse_patch(p).unread, {})

    def test_rs_stats_carry_unread_counts(self):
        """The Rust engine surfaces the same counts in its render stats (tests/test_sfz_rs.py A0): one `unread:` entry
        per opcode, matching the Python parser's report."""
        try:
            import sfz_rs
        except Exception:
            self.skipTest('sfz_rs not importable')
        if not sfz_rs.available():
            self.skipTest('musicgen_dsp_rs is not built')
        d = Path(tempfile.mkdtemp(prefix='a0rs_'))
        import soundfile as sf
        lib = d / 'libs' / 'sfz' / 'a0rs'
        lib.mkdir(parents=True)
        sf.write(str(lib / 'a.wav'), np.zeros(22050, np.float32), 22050)
        (lib / 'p.sfz').write_text('<region> sample=a.wav key=60 eg01_time1=1 lfo01_freqcc21=5\n')
        (d / 'presets' / 'sfzlib').mkdir(parents=True)
        (d / 'presets' / 'sfzlib' / 'a0rs.json').write_text(json.dumps(
            dict(name='a0rs', character='a0 test library', type='library', licence='test', share_alike=False,
                 attribution='t', source=dict(kind='git', repo='https://example.invalid/a0rs.git', ref='main', root=''),
                 entry='.', parts={'core': dict(what='p.sfz', paths=['/p.sfz'], size_mb=1)})))
        import presets
        presets.add_project(str(d))
        ev = [{'t': 0.1, 'p': 60, 'v': 100}]
        offs = [1.1]
        blk = {'library': 'a0rs', 'patch': 'p', 'engine': 'sfz_rs'}
        s = sfz_rs.build_spec(ev, offs, blk, lambda t: 0.0, 22050, project=str(d))
        y, stats = sfz_rs._RS.sfz_render_track(s['patch_path'], s['spec'], s['dyn_hop'], s['dyn_vals'], s['rand'], sfz_rs._load_other)
        got = {k.split(':', 1)[1]: int(v) for k, v in stats.items() if str(k).startswith('unread:')}
        self.assertEqual(got.get('eg01_time1'), 1)
        self.assertEqual(got.get('lfoN_freqcc21'), 1)

    def test_opcode_cli_table_agrees_with_status_list(self):
        import sfz_libs
        for r in sfz_libs.OPCODE_STATUS:
            self.assertIn('opcode', r)
            self.assertIn('since', r)
            self.assertIn('notes', r)
        # Every unread opcode family a shipped library is expected to carry by now has a row.
        seen = {'fil_veltrack', 'fil_keycenter', 'gain_cc', 'cutoff_cc', 'ampeg_vel2decay'}
        known = ' '.join(r['opcode'] for r in sfz_libs.OPCODE_STATUS)
        for s in seen:
            self.assertIn(s, known)

    def test_status_table_is_generated(self):
        import sfz_libs
        rows = []
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            sfz_libs.cmd_opcodes('', '', status_table=True)
        out = buf.getvalue()
        self.assertIn('| Opcode | Status | Notes |', out)
        for r in sfz_libs.OPCODE_STATUS:
            self.assertIn(r['opcode'], out)
        doc = Path(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                                'references', 'instruments-and-vocals', 'sfz-opcode-status.md')).read_text(encoding='utf-8')
        self.assertEqual(doc, out)


class TestSchemaAndGuides(unittest.TestCase):
    def test_block_keys_registered(self):
        import preset_schema
        rows = {r['path']: r for r in preset_schema.fields('sfz')}
        for k in sfz_render.BLOCK_KEYS:
            self.assertIn(k, rows)
        self.assertEqual(rows['library']['type'], 'str')
        self.assertEqual(float(rows['bend_wander_cents']['range'][1]), 50.0)

    def test_check_block_keys_warns_for_adopted_not_for_new(self):
        blk = {'library': 'sso', 'patch': 'x', 'engnie': 'sfizz'}
        old = sfz_render.check_block_keys(blk, adopted=True)
        new = sfz_render.check_block_keys(blk, adopted=False)
        self.assertEqual(len(old), 1)
        self.assertIn('warning', old[0])
        self.assertIn('error', new[0])
        self.assertEqual(sfz_render.check_block_keys({'library': 'sso', 'patch': 'x'}), [])

    def test_guides_have_engine_and_layer_span_rows(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mixer-ui', 'api'))
        import guides
        lines = guides.sfz_lines()
        self.assertTrue(any('playing on' in l and 'opcodes it skips' in l for l in lines), lines)
        # The layer_span row is declared in the schema (FILTERED OUT UNTIL CHECKED - see test_guides below).
        import preset_schema
        rows = {r['path']: r for r in preset_schema.fields('sfz')}
        self.assertIn('layer_span', rows)
        self.assertIn('engine', rows)


class TestAnalytic(unittest.TestCase):
    def test_fixtures_pass(self):
        got = sfz_conformance.analytic_checks()
        for g in got:
            self.assertIn('PASS', g['result'], g['name'])

    def test_compare_note_tolerances(self):
        env = np.concatenate([np.linspace(0.0, 1.0, 1000), np.linspace(1.0, 0.0, 1000)])
        a = dict(rms_db=-20.0, centroid_hz=1000.0, bands=[0.1] * 10, onset_s=1.0, release_s=0.5, env=env)
        b = dict(a)
        cmp = sfz_conformance.compare_note(a, b)
        self.assertTrue(all(ok for _, _, ok in cmp.values()))
        # 3 dB over tolerance fails level but nothing else.
        b2 = dict(a, rms_db=-23.0)
        cmp = sfz_conformance.compare_note(a, b2)
        self.assertFalse(cmp['level'][2])


if __name__ == '__main__':
    unittest.main()
