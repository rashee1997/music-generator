"""Articulation maps (articulation_map.py), warp markers (warp.py) and take lanes with comping (comping.py)."""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import articulation_map  # noqa: E402
import clip_layers  # noqa: E402
import comping  # noqa: E402
import warp  # noqa: E402


class Clock:
    """A plain tempo map: sec(beat) and beat(sec) at one bpm, arrays or numbers."""
    def __init__(self, bpm=120.0):
        self.k = 60.0 / bpm

    def sec(self, b):
        return np.asarray(b, dtype=float) * self.k if np.ndim(b) else float(b) * self.k

    def beat(self, s):
        return np.asarray(s, dtype=float) / self.k if np.ndim(s) else float(s) / self.k


MAP = {'default': 'sus', 'articulations': {
    'sus': {}, 'short': {'art': 'staccato', 'length': 0.5, 'velocity': 1.5},
    'up8': {'transpose': 12}, 'mute': {'group': 2, 'type': 'direction', 'cc': {'32': 2}},
    'open': {'group': 2, 'type': 'direction'}, 'trem': {'art': 'tremolo', 'keyswitch': 25},
    'pont': {'group': 2, 'type': 'direction', 'art': 'sul_pont'}}}


class ArticulationMaps(unittest.TestCase):
    def test_a_part_without_a_map_is_left_alone(self):
        tr = {'name': 'Vln', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 80, 'art': 'staccato'}]}
        self.assertIs(articulation_map.resolve(tr), tr)

    def test_names_become_the_engine_output(self):
        tr = {'name': 'Vln', 'articulation_map': MAP, 'notes': [
            {'t': 0, 'd': 1, 'p': 60, 'v': 80, 'art': 'short'},
            {'t': 1, 'd': 1, 'p': 60, 'v': 80, 'art': 'up8'},
            {'t': 2, 'd': 1, 'p': 60, 'v': 80}]}
        n = articulation_map.resolve(tr)['notes']
        self.assertEqual((n[0]['art'], n[0]['d'], n[0]['v']), ('staccato', 0.5, 120))
        self.assertEqual(n[1]['p'], 72)
        self.assertNotIn('art', n[2])
        self.assertEqual(n[2]['art_name'], 'sus')

    def test_a_direction_holds_until_its_group_changes(self):
        tr = {'name': 'Vln', 'articulation_map': MAP, 'notes': [
            {'t': 0, 'd': 1, 'p': 60, 'v': 80, 'art': 'mute'},
            {'t': 1, 'd': 1, 'p': 60, 'v': 80, 'art': 'short'},
            {'t': 2, 'd': 1, 'p': 60, 'v': 80, 'art': 'open'},
            {'t': 3, 'd': 1, 'p': 60, 'v': 80}]}
        n = articulation_map.resolve(tr)['notes']
        self.assertEqual([x.get('kw', {}).get('cc') for x in n], [{'32': 2}, {'32': 2}, None, None])
        self.assertEqual(n[1]['art_name'], 'short+mute')

    def test_two_groups_play_both_techniques(self):
        tr = {'name': 'Vln', 'articulation_map': MAP, 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 80, 'art': 'short+pont'}]}
        n = articulation_map.resolve(tr)['notes'][0]
        self.assertEqual((n['art'], n['technique']), ('staccato', 'staccato+sul_pont'))

    def test_a_keyswitch_is_sent_once_before_its_note(self):
        tr = {'name': 'Vln', 'articulation_map': MAP, 'notes': [
            {'t': 1, 'd': 1, 'p': 60, 'v': 80, 'art': 'trem'}, {'t': 2, 'd': 1, 'p': 62, 'v': 80, 'art': 'trem'}]}
        n = articulation_map.resolve(tr)['notes']
        ks = [x for x in n if (x.get('kw') or {}).get('keyswitch')]
        self.assertEqual(len(ks), 1)
        self.assertEqual(ks[0]['p'], 25)
        self.assertLess(ks[0]['t'], 1.0)
        self.assertEqual(len(articulation_map.drop_keyswitch_notes(n)), 2)

    def test_an_unknown_name_is_refused_with_the_nearest(self):
        tr = {'name': 'Vln', 'articulation_map': MAP, 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 80, 'art': 'shrt'}]}
        with self.assertRaises(ValueError) as cm:
            articulation_map.resolve(tr)
        self.assertIn('short', str(cm.exception))
        self.assertTrue(articulation_map.note_problems(tr))

    def test_bad_values_are_named(self):
        bad = {'articulations': {'x': {'length': 9, 'group': 12, 'type': 'held', 'zap': 1}}}
        msgs = ' '.join(articulation_map.problems(bad))
        for word in ('length', 'group', 'type', 'zap'):
            self.assertIn(word, msgs)

    def test_the_shipped_map_reads_and_extends(self):
        m = articulation_map.resolve_map({'extends': 'orchestral_strings', 'articulations': {'col_legno': {'art': 'marcato'}}})
        self.assertIn('pizzicato', m['articulations'])
        self.assertIn('col_legno', m['articulations'])
        self.assertEqual(articulation_map.problems('orchestral_strings'), [])
        self.assertEqual(articulation_map.problems('sampler_keyswitch'), [])


