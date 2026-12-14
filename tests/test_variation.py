"""The variation engine (scripts/variation.py), its gate row and its project document, and the section feel
(scripts/section_feel.py): a section part renders as several players."""
import copy
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import variation as V  # noqa: E402


def _score(bars=16, tune=None):
    """A 4/4 piece in C: a tune that repeats a 2-bar idea, a bass and drums that repeat every bar, a pad held."""
    tune = tune or [(0, 1.0, 64), (1, 1.0, 67), (2, 2.0, 72), (4, 0.5, 71), (4.5, 0.5, 69), (5, 1.0, 67), (6, 2.0, 64)]
    mel, bass, drum, pad = [], [], [], []
    for b in range(bars):
        s = b * 4.0
        if b % 2 == 0:
            mel += [dict(t=s + t, d=d, p=p, v=90) for t, d, p in tune]
        bass += [dict(t=s, d=2.0, p=36, v=80), dict(t=s + 2, d=2.0, p=43, v=80)]
        drum += [dict(t=s + k, d=0.25, p='kick' if k % 2 == 0 else 'snare', v=100) for k in range(4)]
        pad += [dict(t=s, d=4.0, p=p, v=60) for p in (48, 52, 55, 60)]
    return dict(bpm=100, ts=[4, 4], key='C', mode='major', tracks=[
        dict(name='lead', instrument='flute', role='melody', notes=mel),
        dict(name='bass', instrument='bass', role='bass', notes=bass),
        dict(name='kit', instrument='drums', role='drum', notes=drum),
        dict(name='pad', instrument='strings', role='pad', notes=pad),
        dict(name='wind', instrument='env:wind', role='environment', notes=[dict(t=0, d=64, p=60, v=40)]),
    ])


class Measure(unittest.TestCase):
    def test_copies_and_tune(self):
        m = V.measure(_score())
        self.assertEqual(m['tune'], 'lead')
        self.assertAlmostEqual(m['tracks']['lead']['share'], 14 / 16, places=3)   # 8 two-bar statements: 14 of 16 bars copied
        self.assertAlmostEqual(m['tracks']['bass']['share'], 15 / 16, places=3)
        self.assertEqual(m['tracks']['kit']['group'], 'drum')
        self.assertEqual(m['tracks']['wind']['group'], 'untouched')

    def test_velocity_is_not_a_change(self):
        s = _score()
        for n in s['tracks'][1]['notes'][2:]:
            n['v'] = 50
        self.assertAlmostEqual(V.measure(s)['tracks']['bass']['share'], 15 / 16, places=3)


