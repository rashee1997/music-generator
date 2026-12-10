"""Notation export: valid MusicXML measures and a MIDI file that carries tuning and dynamics."""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import notation_export  # noqa: E402


def score(notes, **kw):
    s = dict(title='Test', bpm=120, ts=[4, 4], key='C', mode='major',
             tracks=[dict(name='lead', instrument='flute', role='melody', notes=notes)])
    s.update(kw)
    return s


class MusicXML(unittest.TestCase):
    def write(self, s):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 's.musicxml')
        notation_export.write_musicxml(s, p)
        return ET.parse(p).getroot()

    def test_measures_and_pitches(self):
        root = self.write(score([dict(t=0, d=4, p=60, v=0.8), dict(t=4, d=1, p=64, v=0.8),
                                 dict(t=5, d=3, p=67, v=0.8)]))
        self.assertEqual(root.tag, 'score-partwise')
        measures = root.findall('./part/measure')
        self.assertEqual(len(measures), 2)
        steps = [n.findtext('./pitch/step') for n in measures[0].findall('note') if n.find('pitch') is not None]
        self.assertIn('C', steps)
        steps2 = [n.findtext('./pitch/step') for n in measures[1].findall('note') if n.find('pitch') is not None]
        self.assertEqual(steps2, ['E', 'G'])

    def test_a_note_across_the_barline_is_tied(self):
        root = self.write(score([dict(t=3, d=2, p=60, v=0.8)]))
        ties = [n.find('tie').get('type') for m in root.findall('./part/measure') for n in m.findall('note')
                if n.find('tie') is not None]
        self.assertEqual(ties, ['start', 'stop'])

    def test_a_rest_fills_the_silence(self):
        root = self.write(score([dict(t=2, d=1, p=60, v=0.8)]))
        rests = [n for n in root.findall('./part/measure')[0].findall('note') if n.find('rest') is not None]
        self.assertTrue(rests)

    def test_key_signature_follows_the_mode(self):
        self.assertEqual(notation_export.key_fifths('D', 'aeolian'), -1)
        self.assertEqual(notation_export.key_fifths('G', 'major'), 1)

    def test_no_pitched_tracks_is_an_error(self):
        s = score([])
        with self.assertRaises(ValueError):
            self.write(s)


