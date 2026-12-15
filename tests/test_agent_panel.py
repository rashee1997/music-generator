"""The agent panel's newer parts: the project's files read for the agent (mixer-ui/api/agentctx.py) and, in the page,
the autonomy dial, the steps checklist and Review mode's change set (web/js/copilot.js, web/js/agentbridge.js).

No real model service is called: the stand-in service from test_mixer_copilot.py answers as a model would. The page
test boots the real page under the DOM stand-in; it is skipped where Node is not installed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
for p in (API, os.path.dirname(os.path.abspath(__file__))):
    if p not in sys.path:
        sys.path.insert(0, p)

import agentctx  # noqa: E402
from test_mixer_copilot import FakeService, _free_port  # noqa: E402


class ProjectFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        d = self.tmp
        for sub in ('direction', 'reports', 'presets/instruments'):
            os.makedirs(os.path.join(d, sub))
        with open(os.path.join(d, 'direction', 'plan_sheet.md'), 'w') as f:
            f.write('# The plan\nA quiet dawn.\n')
        with open(os.path.join(d, 'direction', 'plan.json'), 'w') as f:
            json.dump(dict(approval=dict(status='approved')), f)
        with open(os.path.join(d, 'reports', 'research_dawn.md'), 'w') as f:
            f.write('# Dawn birds\n## Calls\n' + 'x' * (agentctx.MAX_TEXT + 50))
        with open(os.path.join(d, 'reports', 'ci_report.json'), 'w') as f:
            json.dump(dict(status='FAILED', ci_summary=dict(fail=1), ci_checks=[
                dict(level='PASS', check='a', detail='ok'), dict(level='WARN', check='b', detail='w'),
                dict(level='FAIL', check='c', detail='f')]), f)
        with open(os.path.join(d, 'presets', 'instruments', 'flute.json'), 'w') as f:
            f.write('{}')
        with open(os.path.join(d, 'secret.txt'), 'w') as f:
            f.write('no')
        self.old = agentctx.project_dir
        agentctx.project_dir = lambda pid: d

    def tearDown(self):
        agentctx.project_dir = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_overview_has_every_section(self):
        out = agentctx.project_context('p')
        self.assertEqual(set(agentctx.PARTS) <= set(out), True)
        self.assertIn('quiet dawn', out['plan']['sheet'])
        self.assertEqual(out['plan']['status'], 'approved')
        self.assertEqual(out['research'][0]['headings'], ['Dawn birds', 'Calls'])
        self.assertEqual(out['presets'], {'instruments': ['presets/instruments/flute.json']})
        self.assertEqual([r['level'] for r in out['gate']['rows']], ['FAIL', 'WARN'])   # failures first, no passes

    def test_one_part_and_a_long_file_in_parts(self):
        self.assertEqual(list(agentctx.project_context('p', {'part': ['gate']})), ['gate'])
        first = agentctx.project_context('p', {'file': ['reports/research_dawn.md']})
        self.assertEqual(len(first['text']), agentctx.MAX_TEXT)
        rest = agentctx.project_context('p', {'file': ['reports/research_dawn.md'], 'offset': [str(first['next_offset'])]})
        self.assertIsNone(rest['next_offset'])

    def test_only_project_md_and_json(self):
        with self.assertRaises(ValueError):
            agentctx.project_context('p', {'file': ['../../etc/passwd.json']})
        with self.assertRaises(ValueError):
            agentctx.project_context('p', {'file': ['secret.txt']})
        with self.assertRaises(ValueError):
            agentctx.project_context('p', {'part': ['everything']})


@unittest.skipUnless(shutil.which('node'), 'Node is not installed')
class Page(unittest.TestCase):
    """Review mode end to end: the stand-in model reads the project's files, posts its steps, stages two changes;
    nothing changes until the change set is applied with the second step left out; the set's undo steps back."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

        def script(method, path, body, headers):
            msgs = body['messages']
            results = [m for m in msgs if m['role'] == 'tool']
            names = {t['function']['name'] for t in body.get('tools', [])}
            assert {'project_files', 'steps', 'run_command'} <= names, names
            call = lambda i, name, args: dict(id=f'call_{i}', type='function', function=dict(name=name, arguments=json.dumps(args)))
            if len(results) == 0:
                tc = [call(0, 'steps', dict(items=[dict(text='Read the plan', status='doing'), dict(text='Lower the part')])),
                      call(1, 'project_files', {}), call(2, 'mixer_context', dict(include=['parts']))]
            elif len(results) == 3:
                cls.first_part = json.loads(results[2]['content'])['parts'][0]['name']
                tc = [call(3, 'run_command', dict(name='track.set', args=dict(track=cls.first_part, gain_db=-9), why='quieter, as asked')),
                      call(4, 'run_command', dict(name='ui.click', args=dict(key='#save'), why='keep it'))]
            else:
                return 200, dict(choices=[dict(message=dict(role='assistant', content='Two changes are ready for you.'))])
            return 200, dict(choices=[dict(finish_reason='tool_calls', message=dict(role='assistant', content=None, tool_calls=tc))])

        cls.svc = FakeService(script)
        cfg = os.path.join(cls.tmp, 'copilot.json')
        with open(cfg, 'w') as f:
            json.dump(dict(provider='custom', base_url=cls.svc.url, model='stand-in', tool_mode='native'), f)
        cls.port = _free_port()
        cls.base = f'http://127.0.0.1:{cls.port}'
        env = dict(os.environ, MUSICGEN_COPILOT_CONFIG=cfg)
        cls.proc = subprocess.Popen([sys.executable, os.path.join(API, 'server.py'), '--projects', os.path.join(ROOT, 'projects'),
                                     '--port', str(cls.port), '--no-state'], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                cls.projects = json.load(urllib.request.urlopen(cls.base + '/api/projects', timeout=2))
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError('the mixer server did not start')

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(10)
        cls.svc.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_review_mode_change_set(self):
        pid = next((p['id'] for p in self.projects if os.path.basename(p.get('path') or p.get('dir') or '') == 'redline_apex'), self.projects[0]['id'])
        files = json.load(urllib.request.urlopen(f'{self.base}/api/copilot/project/{pid}', timeout=10))
        self.assertTrue(set(agentctx.PARTS) <= set(files), files.keys())
        env = dict(os.environ, MIXER_SHIM_HTML=os.path.join(ROOT, 'mixer-ui', 'web', 'index.html'), MIXER_SHIM_BASE=self.base)
        args = ['node', '--import', './tests/js/dom_shim.mjs', 'tests/js/boot_page.mjs', 'mixer-ui/web', pid, 'tests/js/checks_agentpanel.mjs']
        out = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180).stdout
        line = [x for x in out.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, out[-2000:])
        rep = json.loads(line[-1][len('@@REPORT@@'):])
        self.assertTrue(rep['booted'] and rep['opened'], rep)
        self.assertEqual(rep['errors'], [])
        r = rep['results']
        self.assertTrue(r['dial'])
        self.assertEqual(r['mode_default'], 'ask')                     # old behaviour unless the person turns the dial
        self.assertEqual(r['mode_set'], 'review')
        self.assertEqual(r['answer'], 'Two changes are ready for you.')
        self.assertTrue(set(agentctx.PARTS) <= set(r['files'] or []), r['files'])
        self.assertEqual(r['checklist'], 2)
        self.assertTrue(r['why_shown'])
        self.assertAlmostEqual(r['gain_staged'], r['gain_before'])     # staged: nothing changed yet
        self.assertTrue(r['card'])
        self.assertEqual(r['pending'], ['track.set', 'ui.click'])
        self.assertEqual(r['applied']['applied'], 1)
        self.assertEqual(r['applied']['skipped'], 1)                   # Save was left out
        self.assertAlmostEqual(r['gain_applied'], -9)
        self.assertTrue(r['card_after'])
        self.assertAlmostEqual(r['gain_undone'], r['gain_before'])


if __name__ == '__main__':
    unittest.main()
