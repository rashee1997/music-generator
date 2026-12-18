"""Harmonic function and the aggregate report: secondary dominants, basses, cadences and pivots."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import features_report  # noqa: E402
import theory  # noqa: E402


class Chords(unittest.TestCase):
    def setUp(self):
        self.key = theory.Key('C', 'major')

    def test_a_secondary_dominant_is_the_dominant_of_its_target(self):
        ch = self.key.chord('V/V')
        self.assertEqual(ch['function'], 'secondary_dominant')
        self.assertEqual(ch['root_pc'], 2)          # D
        self.assertEqual(ch['target_pc'], 7)        # G
        self.assertEqual(ch['pcs'], {2, 6, 9})

    def test_a_secondary_dominant_takes_extensions(self):
        ch = self.key.chord('V7/vi')
        self.assertEqual(ch['root_pc'], 4)          # E
        self.assertEqual(ch['target_pc'], 9)        # A
        self.assertIn(10, ch['tones'])              # the seventh

    def test_a_slash_bass_moves_the_bass_not_the_chord(self):
        ch = self.key.chord('I/E')
        self.assertEqual(ch['function'], 'slash')
        self.assertEqual(ch['bass_pc'], 4)
        self.assertEqual(theory.bass_note(ch, None, 36, 50), 40)

    def test_an_unknown_slash_is_an_error(self):
        with self.assertRaises(ValueError):
            self.key.chord('I/H')

    def test_a_progression_can_carry_them(self):
        chords = theory.parse_progression(self.key, 'I V/V vi IV')
        self.assertEqual([c['root_pc'] for c in chords], [0, 2, 9, 5])


class Cadences(unittest.TestCase):
    def setUp(self):
        self.key = theory.Key('C', 'major')

    def test_authentic_needs_the_tonic_in_the_soprano_to_be_perfect(self):
        v, i = self.key.chord('V'), self.key.chord('I')
        self.assertEqual(theory.cadence_type(v, i, self.key), 'imperfect_authentic')
        self.assertEqual(theory.cadence_type(v, i, self.key, soprano=72), 'perfect_authentic')

    def test_half_and_deceptive(self):
        self.assertEqual(theory.cadence_type(self.key.chord('I'), self.key.chord('V'), self.key), 'half')
        self.assertEqual(theory.cadence_type(self.key.chord('V'), self.key.chord('vi'), self.key), 'deceptive')

    def test_plagal(self):
        self.assertEqual(theory.cadence_type(self.key.chord('IV'), self.key.chord('I'), self.key), 'plagal')


class Pivots(unittest.TestCase):
    def test_c_major_and_g_major_share_the_tonic_and_the_fourth(self):
        pivots = theory.pivot_chords(theory.Key('C', 'major'), theory.Key('G', 'major'))
        pairs = {(p['roman_a'], p['roman_b']) for p in pivots}
        self.assertIn(('I', 'IV'), pairs)
        self.assertIn(('V', 'I'), pairs)


class Report(unittest.TestCase):
    def test_flat_import_remains_a_compatibility_entrypoint(self):
        import quality.features_report as implementation

        self.assertIs(features_report.collect, implementation.collect)
        self.assertIs(features_report.harmony_report, implementation.harmony_report)
        self.assertIs(features_report.main, implementation.main)

    def test_rows_are_advisory_and_named(self):
        score = dict(bpm=120, ts=[4, 4], sections=[dict(name='A', bars=[1, 4], energy=0.5)],
                     tracks=[dict(name='lead', role='melody', instrument='flute',
                                  notes=[dict(t=0, d=1, p=60, v=0.8), dict(t=1, d=1, p=62, v=0.8)]),
                             dict(name='bass', role='bass', instrument='cello',
                                  notes=[dict(t=0, d=1, p=36, v=0.8), dict(t=1, d=1, p=38, v=0.8)])])
        rows = features_report.collect(score)
        names = [r['row'] for r in rows]
        self.assertIn('feature.theme', names)
        self.assertIn('feature.counterpoint', names)
        self.assertIn('feature.form', names)
        self.assertTrue(all(r['state'] in ('PASS', 'WARN', 'INFO') for r in rows))

    def test_the_gate_appends_them_as_advisory_rows(self):
        import quality_gate
        score = dict(bpm=120, ts=[4, 4], key='C', mode='major',
                     tracks=[dict(name='lead', role='melody', instrument='flute',
                                  notes=[dict(t=0, d=1, p=60, v=0.8), dict(t=1, d=1, p=64, v=0.8)])])
        out = []
        quality_gate._features_rows(score, {}, out)
        names = [r[1] for r in out]
        self.assertIn('feature.theme', names)
        self.assertNotIn('FAIL', [r[0] for r in out])

    def test_every_reported_row_has_a_tier(self):
        import gate_tiers
        self.assertEqual(gate_tiers.problems(), [])
        for rid in ('feature.theme', 'feature.counterpoint', 'feature.harmony', 'feature.meter', 'feature.form'):
            self.assertEqual(gate_tiers.tier_of(rid), '3')


if __name__ == '__main__':
    unittest.main()
