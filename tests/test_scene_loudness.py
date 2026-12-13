"""Step 8 of the immersive plan, the loudness half: an object render (ADM, and the IAMF file made from it) states its
loudness range beside its integrated loudness and true peak, and reports how far the programme sits above its lead
figure, measured on the same stereo fold."""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from mix_engine import dsp_utils  # noqa: E402
from spatial_engine import adm, render  # noqa: E402

SR = 48000
NS = {'e': 'urn:ebu:metadata-schema:ebuCore_2016'}


def _bus(lead_db=-6.0, with_lead=True, seconds=12.0):
    """A pad pair over the whole piece and, optionally, a lead `lead_db` under the pads at the front."""
    rng = np.random.default_rng(3)
    n = int(seconds * SR)
    bus = adm.AdmBus(SR, {}, {'tracks': []})
    for name, az in (('pad L', -30.0), ('pad R', 30.0)):
        bus.objects.append((name, (rng.standard_normal(n) * 0.1).astype(np.float32), az, 0.0, 1.0, None, 'pad'))
    if with_lead:
        lead = (rng.standard_normal(n) * 0.1 * 10 ** (lead_db / 20.0)).astype(np.float32)
        bus.objects.append(('flute', lead, 0.0, 0.0, 1.0, None, 'melody'))
    return bus, bus.result()


class Fold(unittest.TestCase):
    def test_a_role_fold_holds_only_those_objects(self):
        bus, audio = _bus()
        self.assertEqual(bus.roles(), {'pad', 'melody'})
        only = bus.stereo_fold(audio, roles={'melody'})
        np.testing.assert_allclose(only[:, 0], only[:, 1], atol=1e-6)            # the lead is centred
        whole = bus.stereo_fold(audio)
        pads = bus.stereo_fold(audio, roles={'pad'})
        np.testing.assert_allclose(whole, only + pads, atol=1e-5)
        self.assertFalse(np.any(bus.stereo_fold(audio, roles={'bass'})))

    def test_an_unknown_role_is_no_role(self):
        bus = adm.AdmBus(SR, {}, {})
        bus.objects.append(('x', np.zeros(10, np.float32), 0.0, 0.0, 1.0, None, 'not-a-role'))
        self.assertEqual(bus.roles(), set())


class SceneLoudness(unittest.TestCase):
    def test_the_lead_is_measured_against_the_programme(self):
        bus, audio = _bus(lead_db=-6.0)
        m = render._scene_loudness(bus, audio, SR, {'tracks': []})
        self.assertEqual(m['anchor_roles'], ['melody'])
        fold = bus.stereo_fold(audio)
        self.assertAlmostEqual(m['integrated_lufs'], dsp_utils.lufs(fold, SR), places=6)
        # two pads at the lead's level + 6 dB, plus the lead: programme minus lead = 10 log10(1 + 2 * 4) = 9.5 LU
        self.assertAlmostEqual(m['anchor_ratio_lu'], 10 * np.log10(9.0), delta=0.3)
        self.assertAlmostEqual(m['anchor_ratio_lu'], m['integrated_lufs'] - m['anchor_lufs'], places=9)
        self.assertGreaterEqual(m['loudness_range_lu'], 0.0)
        self.assertLess(m['loudness_range_lu'], 2.0)                             # steady noise: next to no range

    def test_no_lead_is_no_ratio(self):
        bus, audio = _bus(with_lead=False)
        m = render._scene_loudness(bus, audio, SR, {'tracks': []})
        self.assertEqual(m['anchor_roles'], [])
        self.assertIsNone(m['anchor_lufs'])
        self.assertIsNone(m['anchor_ratio_lu'])


class Metadata(unittest.TestCase):
    def _lm(self, loudness):
        bus, audio = _bus()
        root = ET.fromstring(bus.xml(len(audio), SR, loudness))
        return root.find('.//e:audioProgramme/e:loudnessMetadata', NS), bus

    def test_the_range_is_written_in_the_standard_order(self):
        lm, bus = self._lm(dict(integrated_lufs=-18.04, loudness_range_lu=7.26, max_true_peak_dbtp=-1.3))
        self.assertEqual([c.tag.split('}')[1] for c in lm],
                         ['integratedLoudness', 'loudnessRange', 'maxTruePeak', 'renderer'])
        self.assertEqual(lm.find('e:loudnessRange', NS).text, '7.3')
        good = bus.xml(SR, SR, dict(integrated_lufs=-18.0, loudness_range_lu=7.3, max_true_peak_dbtp=-1.3))
        self.assertEqual(adm.validate_adm(good, bus.chna()), [])

    def test_an_older_measurement_writes_what_it_had(self):
        lm, _ = self._lm(dict(integrated_lufs=-18.0, max_true_peak_dbtp=-1.0))
        self.assertEqual([c.tag.split('}')[1] for c in lm], ['integratedLoudness', 'maxTruePeak', 'renderer'])

    def test_a_negative_range_is_refused(self):
        bus, audio = _bus()
        xml = bus.xml(len(audio), SR, dict(integrated_lufs=-18.0, loudness_range_lu=-1.0))
        self.assertTrue(any('loudnessRange' in p for p in adm.validate_adm(xml, bus.chna())), adm.validate_adm(
            xml, bus.chna()))


class EndToEnd(unittest.TestCase):
    def test_an_adm_render_reports_and_writes_the_figures(self):
        import json
        import os
        import tempfile
        t = np.arange(SR * 4) / SR
        score = dict(title='t', bpm=90, tracks=[
            dict(name='cello', role='melody', instrument='cello', notes=[dict(t=0, d=1, v=100)]),
            dict(name='pad', role='pad', instrument='strings', notes=[dict(t=0, d=1, v=100)])])
        stems = {'cello': 0.1 * np.sin(2 * np.pi * 220.0 * t), 'pad': 0.1 * np.sin(2 * np.pi * 330.0 * t)}
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'master_adm.wav')
            out = render.render_deliverable(score, stems, 'adm_bw64', path, SR)
            report = json.load(open(str(out) + '.adm_report.json'))
            self.assertEqual(adm.validate_file(str(out)), [])
            with open(str(out), 'rb') as fh:
                raw = fh.read()
        self.assertEqual(report['anchor_roles'], ['melody'])
        self.assertIsNotNone(report['anchor_ratio_lu'])
        self.assertLess(abs(report['anchor_ratio_lu']), 20.0)
        self.assertIn(f"<loudnessRange>{report['loudness_range_lu']:.1f}</loudnessRange>".encode(), raw)


if __name__ == '__main__':
    unittest.main()
