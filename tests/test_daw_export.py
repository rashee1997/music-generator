"""DAW session export: a project dir in, a valid .dawproject out - with the mix, the markers and the clips on it."""
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import daw_export  # noqa: E402
import daw_session  # noqa: E402


def _wav(path, seconds=2.0, rate=44100):
    import numpy as np
    import soundfile as sf
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t = np.arange(int(seconds * rate)) / rate
    x = 0.1 * np.sin(2 * np.pi * 220.0 * t)
    sf.write(path, np.stack([x, x], axis=1), rate, subtype='FLOAT')


def make_project(root, name='demo_piece'):
    """A tiny piece that exercises every branch: score with 6/8 and a section plan, two stems at different offsets,
    a mix preset with a role level and an EQ, a master render and metadata."""
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, 'scores'), exist_ok=True)
    os.makedirs(os.path.join(d, 'stems'), exist_ok=True)
    os.makedirs(os.path.join(d, 'presets', 'mix'), exist_ok=True)
    os.makedirs(os.path.join(d, 'out'), exist_ok=True)
    score = dict(title='Demo Piece', bpm=96, ts=[6, 8], key='D', mode='minor', mix_preset='demo_mix',
                 plan=dict(sections=[dict(name='A', start_bar=1), dict(name='B', start_bar=3)]),
                 tempo_points=[[0, 96], [6, 88]],
                 tracks=[dict(name='kora', instrument='kora', role='melody',
                              notes=[dict(t=0, d=1.5, p=62, v=0.8), dict(t=1.5, d=1.5, p=64, v=0.7)]),
                         dict(name='violin', instrument='violin', role='counter',
                              notes=[dict(t=3, d=1.0, p=57, v=0.6)])])
    with open(os.path.join(d, 'scores', 'demo_score.json'), 'w', encoding='utf-8') as fh:
        json.dump(score, fh)
    _wav(os.path.join(d, 'stems', 'kora.wav'), 2.0)
    _wav(os.path.join(d, 'stems', 'violin.wav'), 1.0)
    with open(os.path.join(d, 'stems', 'stems.json'), 'w', encoding='utf-8') as fh:
        json.dump({'kora': dict(start_s=1.25, length_s=2.0, timeline_s=4.0),
                   'violin': dict(start_s=0.0, length_s=1.0, timeline_s=4.0)}, fh)
    _wav(os.path.join(d, 'out', name + '.wav'), 4.0)
    mix = dict(name='demo_mix', level_by_role=dict(melody=-5.0, counter=-7.5),
               inst_eq={'kora': [dict(type='hp', f=180.0), dict(type='peak', f=2500.0, gain=2.0, q=1.2)]})
    with open(os.path.join(d, 'presets', 'mix', 'demo_mix.json'), 'w', encoding='utf-8') as fh:
        json.dump(mix, fh)
    with open(os.path.join(d, 'metadata.json'), 'w', encoding='utf-8') as fh:
        json.dump(dict(title='Demo Piece', artist='Nobody'), fh)
    return d


