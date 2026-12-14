"""knowledgebase/world_instruments_db.json: every entry follows the schema and every recipe is one the engine accepts."""
import copy
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'helpers'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import validate_world_instruments as v  # noqa: E402


class Database(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = v.load()

    def test_the_shipped_database_is_valid(self):
        self.assertEqual(v.validate(self.doc), [])

    def test_it_is_a_global_catalogue(self):
        s = v.summary(self.doc)
        self.assertGreaterEqual(s['total'], 80)
        self.assertEqual(set(s['by_region']), set(v.REGIONS))
        # every instrument now has a recipe, so closed_loop_future may be empty
        self.assertLessEqual(set(s['by_feasibility']), set(v.FEASIBILITY))
        self.assertIn('native_instrument_2', s['by_feasibility'])
        for cat in ('Idiophone', 'Membranophone', 'Chordophone', 'Aerophone'):
            self.assertGreater(s['by_category'][cat], 0, cat)

    def test_the_santoor_entry_matches_the_shipped_preset(self):
        e = next(x for x in self.doc['instruments'] if x['id'] == 'kashmiri_santoor')
        shipped = json.load(open(os.path.join(v.PRESETS, 'santoor.json')))
        self.assertEqual(e['engine_synthesis_blueprint']['instrument_2_recipe']['voices'], shipped['voices'])
        self.assertEqual(e['engine_synthesis_blueprint']['feasibility'], 'waveguide_required')

    def test_the_validator_catches_a_broken_entry(self):
        for mutate, why in ((lambda e: e.update(region='Atlantis'), 'region'),
                            (lambda e: e['musical_profile'].update(midi_range=[90, 20]), 'range'),
                            (lambda e: e['musical_profile'].update(roles=['wizard']), 'role'),
                            (lambda e: e['engine_synthesis_blueprint'].update(feasibility='soon'), 'feasibility'),
                            (lambda e: e['engine_synthesis_blueprint']['instrument_2_recipe']['voices'][0]['excite'].update(kind='laser'), 'exciter'),
                            (lambda e: e.update(sources=['https://example.invalid/x']), 'url'),
                            (lambda e: e.pop('aliases'), 'missing key')):
            d = copy.deepcopy(self.doc)
            mutate(d['instruments'][0])
            self.assertTrue(v.validate(d), why)

    def test_a_closed_loop_entry_says_what_is_missing(self):
        for e in self.doc['instruments']:
            if e['engine_synthesis_blueprint']['feasibility'] == 'closed_loop_future':
                self.assertTrue(e['engine_synthesis_blueprint']['missing_physics_notes'], e['id'])

    def test_every_recipe_renders_a_note(self):
        import numpy as np
        from instrument_engine import render
        for e in self.doc['instruments']:
            p = v.as_preset(e)
            y = render.render_note(p, sum(p['range']) // 2, dur=0.5, vel=90, seed=1)
            self.assertTrue(np.isfinite(y).all() and float(np.abs(y).max()) > 1e-4, e['id'])

    def test_scaffold_refuses_a_future_entry_and_an_existing_preset(self):
        future = copy.deepcopy(self.doc)            # no shipped entry is closed_loop_future any more: make one
        e = next(x for x in future['instruments'] if x['id'] == 'oud')
        e['engine_synthesis_blueprint'].update(feasibility='closed_loop_future', missing_physics_notes='a test entry')
        with self.assertRaises(SystemExit):
            v.scaffold(future, 'oud')
        with self.assertRaises(SystemExit):
            v.scaffold(self.doc, 'kashmiri_santoor')            # synth:santoor already ships: never overwritten
        old = v.PRESETS
        try:
            with tempfile.TemporaryDirectory() as td:
                v.PRESETS = td
                import subprocess
                real = subprocess.run
                subprocess.run = lambda *a, **k: type('R', (), dict(stdout='ok', stderr='', returncode=0))()
                try:
                    self.assertEqual(v.scaffold(self.doc, 'oud'), 0)
                finally:
                    subprocess.run = real
                p = json.load(open(os.path.join(td, 'oud.json')))
                from instrument_engine import schema
                self.assertEqual(schema.problems(p), [])
        finally:
            v.PRESETS = old

    def test_the_markdown_is_derived_from_the_json(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, 'x.md')
            v.write_md(self.doc, path)
            text = open(path, encoding='utf-8').read()
        self.assertIn(f'**{len(self.doc["instruments"])} instruments.**', text)
        for e in self.doc['instruments'][:5]:
            self.assertIn(e['id'], text)


if __name__ == '__main__':
    unittest.main()
