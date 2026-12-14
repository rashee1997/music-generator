"""The project manifest (project.mgproj.json), adopting older projects, the output licence and the mixer's folder
browser: one schema and one validator for the CLI, the gate, the pipeline and the editor; an older folder is adopted,
never opened silently; the audio's licence is the person's choice, never AGPL by default, and travels in the tags with
the credit lines its sources ask for."""
import glob
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'helpers'))
import output_license  # noqa: E402
import plan_gate  # noqa: E402
import project_manifest as pm  # noqa: E402
import schema_check  # noqa: E402
from test_composing_intake import filled_plan  # noqa: E402

SCORE = {'title': 'Test Piece', 'piece_type': 'film', 'bpm': 90,
         'tracks': [{'name': 'pad', 'instrument': 'synth:pad', 'notes': []}]}


def old_project(root, name='old', meta=None):
    """A folder as projects were made before the manifest: scores and an optional metadata.json."""
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, 'scores'))
    with open(os.path.join(d, 'scores', 'main_score.json'), 'w', encoding='utf-8') as fh:
        json.dump(SCORE, fh)
    if meta is not None:
        with open(os.path.join(d, 'metadata.json'), 'w', encoding='utf-8') as fh:
            json.dump(meta, fh)
    return d


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='mgproj_')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Schema(unittest.TestCase):
    def test_the_schema_is_valid_json_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema is not installed (the shipped validator needs no package)')
        jsonschema.Draft202012Validator.check_schema(schema_check.load(pm.SCHEMA))

    def test_licence_enum_matches_the_catalogue(self):
        enum = schema_check.load(pm.SCHEMA)['properties']['output']['properties']['license']['enum']
        self.assertEqual([x for x in enum if x is not None], output_license.ids())
        self.assertIn(None, enum, 'an adopted project starts with no licence chosen')

    def test_format_version_range_is_the_engine_version(self):
        p = schema_check.load(pm.SCHEMA)['properties']
        self.assertEqual(p['format_version']['maximum'], pm.VERSION)
        self.assertEqual(p['format']['const'], pm.FORMAT)
        self.assertEqual(schema_check.load(pm.SCHEMA)['$id'], pm.SCHEMA_REF)

    def test_validator_names_the_field(self):
        doc = pm.blank('A title')
        self.assertEqual(pm.problems(doc), [])
        doc['metadata'] = {'year': '20x6', 'nonsense': 1}
        doc['kind'] = 'symphony'
        paths = {p for p, _m in schema_check.validate(doc, schema_check.load(pm.SCHEMA))}
        self.assertIn('metadata.year', paths)
        self.assertIn('kind', paths)
        self.assertTrue(any(p.startswith('metadata') for p in paths if p != 'metadata.year'), paths)

    def test_missing_fields_are_reported(self):
        probs = schema_check.validate({'format': pm.FORMAT}, schema_check.load(pm.SCHEMA))
        self.assertIn('id', {p for p, _ in probs})


