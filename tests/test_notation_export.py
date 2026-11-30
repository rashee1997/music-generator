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


if __name__ == '__main__':
    unittest.main()
