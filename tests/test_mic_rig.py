"""The scoring stage: the mic rig presets, the `preflight.mics` row and the MicRigBus."""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import mics_gate               # noqa: E402
import presets                 # noqa: E402
from mix_engine import mic_rig  # noqa: E402

SR = 44100


def _score(**kw):
    s = {'tracks': [{'name': 'vln', 'instrument': 'violin'}]}
    s.update(kw)
    return s


def _levels(rows):
    return [r[0] for r in rows]


class GateTest(unittest.TestCase):
    def test_old_project_warns(self):
        self.assertEqual(_levels(mics_gate.rows(_score())), ['WARN'])

    def test_false_needs_reason(self):
        self.assertEqual(_levels(mics_gate.rows(_score(mics=False))), ['FAIL'])
        self.assertEqual(_levels(mics_gate.rows(_score(mics=False, mics_reason='a synth piece, no room'))), ['PASS'])

    def test_choose_fails(self):
        self.assertIn('FAIL', _levels(mics_gate.rows(_score(mics={'rig': 'CHOOSE', 'why': ''}))))

    def test_shipped_rigs_pass(self):
        for name in ('decca_tree_scoring', 'spaced_pair_chamber'):
            rows = mics_gate.rows(_score(mics={'rig': name, 'why': 'one orchestra in one room'}))
            self.assertEqual(rows[0][0], 'PASS', rows)

    def test_impossible_height_fails(self):
        rig = dict(presets.exact('mic_rigs', 'decca_tree_scoring'))
        mics = [dict(m) for m in rig['mics']]
        mics[0]['z'] = 20.0
        rows = mics_gate.rows(_score(mics={'rig': 'decca_tree_scoring', 'why': 'test', 'mics': mics}))
        self.assertEqual(rows[0][0], 'FAIL')

    def test_track_opt_out_needs_reason(self):
        s = _score(mics={'rig': 'decca_tree_scoring', 'why': 'test'})
        s['tracks'].append({'name': 'pad', 'instrument': 'synth_pad', 'mics': False})
        self.assertEqual(mics_gate.rows(s)[0][0], 'FAIL')
        s['tracks'][-1]['mics_reason'] = 'an electronic bed, not on the stage'
        self.assertEqual(mics_gate.rows(s)[0][0], 'PASS')


class BusTest(unittest.TestCase):
    def setUp(self):
        self.rig = mic_rig.rig_from_score({'mics': {'rig': 'decca_tree_scoring', 'why': 't'}})

    def test_no_rig_is_old_path(self):
        self.assertIsNone(mic_rig.rig_from_score({}))
        self.assertIsNone(mic_rig.rig_from_score({'mics': False}))
        self.assertIsNone(mic_rig.rig_from_score({'mics': {'rig': 'CHOOSE'}}))

    def test_violins_land_left_and_late(self):
        bus = mic_rig.MicRigBus({}, {}, SR, self.rig)
        x = np.zeros((SR, 2), np.float32)
        x[100] = 1.0
        bus.add('vln', x, {'inst': 'violin', 'role': 'melody'})
        y = bus.result()
        self.assertEqual(len(y), SR)
        self.assertGreater(np.abs(y[:, 0]).sum(), np.abs(y[:, 1]).sum())
        first = int(np.argmax(np.abs(y[:, 0]) > 0.05 * np.abs(y[:, 0]).max()))
        d = math.dist((-4.5, 3.5, mic_rig.PLAYER_Z), (-3.0, 1.5, 3.2))     # the left outrigger is the nearest microphone
        self.assertAlmostEqual((first - 100) / SR, d / mic_rig.C_MPS, delta=0.004)

    def test_opt_out_is_dry(self):
        bus = mic_rig.MicRigBus({}, {}, SR, self.rig)
        x = np.random.default_rng(1).standard_normal((2000, 2)).astype(np.float32)
        bus.add('pad', x, {'inst': 'synth_pad', 'mics': False})
        np.testing.assert_allclose(bus.result(), x)


class FilmSectionsTest(unittest.TestCase):
    def test_missing_family_only_warns(self):
        from media import film_sections
        s = {'piece_type': 'cinematic', 'tracks': [{'instrument': i} for i in ('violin', 'cello', 'horn', 'timpani')]}
        rows = film_sections.rows(s)
        self.assertEqual([r[0] for r in rows], ['WARN'])
        s['sections_omitted'] = {'woodwinds': 'a brass and string fanfare'}
        self.assertEqual([r[0] for r in film_sections.rows(s)], ['PASS'])
        self.assertEqual(film_sections.rows({'tracks': [{'instrument': 'synth_pad'}]}), [])


if __name__ == '__main__':
    unittest.main()