class Midi(unittest.TestCase):
    def test_pitch_bends_and_dynamics_are_written(self):
        import pretty_midi
        s = score([dict(t=0, d=1, p=60, v=0.8, c=25)], dynamics=[[0.0, 0.9]])
        p = os.path.join(tempfile.mkdtemp(), 's.mid')
        notation_export.write_midi(s, p, expressive=True)
        pm = pretty_midi.PrettyMIDI(p)
        self.assertTrue(any(b.pitch for b in pm.instruments[0].pitch_bends))
        self.assertTrue(any(c.number == 11 for c in pm.instruments[0].control_changes))

    def test_a_plain_export_carries_notes_only(self):
        import pretty_midi
        s = score([dict(t=0, d=1, p=60, v=0.8, c=25)])
        p = os.path.join(tempfile.mkdtemp(), 's.mid')
        notation_export.write_midi(s, p, expressive=False)
        pm = pretty_midi.PrettyMIDI(p)
        self.assertEqual(len(pm.instruments[0].pitch_bends), 0)
        self.assertEqual(len(pm.instruments[0].control_changes), 0)

    def _read(self, s, **kw):
        import mido
        p = os.path.join(tempfile.mkdtemp(), 's.mid')
        n = notation_export.write_midi(s, p, **kw)
        mid = mido.MidiFile(p)
        rows, tick = [], 0
        for m in mid.tracks[0]:
            tick += m.time
            rows.append((round(tick / mid.ticks_per_beat, 6), m))
        return mid, rows, p, n

    def test_editable_format_one_track_per_part(self):
        """A DAW needs one named track per part, not one baked line."""
        s = score([dict(t=0, d=1, p=60, v=0.8)], tracks=[
            dict(name='lead', instrument='flute', role='melody', notes=[dict(t=0, d=1, p=72, v=0.8)]),
            dict(name='bass', instrument='cello', role='bass', notes=[dict(t=0, d=2, p=36, v=0.8)])])
        mid, _rows, _p, n = self._read(s)
        self.assertEqual(mid.type, 1)
        self.assertEqual(n, 2)
        self.assertEqual([t.name for t in mid.tracks[1:]], ['lead', 'bass'])

    def test_the_meter_plan_is_the_file_grid(self):
        """6/8 then 7/8: the bar lines a DAW draws must be the score's, not a default 4/4."""
        s = score([dict(t=0, d=3, p=60, v=0.8)], ts=[6, 8], meter_plan=[
            dict(at_beat=0, num=6, den=8), dict(at_beat=9, num=7, den=8)])
        _mid, rows, _p, _n = self._read(s)
        ts = [(beat, m.numerator, m.denominator) for beat, m in rows if m.type == 'time_signature']
        self.assertEqual(ts, [(0.0, 6, 8), (9.0, 7, 8)])
        self.assertTrue(any(m.type == 'key_signature' for _b, m in rows))

    def test_sections_and_hits_are_markers_on_the_bar(self):
        s = score([dict(t=0, d=3, p=60, v=0.8)], ts=[3, 4], hits_at=[6], plan=dict(sections=[
            dict(name='A', start_bar=1), dict(name='B', start_bar=3)]))
        _mid, rows, _p, _n = self._read(s)
        marks = {m.text: beat for beat, m in rows if m.type == 'marker'}
        self.assertEqual(marks['A'], 0.0)
        self.assertEqual(marks['B'], 6.0)
        self.assertIn('hit 1', marks)

    def test_the_tempo_map_is_written_and_the_beats_do_not_move(self):
        """A ritardando is set_tempo events at the score's beats; notes stay on the beat grid."""
        import pretty_midi
        s = score([dict(t=0, d=1, p=60, v=0.8), dict(t=8, d=1, p=62, v=0.8)],
                  tempo_points=[[0, 120], [8, 60]])
        _mid, rows, p, _n = self._read(s)
        tempos = [(beat, round(60e6 / m.tempo)) for beat, m in rows if m.type == 'set_tempo']
        self.assertEqual(tempos[:2], [(0.0, 120), (8.0, 60)])
        pm = pretty_midi.PrettyMIDI(p)
        self.assertAlmostEqual(pm.instruments[0].notes[1].start, 8 * 60.0 / 120, places=3)

    def test_every_part_gets_its_own_file_with_the_same_meta(self):
        import mido
        s = score([dict(t=0, d=3, p=60, v=0.8)], ts=[6, 8], plan=dict(sections=[dict(name='A', start_bar=1)]),
                  tracks=[dict(name='lead', instrument='flute', role='melody', notes=[dict(t=0, d=3, p=60, v=0.8)]),
                          dict(name='pad', instrument='strings', role='pad', notes=[dict(t=0, d=3, p=48, v=0.8)])])
        d = tempfile.mkdtemp()
        notation_export.write_midi(s, os.path.join(d, 'piece.mid'), split_dir=os.path.join(d, 'stems'))
        files = sorted(os.listdir(os.path.join(d, 'stems')))
        self.assertEqual(files, ['piece__lead.mid', 'piece__pad.mid'])
        mid = mido.MidiFile(os.path.join(d, 'stems', files[0]))
        self.assertEqual(len(mid.tracks), 2)
        self.assertEqual([(m.numerator, m.denominator) for m in mid.tracks[0] if m.type == 'time_signature'], [(6, 8)])
        self.assertEqual([m.text for m in mid.tracks[0] if m.type == 'marker'], ['A'])


if __name__ == '__main__':
    unittest.main()
