"""Markers, the loop region and section moves in the score (scripts/score_ops.py).
Run: python -m unittest tests.test_score_ops
"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import automation             # noqa: E402
import score_ops as so        # noqa: E402


def piece():
    """Three 2-bar sections in 4/4 (A bars 1-2, B 3-4, C 5-6), one note per bar on each of two parts."""
    notes = lambda p: [{'t': float(i * 4), 'd': 4.0, 'p': p + i, 'v': 80} for i in range(6)]
    return {
        'bpm': 120, 'ts': [4, 4], 'humanize': 'tight', 'rubato': 0.0,
        'tracks': [{'name': 'pad', 'role': 'pad', 'instrument': 'strings', 'notes': notes(48)},
                   {'name': 'lead', 'role': 'melody', 'instrument': 'flute', 'notes': notes(72)}],
        'plan': {'sections': [{'name': 'A', 'start_bar': 1, 'end_bar': 2, 'energy': 0.3},
                              {'name': 'B', 'start_bar': 3, 'end_bar': 4, 'energy': 0.8},
                              {'name': 'C', 'start_bar': 5, 'end_bar': 6, 'energy': 0.5}]},
        'automation': {'pad': {'gain_db': [[0, -12], [10, 0, 's'], {'section': 'C', 'edge': 'start', 'v': -3},
                                           {'bar': 6, 'v': -20}]}},
        'hits_at': [9.0, 17.0],
        'markers': [{'beat': 10, 'name': 'door'}, {'bar': 6, 'name': 'last bar'}],
        'loop': {'a': 8, 'b': 16},
        'tempo_points': [[0, 120], [16, 100]],
    }


def pitches(s, track='pad'):
    return [n['p'] for t in s['tracks'] if t['name'] == track for n in t['notes']]


def sec_bars(s):
    return [(x['name'], x['start_bar'], x['end_bar']) for x in s['plan']['sections']]


class MarkersAndLoop(unittest.TestCase):
    def test_markers_by_beat_and_by_bar(self):
        self.assertEqual(so.markers(piece()), [{'beat': 10.0, 'name': 'door'}, {'beat': 20.0, 'name': 'last bar'}])
        self.assertEqual(so.loop(piece()), (8.0, 16.0))
        self.assertEqual(so.problems(piece()), [])

    def test_bad_markers_and_loop_are_named(self):
        bad = dict(piece(), markers=[{'name': 'x'}, {'beat': -1}], loop={'a': 8, 'b': 4})
        msgs = ' '.join(so.problems(bad))
        self.assertIn('markers[0]', msgs)
        self.assertIn('markers[1]', msgs)
        self.assertIn('loop', msgs)


    def test_preflight_row(self):
        import preflight_lint
        self.assertEqual(preflight_lint.marker_rows({'tracks': []}), [])
        rows = preflight_lint.marker_rows(piece())
        self.assertEqual(rows[-1][:2], ('PASS', 'preflight.markers'))
        rows = preflight_lint.marker_rows(dict(piece(), loop={'a': 8, 'b': 2}))
        self.assertEqual(rows[0][:2], ('FAIL', 'preflight.markers'))


class SectionMoves(unittest.TestCase):
    def test_delete_takes_the_bars_out_of_every_part(self):
        s = so.apply(piece(), dict(op='delete', section='B'))
        self.assertEqual(pitches(s), [48, 49, 52, 53])
        self.assertEqual(pitches(s, 'lead'), [72, 73, 76, 77])
        self.assertEqual([n['t'] for n in s['tracks'][0]['notes']], [0, 4, 8, 12])
        self.assertEqual(sec_bars(s), [('A', 1, 2), ('C', 3, 4)])
        self.assertEqual(s['hits_at'], [9.0])                  # the hit in B went; the one in C moved earlier
        self.assertEqual(so.markers(s), [{'beat': 12.0, 'name': 'last bar'}])
        self.assertEqual(automation.problems(s), [])
        # the point placed on section C follows C; the bar-6 point is now bar 4
        lane = s['automation']['pad']['gain_db']
        self.assertIn({'section': 'C', 'edge': 'start', 'v': -3}, lane)
        self.assertIn({'bar': 4, 'v': -20}, lane)
        self.assertNotIn([10, 0, 's'], lane)

    def test_delete_keeps_the_tempo_after_the_join(self):
        s = so.apply(piece(), dict(op='delete', section='A'))
        self.assertEqual(s['tempo_points'][0], [0.0, 110.0])   # the tempo B started at

    def test_copy_lands_right_after_itself_by_default(self):
        s = so.apply(piece(), dict(op='copy', section='A'))
        self.assertEqual(pitches(s), [48, 49, 48, 49, 50, 51, 52, 53])
        self.assertEqual(sec_bars(s), [('A', 1, 2), ('A 2', 3, 4), ('B', 5, 6), ('C', 7, 8)])
        self.assertEqual(s['plan']['sections'][1]['energy'], 0.3)
        self.assertEqual(s['loop'], {'a': 16.0, 'b': 24.0})
        self.assertEqual(s['hits_at'], [17.0, 25.0])
        self.assertEqual(automation.problems(s), [])
        beats = [automation.point(s, p)[0] for p in s['automation']['pad']['gain_db']]
        self.assertEqual(beats, sorted(beats))
        self.assertIn(8.0, beats)                               # the copy of the first point

    def test_copy_to_the_end(self):
        s = so.apply(piece(), dict(op='copy', section='B', before='end'))
        self.assertEqual(sec_bars(s)[-1], ('B 2', 7, 8))
        self.assertEqual(pitches(s)[-2:], [50, 51])

    def test_move_before_another_section(self):
        s = so.apply(piece(), dict(op='move', section='C', before='B'))
        self.assertEqual(pitches(s), [48, 49, 52, 53, 50, 51])
        self.assertEqual(sec_bars(s), [('A', 1, 2), ('C', 3, 4), ('B', 5, 6)])
        lane = s['automation']['pad']['gain_db']
        self.assertIn({'section': 'C', 'edge': 'start', 'v': -3}, lane)
        self.assertEqual(automation.problems(s), [])
        self.assertEqual(so.problems(s), [])

    def test_move_to_the_end(self):
        s = so.apply(piece(), dict(op='move', section='A'))
        self.assertEqual(pitches(s), [50, 51, 52, 53, 48, 49])
        self.assertEqual(sec_bars(s), [('B', 1, 2), ('C', 3, 4), ('A', 5, 6)])

    def test_a_note_ringing_into_a_cut_is_shortened(self):
        sc = piece()
        sc['tracks'][0]['notes'][1]['d'] = 8.0                # bar 2 rings through bar 3
        s = so.apply(sc, dict(op='delete', section='B'))
        self.assertEqual(s['tracks'][0]['notes'][1]['d'], 4.0)

    def test_meter_after_the_join_is_the_music_s(self):
        sc = piece()
        sc['meter_plan'] = [{'at_beat': 0, 'num': 4, 'den': 4}, {'at_beat': 8, 'num': 3, 'den': 4},
                            {'at_beat': 14, 'num': 4, 'den': 4}]
        for t in sc['tracks']:
            t['notes'] = [n for n in t['notes'] if n['t'] < 8]
        s = so.apply(sc, dict(op='copy', section='B'))
        self.assertEqual(s['meter_plan'], [{'at_beat': 0.0, 'num': 4, 'den': 4}, {'at_beat': 8.0, 'num': 3, 'den': 4},
                                           {'at_beat': 20.0, 'num': 4, 'den': 4}])
        self.assertEqual(sec_bars(s), [('A', 1, 2), ('B', 3, 4), ('B 2', 5, 6), ('C', 7, 8)])

    def test_the_original_is_never_changed(self):
        sc = piece()
        before = copy.deepcopy(sc)
        for op in ('delete', 'copy', 'move'):
            so.apply(sc, dict(op=op, section='B'))
        self.assertEqual(sc, before)

    def test_refusals(self):
        with self.assertRaises(ValueError):
            so.apply(piece(), dict(op='delete', section='nope'))
        with self.assertRaises(ValueError):
            so.apply(piece(), dict(op='spin', section='A'))
        lines = dict(piece(), tracks=[{'name': 'x', 'lines': []}])
        with self.assertRaises(ValueError):
            so.apply(lines, dict(op='delete', section='A'))


if __name__ == '__main__':
    unittest.main()
