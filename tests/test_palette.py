"""palette.py - widen the palette for a brief, and flag a palette that was inherited."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import palette  # noqa: E402


def score(*insts, notes=True):
    return dict(tracks=[dict(name=f't{i}', instrument=x, role='melody', notes=[dict(t=0, d=1, p=60, v=80)] if notes else []) for i, x in enumerate(insts)])


class Suggest(unittest.TestCase):
    def test_a_named_instrument_is_an_anchor_with_its_scaffold_command(self):
        r = palette.suggest('a lament on the duduk')
        self.assertIn('duduk', [a['id'] for a in r['anchors']])
        a = next(x for x in r['anchors'] if x['id'] == 'duduk')
        self.assertEqual(a['backend'], 'synth:duduk')
        self.assertIn('--scaffold duduk', a['how'])

    def test_the_feel_of_a_brief_finds_colours_it_did_not_name(self):
        r = palette.suggest('a haunting breathy dawn')
        self.assertTrue(r['colours'] or r['anchors'])
        self.assertIn('haunting', r['feel_words'])

    def test_wildcards_are_the_unasked_and_differ_between_briefs(self):
        a = palette.suggest('tense chase through a hostile desert')
        b = palette.suggest('a quiet morning by the river')
        self.assertEqual(len(a['wildcards']), 2)
        asked = {x['backend'] for g in ('anchors', 'colours', 'hybrids') for x in a[g]}
        self.assertTrue(all(w['backend'] not in asked for w in a['wildcards']))
        self.assertNotEqual([w['backend'] for w in a['wildcards']], [w['backend'] for w in b['wildcards']])
        self.assertEqual([w['backend'] for w in a['wildcards']], [w['backend'] for w in palette.suggest('tense chase through a hostile desert')['wildcards']])

    def test_hybrids_are_offered_and_gm_is_last(self):
        r = palette.suggest('a breathy wonder, shimmering and bright')
        self.assertTrue(any(h['backend'].startswith('hybrid:') for h in r['hybrids'] + r['wildcards']))
        self.assertIn('fallback', r['gm'][0]['why'])

    def test_no_closed_loop_instrument_is_a_wildcard(self):
        import json
        future = {e['id'] for e in json.load(open(palette.DB))['instruments'] if e['engine_synthesis_blueprint']['feasibility'] == 'closed_loop_future'}
        for brief in ('a', 'b c', 'tense', 'a long brief about nothing in particular'):
            for w in palette.suggest(brief)['wildcards']:
                self.assertNotIn(w.get('id'), future)


class Report(unittest.TestCase):
    def test_an_all_gm_palette_is_flagged_as_inherited(self):
        r = palette.report(score('piano', 'strings', 'flute', 'bass'))
        self.assertEqual(r['custom_share'], 0.0)
        self.assertTrue(any('inherited' in f for f in r['flags']))

    def test_a_palette_with_custom_colours_is_not(self):
        r = palette.report(score('synth:santoor', 'hybrid:glass_cello', 'cello', 'flute', 'piano'))
        self.assertEqual(r['kinds'], {'model': 1, 'hybrid': 1, 'gm': 3})
        self.assertFalse(any('inherited' in f for f in r['flags']))

    def test_too_few_different_instruments_is_flagged(self):
        r = palette.report(score('synth:santoor', 'synth:santoor', 'synth:santoor'))
        self.assertTrue(any('different instrument' in f for f in r['flags']))

    def test_effects_and_environments_are_not_instruments(self):
        r = palette.report(score('sfx:impact', 'env:rain', 'synth:santoor', 'flute', 'hybrid:bowl_pad', 'cello'))
        self.assertEqual(r['parts'], 4)

    def test_the_sheet_must_give_each_part_a_reason(self):
        sc = score('synth:santoor', 'hybrid:glass_cello', 'cello', 'flute')
        self.assertTrue(any('instrumentation.parts' in f for f in palette.report(sc, {})['flags']))
        sheet = {'instrumentation': {'parts': [dict(part='lead', why='the hammered shimmer carries the theme'), dict(part='pad', why='x')]}}
        self.assertTrue(any('no reason' in f for f in palette.report(sc, sheet)['flags']))

    def test_the_feature_row_is_registered_and_never_fails(self):
        import features_report
        rows = features_report.collect(score('piano', 'strings', 'flute', 'bass'), None)
        row = next(r for r in rows if r['row'] == 'feature.palette')
        self.assertIn(row['state'], ('WARN', 'PASS'))
        import gate_tiers
        self.assertEqual(int(gate_tiers.tier_of('feature.palette')), 3)


class Sheet(unittest.TestCase):
    def _problems(self, part):
        import project_gate
        sheet = {'instruments': ['santoor'], 'instrumentation': {'why': 'a set of parts that can each be heard alone', 'parts': [dict(part='santoor', why='the hammered shimmer carries the theme', **part)]}}
        return project_gate.research_block_problems(sheet)

    def test_a_part_may_name_its_backend_and_the_instruments_it_rejected(self):
        ok = dict(backend='synth:santoor', rejected=[dict(instrument='piano', because='too round for a desert'), dict(instrument='harp', because='too soft an attack')])
        self.assertEqual(self._problems(ok), [])

    def test_a_malformed_rejection_is_refused(self):
        self.assertTrue(self._problems(dict(rejected=['piano'])))
        self.assertTrue(self._problems(dict(rejected=[dict(instrument='piano')])))
        self.assertTrue(self._problems(dict(rejected=[])))


if __name__ == '__main__':
    unittest.main()