class Manifest(Tmp):
    def test_create_is_valid_and_kept(self):
        d = os.path.join(self.tmp, 'p')
        os.makedirs(d)
        doc = pm.create(d, 'My Piece')
        self.assertEqual(pm.status(d), 'valid')
        self.assertIsNone(doc['output']['license'])
        again = pm.create(d, 'Other')
        self.assertEqual(again['id'], doc['id'], 'an existing manifest is never replaced')

    def test_inspect_statuses(self):
        d = os.path.join(self.tmp, 'p')
        os.makedirs(d)
        self.assertEqual(pm.inspect(d)['type'], 'folder')
        old = old_project(self.tmp)
        self.assertEqual(pm.inspect(old)['status'], 'not_adopted')
        self.assertFalse(pm.is_project(old), 'scores alone no longer make a project')
        pm.create(d, 'X')
        with open(pm.path_of(d), 'w', encoding='utf-8') as fh:
            fh.write('{ not json')
        info = pm.inspect(d)
        self.assertEqual(info['status'], 'broken')
        self.assertTrue(info['problems'])

    def test_upgrade_runs_migrations_and_keeps_a_backup(self):
        d = os.path.join(self.tmp, 'p')
        os.makedirs(d)
        doc = pm.create(d, 'Old format')

        def v1_to_v2(x):                     # a future format: version 2 adds a field
            return dict(x, description=x.get('description') or 'lifted')
        with mock.patch.object(pm, 'VERSION', 2), mock.patch.dict(pm.MIGRATIONS, {1: v1_to_v2}), \
                mock.patch.object(pm, 'problems', lambda _doc: []):
            self.assertEqual(pm.inspect(d)['status'], 'needs_upgrade')
            self.assertFalse(pm.is_project(d) is False)
            new = pm.upgrade(d)
            self.assertEqual(pm.inspect(d)['status'], 'valid')
        self.assertEqual(new['format_version'], 2)
        self.assertEqual(new['description'], 'lifted')
        self.assertEqual(new['id'], doc['id'], 'the id survives an upgrade')
        backups = glob.glob(os.path.join(d, pm.BACKUPS, 'project.mgproj.*.json'))
        self.assertEqual(len(backups), 1)
        with open(backups[0], encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['format_version'], 1, 'the old file is kept as it was')

    def test_a_missing_migration_is_broken(self):
        d = os.path.join(self.tmp, 'p')
        os.makedirs(d)
        pm.create(d, 'Old format')
        with mock.patch.object(pm, 'VERSION', 2):
            info = pm.inspect(d)
        self.assertEqual(info['status'], 'broken')
        self.assertTrue(any('migration' in p for p in info['problems']), info['problems'])

    def test_a_newer_format_is_not_opened(self):
        d = os.path.join(self.tmp, 'p')
        os.makedirs(d)
        doc = pm.create(d, 'Future')
        with open(pm.path_of(d), 'w', encoding='utf-8') as fh:
            json.dump(dict(doc, format_version=pm.VERSION + 1), fh)
        self.assertEqual(pm.inspect(d)['status'], 'broken')

    def test_render_problems(self):
        old = old_project(self.tmp)
        self.assertTrue(any('adopt' in p for p in pm.render_problems(old)))
        pm.adopt(old)
        self.assertEqual(pm.render_problems(old), [])
        self.assertTrue(pm.license_problems(old), 'no licence chosen holds the render')
        pm.set_license(old, 'all_rights_reserved', 'keep all rights', via='cli')
        self.assertEqual(pm.license_problems(old), [])

    def test_gate_row(self):
        old = old_project(self.tmp)
        self.assertEqual(pm.gate_rows(old)[0][0], 'FAIL')
        pm.adopt(old)
        st, row, _ = pm.gate_rows(old)[0]
        self.assertEqual((st, row), ('PASS', 'project.manifest'))


class Adopt(Tmp):
    def test_adopt_folds_metadata_and_leaves_the_licence_unchosen(self):
        d = old_project(self.tmp, meta={'title': 'Night Run', 'artist': 'R', 'composer': 'R', 'year': 2025,
                                         'license': 'AGPL-3.0-or-later', 'copyright': 'mine'})
        r = pm.adopt(d)
        self.assertTrue(r['adopted'])
        doc = pm.read(d)
        self.assertEqual(doc['title'], 'Night Run')
        self.assertEqual(doc['kind'], 'piece')
        self.assertEqual(doc['metadata']['artist'], 'R')
        self.assertEqual(doc['metadata']['year'], '2025')
        self.assertIsNone(doc['output']['license'], 'a licence in the old file is not carried over')
        self.assertEqual(doc['adopted']['moved'], ['metadata.json'])
        self.assertFalse(os.path.exists(os.path.join(d, 'metadata.json')))
        self.assertTrue(glob.glob(os.path.join(d, pm.BACKUPS, 'metadata.*.json')), 'the old file is kept as a backup')
        self.assertTrue(any('licence' in n for n in r['notes']))
        self.assertEqual(pm.status(d), 'valid')

    def test_adopt_is_idempotent(self):
        d = old_project(self.tmp)
        first = pm.read(d) if pm.has_manifest(d) else pm.adopt(d)['doc']
        second = pm.adopt(d)
        self.assertFalse(second['adopted'])
        self.assertEqual(pm.read(d)['id'], first['id'])

    def test_a_plain_folder_is_refused(self):
        d = os.path.join(self.tmp, 'plain')
        os.makedirs(d)
        with self.assertRaises(ValueError):
            pm.adopt(d)

    def test_adopt_all(self):
        for n in ('a', 'b', 'c'):
            old_project(self.tmp, n)
        os.makedirs(os.path.join(self.tmp, 'notes'))
        res = pm.adopt_all(self.tmp)
        self.assertEqual(sorted(os.path.basename(r['path']) for r in res if r.get('adopted')), ['a', 'b', 'c'])
        self.assertEqual({e['status'] for e in pm.scan(self.tmp) if e['status']}, {'valid'})

    def test_film_cues_record_the_film(self):
        film = os.path.join(self.tmp, 'film')
        os.makedirs(os.path.join(film, 'cues'))
        with open(os.path.join(film, 'film.json'), 'w', encoding='utf-8') as fh:
            json.dump({'title': 'Glaciers', 'fps': 25}, fh)
        old_project(os.path.join(film, 'cues'), 'reel_1')
        pm.adopt_tree(film)
        fdoc, cdoc = pm.read(film), pm.read(os.path.join(film, 'cues', 'reel_1'))
        self.assertEqual(fdoc['kind'], 'film')
        self.assertEqual(cdoc['kind'], 'cue')
        self.assertEqual(cdoc['film'], {'id': fdoc['id'], 'cue': 'reel_1'})


