"""The immersive fixes: speaker stereo master, 3D opt-in by role, the ADM room bed, IAMF headphones mode, binaural at
48 kHz and choir head cues that are not heard twice."""
import importlib.util
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import spatial_choice_gate as scg  # noqa: E402
from spatial_engine import adm, iamf, pan  # noqa: E402

SR = 48000
NS = {'e': 'urn:ebu:metadata-schema:ebuCore_2016'}
HAS_MIXER = importlib.util.find_spec('pedalboard') is not None


class Defaults(unittest.TestCase):
    def test_stereo_master_is_the_speaker_decode(self):
        imm = json.loads((ROOT / 'references/data/mix_defaults.json').read_text(encoding='utf-8'))['immersive']
        self.assertEqual(imm['stereo_decode'], 'speakers')
        self.assertTrue(imm['speaker_height_cue'])
        for role in ('bass', 'drum', 'vocal', 'environment'):
            self.assertIn(role, imm['binaural_off_roles'])


@unittest.skipUnless(HAS_MIXER, 'the mixer needs pedalboard')
class OptIn(unittest.TestCase):
    def test_head_filter_only_on_headphones_and_by_role(self):
        from mix_engine import placement
        imm = dict(enabled=True, binaural_off_roles=['bass', 'environment'])
        hp = dict(imm, _headphones=True)
        part = lambda role, **sp: dict(role=role, spatial=dict(azimuth=40, **sp))   # noqa: E731
        self.assertFalse(placement.head_filtered(part('pad'), imm))            # speaker render: never
        self.assertTrue(placement.head_filtered(part('pad'), hp))
        self.assertFalse(placement.head_filtered(part('environment'), hp))     # ambience stays off by default
        self.assertTrue(placement.head_filtered(part('environment', binaural=True), hp))   # unless it asks
        self.assertFalse(placement.head_filtered(part('pad', binaural=False), hp))
        self.assertTrue(placement.head_filtered(part('bass', binaural=True), hp))         # the part's choice wins
        self.assertFalse(placement.head_filtered(part('pad', binaural='CHOOSE'), imm))


class Choice(unittest.TestCase):
    PLACED = staticmethod(lambda tr: dict(azimuth=30.0, elevation=10.0, distance=2.0))

    def _rows(self, *tracks):
        return scg.rows(dict(tracks=list(tracks)), preset_spatial=self.PLACED)

    def test_older_project_warns_and_keeps_the_default(self):
        (row,) = self._rows(dict(name='a'), dict(name='b'))
        self.assertEqual(row[0], 'WARN')

    def test_every_part_chooses_with_a_reason(self):
        ok = self._rows(dict(name='wind', binaural=True, binaural_why='ambience wraps the listener'),
                        dict(name='bass', binaural=False, binaural_why='low end stays centred and solid'))
        self.assertEqual(ok[0][0], 'PASS')
        self.assertIn('wind', ok[0][2])
        for bad in (dict(name='b', binaural='CHOOSE', binaural_why=''),
                    dict(name='b', binaural=True),                       # no reason
                    dict(name='b')):                                     # no choice once another part chose
            rows = self._rows(dict(name='a', binaural=False, binaural_why='centred lead'), bad)
            self.assertEqual(rows[0][0], 'FAIL', bad)

    def test_impossible_placement_fails_only_for_a_3d_part(self):
        far = dict(name='x', spatial=dict(azimuth=270.0, distance=0.0), binaural_why='a mover')
        self.assertEqual(self._rows(dict(far, binaural=True))[0][0], 'FAIL')
        self.assertEqual(self._rows(dict(far, binaural=False))[0][0], 'PASS')

    def test_unplaced_parts_are_not_asked(self):
        self.assertEqual(scg.rows(dict(tracks=[dict(name='a')]), preset_spatial=lambda tr: {}), [])


class StereoPair(unittest.TestCase):
    SPK = [dict(name='L', azimuth=-30.0), dict(name='R', azimuth=30.0)]

    def test_rear_mirrors_to_the_front_instead_of_the_centre(self):
        side = pan._stereo_gains(150.0, self.SPK)      # behind on the right stays on the right
        self.assertGreater(side['R'], 0.99)
        g = pan._stereo_gains(0.0, self.SPK)
        self.assertAlmostEqual(g['L'] ** 2 + g['R'] ** 2, 1.0)
        self.assertAlmostEqual(g['L'], g['R'])