def tone(sec, sr=8000, hz=220.0):
    t = np.arange(int(sec * sr)) / sr
    x = (0.5 * np.sin(2 * np.pi * hz * t)).astype(np.float32)
    return np.column_stack([x, x])


def pitch(y, sr):
    m = y.mean(axis=1)
    spec = np.abs(np.fft.rfft(m * np.hanning(len(m))))
    return np.fft.rfftfreq(len(m), 1 / sr)[int(np.argmax(spec))]


class WarpMarkers(unittest.TestCase):
    def test_bad_markers_are_named(self):
        self.assertTrue(warp.problems({'markers': [[1.0, 2.0], [0.5, 3.0]]}))
        self.assertTrue(warp.problems({'markers': [[1.0, 9.0]]}, d=4))
        self.assertTrue(warp.problems({}))
        self.assertEqual(warp.problems({'source_bpm': 90}), [])

    def test_the_map_is_straight_between_markers(self):
        w = {'markers': [[1.0, 1.0], [1.5, 3.0]]}
        f = warp.file_seconds(w, [0.5, 1.0, 2.0, 3.0, 4.0], lambda b: np.asarray(b) * 0.5)
        np.testing.assert_allclose(f, [0.5, 1.0, 1.25, 1.5, 2.0])

    def test_musical_mode_follows_the_tempo(self):
        f = warp.file_seconds({'source_bpm': 60}, [0.0, 2.0], lambda b: np.asarray(b) * 0.5)
        np.testing.assert_allclose(f, [0.0, 2.0])

    def test_a_stretch_keeps_pitch_and_lands_on_length(self):
        sr = 8000
        x = tone(2.0, sr)
        tm = Clock(120)
        # 1 s of file pinned to 4 beats (2 s at 120 bpm): twice as long, same pitch
        y = warp.render(x, 0, 2 * sr, {'markers': [[1.0, 4.0]]}, 0.0, tm, sr)
        self.assertEqual(y.shape, (2 * sr, 2))
        self.assertAlmostEqual(pitch(y[sr // 4: -sr // 4], sr), 220.0, delta=6.0)
        self.assertGreater(float(np.sqrt(np.mean(y[sr // 4: -sr // 4] ** 2))), 0.2)

    def test_a_warped_clip_splits_where_the_warp_has_reached(self):
        tm = Clock(120)
        n = {'t': 0.0, 'd': 4.0, 'p': 60, 'v': 1.0, 'kw': {'offset_s': 0.5, 'warp': {'markers': [[1.0, 2.0], [1.5, 3.0]]}}}
        left, right = clip_layers.split(n, 2.5, tm.sec)
        self.assertEqual(left['kw']['warp'], {'markers': [[1.0, 2.0]]})
        self.assertAlmostEqual(right['kw']['offset_s'], 0.5 + 1.25, places=4)
        self.assertEqual(right['kw']['warp'], {'markers': [[0.25, 0.5]]})


class TakeLanes(unittest.TestCase):
    TAKES = [{'name': 'A', 'notes': [{'t': 0, 'd': 1, 'p': 60, 'v': 80}, {'t': 2, 'd': 1, 'p': 62, 'v': 80}]},
             {'name': 'B', 'notes': [{'t': 0, 'd': 1, 'p': 64, 'v': 80}, {'t': 2, 'd': 1, 'p': 65, 'v': 80}]}]

    def test_a_note_part_plays_its_comp(self):
        tr = {'name': 'Lead', 'takes': self.TAKES, 'comp_regions': [{'from': 0, 'to': 2, 'take': 1}, {'from': 2, 'to': 4, 'take': 0}]}
        self.assertEqual([n['p'] for n in comping.compile_track(tr)], [64, 62])

    def test_takes_without_a_comp_leave_the_notes(self):
        tr = {'name': 'Lead', 'notes': [{'t': 0, 'd': 1, 'p': 50}], 'takes': self.TAKES}
        self.assertEqual(comping.compile_track(tr), tr['notes'])

    def test_the_old_form_still_reads(self):
        tr = {'name': 'Lead', 'takes': self.TAKES, 'comp_regions': [[0, 2, 0], [2, 4, 1]]}
        self.assertEqual([n['p'] for n in comping.compile_track(tr)], [60, 65])

    def test_bad_comps_are_named(self):
        tr = {'name': 'Lead', 'takes': self.TAKES, 'comp_regions': [{'from': 0, 'to': 3, 'take': 5}, {'from': 2, 'to': 4, 'take': 0}]}
        msgs = ' '.join(comping.problems(tr))
        self.assertIn('take 5', msgs)
        self.assertIn('inside the region before', msgs)

    def test_recorded_clips_are_cut_and_crossfaded_at_the_join(self):
        tm = Clock(120)
        clip = lambda off: {'t': 0.0, 'd': 8.0, 'p': 60, 'v': 1.0, 'kw': {'offset_s': off}}
        tr = {'name': 'Vox', 'instrument': 'audio:vox', 'takes': [{'name': 'A', 'notes': [clip(0.0)]}, {'name': 'B', 'notes': [clip(10.0)]}],
              'comp_regions': [{'from': 0, 'to': 4, 'take': 0, 'xfade_s': 0.02}, {'from': 4, 'to': 8, 'take': 1}]}
        a, b = comping.compile_track(tr, tm)
        self.assertAlmostEqual(a['t'] + a['d'], 4.02, places=4)          # runs 10 ms past the join
        self.assertAlmostEqual(b['t'], 3.98, places=4)                   # and the next starts 10 ms early
        self.assertAlmostEqual(b['kw']['offset_s'], 10.0 + 1.99, places=4)   # its sound stays where it was in take B
        self.assertGreater(a['kw']['fade_out'], 0)
        self.assertGreater(b['kw']['fade_in'], 0)


class Preflight(unittest.TestCase):
    def test_bad_maps_and_comps_fail_and_old_scores_say_nothing(self):
        import preflight_lint
        rows = preflight_lint.editing_rows({'tracks': [
            {'name': 'A', 'articulation_map': {'articulations': {'x': {'zap': 1}}}, 'notes': []},
            {'name': 'B', 'takes': [{'notes': []}], 'comp_regions': [{'from': 0, 'to': 1, 'take': 3}]}]})
        self.assertEqual([r[0] for r in rows], ['FAIL', 'FAIL'])
        self.assertEqual(preflight_lint.editing_rows({'tracks': [{'name': 'A', 'notes': []}]}), [])


if __name__ == '__main__':
    unittest.main()
