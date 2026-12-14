"""The plan gate on the render path and the plan sheet (direction/plan_sheet.md): the sheet follows every save,
approval and skip; the pipeline's stage 1c holds a render with no approved plan; the quality gate's plan rows
(plan.approved, plan.length, plan.singing) check the master against the plan and are recorded on the sheet; the
mixer's plan document carries the same hold the co-pilot shows."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import plan_gate  # noqa: E402
from test_composing_intake import filled_plan  # noqa: E402


def sheet(d):
    with open(plan_gate.sheet_path(d), encoding='utf-8') as fh:
        return fh.read()


def approved(d, **plan):
    doc = filled_plan()
    doc['plan'].update(plan)
    plan_gate.save(d, doc)
    return plan_gate.approve(d, 'yes, that is it')


class Sheet(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='plansheet_')

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_save_writes_the_sheet_in_the_direction_folder(self):
        plan_gate.save(self.d, filled_plan())
        p = os.path.join(self.d, 'direction', 'plan_sheet.md')
        self.assertTrue(os.path.isfile(p))
        text = sheet(self.d)
        self.assertIn('# Plan sheet', text)
        self.assertIn('waiting', text.lower())
        self.assertIn('A slow flute tune rises', text)
        self.assertIn('a calm piece for a temple scene at dawn', text)
        with open(p, 'rb') as fh:
            self.assertNotIn(b'\r\n', fh.read())

    def test_approval_and_skip_show_the_persons_words(self):
        approved(self.d)
        self.assertIn('yes, that is it', sheet(self.d))
        self.assertIn('Approved by the person', sheet(self.d))
        d2 = tempfile.mkdtemp(prefix='plansheet_')
        try:
            plan_gate.skip(d2, 'just render it, no plan', request='quick test')
            self.assertIn('just render it, no plan', sheet(d2))
        finally:
            shutil.rmtree(d2, ignore_errors=True)

    def test_a_changed_plan_says_so_on_the_sheet(self):
        approved(self.d)
        doc = plan_gate.load(self.d)
        doc['plan']['length_s'] = 90
        plan_gate.save(self.d, doc)
        self.assertEqual(plan_gate.status(doc), 'changed')
        self.assertIn('older version of the plan', sheet(self.d))

    def test_incomplete_plan_lists_what_is_still_empty(self):
        plan_gate.new(self.d, 'something sad')
        self.assertIn('Still to fix', sheet(self.d))

    def test_cli_sheet_and_check(self):
        self.assertEqual(plan_gate.main(['check', self.d]), 1)                 # missing
        plan_gate.save(self.d, filled_plan())
        os.remove(plan_gate.sheet_path(self.d))
        self.assertEqual(plan_gate.main(['sheet', self.d]), 0)
        self.assertTrue(os.path.isfile(plan_gate.sheet_path(self.d)))
        self.assertEqual(plan_gate.main(['check', self.d]), 1)                 # draft
        plan_gate.approve(self.d, 'go ahead')
        self.assertEqual(plan_gate.main(['check', self.d]), 0)


class RenderGate(unittest.TestCase):
    """Pipeline stage 1c: what stops a project render before anything is composed or rendered."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='plangate_')
        os.makedirs(os.path.join(self.d, 'direction'))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_missing_plan_blocks_and_writes_a_draft_with_its_sheet(self):
        probs = plan_gate.render_problems(self.d, request='a sad cello piece')
        self.assertEqual(len(probs), 1)
        self.assertIn('no plan the person agreed to', probs[0])
        doc = plan_gate.load(self.d)
        self.assertEqual(plan_gate.status(doc), 'draft')
        self.assertEqual(doc['request'], 'a sad cello piece')
        self.assertTrue(os.path.isfile(plan_gate.sheet_path(self.d)))
        self.assertIsNone(doc.get('approved'))                                  # the person's yes is not written

    def test_draft_and_changed_block(self):
        plan_gate.save(self.d, filled_plan())
        self.assertIn('has not been approved', plan_gate.render_problems(self.d)[0])
        approved(self.d)
        doc = plan_gate.load(self.d)
        doc['plan']['avoid'] = 'flute'
        plan_gate.save(self.d, doc)
        self.assertIn('changed after the person approved', plan_gate.render_problems(self.d)[0])

    def test_approved_and_skipped_pass(self):
        approved(self.d)
        self.assertEqual(plan_gate.render_problems(self.d), [])
        d2 = tempfile.mkdtemp(prefix='plangate_')
        try:
            plan_gate.skip(d2, 'skip it')
            self.assertEqual(plan_gate.render_problems(d2), [])
        finally:
            shutil.rmtree(d2, ignore_errors=True)

    def test_singing_against_the_plan_blocks_before_rendering(self):
        approved(self.d, singing='none')
        score = dict(tracks=[dict(name='Lead Vocal', instrument='choir_aahs', notes=[[60, 0, 1, 90]])])
        probs = plan_gate.render_problems(self.d, score)
        self.assertEqual(len(probs), 1)
        self.assertIn('no singing', probs[0])
        self.assertEqual(plan_gate.render_problems(self.d, dict(tracks=[dict(name='Flute', instrument='flute')])), [])

    def test_bad_json_is_a_problem_not_a_crash(self):
        with open(plan_gate.path_of(self.d), 'w', encoding='utf-8') as fh:
            fh.write('{not json')
        self.assertIn('not valid JSON', plan_gate.render_problems(self.d)[0])

    def test_no_project_is_not_held(self):
        self.assertEqual(plan_gate.render_problems(None), [])


