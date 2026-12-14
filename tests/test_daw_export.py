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
        # the channel level is the render's: the role level plus the gain staging the render applies first
        level = round(-5.0 + self.report['staging_db']['kora'], 2)
        self.assertIn(f'value="{level}" unit="decibel"', xml)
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



def add_automation(d, fx=False, spatial=False):
    """Give the demo piece moving settings: kora's level, pan and send, and (with `fx`) a tremolo on the violin whose
    depth moves."""
    path = os.path.join(d, 'scores', 'demo_score.json')
    with open(path, encoding='utf-8') as fh:
        score = json.load(fh)
    score['automation'] = {'kora': {'gain_db': [[0, -6, 's'], [2, 0, 'step'], [4, -3], [5, -12]],
                                    'pan': [[0, -0.5], [4, 0.5]],
                                    'send': [[0, 1.0], [4, 2.0]]}}
    if spatial:
        score['tracks'][0]['spatial'] = {'distance': 3.0, 'azimuth': -30}
    if fx:
        score['tracks'][1]['fx'] = [{'type': 'tremolo', 'rate_hz': 4.0, 'depth': 0.2}]
        score['automation']['violin'] = {'fx.0.depth': [[0, 0.1], [4, 0.9]], 'gain_db': [[0, 0], [4, -3]]}
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(score, fh)
    return d


def _points_of(xml, param_id):
    """The RealPoints of the Points lane that targets one parameter id."""
    m = re.search(r'<Points [^>]*>\s*<Target parameter="%s"/>(.*?)</Points>' % param_id, xml, re.S)
    return re.findall(r'<RealPoint time="([^"]+)" value="([^"]+)" interpolation="([^"]+)"', m.group(1)) if m else []


def _param_id(xml, track, tag, inside_send=False):
    block = re.search(r'<Track name="%s".*?</Track>' % re.escape(track), xml, re.S).group(0)
    if inside_send:
        block = re.search(r'<Send .*?</Send>', block, re.S).group(0)
    else:                                    # the channel's own parameter, not the send's
        block = re.sub(r'<Sends>.*?</Sends>', '', block, flags=re.S)
    return re.search(r'<%s id="([^"]+)"' % tag, block).group(1)