class ShippedProjects(unittest.TestCase):
    def test_every_shipped_project_is_adopted_with_no_licence_chosen(self):
        dirs = sorted(d for d in glob.glob(os.path.join(ROOT, 'projects', '*')) if os.path.isdir(d))
        self.assertTrue(dirs)
        for d in dirs:
            if not pm.has_scores(d) and not pm.has_manifest(d):
                continue
            with self.subTest(project=os.path.basename(d)):
                self.assertEqual(pm.inspect(d)['status'], 'valid', pm.inspect(d)['problems'])
                self.assertFalse(os.path.exists(os.path.join(d, 'metadata.json')))
                self.assertIsNone(pm.read(d)['output']['license'],
                                  'an adopted project waits for the person to choose its licence')

    def test_default_tags_carry_no_agpl(self):
        with open(os.path.join(ROOT, 'presets', 'metadata', 'metadata.json'), encoding='utf-8') as fh:
            text = fh.read()
        self.assertNotIn('AGPL', json.dumps({k: v for k, v in json.loads(text).items() if not k.startswith('_')}))


class Licence(Tmp):
    def test_catalogue(self):
        ids = output_license.ids()
        self.assertEqual(len(ids), 8)
        self.assertEqual(output_license.catalog()['recommended'], 'all_rights_reserved')
        for i in ids:
            lic = output_license.get(i)
            self.assertTrue(lic['plain'] and lic['short'] and lic['name'], i)
        self.assertNotIn('agpl', ' '.join(ids).lower())

    def test_tags(self):
        t = output_license.tags('cc_by_4', 'Rasheedh', '2026')
        self.assertEqual(t['license'], 'CC BY 4.0')
        self.assertIn('creativecommons.org/licenses/by/4.0', t['license_url'])
        self.assertIn('Rasheedh', t['copyright'])
        none = output_license.tags(None, 'Rasheedh', '2026')
        self.assertEqual(none['license'], '')
        self.assertIn('2026', none['copyright'])

    def test_set_license_needs_the_persons_words_from_the_plan_or_cli(self):
        d = old_project(self.tmp)
        pm.adopt(d)
        with self.assertRaises(ValueError):
            pm.set_license(d, 'cc0_1', '', via='cli')
        with self.assertRaises(ValueError):
            pm.set_license(d, 'agpl', 'yes', via='cli')
        doc = pm.set_license(d, 'cc0_1', '', via='mixer')      # a button the person pressed
        self.assertEqual(doc['output']['license'], 'cc0_1')
        self.assertEqual(doc['output']['chosen']['via'], 'mixer')

    def test_conflicts(self):
        src = lambda cls: dict(kind='sf2', id=cls, name=cls, cls=cls, why='test', credit=f'{cls} credit')  # noqa: E731
        lv = lambda lic, cls: [s for s, _ in output_license.conflicts(lic, [src(cls)])]  # noqa: E731
        self.assertIn('WARN', lv('all_rights_reserved', 'noncommercial'))
        self.assertNotIn('WARN', lv('cc_by_nc_4', 'noncommercial'))
        self.assertIn('WARN', lv('cc_by_4', 'unread'))
        self.assertIn('WARN', lv('cc0_1', 'share_alike'))
        self.assertNotIn('WARN', lv('cc_by_sa_4', 'share_alike'))
        self.assertEqual(lv('cc_by_4', 'free'), [])
        self.assertEqual(output_license.credits([src('credit'), src('free')]), ['credit credit'])

    def test_sources_and_head_data_credits(self):
        score = dict(SCORE, output_targets=['binaural'])
        found = output_license.sources(None, score)
        hrtf = [s for s in found if s['kind'] == 'hrtf']
        self.assertTrue(hrtf, found)
        self.assertTrue(any('FABIAN' in c or 'SADIE' in c for c in output_license.credits(found)))

    def test_credit_lines(self):
        with open(os.path.join(ROOT, 'references', 'data', 'licenses', 'credits.json'), encoding='utf-8') as fh:
            credits = json.load(fh)
        text = json.dumps(credits)
        self.assertIn('CC BY 4.0', text)
        self.assertIn('Apache', text)

    def test_gate_row(self):
        d = old_project(self.tmp)
        pm.adopt(d)
        self.assertEqual(output_license.gate_rows(d, SCORE)[0][0], 'WARN')
        pm.set_license(d, 'all_rights_reserved', 'mine', via='cli')
        self.assertEqual(output_license.gate_rows(d, SCORE)[0][0], 'PASS')


