"""Step 8 of the immersive plan, the stream half: the 7.1.4 bed is written as one IAMF stream with four scalable
layers (stereo, 3.1.2, 7.1.2, 7.1.4) through the external AOMedia iamf-tools. The textproto, the channel labels and
the layer check run without the tool; the encode, read-back and decode tests run when IAMF_ENCODER points at a
built encoder_main (probe_main and decoder_main next to it)."""
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import presets  # noqa: E402
from spatial_engine import iamf, render  # noqa: E402

SR = 48000
ENCODER = os.environ.get('IAMF_ENCODER')


class Textproto(unittest.TestCase):
    def test_four_layers_smallest_first(self):
        text = iamf.textproto(SR * 3, SR)
        layouts = re.findall(r'loudspeaker_layout: LOUDSPEAKER_LAYOUT_(\w+)', text)
        self.assertEqual(layouts, ['STEREO', '3_1_2_CH', '7_1_2_CH', '7_1_4_CH'])
        systems = re.findall(r'sound_system: SOUND_SYSTEM_(\w+)', text)
        self.assertEqual(systems, ['A_0_2_0', '11_2_3_0', '10_2_7_0', 'J_4_7_0'])
        self.assertIn('audio_substream_ids: [0, 1, 2, 3, 4, 5, 6]', text)
        self.assertEqual(text.count('LOUDNESS_INFO_TYPE_TRUE_PEAK'), 4)
        self.assertIn('is_valid: true', text)

    def test_twelve_labels_in_bed_order(self):
        labels = re.findall(r'channel_id: (\d+) channel_label: CHANNEL_LABEL_(\w+)', iamf.textproto(SR, SR))
        self.assertEqual([int(i) for i, _ in labels], list(range(12)))
        self.assertEqual([lab for _, lab in labels], [iamf.LABELS[c] for c in iamf.ORDER])
        self.assertEqual(sorted(iamf.DECODED), list(range(12)))

    def test_end_padded_to_a_whole_frame(self):
        for n, trim in ((iamf.FRAME * 10, 0), (iamf.FRAME * 10 + 1, iamf.FRAME - 1), (144000, 384)):
            self.assertIn(f'samples_to_trim_at_end: {trim}', iamf.textproto(n, SR))

    def test_rate_must_be_an_lpcm_rate(self):
        self.assertIn('parameter_rate: 44100', iamf.textproto(SR, 44100))
        with self.assertRaises(ValueError):
            iamf.textproto(SR, 22050)

    def test_no_anchor_is_written(self):
        self.assertNotIn('anchor', iamf.textproto(SR, SR).lower())