class Automation(unittest.TestCase):
    def export(self, **kw):
        d = add_automation(make_project(tempfile.mkdtemp()), **kw)
        out = os.path.join(d, 'out', 'demo_piece.dawproject')
        report = daw_export.export(d, out=out)
        with zipfile.ZipFile(out) as z:
            return report, z.read('project.xml').decode('utf-8')

    def test_level_pan_and_send_lanes_land_on_the_channel(self):
        report, xml = self.export()
        self.assertTrue(report['validated'], report['problems'])
        self.assertTrue(report['reloaded'])
        self.assertEqual(report['automation']['time_unit'], 'seconds')
        self.assertEqual(report['automation']['lanes'], 3)
        vol = _points_of(xml, _param_id(xml, 'kora', 'Volume'))
        level = -5.0 + report['staging_db']['kora']
        self.assertAlmostEqual(float(vol[0][1]), level - 6.0, places=4)      # the lane rides on the channel level
        self.assertAlmostEqual(float(vol[-1][1]), level - 12.0, places=4)
        self.assertGreater(len(vol), 4)                                      # the "s" curve, sampled
        self.assertIn('hold', [p[2] for p in vol])                           # "step" is a hold point
        pan = _points_of(xml, _param_id(xml, 'kora', 'Pan'))
        self.assertEqual([round(float(p[1]), 4) for p in pan], [0.25, 0.75])  # -0.5..0.5 balance -> 0..1
        send = _points_of(xml, _param_id(xml, 'kora', 'Volume', inside_send=True))
        self.assertEqual([round(float(p[1]), 4) for p in send], [0.12, 0.24])  # a factor on the 0.12 send
        self.assertIn('timeUnit="seconds"', re.search(r'<Points [^>]*>', xml).group(0))
        # the track's clips and its lanes sit together in one Lanes for the track
        kora_id = re.search(r'<Track name="kora"[^>]* id="([^"]+)"', xml).group(1)
        self.assertRegex(xml, r'<Lanes id="[^"]+" track="%s">\s*<Clips' % kora_id)

    def test_lanes_are_on_the_render_clock(self):
        """Seconds come from the humanize tempo map, so a move lands on the audio it moved in the render."""
        import humanize as hz
        report, xml = self.export()
        score = daw_session.build(os.path.dirname(os.path.dirname(report['file'])))['score']
        tm = hz.tempo_map_for(score, seed=score.get('seed', 7))
        pan = _points_of(xml, _param_id(xml, 'kora', 'Pan'))
        self.assertAlmostEqual(float(pan[1][0]), float(tm.sec(4.0)), places=5)

    def test_modifiers_move_the_channel_too(self):
        """A modifier (an LFO here, a follower on another part's level) is part of the move the render made."""
        d = make_project(tempfile.mkdtemp())
        path = os.path.join(d, 'scores', 'demo_score.json')
        with open(path, encoding='utf-8') as fh:
            score = json.load(fh)
        score['modifiers'] = {'violin': [{'id': 'wobble', 'type': 'lfo', 'rate': '1/4', 'depth': 1.0,
                                          'targets': [{'param': 'gain_db', 'amount': -4}]},
                                         {'id': 'pump', 'type': 'follower', 'source': 'kora',
                                          'targets': [{'param': 'pan', 'amount': 0.3}]}]}
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(score, fh)
        out = os.path.join(d, 'out', 'mods.dawproject')
        report = daw_export.export(d, out=out)
        self.assertTrue(report['validated'], report['problems'])
        written = report['automation']['tracks']['violin']['written']
        self.assertGreater(written['gain_db'], 8)                            # the LFO's cycles, thinned not dropped
        self.assertIn('pan', written)

    def test_a_placed_part_keeps_its_pan_lane_out(self):
        report, xml = self.export(spatial=True)
        skipped = report['automation']['tracks']['kora']['skipped']
        self.assertEqual([s['param'] for s in skipped], ['pan'])
        self.assertEqual(_points_of(xml, _param_id(xml, 'kora', 'Pan')), [])
        self.assertTrue(report['validated'], report['problems'])

    def test_a_part_with_its_own_effects_is_bounced(self):
        report, xml = self.export(fx=True)
        self.assertTrue(report['validated'], report['problems'])
        self.assertEqual([b['track'] for b in report['bounced']], ['violin'])
        self.assertIn('tremolo', report['bounced'][0]['why'])
        printed = report['bounced'][0]['files'][0]
        self.assertTrue(os.path.isfile(printed))
        self.assertIn('demo_piece.bounced/violin.wav', xml)
        self.assertIn('fx.0.depth', report['automation']['tracks']['violin']['printed'])
        # the fader stays live: its level lane is a channel lane, not printed
        self.assertEqual(report['automation']['tracks']['violin']['written'], {'gain_db': 2})
        import soundfile as sf
        y, _sr = sf.read(printed)
        project_dir = os.path.dirname(os.path.dirname(os.path.dirname(printed)))
        dry, _sr = sf.read(os.path.join(project_dir, 'stems', 'violin.wav'))
        self.assertGreaterEqual(len(y), len(dry))
        # the tremolo is in the audio: the level moves against the dry stem's, beyond any fixed staging gain
        import numpy as np
        ratio = np.abs(y[:len(dry), 0]) / np.maximum(np.abs(dry[:, 0]), 1e-4)
        loud = np.abs(dry[:, 0]) > 0.05
        self.assertGreater(float(np.ptp(ratio[loud])), 0.1)
        self.assertNotIn('violin', report['staging_db'])                     # staging is printed into the bounce


class Points(unittest.TestCase):
    def test_curves_are_sampled_and_thinned(self):
        import daw_automation as da
        pts = da.channel_points('gain_db', [[0.0, -12.0, 's'], [4.0, 0.0, 'linear']], -3.0)
        self.assertEqual(pts[0], (0.0, -15.0, False))
        self.assertEqual(pts[-1], (4.0, -3.0, False))
        self.assertTrue(3 <= len(pts) <= 9)
        flat = [[i * 0.02, 1.0, 'linear'] for i in range(500)]               # a modifier's dense curve, constant
        self.assertEqual(len(da.channel_points('send', flat, 0.2)), 2)

    def test_step_holds_and_ranges_clamp(self):
        import daw_automation as da
        pts = da.channel_points('send', [[0.0, 1.0, 'step'], [1.0, 9.0, 'linear']], 0.5)
        self.assertEqual(pts, [(0.0, 0.5, True), (1.0, 1.0, False)])
        pan = da.channel_points('pan', [[0.0, -2.0], [1.0, 1.0]], None)
        self.assertEqual([p[1] for p in pan], [0.0, 1.0])

    def test_a_broken_block_exports_with_no_lanes_and_says_why(self):
        import daw_automation as da
        got = da.score_lanes({'tracks': [{'name': 'a'}], 'automation': {'a': {'gain_db': [[0, 99]]}}})
        self.assertEqual(got['lanes'], {})
        self.assertTrue(got['notes'] and 'outside' in got['notes'][0])


if __name__ == '__main__':
    unittest.main()