class Plan(Tmp):
    def test_plan_without_licence_fails(self):
        doc = filled_plan()
        doc['plan']['output_license'] = ''
        self.assertTrue(any(lv == 'FAIL' and 'output_license' in t for lv, t in plan_gate.problems(doc)))
        doc['plan']['output_license'] = 'all_rights_reserved'
        self.assertFalse(any('output_license' in t for _lv, t in plan_gate.problems(doc)))

    def test_approval_copies_the_licence_into_the_manifest(self):
        d = old_project(self.tmp)
        pm.adopt(d)
        doc = filled_plan()
        doc['plan']['output_license'] = 'cc_by_nc_4'
        plan_gate.save(d, doc)
        plan_gate.approve(d, 'yes, non-commercial is fine')
        out = pm.read(d)['output']
        self.assertEqual(out['license'], 'cc_by_nc_4')
        self.assertEqual(out['chosen']['via'], 'plan')
        self.assertEqual(out['chosen']['words'], 'yes, non-commercial is fine')

    def test_template_leaves_it_empty(self):
        with open(os.path.join(ROOT, 'templates', 'plan.json'), encoding='utf-8') as fh:
            self.assertEqual(json.load(fh)['plan']['output_license'], '')


class Tags(Tmp):
    def setUp(self):
        super().setUp()
        import ingest_metadata
        self.im = ingest_metadata
        self.d = old_project(self.tmp, meta={'artist': 'R'})
        pm.adopt(self.d)

    def test_no_licence_chosen_writes_no_licence_tag(self):
        tags = self.im.build(SCORE, self.d)
        self.assertFalse(tags.get('license'))
        self.assertNotIn('AGPL', json.dumps(tags))
        self.assertIn('Copyright', tags.get('copyright', ''))
        self.assertEqual(tags.get('artist'), 'R', 'the manifest metadata block feeds the tags')

    def test_chosen_licence_is_written(self):
        pm.set_license(self.d, 'cc_by_4', 'credit me', via='cli')
        tags = self.im.build(SCORE, self.d)
        self.assertEqual(tags['license'], 'CC BY 4.0')
        self.assertIn('creativecommons.org', tags['license_url'])


class Scaffold(Tmp):
    def test_new_project_and_film_have_manifests(self):
        import setup_project
        p = os.path.join(self.tmp, 'piece')
        setup_project.scaffold_project(p, 'Piece')
        self.assertEqual(pm.status(p), 'valid')
        self.assertFalse(os.path.exists(os.path.join(p, 'metadata.json')))
        f = os.path.join(self.tmp, 'film')
        setup_project.scaffold_film_project(f, 'Film', fps=25)
        self.assertEqual(pm.read(f)['kind'], 'film')
        cues = pm.cue_dirs(f)
        self.assertTrue(cues)
        self.assertEqual(pm.read(cues[0])['kind'], 'cue')
        self.assertEqual(pm.read(cues[0])['film']['id'], pm.read(f)['id'])