class Vary(unittest.TestCase):
    def test_reaches_the_level_and_leaves_the_input(self):
        s = _score()
        before = copy.deepcopy(s)
        new, rep = V.vary(s, level='a little different each time')
        self.assertEqual(s, before)
        self.assertLessEqual(rep['tracks']['lead']['share_after'], 0.25 + 1e-9)
        self.assertLessEqual(rep['tracks']['bass']['share_after'], 0.5 + 1e-9)
        self.assertLess(rep['after']['piece_share'], rep['before']['piece_share'])
        self.assertTrue(all(e['what'] for e in rep['events']))

    def test_same_each_time_changes_nothing(self):
        new, rep = V.vary(_score(), level='the same each time')
        self.assertEqual(new, _score())
        self.assertEqual(rep['events'], [])

    def test_bold_varies_more(self):
        _, a = V.vary(_score(), level='a little different each time')
        _, b = V.vary(_score(), level='changes a lot each time')
        self.assertGreater(len(b['events']), len(a['events']))

    def test_first_return_kept(self):
        _, rep = V.vary(_score(), level='a little different each time')
        varied = {e['bar'] for e in rep['events'] if e['track'] == 'lead'}
        self.assertNotIn(3, varied)                    # bar 3 is the first return of bar 1

    def test_keep_protect_and_colour(self):
        _, rep = V.vary(_score(), keep={'bass'}, protect_bars=[16])
        self.assertEqual(rep['tracks']['bass']['changed'], 0)
        self.assertEqual(rep['tracks']['wind']['changed'], 0)
        self.assertNotIn(16, {e['bar'] for e in rep['events']})

    def test_deterministic_and_seeded(self):
        a, _ = V.vary(_score(), seed=0)
        b, _ = V.vary(_score(), seed=0)
        c, _ = V.vary(_score(), seed=3)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_varied_bars_are_new_and_in_range(self):
        new, rep = V.vary(_score(), level='changes a lot each time')
        lead = [n for n in new['tracks'][0]['notes']]
        self.assertTrue(all(64 - 2 <= n['p'] <= 72 + 2 for n in lead))
        self.assertTrue(all(0 <= n['v'] <= 127 for t in new['tracks'] for n in t['notes']))
        self.assertLessEqual(V.measure(new)['tracks']['lead']['share'], 0.1 + 1e-9)

    def test_sung_bars_keep_their_note_count(self):
        s = _score()
        for n in s['tracks'][0]['notes']:
            n['syl'] = 'la'
        before = len(s['tracks'][0]['notes'])
        new, _ = V.vary(s, parts={'lead': {'techniques': ['passing', 'neighbor', 'interval', 'rhythm', 'cadence']}})
        self.assertEqual(len(new['tracks'][0]['notes']), before)

    def test_each_technique_changes_a_bar(self):
        key = V._key(dict(key='C', mode='major'))
        ctx = V.Ctx(0.0, 4.0, key, 40, 90, 127.0, 62, V.config()['limits'], 0)
        line = [dict(t=0, d=1.0, p=60, v=90), dict(t=1, d=1.0, p=64, v=90), dict(t=2, d=2.0, p=67, v=90)]
        chord = [dict(t=0, d=4.0, p=p, v=60) for p in (48, 52, 55)] + [dict(t=2.5, d=1.0, p=60, v=60)]
        kit = [dict(t=k, d=0.25, p='kick', v=100) for k in (0, 2)]
        for name, ns in (('passing', line), ('neighbor', line), ('rhythm', line), ('interval', line),
                         ('cadence', line), ('revoice', chord), ('thin', chord), ('reorder', line),
                         ('octave', line), ('approach', line), ('fill', kit), ('ghost', kit), ('accent', line)):
            out = V.TECHNIQUES[name](ns, ctx)
            self.assertIsNotNone(out, name)
            self.assertNotEqual(sorted(map(json.dumps, out)), sorted(map(json.dumps, ns)), name)


