"""Adaptive package: a manifest a runtime can play, and a verifier that finds a missing stem."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import adaptive_export  # noqa: E402

SCORE = dict(title='Loop', bpm=120, ts=[4, 4], loop=False,
             sections=[dict(name='Explore', bars=[1, 4], energy=0.3),
                       dict(name='Combat', bars=[5, 8], energy=0.9)],
             tracks=[dict(name='drums', role='drum', notes=[]), dict(name='bass', role='bass', notes=[]),
                     dict(name='lead', role='melody', notes=[])])


class Manifest(unittest.TestCase):
    def test_sections_layers_and_transitions(self):
        m = adaptive_export.validate(adaptive_export.manifest(SCORE))
        self.assertEqual([s['id'] for s in m['sections']], ['explore', 'combat'])
        self.assertEqual(len(m['transitions']), 1)
        self.assertEqual(m['transitions'][0]['when'], 'next_bar')
        self.assertEqual([l['id'] for l in m['layers']], ['bass', 'lead', 'rhythm'])

    def test_an_unknown_stem_is_refused(self):
        m = adaptive_export.manifest(SCORE)
        m['layers'][0]['stems'] = ['not_a_stem']
        with self.assertRaises(ValueError):
            adaptive_export.validate(m)

    def test_overlapping_sections_are_refused(self):
        m = adaptive_export.manifest(SCORE)
        m['sections'][1]['start_s'] = m['sections'][0]['end_s'] - 1.0
        with self.assertRaises(ValueError):
            adaptive_export.validate(m)

    def test_a_non_monotonic_curve_is_refused(self):
        m = adaptive_export.manifest(SCORE)
        m['layers'][0]['parameter']['curve'] = [[0.5, 0.0], [0.2, -6.0]]
        with self.assertRaises(ValueError):
            adaptive_export.validate(m)

    def test_a_loop_section_uses_the_declared_end(self):
        s = dict(SCORE, loop=True, loop_seconds=12.0)
        m = adaptive_export.manifest(s)
        self.assertTrue(m['sections'][-1]['loop'])
        self.assertEqual(m['sections'][-1]['end_s'], 12.0)


class Verify(unittest.TestCase):
    def test_missing_stems_are_reported(self):
        import numpy as np
        import soundfile as sf
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'stems'))
        sf.write(os.path.join(d, 'stems', 'lead.wav'), np.zeros((4800, 1)), 48000)
        m = adaptive_export.manifest(SCORE)
        v = adaptive_export.verify(d, m)
        self.assertIn('drums', v['missing'])
        self.assertIn('bass', v['missing'])
        self.assertTrue(v['flags'])

    def test_a_clean_loop_seam_passes(self):
        import numpy as np
        import soundfile as sf
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'stems'))
        for name in ('drums', 'bass', 'lead'):
            sf.write(os.path.join(d, 'stems', name + '.wav'), np.zeros((192000, 1)), 48000)
        s = dict(SCORE, loop=True, loop_seconds=4.0,
                 sections=[dict(name='Explore', bars=[1, 1], energy=0.3),
                           dict(name='Combat', bars=[2, 2], energy=0.9)])
        m = adaptive_export.manifest(s)
        v = adaptive_export.verify(d, m)
        self.assertFalse(v['flags'])
        self.assertTrue(v['seams'])
        self.assertLess(max(x['seam_db'] for x in v['seams']), -20.0)


if __name__ == '__main__':
    unittest.main()
