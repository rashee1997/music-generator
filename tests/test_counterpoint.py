"""Counterpoint: the checks find the fault they name, and the generated line is a real second voice."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import counterpoint  # noqa: E402
import theory  # noqa: E402


def voice(pitches, start=0.0, step=1.0):
    return [dict(t=start + i * step, d=step, p=p, v=0.7) for i, p in enumerate(pitches)]


class Checks(unittest.TestCase):
    def test_parallel_fifths_are_found(self):
        r = counterpoint.check(voice([60, 62]), voice([53, 55]))
        self.assertEqual(r['parallel_perfects'], 1)
        self.assertTrue(any('parallel' in f for f in r['flags']))

    def test_contrary_motion_is_measured(self):
        r = counterpoint.check(voice([60, 62]), voice([55, 53]))
        self.assertAlmostEqual(r['contrary_share'], 1.0)

    def test_a_crossing_is_a_crossing(self):
        r = counterpoint.check(voice([60, 60]), voice([62, 62]))
        self.assertEqual(r['crossings'], 2)

    def test_a_dissonance_on_the_beat_is_reported(self):
        r = counterpoint.check(voice([60, 60]), voice([57, 54]))
        self.assertEqual(r['dissonant_beats'], 1)

    def test_invertibility_at_the_twelfth(self):
        self.assertTrue(counterpoint.invertible(voice([72]), voice([60]))['ok'])
        self.assertFalse(counterpoint.invertible(voice([72]), voice([62]))['ok'])

    def test_imitation_finds_delay_and_interval(self):
        leader = voice([60, 62, 64, 65], step=1.0)
        follower = voice([67, 69, 71, 72], start=1.0, step=1.0)
        r = counterpoint.imitation(leader, follower)
        self.assertTrue(r['found'])
        self.assertEqual(r['delay_beats'], 1.0)
        self.assertEqual(r['semitones'], 7)

    def test_sequential_melodies_are_not_compared(self):
        r = counterpoint.check(voice([60, 62], start=0.0), voice([55, 57], start=8.0))
        self.assertEqual(r['pairs'], 0)
        self.assertTrue(any('do not sound together' in f for f in r['flags']))
        self.assertEqual(r['crossings'], 0)

    def test_a_short_phrase_is_not_declared_imitative(self):
        r = counterpoint.imitation(voice([60, 62]), voice([62, 64]))
        self.assertFalse(r['found'])


class Counterline(unittest.TestCase):
    def test_the_line_is_consonant_and_does_not_cross(self):
        key = theory.Key('C', 'major')
        melody = voice([60, 62, 64, 65, 67, 65, 64, 62])
        line = counterpoint.make_counterline(melody, key, lo=48, hi=72)
        self.assertEqual(len(line), len(melody))
        r = counterpoint.check(melody, line)
        self.assertEqual(r['dissonant_beats'], 0)
        self.assertEqual(r['crossings'], 0)
        self.assertGreater(r['contrary_share'], 0.4)

    def test_it_is_deterministic(self):
        key = theory.Key('D', 'aeolian')
        melody = voice([62, 65, 69, 67])
        self.assertEqual([n['p'] for n in counterpoint.make_counterline(melody, key)],
                         [n['p'] for n in counterpoint.make_counterline(melody, key)])

    def test_the_species_file_is_data(self):
        sp = counterpoint.load_species()
        self.assertIn(0, sp['species_1']['consonant'])


if __name__ == '__main__':
    unittest.main()