class ProjectAndGate(unittest.TestCase):
    def _project(self, returns=None, doc=None):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'direction'))
        with open(os.path.join(ROOT, 'templates', 'plan.json'), encoding='utf-8') as fh:
            plan = json.load(fh)
        if returns is not None:
            plan['plan']['returns'] = returns
        with open(os.path.join(d, 'direction', 'plan.json'), 'w', encoding='utf-8') as fh:
            json.dump(plan, fh)
        if doc is not None:
            with open(os.path.join(d, 'direction', 'variation.json'), 'w', encoding='utf-8') as fh:
                json.dump(doc, fh)
        return d

    def test_level_resolution(self):
        self.assertEqual(V.resolve(self._project('changes a lot each time'))[0], 'changes a lot each time')
        self.assertEqual(V.resolve(self._project('', {'level': 'the same each time'}))[0], 'the same each time')
        self.assertEqual(V.resolve(self._project(''))[0], 'a little different each time')   # experiment: balanced

    def test_gate_row(self):
        rows = V.gate_rows(self._project(''), _score())
        self.assertEqual(rows[0][0], 'FAIL')                 # the tune copies 75%
        self.assertEqual(rows[0][1], 'variation.repeats')
        self.assertEqual(V.gate_rows(self._project('the same each time'), _score())[0][0], 'PASS')
        new, _ = V.vary(_score())
        self.assertIn(V.gate_rows(self._project(''), new)[0][0], ('PASS', 'WARN'))

    def test_template_and_schema(self):
        with open(os.path.join(ROOT, 'templates', 'variation.json'), encoding='utf-8') as fh:
            self.assertEqual(V.doc_problems(json.load(fh)), [])
        self.assertTrue(V.doc_problems({'level': 'sometimes'}))
        self.assertTrue(V.doc_problems({'parts': {'lead': {'techniques': ['zap']}}}))
        self.assertTrue(V.doc_problems({'unknown': 1}))

    def test_schema_matches_config(self):
        import schema_check
        sch = schema_check.load('variation')
        cfg = V.config()
        self.assertEqual(sch['properties']['level']['enum'], list(cfg['levels']))
        techs = {t for g, ts in cfg['techniques'].items() if g != 'provenance' for t in ts} | set(cfg['extra'])
        self.assertEqual(set(sch['properties']['parts']['additionalProperties']['properties']['techniques']['items']['enum']), techs)
        self.assertTrue(techs <= set(cfg['defs']))
        import engine_data
        self.assertEqual(engine_data.load('composition')['plan']['returns'], list(cfg['levels']))

    def test_plan_field(self):
        import plan_gate
        with open(os.path.join(ROOT, 'templates', 'plan.json'), encoding='utf-8') as fh:
            doc = json.load(fh)
        doc['plan']['returns'] = 'sometimes'
        self.assertTrue(any('plan.returns' in m for _, m in plan_gate.problems(doc)))
        doc['plan']['returns'] = 'a little different each time'
        self.assertFalse(any('plan.returns' in m for _, m in plan_gate.problems(doc)))

    def test_registries(self):
        def load(*p):
            with open(os.path.join(ROOT, *p), encoding='utf-8') as fh:
                return json.load(fh)
        rows = load('references', 'data', 'presets', 'gate', 'data', 'rows.json')['rows']
        self.assertIn('variation.repeats', rows)
        self.assertIn('variation.repeats', load('references', 'data', 'presets', 'gate', 'data', 'tiers.json')['tiers']['2']['ids'])
        import lint_coverage
        self.assertIn('variation.repeats', lint_coverage.COVERAGE)
        fx = load('tests', 'fixtures', 'gate', 'thresholds.json')['rows']['variation.repeats']
        self.assertEqual(fx, {k: v['default'] for k, v in rows['variation.repeats']['params'].items()})


class SectionFeel(unittest.TestCase):
    def test_resolution(self):
        import section_feel as S
        blk, why = S.block(dict(name='violins_long', instrument='violin', role='chord'))
        self.assertEqual(blk['players'], 4, why)
        self.assertIsNone(S.block(dict(name='violins', instrument='violin', role='chord', ensemble=False))[0])
        self.assertEqual(S.block(dict(name='horns', instrument='horn', role='chord'),
                                 {'ensemble': {'players': 2}})[0], {'players': 2})
        self.assertIsNone(S.block(dict(name='violin_solo', instrument='violin', role='melody'))[0])
        self.assertIsNone(S.block(dict(name='strings', instrument='strings', role='pad'))[0])   # already a section
        self.assertIsNone(S.block(dict(name='kit', instrument='drums', role='drum'))[0])

    def test_renderer_reads_the_preset_block(self):
        import numpy as np  # noqa: F401  (the renderer needs it)
        import render_natural as rn
        from humanize_engine.timemap import TempoMap
        notes = [dict(t=0.0, d=1.0, p=60, v=80)]
        out = rn._expand_ensemble(dict(name='horns', instrument='x', role='chord'), notes, TempoMap(100, total_beats=4),
                                  'chord', 1, {'ensemble': {'players': 3, 'spread_cents': 4, 'spread_ms': 8, 'vel_spread': 2}})
        self.assertEqual(len(out), 3)


if __name__ == '__main__':
    unittest.main()