class GateRows(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='planrows_')
        os.makedirs(os.path.join(self.d, 'direction'))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def levels(self, rows, rid):
        return [lvl for lvl, name, _ in rows if name == rid]

    def test_plan_approved_row(self):
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d), 'plan.approved'), ['FAIL'])
        plan_gate.save(self.d, filled_plan())
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d), 'plan.approved'), ['FAIL'])
        plan_gate.approve(self.d, 'yes')
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d), 'plan.approved'), ['PASS'])

    def test_not_a_project_is_info(self):
        self.assertEqual(plan_gate.gate_rows(None)[0][0], 'INFO')
        bare = tempfile.mkdtemp()
        try:
            self.assertEqual(plan_gate.gate_rows(bare)[0][0], 'INFO')
        finally:
            shutil.rmtree(bare, ignore_errors=True)

    def test_length_within_tolerance(self):
        approved(self.d, length_s=60)
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d, duration_s=66), 'plan.length'), ['PASS'])
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d, duration_s=80), 'plan.length'), ['FAIL'])
        self.assertEqual(self.levels(plan_gate.gate_rows(self.d, duration_s=None), 'plan.length'), ['WARN'])
        # a short piece still gets min_s of room: 8 s on a 20 s plan
        doc = filled_plan()
        doc['plan']['length_s'] = 20
        self.assertEqual(plan_gate.length_rows(doc, 27.5), [])                  # not approved: nothing to hold it to
        doc['approved'] = dict(by_user=True, at='now', words='yes', sha256=plan_gate.digest(doc))
        self.assertEqual(plan_gate.status(doc), 'approved')
        self.assertEqual(plan_gate.length_rows(doc, 27.5)[0][0], 'PASS')
        self.assertEqual(plan_gate.length_rows(doc, 28.5)[0][0], 'FAIL')

    def test_vowels_with_no_voice_fail(self):
        approved(self.d, singing='vowels')
        rows = plan_gate.gate_rows(self.d, score=dict(tracks=[dict(name='Flute', instrument='flute')]))
        self.assertEqual(self.levels(rows, 'plan.singing'), ['FAIL'])

    def test_checks_are_recorded_and_kept_for_the_same_plan_only(self):
        approved(self.d, length_s=60)
        plan_gate.gate_rows(self.d, duration_s=61)
        self.assertIn('The last render, checked against this plan', sheet(self.d))
        self.assertIn('plan.length', sheet(self.d))
        plan_gate.write_sheet(self.d)                                           # same plan: the checks stay
        self.assertIn('The last render, checked against this plan', sheet(self.d))
        doc = plan_gate.load(self.d)
        doc['plan']['length_s'] = 120
        plan_gate.save(self.d, doc)                                             # a new plan: they no longer apply
        self.assertNotIn('The last render, checked against this plan', sheet(self.d))

    def test_rows_are_registered_in_the_gate(self):
        with open(os.path.join(ROOT, 'references', 'data', 'presets', 'gate', 'data', 'rows.json'), encoding='utf-8') as fh:
            rows = json.load(fh)
        rows = rows.get('rows', rows) if isinstance(rows, dict) else rows
        ids = set(rows) if isinstance(rows, dict) else {r.get('id') for r in rows}
        for rid in ('plan.approved', 'plan.length', 'plan.singing'):
            self.assertIn(rid, ids)
        with open(os.path.join(ROOT, 'references', 'data', 'presets', 'gate', 'data', 'tiers.json'), encoding='utf-8') as fh:
            self.assertIn('plan.approved', json.dumps(json.load(fh)))


class Hold(unittest.TestCase):
    def test_hold_follows_the_status(self):
        self.assertIn('no plan yet', plan_gate.hold(None))
        doc = filled_plan()
        self.assertIn('waiting for the person', plan_gate.hold(doc))
        doc['skip_plan'] = dict(by_user=True, at='now', words='skip')
        self.assertIsNone(plan_gate.hold(doc))


class MixerPlanDoc(unittest.TestCase):
    """The co-pilot holds on the server's own reading of the plan: doc_get carries `hold` and the sheet's path, and a
    save through the mixer rewrites the sheet."""

    def setUp(self):
        api = os.path.join(ROOT, 'mixer-ui', 'api')
        if api not in sys.path:
            sys.path.insert(0, api)
        try:
            import projects
            import projectdocs
        except ImportError as exc:                                          # pragma: no cover
            self.skipTest(f'mixer api not importable here: {exc}')
        self.P = projectdocs
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'direction'))
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 'main_score.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(tracks=[]), fh)                                  # a folder with a score is a project
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir
        self.projects = projects

    def tearDown(self):
        self.projects.REGISTRY.pop(self.pid, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_plan_is_held(self):
        g = self.P.doc_get(self.pid, 'plan')
        self.assertEqual(g['status'], 'missing')
        self.assertTrue(g['hold'])
        self.assertEqual(g['sheet'], 'direction/plan_sheet.md')

    def test_save_writes_the_sheet_and_approval_lifts_the_hold(self):
        self.P.doc_save(self.pid, dict(kind='plan', data=filled_plan(), proposal=True))
        self.assertTrue(os.path.isfile(plan_gate.sheet_path(self.pdir)))
        self.assertTrue(self.P.doc_get(self.pid, 'plan')['hold'])
        self.P.plan_act(self.pid, dict(approve='yes please'))
        g = self.P.doc_get(self.pid, 'plan')
        self.assertEqual(g['status'], 'approved')
        self.assertIsNone(g['hold'])
        self.assertIn('yes please', sheet(self.pdir))


if __name__ == '__main__':
    unittest.main()