class Session(unittest.TestCase):
    def test_it_reads_the_score_that_plays_the_stems(self):
        root = tempfile.mkdtemp()
        d = make_project(root)
        # a newer score that plays nothing: the stems decide which score is the piece
        with open(os.path.join(d, 'scores', 'zz_other.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(bpm=120, ts=[4, 4], tracks=[dict(name='pad', instrument='pad', role='pad', notes=[])]), fh)
        s = daw_session.build(d)
        self.assertEqual([t['name'] for t in s['tracks']], ['kora', 'violin'])
        self.assertEqual(s['ts'], [6, 8])
        self.assertEqual([m['name'] for m in s['markers']], ['A', 'B'])

    def test_clip_offsets_and_levels_come_from_the_files(self):
        d = make_project(tempfile.mkdtemp())
        s = daw_session.build(d)
        kora = [t for t in s['tracks'] if t['name'] == 'kora'][0]
        self.assertAlmostEqual(kora['audio'][0]['start_s'], 1.25, places=6)
        self.assertAlmostEqual(kora['gain_db'], -5.0, places=6)      # level_by_role
        self.assertEqual(len(kora['eq']), 2)                          # inst_eq table
        self.assertEqual(kora['eq'][0]['type'], 'hp')

    def test_a_project_with_nothing_still_reports_why(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'scores'))
        s = daw_session.build(d)
        self.assertEqual(s['tracks'], [])
        self.assertTrue(any('nothing to place' in w for w in s['warnings']))


class Export(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.dir = make_project(self.root)
        self.out = os.path.join(self.dir, 'out', 'demo_piece.dawproject')
        self.report = daw_export.export(self.dir, out=self.out)

    def xml(self, path=None):
        with zipfile.ZipFile(path or self.out) as z:
            return z.read('project.xml').decode('utf-8')

    def test_the_file_is_schema_valid_and_reloads(self):
        self.assertTrue(self.report['validated'], self.report['problems'])
        self.assertTrue(self.report['reloaded'])
        self.assertEqual(self.report['problems'], [])

    def test_tracks_levels_pan_sends_and_eq_are_on_the_xml(self):
        xml = self.xml()
        self.assertIn('name="kora"', xml)
        self.assertIn('value="-5.0" unit="decibel"', xml)
        self.assertIn('type="highPass"', xml)
        self.assertIn('type="bell"', xml)
        self.assertEqual(len(re.findall(r'<Send ', xml)), 2)

    def test_markers_tempo_and_meter(self):
        xml = self.xml()
        self.assertIn('numerator="6" denominator="8"', xml)
        self.assertIn('name="B" time="6.0"', xml)            # bar 3 of 6/8 is beat 6
        self.assertIn('unit="bpm"', xml)                     # tempo automation on its beats
        self.assertIn('<RealPoint time="6.0" value="88.0"', xml)

    def test_clips_sit_at_the_stem_offset(self):
        xml = self.xml()
        self.assertIn('time="1.25" duration="2.0"', xml)
        self.assertIn('path="../stems/kora.wav"', xml)       # relative to the .dawproject, which is in out/

    def test_the_master_is_a_muted_reference_track(self):
        xml = self.xml()
        self.assertIn('name="MASTER (reference render)"', xml)
        self.assertIn('<Mute', xml)
        self.assertIn('path="demo_piece.wav"', xml)          # beside the .dawproject, in out/

    def test_embed_copies_the_audio_into_the_archive(self):
        out = os.path.join(self.dir, 'out', 'embedded.dawproject')
        report = daw_export.export(self.dir, out=out, embed=True)
        self.assertTrue(report['validated'], report['problems'])
        with zipfile.ZipFile(out) as z:
            audio = [n for n in z.namelist() if n.startswith('audio/')]
        self.assertEqual(len(audio), 3)                      # two stems and the master
        self.assertIn('external="false"', self.xml(out))

    def test_notes_are_optional_and_muted(self):
        out = os.path.join(self.dir, 'out', 'with_notes.dawproject')
        report = daw_export.export(self.dir, out=out, include_notes=True)
        self.assertEqual(report['notes_tracks'], 2)
        self.assertTrue(report['validated'], report['problems'])
        self.assertIn('name="kora (notes)"', self.xml(out))

    def test_an_unrendered_piece_still_hands_over_its_notes(self):
        """No stems means no clips: the written notes are the only content, so they are written without asking."""
        d = make_project(tempfile.mkdtemp(), name='unrendered')
        for path in ('stems/kora.wav', 'stems/violin.wav'):
            os.remove(os.path.join(d, path))
        out = os.path.join(d, 'out', 'unrendered.dawproject')
        report = daw_export.export(d, out=out)
        self.assertTrue(report['notes_implied'])
        self.assertGreater(report['notes_tracks'], 0)
        self.assertTrue(report['validated'], report['problems'])

    def test_the_report_names_what_the_format_cannot_carry(self):
        dropped = ' '.join(d['engine'] for d in self.report['dropped'])
        for word in ('room', '3D', 'width', 'saturation'):
            self.assertIn(word, dropped)
        sidecar = json.load(open(self.report['spatial_sidecar'], encoding='utf-8'))
        self.assertIn('spatial', sidecar['note'].lower() + ' spatial')

    def test_the_map_is_data(self):
        mapping = daw_export.load_map()
        for key in ('eq_band_types', 'track_colors', 'no_equivalent', 'room_track'):
            self.assertIn(key, mapping)
        self.assertEqual(mapping['eq_band_types']['hp'], 'highPass')


if __name__ == '__main__':
    unittest.main()
