"""The render window (mixer-ui/web/js/renderdialog.js) and the gate report it reads (mixer-ui/api/gatepanel.py).

The pipeline writes reports/ci_report.json with `ci_summary` and `ci_checks` ({level, check, detail}); a stem-gate stop
writes {level, name, detail} and `pass_`. The window groups every row as failed, warnings and passed, and reads the
pipeline's "[CI/CD Stage <n>: ...]" lines as its steps."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)
HAVE_NODE = bool(shutil.which('node'))


class GateReport(unittest.TestCase):
    def setUp(self):
        import gatepanel
        self.gp = gatepanel
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, 'reports'))
        self._pd = gatepanel.project_dir
        gatepanel.project_dir = lambda pid: self.tmp

    def tearDown(self):
        self.gp.project_dir = self._pd
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, doc):
        with open(os.path.join(self.tmp, 'reports', 'ci_report.json'), 'w', encoding='utf-8') as f:
            json.dump(doc, f)

    def test_no_report(self):
        g = self.gp.gate_report('x')
        self.assertFalse(g['has_report'])
        self.assertEqual(g['rows'], [])
        self.assertIsNone(g['written'])

    def test_pipeline_report_rows(self):
        self.write(dict(status='FAILED', ci_summary=dict(**{'pass': 1}, warn=1, fail=1), ci_checks=[
            dict(level='PASS', check='loudness', detail='-14.0 LUFS'),
            dict(level='WARN', check='stem.tempo', detail='stem "Cello": drifts'),
            dict(level='FAIL', check='true_peak', detail='-0.2 dBTP over the ceiling')]))
        g = self.gp.gate_report('x')
        self.assertTrue(g['has_report'])
        self.assertEqual([r['level'] for r in g['rows']], ['PASS', 'WARN', 'FAIL'], 'every row, in the gate order')
        self.assertEqual([r['id'] for r in g['rows']], ['loudness', 'stem.tempo', 'true_peak'])
        self.assertEqual(g['rows'][1]['detail'], 'stem "Cello": drifts', 'the gate\'s own words are kept')
        self.assertEqual([i['status'] for i in g['issues']], ['WARN', 'FAIL'], 'issues stay the failed and warned rows')
        self.assertEqual(g['summary'], {'pass': 1, 'warn': 1, 'fail': 1})
        self.assertEqual(g['status'], 'FAILED')
        self.assertIsInstance(g['written'], float)

    def test_stem_stop_report(self):
        self.write(dict(status='FAILED', ci_summary=dict(pass_=2, warn=0, fail=1),
                        ci_checks=[dict(level='FAIL', name='stem.integrity', detail='stem "Bass": not measurable')]))
        g = self.gp.gate_report('x')
        self.assertEqual(g['rows'][0]['id'], 'stem.integrity')
        self.assertEqual(g['summary']['pass'], 2)


@unittest.skipUnless(HAVE_NODE, 'needs node')
class StagesAndTracks(unittest.TestCase):
    def test_read_stages_and_row_track(self):
        js = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'renderdialog.js')
        script = (
            'globalThis.location = { search: "" }; globalThis.window = globalThis;'
            f'const m = await import({json.dumps("file://" + js)});'
            'const log = ["x", "[CI/CD Stage 1: Score]", "[CI/CD Stage 1b: Gate]", "[CI/CD Stage 4: Stems]", "[CI/CD Stage 4b: Stem Gate]"];'
            'const r = m.readStages(log); const first = [...r.seen].sort();'
            'const later = m.readStages(["[CI/CD Stage 6: Quality gate]"], m.STAGES, r.seen);'
            'console.log(JSON.stringify({ at: r.at, seen: first, later: later.at,'
            ' quoted: m.rowTrack({ id: "stem.integrity", detail: \'stem "Cello": x\' }, ["Cello", "Cel"]),'
            ' idpart: m.rowTrack({ id: "mix:Bass", detail: "" }, ["Cello", "Bass"]),'
            ' none: m.rowTrack({ id: "loudness", detail: "too quiet for the bass" }, ["bass"]) }));')
        out = subprocess.run(['node', '--input-type=module', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(got['at'], 3, 'stage 4b is the stem gate, the fourth step')
        self.assertEqual(got['seen'], [0, 2, 3], 'stage 2 and 3 never printed: the step is not marked as seen')
        self.assertEqual(got['later'], 5, 'a trimmed log keeps what an earlier read saw')
        self.assertEqual(got['quoted'], 'Cello', 'the longest quoted name wins')
        self.assertEqual(got['idpart'], 'Bass')
        self.assertIsNone(got['none'], 'a word in the message is not a link: only a quoted name or an id segment')


if __name__ == '__main__':
    unittest.main()