class Targets(unittest.TestCase):
    def test_preset_names_the_bed_and_the_chain(self):
        tgt = presets.get('outputs', 'iamf')
        self.assertEqual(tgt['bed'], 'immersive_7_1_4')
        self.assertEqual(tuple(tgt['layers']), iamf.LAYERS)
        iamf.check_target(presets.get('outputs', tgt['bed']), tgt['layers'])

    def test_other_beds_and_chains_are_refused(self):
        with self.assertRaises(ValueError) as ctx:
            iamf.check_target({'channel_order': ['FL', 'FR']})
        self.assertIn('7.1.4', str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            iamf.check_target({'channel_order': list(iamf.ORDER)}, ['stereo', '7.1.4'])
        self.assertIn('3.1.2', str(ctx.exception))

    def test_over_ceiling_uses_the_true_peak(self):
        layers = [dict(layout=n, integrated_lufs=-20.0, digital_peak_dbfs=-3.0, true_peak_dbtp=tp)
                  for n, tp in zip(iamf.LAYERS, (-0.4, -2.0, -3.0, None))]
        self.assertAlmostEqual(iamf.over_ceiling(layers, -1.0), 0.6)


class GateRow(unittest.TestCase):
    def _rows(self, report):
        import json
        import spatial_gate
        work = tempfile.mkdtemp(prefix='iamf_gate_')
        self.addCleanup(shutil.rmtree, work, True)
        path = os.path.join(work, 'master.iamf')
        if report is not None:
            with open(path + '.iamf_report.json', 'w', encoding='utf-8') as fh:
                json.dump(report, fh)
        out = []
        spatial_gate.iamf_layer_rows(path, 'iamf', {'true_peak_dbtp': -1.0}, out)
        return [(lvl, name) for lvl, name, _ in out]

    @staticmethod
    def _report(top_peak=-3.0, validated=True):
        return dict(iamf_validated=validated, iamf_validation='checked',
                    layers=[dict(layout=n, integrated_lufs=-18.0, digital_peak_dbfs=-4.0, true_peak_dbtp=tp)
                            for n, tp in zip(iamf.LAYERS, (top_peak, -4.0, -4.0, -4.0))])

    def test_row_is_registered(self):
        import gate_profiles
        self.assertIn('iamf.layers', gate_profiles.ROWS)

    def test_pass_fail_and_warn(self):
        self.assertEqual(self._rows(self._report()), [('PASS', 'iamf.layers')])
        self.assertEqual(self._rows(self._report(top_peak=-0.5)), [('FAIL', 'iamf.layers')])
        self.assertEqual(self._rows(self._report(validated=False)), [('FAIL', 'iamf.layers')])
        self.assertEqual(self._rows(self._report(validated=None)), [('WARN', 'iamf.layers')])
        self.assertEqual(self._rows(None), [('WARN', 'iamf.layers')])


def _bed(level, seconds=3.0):
    """Twelve channels of one tone, every bed channel in phase, so the stereo layer sums them."""
    t = np.arange(int(seconds * SR)) / SR
    tone = (level * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32)
    bed = np.repeat(tone[:, None], 12, axis=1)
    bed[:, 3] *= 0.1
    return bed


@unittest.skipUnless(ENCODER and os.path.isfile(ENCODER), 'IAMF_ENCODER is not set to a built encoder_main')
class Stream(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix='iamf_test_')

    def tearDown(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def test_quiet_bed_is_kept_and_decodes_back(self):
        bed = _bed(0.05)
        out = os.path.join(self.work, 'm.iamf')
        path, sent, fields = iamf.deliver(bed, SR, out, os.path.join(self.work, 'w'), ENCODER, -1.0)
        with open(path, 'rb') as fh:
            head = fh.read(12)
        self.assertEqual(head[0] >> 3, 31)          # an IA sequence header opens the stream
        self.assertIn(b'iamf', head[1:8])
        self.assertEqual([lay['layout'] for lay in fields['layers']], list(iamf.LAYERS))
        self.assertEqual(fields['layer_trim_db'], 0.0)
        self.assertTrue(np.array_equal(sent, bed))
        self.assertTrue(fields['iamf_validated'], fields['iamf_validation'])
        self.assertLessEqual(fields['top_layer_max_error_lsb'], iamf.MAX_LSB)

    def test_a_layer_over_the_ceiling_turns_the_bed_down_once(self):
        bed = _bed(0.3)
        out = os.path.join(self.work, 'm.iamf')
        path, sent, fields = iamf.deliver(bed, SR, out, os.path.join(self.work, 'w'), ENCODER, -1.0)
        self.assertGreater(fields['layer_trim_db'], 0.0)
        self.assertLess(float(np.max(np.abs(sent))), float(np.max(np.abs(bed))))
        self.assertLessEqual(iamf.over_ceiling(fields['layers'], -1.0), 0.0)
        self.assertTrue(fields['iamf_validated'], fields['iamf_validation'])

    def test_render_deliverable_writes_stream_and_report(self):
        import json
        t = np.arange(SR * 3) / SR
        score = dict(title='t', bpm=90, tracks=[
            dict(name='cello', role='melody', instrument='cello', notes=[dict(t=0, d=1, v=100)]),
            dict(name='pad', role='pad', instrument='strings', notes=[dict(t=0, d=1, v=100)])])
        stems = {'cello': 0.1 * np.sin(2 * np.pi * 220.0 * t), 'pad': 0.1 * np.sin(2 * np.pi * 330.0 * t)}
        out = render.render_deliverable(score, stems, 'iamf', os.path.join(self.work, 'master.iamf'), SR)
        with open(str(out) + '.iamf_report.json', encoding='utf-8') as fh:
            report = json.load(fh)
        self.assertEqual(report['bed'], 'immersive_7_1_4')
        self.assertEqual(len(report['layers']), 4)
        self.assertTrue(report['iamf_validated'], report['iamf_validation'])
        self.assertIsNone(report['anchored_loudness'])
        self.assertLessEqual(max(lay['true_peak_dbtp'] for lay in report['layers']), -1.0)
        import spatial_gate
        rows = []
        spatial_gate.iamf_rows(score, out, rows)
        got = {name: lvl for lvl, name, _ in rows}
        self.assertEqual(got['iamf.container'], 'PASS')
        self.assertEqual(got['iamf.layers'], 'PASS')


if __name__ == '__main__':
    unittest.main()