def _bus():
    return adm.AdmBus(SR, dict(enabled=True, adm={}))


class AdmRoom(unittest.TestCase):
    def test_room_bed_has_height_and_surround(self):
        els = [s[2] for s in adm.ROOM]
        azs = [abs(s[1]) for s in adm.ROOM]
        self.assertEqual(len(adm.ROOM), 8)
        self.assertGreater(max(els), 0.0)              # height layer
        self.assertGreater(max(azs), 90.0)             # surround layer

    def test_spread_keeps_the_return_power(self):
        rng = np.random.default_rng(3)
        ret = (rng.standard_normal((SR, 2)) * 0.05).astype(np.float32)
        bed = adm.spread_return(ret, SR)
        self.assertEqual(bed.shape, (SR, 8))
        self.assertAlmostEqual(float(np.sum(bed.astype(float) ** 2)) / float(np.sum(ret.astype(float) ** 2)), 1.0,
                               delta=0.05)

    def test_file_carries_absolute_distance_and_validates(self):
        bus = _bus()
        bus.objects.append(('near', np.ones(4800, np.float32) * 0.1, 0.0, 0.0, 2.0, None, 'melody'))
        bus.objects.append(('far', np.ones(4800, np.float32) * 0.1, 30.0, 0.0, 8.0, None, 'pad'))
        bus.add_reverb(np.full((4800, 2), 0.01, np.float32))
        out = bus.result()
        self.assertEqual(out.shape, (4800, 2 + 8))
        xml = bus.xml(len(out), SR)
        self.assertEqual(adm.validate_adm(xml, bus.chna(), sr=SR, channels=out.shape[1]), [])
        root = ET.fromstring(xml)
        packs = [p for p in root.findall('.//e:audioPackFormat', NS) if p.get('absoluteDistance')]
        self.assertTrue(packs)
        self.assertAlmostEqual(float(packs[0].get('absoluteDistance')), 8.0)
        dists = [float(b.text) for b in root.findall(".//e:position[@coordinate='distance']", NS)]
        self.assertTrue(dists and max(dists) <= 1.0 + 1e-9)


class Iamf(unittest.TestCase):
    def test_headphones_render_binaural_by_default(self):
        self.assertIn('HEADPHONES_RENDERING_MODE_BINAURAL', iamf.textproto(SR, SR))
        self.assertIn('HEADPHONES_RENDERING_MODE_STEREO', iamf.textproto(SR, SR, headphones='stereo'))
        with self.assertRaises(ValueError):
            iamf.textproto(SR, SR, headphones='surround')


class BinauralRate(unittest.TestCase):
    def test_a_48k_mix_is_placed_at_the_set_rate_and_returned_at_its_own(self):
        try:
            from spatial_hrtf import binaural
        except ImportError as e:            # the head-set reader needs h5py and friends
            self.skipTest(str(e))
        seen = []

        @binaural._at_set_rate
        def fake(x, sr=binaural.SR):
            seen.append(sr)
            return np.stack([x, x], axis=1)
        x = np.sin(np.linspace(0, 200, SR))
        y = fake(x, sr=SR)
        self.assertEqual(seen, [binaural.SR])
        self.assertEqual(y.shape, (SR, 2))
        self.assertLess(float(np.max(np.abs(y[1000:-1000, 0] - x[1000:-1000]))), 0.02)


class ChoirCues(unittest.TestCase):
    def test_zero_shadow_leaves_the_far_ear_untouched(self):
        from vocal_engine import binaural as vb
        E = dict(itd_ms=0.0, head_shadow_db=0.0, head_shadow_hz=2000.0, reflection_taps=0, reflection_ms=[5, 9],
                 reflection_gain=0.0, reflection_lp_hz=4000.0)
        x = np.random.default_rng(1).standard_normal(4800)
        left, right, cues = vb.place(x, 0.8, SR, E, np.random.default_rng(2), n_total=1)
        np.testing.assert_allclose(left, np.sqrt(0.5 * 0.2) * x)   # plain constant-power pan, no darkening
        self.assertEqual(cues['shadow_db'], 0.0)


if __name__ == '__main__':
    unittest.main()
