"""Form: a declared return must contain a return, and a payoff that repeats itself is reported."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import form  # noqa: E402

MOTIF = [dict(t=0.0, d=1.0, p=60, v=0.7), dict(t=1.0, d=1.0, p=64, v=0.7)]
OTHER = [dict(t=0.0, d=1.0, p=67, v=0.7), dict(t=1.0, d=1.0, p=70, v=0.7)]


def score(bars):
    notes = []
    for bar, cell in bars:
        notes.extend(dict(n, t=n['t'] + (bar - 1) * 4.0) for n in cell)
    return dict(bpm=120, ts=[4, 4], key='C', mode='major',
                sections=[dict(name='A', bars=[1, 2], energy=0.4, role='statement'),
                          dict(name='B', bars=[3, 4], energy=0.9, role='chorus')],
                tracks=[dict(name='lead', role='melody', instrument='flute', notes=notes)])


class Report(unittest.TestCase):
    def test_an_exact_return_is_flagged_as_unchanged(self):
        r = form.report(score([(1, MOTIF), (2, OTHER), (3, MOTIF), (4, OTHER)]))
        self.assertEqual(r['return_count'], 1)
        self.assertTrue(any('exact copy' in f for f in r['flags']))

    def test_a_declared_return_with_no_motif_is_flagged(self):
        r = form.report(score([(1, MOTIF), (2, OTHER), (3, OTHER), (4, OTHER)]))
        self.assertEqual(r['return_count'], 0)
        self.assertTrue(any('does not' in f and 'return' in f for f in r['flags']))

    def test_the_payoff_repeating_unchanged_is_flagged(self):
        r = form.report(score([(1, MOTIF), (2, OTHER), (3, MOTIF), (4, OTHER)]))
        self.assertTrue(any('payoff' in f for f in r['flags']))

    def test_sheet_sections_are_read_when_the_score_has_none(self):
        s = score([(1, MOTIF), (2, OTHER)])
        s.pop('sections')
        sheet = dict(sections=[dict(name='A', start_s=0.0, end_s=4.0, energy=0.4, role='statement')])
        r = form.report(s, sheet)
        self.assertEqual(r['sections'][0]['name'], 'A')

    def test_no_figure_is_not_a_pass(self):
        s = score([(1, MOTIF)])
        s['tracks'] = []
        r = form.report(s)
        self.assertTrue(r['flags'])


if __name__ == '__main__':
    unittest.main()
