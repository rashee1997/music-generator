# SPDX-License-Identifier: AGPL-3.0-or-later
"""MPE: two notes start together, one bends up, one stays flat. Export, import, check each curve."""
import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import mido
import mpe

SCORE = {'bpm': 120, 'tracks': [{'name': 'lead', 'instrument': 'synth:test', 'notes': [
    {'t': 0, 'd': 2, 'p': 60, 'v': 0.8, 'mpe': {'bend': [[0, 0], [1, 200]]}},
    {'t': 0, 'd': 2, 'p': 64, 'v': 0.8},
]}]}

class Mpe(unittest.TestCase):
    def test_roundtrip_per_note_bends(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.mid')
            self.assertEqual(mpe.write_mpe(SCORE, path), 1)
            mid = mido.MidiFile(path)
            # each note on its own channel
            chans = set()
            for tr in mid.tracks[1:]:
                for msg in tr:
                    if msg.type == 'note_on' and msg.velocity > 0:
                        chans.add(msg.channel)
            self.assertGreaterEqual(len(chans), 2)
            got = mpe.read_mpe(path)
            self.assertEqual(len(got), 1)
            notes = {n['p']: n for n in got[0]['notes']}
            self.assertIn(60, notes); self.assertIn(64, notes)
            bend = notes[60].get('mpe', {}).get('bend') or []
            self.assertTrue(any(abs(c - 200) < 15 for _o, c in bend), bend)
            self.assertNotIn('mpe', notes[64])  # flat note has no curve
    def test_problems_sfz(self):
        score = {'tracks': [{'name': 'a', 'instrument': 'sfz:x', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'mpe': {'bend': [[0, 100]]}}]}]}
        self.assertTrue(mpe.problems(score))
        ok = {'tracks': [{'name': 'a', 'instrument': 'synth:x', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'mpe': {'bend': [[0, 100]]}}]}]}
        self.assertEqual(mpe.problems(ok), [])
    def test_mixer_import_groups_mpe_take_into_one_part(self):
        root = os.path.dirname(HERE)
        for p in (os.path.join(root, 'scripts'), os.path.join(root, 'mixer-ui'), os.path.join(root, 'mixer-ui', 'api')):
            if p not in sys.path:
                sys.path.insert(0, p)
        try:
            import transfer
        except Exception as exc:                                  # noqa: BLE001 - the mixer API needs its own package
            self.skipTest(f'mixer API unavailable: {exc}')
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'm.mid')
            mpe.write_mpe(SCORE, path)
            tracks, _tpq, _bpm, _ts = transfer._read(path)
            self.assertEqual(len(tracks), 1)
            self.assertEqual(len(tracks[0]['notes']), 2)
            keys = tracks[0].get('mpe') or {}
            self.assertEqual(len(keys), 1)
            bend = list(keys.values())[0]['bend']
            self.assertTrue(any(abs(c - 200) < 15 for _o, c in bend), bend)

    def test_no_mpe_notes_still_write(self):
        score = {'bpm': 90, 'tracks': [{'name': 'a', 'instrument': 'synth:x', 'notes': [{'t': 0, 'd': 1, 'p': 60}]}]}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'x.mid')
            self.assertEqual(mpe.write_mpe(score, path), 1)
            self.assertEqual(len(mpe.read_mpe(path)[0]['notes']), 1)

if __name__ == '__main__':
    unittest.main()
