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
"""The optional spatial.object block: checked by objects.problems, written to ADM only when declared, read back
by adm.parse_objects, range-checked by adm.validate_adm, and flagged before a render by preflight.object."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

SK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SK / 'scripts'))

from spatial_engine import adm, objects  # noqa: E402

SR = 44100
NS = {'e': 'urn:ebu:metadata-schema:ebuCore_2016'}
BLOCK = dict(importance=8, width_deg=20, height_deg=10, depth=0.25, diffuse=0.3,
             divergence=0.5, divergence_range_deg=30)


def _bus():
    return adm.AdmBus(SR, dict(enabled=True, height_by_role={'melody': 20.0},
                               max_elevation=60.0, pair=dict(width_deg_stereo=12.0, width_deg_bed=40.0)),
                      dict(title='t'))


def _xml(block, stereo=False):
    bus = _bus()
    sp = dict(azimuth=30.0, elevation=10.0, distance=2.0)
    if block is not None:
        sp['object'] = block
    n = SR // 10
    rng = np.random.default_rng(1)
    y = (rng.standard_normal((n, 2) if stereo else n) * 0.01).astype(np.float32)
    bus.add('lead', y, dict(name='lead', role='melody', spatial=sp))
    audio = bus.result()
    return bus, audio, bus.xml(len(audio), SR)


class TestObjectBlock(unittest.TestCase):
    def test_valid_block_has_no_problems(self):
        self.assertEqual(objects.problems(BLOCK), [])
        self.assertEqual(objects.problems(None), [])

    def test_bad_values_are_named(self):
        bad = objects.problems(dict(importance=11, width_deg=-1, diffuse=True, depth='x', wobble=1,
                                    divergence_range_deg=10))
        text = '\n'.join(bad)
        for key in ('importance', 'width_deg', 'diffuse', 'depth', 'wobble', 'divergence_range_deg'):
            self.assertIn(f'spatial.object.{key}', text)
        self.assertTrue(objects.problems(dict(importance=2.5)))
        self.assertTrue(objects.problems([1, 2]))

    def test_of_raises_on_a_bad_block(self):
        with self.assertRaises(ValueError):
            objects.of(dict(name='x', spatial=dict(object=dict(importance=20))))
        self.assertEqual(objects.of(dict(spatial=dict(azimuth=0))), {})


class TestAdmObjectMetadata(unittest.TestCase):
    def test_no_block_writes_the_same_bytes(self):
        """A project without the block makes the exact same axml as before the block existed."""
        _, _, plain = _xml(None)
        self.assertNotIn(b'<width>', plain)
        self.assertNotIn(b'importance', plain)
        self.assertNotIn(b'diffuse', plain)
        _, _, empty = _xml({})
        self.assertEqual(plain, empty)

    def test_declared_keys_are_written_and_read_back(self):
        _, _, xml = _xml(BLOCK)
        root = ET.fromstring(xml)
        blk = root.find('.//e:audioChannelFormat/e:audioBlockFormat', NS)
        tags = [c.tag.split('}')[-1] for c in blk]
        self.assertEqual(tags, ['position', 'position', 'position', 'width', 'height', 'depth',
                                'objectDivergence', 'importance', 'diffuse'])
        self.assertEqual(blk.find('e:objectDivergence', NS).get('azimuthRange'), '30.000')
        obj = root.find('.//e:audioObject', NS)
        self.assertEqual(obj.get('importance'), '8')
        back = adm.parse_objects(xml)
        self.assertEqual(set(back), {'lead'})
        for k, v in BLOCK.items():
            self.assertAlmostEqual(back['lead'][k], v, places=3)
        self.assertEqual(adm.validate_adm(xml, None), [])

    def test_only_declared_keys_are_written(self):
        _, _, xml = _xml(dict(width_deg=40))
        blk = ET.fromstring(xml).find('.//e:audioChannelFormat/e:audioBlockFormat', NS)
        self.assertEqual([c.tag.split('}')[-1] for c in blk][3:], ['width'])
        self.assertIsNone(ET.fromstring(xml).find('.//e:audioObject', NS).get('importance'))
        self.assertEqual(adm.parse_objects(xml), {'lead': {'width_deg': 40.0}})

    def test_stereo_pair_carries_the_block_on_both_objects(self):
        bus, _, xml = _xml(dict(importance=3, diffuse=0.5), stereo=True)
        self.assertEqual([o[0] for o in bus.objects], ['lead L', 'lead R'])
        back = adm.parse_objects(xml)
        self.assertEqual(back['lead L'], {'importance': 3, 'diffuse': 0.5})
        self.assertEqual(back['lead R'], {'importance': 3, 'diffuse': 0.5})

    def test_bad_block_fails_before_any_audio(self):
        with self.assertRaises(ValueError):
            _xml(dict(diffuse=2.0))

    def test_file_round_trip_is_valid(self):
        bus, audio, xml = _xml(BLOCK)
        fd, path = tempfile.mkstemp(suffix='.wav')
        os.close(fd)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        adm.write(path, audio, SR, xml, bus.chna())
        self.assertEqual(adm.validate_file(path), [])
        self.assertEqual(adm.parse_objects(adm.parse(path)['axml'])['lead']['importance'], 8)

    def test_validator_rejects_out_of_range_elements(self):
        _, _, xml = _xml(BLOCK)
        for old, new in ((b'<diffuse>0.300</diffuse>', b'<diffuse>1.500</diffuse>'),
                         (b'<width>20.000</width>', b'<width>400.000</width>'),
                         (b'azimuthRange="30.000"', b'azimuthRange="200.000"'),
                         (b'importance="8"', b'importance="12"')):
            self.assertIn(old, xml)
            self.assertTrue(adm.validate_adm(xml.replace(old, new), None), new)


class TestPreflightObjectRow(unittest.TestCase):
    def _rows(self, block, preset_block=None):
        import preflight_lint
        track = dict(name='lead', instrument='piano', role='melody', notes=[dict(t=0, d=1, p=60)])
        if block is not None:
            track['spatial'] = dict(azimuth=10, object=block)
        preset = dict(spatial=dict(azimuth=0, object=preset_block)) if preset_block is not None else None
        return [r for r in preflight_lint.object_rows(dict(tracks=[track]), lambda k, n: preset)]

    def test_no_block_no_row(self):
        self.assertEqual(self._rows(None), [])

    def test_valid_block_passes(self):
        self.assertEqual([r[0] for r in self._rows(BLOCK)], ['PASS'])

    def test_bad_block_fails_with_the_track_named(self):
        rows = self._rows(dict(importance=12))
        self.assertEqual([r[:2] for r in rows], [('FAIL', 'preflight.object')])
        self.assertIn('lead', rows[0][2])

    def test_preset_block_is_checked_when_the_track_has_none(self):
        rows = self._rows(None, preset_block=dict(diffuse=-1))
        self.assertEqual([r[0] for r in rows], ['FAIL'])


if __name__ == '__main__':
    unittest.main()