class Mixer(Tmp):
    def setUp(self):
        super().setUp()
        sys.path.insert(0, os.path.join(ROOT, 'mixer-ui', 'api'))
        try:
            import projects
            import projectdocs
        except ImportError as exc:                                          # pragma: no cover
            self.skipTest(f'mixer api not importable here: {exc}')
        self.P, self.D = projects, projectdocs
        self._state = mock.patch.object(projects, 'STATE_PATH', os.devnull)
        self._state.start()

    def tearDown(self):
        self._state.stop()
        super().tearDown()

    def test_old_folder_asks_before_opening(self):
        d = old_project(self.tmp)
        r = self.P.open_path(d)
        self.assertEqual(r['kind'], 'old')
        self.assertEqual(r['question'], 'Old project, adopt it?')
        self.assertFalse(pm.has_manifest(d), 'nothing is written before the person says yes')
        with self.assertRaises(KeyError):
            self.P.project_dir(self.P.project_id(d))
        r = self.P.open_path(d, adopt=True)
        self.assertEqual(r['kind'], 'project')
        self.assertEqual(r['project']['status'], 'valid')
        self.assertEqual(self.P.project_dir(r['project']['id']), d)

    def test_broken_manifest_shows_its_errors(self):
        d = old_project(self.tmp)
        pm.adopt(d)
        with open(pm.path_of(d), 'w', encoding='utf-8') as fh:
            json.dump({'format': pm.FORMAT}, fh)
        r = self.P.open_path(d)
        self.assertEqual(r['kind'], 'broken')
        self.assertTrue(r['problems'])

    def test_browse_marks_each_folder(self):
        old_project(self.tmp, 'old')
        pm.adopt(old_project(self.tmp, 'new'))
        os.makedirs(os.path.join(self.tmp, 'plain'))
        b = self.P.browse(self.tmp)
        st = {e['name']: e['status'] for e in b['entries']}
        self.assertEqual(st, {'old': 'not_adopted', 'new': 'valid', 'plain': None})
        self.assertEqual(b['path'], os.path.abspath(self.tmp))
        self.assertTrue(b['roots'])
        self.assertEqual(os.listdir(os.path.join(self.tmp, 'old')), ['scores'], 'browsing writes nothing')

    def test_adopt_endpoint(self):
        d = old_project(self.tmp, meta={'artist': 'R'})
        r = self.P.adopt(d)
        self.assertEqual(r['kind'], 'project')
        self.assertEqual(len(r['adopted']), 1)

    def test_manifest_editor_keeps_engine_fields_and_licence(self):
        d = old_project(self.tmp)
        pm.adopt(d)
        r = self.P.open_path(d)
        pid = r['project']['id']
        g = self.D.doc_get(pid, 'manifest')
        data = dict(g['data'])
        old_id = data['id']
        data.update(title='Renamed', id='not-a-uuid', output=dict(data['output'], license='cc0_1'))
        res = self.D.doc_save(pid, dict(kind='manifest', data=data))
        self.assertTrue(res['ok'], res)
        self.assertEqual(pm.read(d)['title'], 'Renamed')
        self.assertEqual(pm.read(d)['id'], old_id)
        self.assertIsNone(pm.read(d)['output']['license'], 'the licence changes only by the chooser')
        bad = dict(data, metadata=dict(data.get('metadata') or {}, year='soon'))
        res = self.D.doc_save(pid, dict(kind='manifest', data=bad))
        self.assertFalse(res['ok'])
        self.assertEqual(pm.read(d)['title'], 'Renamed', 'a refused save writes nothing')
        res = self.D.license_set(pid, {'license': 'cc_by_sa_4'})
        self.assertEqual(pm.read(d)['output']['license'], 'cc_by_sa_4')
        self.assertEqual(pm.read(d)['output']['chosen']['via'], 'mixer')

    def test_licence_choices_for_the_page(self):
        c = self.D.license_choices()
        self.assertEqual([x['id'] for x in c['choices']], output_license.ids())
        self.assertEqual(c['recommended'], 'all_rights_reserved')


if __name__ == '__main__':
    unittest.main()
