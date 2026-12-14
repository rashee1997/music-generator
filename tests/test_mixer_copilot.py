"""The mixer's AI co-pilot: the model side (mixer-ui/api/copilot.py) and the panel (web/js/copilot.js).

No real model service is called: a small local HTTP server stands in for an OpenAI-style service, Anthropic's Messages
API and Gemini, records what it was sent and answers what a model would. The page test boots the real page under the
DOM stand-in (tests/js/dom_shim.mjs) with the stand-in service as its model, lets the co-pilot read the project and
change a part through the page's commands, and undoes the reply; it is skipped where Node is not installed."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)

import copilot  # noqa: E402

SECRET = 'sk-test-0123456789abcdef'


class FakeService:
    """A stand-in model service. `script(kind, path, body, headers)` returns the JSON answer; every request is kept."""

    def __init__(self, script):
        self.script, self.seen = script, []
        svc = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, body):
                svc.seen.append(dict(method=self.command, path=self.path, body=body, headers={k.lower(): v for k, v in self.headers.items()}))
                code, out = svc.script(self.command, self.path, body, svc.seen[-1]['headers'])
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._answer(None)

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                self._answer(json.loads(self.rfile.read(n) or b'{}'))

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = {k: os.environ.get(k) for k in ('MUSICGEN_COPILOT_CONFIG', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY')}
        os.environ['MUSICGEN_COPILOT_CONFIG'] = os.path.join(self.tmp, 'sub', 'copilot.json')
        for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY'):
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_key_is_kept_outside_and_never_shown(self):
        s = copilot.save_settings(dict(provider='openai', model='some-model', api_key=SECRET))
        self.assertNotIn(SECRET, json.dumps(s))
        row = next(p for p in s['providers'] if p['id'] == 'openai')
        self.assertEqual(row['key'], 'saved')
        self.assertTrue(s['ready'])
        path = os.environ['MUSICGEN_COPILOT_CONFIG']
        with open(path) as f:
            self.assertEqual(json.load(f)['keys']['openai'], SECRET)
        if os.name == 'posix':
            self.assertEqual(os.stat(path).st_mode & 0o077, 0)            # readable by the user only
        s = copilot.save_settings(dict(provider='openai', clear_key=True))
        self.assertIsNone(next(p for p in s['providers'] if p['id'] == 'openai')['key'])
        self.assertFalse(s['ready'])

    def test_environment_key(self):
        os.environ['ANTHROPIC_API_KEY'] = SECRET
        s = copilot.save_settings(dict(provider='anthropic', model='m'))
        self.assertEqual(next(p for p in s['providers'] if p['id'] == 'anthropic')['key'], 'environment (ANTHROPIC_API_KEY)')
        self.assertNotIn(SECRET, json.dumps(s))

    def test_never_written_inside_the_repository(self):
        os.environ['MUSICGEN_COPILOT_CONFIG'] = os.path.join(ROOT, 'copilot-test.json')
        with self.assertRaises(ValueError):
            copilot.save_settings(dict(provider='ollama', model='m'))
        self.assertFalse(os.path.exists(os.path.join(ROOT, 'copilot-test.json')))

    def test_refuses_bad_settings(self):
        for bad in (dict(provider='nope'), dict(base_url='file:///etc/passwd'), dict(model='two words'), dict(tool_mode='x'),
                    dict(api_key='has space'), dict(max_tokens='lots')):
            with self.assertRaises(ValueError, msg=bad):
                copilot.save_settings(bad)

    def test_chat_needs_a_model_and_a_key(self):
        copilot.save_settings(dict(provider='openai', model=''))
        with self.assertRaises(ValueError):
            copilot.chat(dict(messages=[dict(role='user', content='hi')]))
        copilot.save_settings(dict(provider='openai', model='m'))
        with self.assertRaises(ValueError) as cm:
            copilot.chat(dict(messages=[dict(role='user', content='hi')]))
        self.assertIn('OPENAI_API_KEY', str(cm.exception))
        with self.assertRaises(ValueError):
            copilot.chat(dict(messages=[]))
        with self.assertRaises(ValueError):
            copilot.chat(dict(messages=[dict(role='system', content='x')]))


TOOLS = [
    dict(name='run_command', description='run one', parameters=dict(type='object', properties=dict(
        name=dict(type='string'), args=dict(type='object', description='free arguments')), required=['name'])),
    dict(name='mixer_context', description='read', parameters=dict(type='object', properties=dict(
        include=dict(type='array', items=dict(type='string', enum=['parts', 'qa']))))),
]
CONVO = [
    dict(role='user', content='duck the strings'),
    dict(role='assistant', content='Looking first.', tool_calls=[dict(id='c1', name='mixer_context', args=dict(include=['parts']))]),
    dict(role='tool', tool_call_id='c1', name='mixer_context', content='{"parts": []}'),
]


class Adapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = os.environ.get('MUSICGEN_COPILOT_CONFIG')
        os.environ['MUSICGEN_COPILOT_CONFIG'] = os.path.join(self.tmp, 'copilot.json')
        self.svc = None

    def tearDown(self):
        if self.svc:
            self.svc.close()
        if self.old is None:
            os.environ.pop('MUSICGEN_COPILOT_CONFIG', None)
        else:
            os.environ['MUSICGEN_COPILOT_CONFIG'] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def serve(self, script, **settings):
        self.svc = FakeService(script)
        copilot.save_settings(dict(dict(base_url=self.svc.url, model='test-model', api_key=SECRET), **settings))
        return self.svc

    def test_openai_style(self):
        def script(method, path, body, headers):
            if method == 'GET':
                return 200, dict(data=[dict(id='b-model'), dict(id='a-model')])
            return 200, dict(choices=[dict(finish_reason='tool_calls', message=dict(role='assistant', content=None, tool_calls=[
                dict(id='x9', type='function', function=dict(name='run_command', arguments='{"name": "track.set", "args": {"track": "strings", "gain_db": -4}}'))]))],
                usage=dict(prompt_tokens=10, completion_tokens=5))
        svc = self.serve(script, provider='openrouter')
        turn = copilot.chat(dict(messages=CONVO, tools=TOOLS, system='page note'))
        self.assertEqual(turn['message']['tool_calls'], [dict(id='x9', name='run_command', args=dict(name='track.set', args=dict(track='strings', gain_db=-4)))])
        req = svc.seen[-1]
        self.assertEqual(req['path'], '/chat/completions')
        self.assertEqual(req['headers']['authorization'], f'Bearer {SECRET}')
        msgs = req['body']['messages']
        self.assertEqual(msgs[0]['role'], 'system')
        self.assertIn('co-pilot inside the music-generator mixer', msgs[0]['content'])
        self.assertIn('page note', msgs[0]['content'])
        self.assertEqual(msgs[2]['tool_calls'][0]['function']['name'], 'mixer_context')
        self.assertEqual(json.loads(msgs[2]['tool_calls'][0]['function']['arguments']), dict(include=['parts']))
        self.assertEqual(msgs[3], dict(role='tool', tool_call_id='c1', content='{"parts": []}'))
        self.assertEqual(req['body']['tools'][0]['function']['name'], 'run_command')
        self.assertEqual(copilot.models({})['models'], ['a-model', 'b-model'])

    def test_no_key_for_a_local_service(self):
        svc = self.serve(lambda *a: (200, dict(choices=[dict(message=dict(content='hi'))])), provider='ollama', api_key='')
        self.assertEqual(copilot.chat(dict(messages=[dict(role='user', content='x')]))['message']['content'], 'hi')
        self.assertNotIn('authorization', svc.seen[-1]['headers'])

    def test_anthropic_native(self):
        blocks = [dict(type='thinking', thinking='', signature='sig'), dict(type='text', text='Ducking now.'),
                  dict(type='tool_use', id='toolu_1', name='run_command', input=dict(name='automation.set', args=dict(track='strings')))]

        def script(method, path, body, headers):
            if method == 'GET':
                return 200, dict(data=[dict(id='m-two'), dict(id='m-one')])
            return 200, dict(content=blocks, stop_reason='tool_use', usage=dict(input_tokens=3, output_tokens=4))
        svc = self.serve(script, provider='anthropic')
        turn = copilot.chat(dict(messages=CONVO, tools=TOOLS))
        m = turn['message']
        self.assertEqual(m['content'], 'Ducking now.')
        self.assertEqual(m['tool_calls'], [dict(id='toolu_1', name='run_command', args=dict(name='automation.set', args=dict(track='strings')))])
        self.assertEqual(m['raw']['data'], blocks)
        req = svc.seen[-1]
        self.assertEqual(req['path'], '/v1/messages')
        self.assertEqual(req['headers']['x-api-key'], SECRET)
        self.assertEqual(req['headers']['anthropic-version'], '2023-06-01')
        b = req['body']
        self.assertNotIn('temperature', b)
        self.assertNotIn('tool_choice', b)
        self.assertIn('co-pilot', b['system'])
        self.assertEqual(b['tools'][0]['input_schema'], TOOLS[0]['parameters'])
        self.assertEqual(b['messages'][1]['content'][1], dict(type='tool_use', id='c1', name='mixer_context', input=dict(include=['parts'])))
        self.assertEqual(b['messages'][2]['content'], [dict(type='tool_result', tool_use_id='c1', content='{"parts": []}')])

        # the model's own blocks go back unchanged, and the results of its calls follow in one user turn
        nxt = CONVO + [m, dict(role='tool', tool_call_id='toolu_1', name='run_command', content='boom', is_error=True)]
        copilot.chat(dict(messages=nxt, tools=TOOLS))
        sent = svc.seen[-1]['body']['messages']
        self.assertEqual(sent[3], dict(role='assistant', content=blocks))
        self.assertEqual(sent[4]['content'], [dict(type='tool_result', tool_use_id='toolu_1', content='boom', is_error=True)])
        self.assertEqual(copilot.models({})['models'], ['m-one', 'm-two'])

    def test_anthropic_refusal(self):
        self.serve(lambda *a: (200, dict(content=[], stop_reason='refusal', stop_details=dict(explanation='not this'))), provider='anthropic')
        self.assertIn('declined', copilot.chat(dict(messages=[dict(role='user', content='x')]))['message']['content'])

    def test_gemini_native(self):
        parts = [dict(text='thinking', thought=True), dict(functionCall=dict(name='run_command', args=dict(name='track.set', args='{"track": "a", "pan": 0.5}')),
                                                         thoughtSignature='abc')]

        def script(method, path, body, headers):
            if method == 'GET':
                return 200, dict(models=[dict(name='models/g-chat', supportedGenerationMethods=['generateContent']),
                                         dict(name='models/g-embed', supportedGenerationMethods=['embedContent'])])
            return 200, dict(candidates=[dict(content=dict(role='model', parts=parts), finishReason='STOP')])
        svc = self.serve(script, provider='gemini', model='models/g-chat')
        turn = copilot.chat(dict(messages=CONVO, tools=TOOLS))
        c = turn['message']['tool_calls'][0]
        self.assertEqual((c['name'], c['args']), ('run_command', dict(name='track.set', args=dict(track='a', pan=0.5))))
        self.assertEqual(turn['message']['content'], '')                  # a thought is not the answer
        req = svc.seen[-1]
        self.assertEqual(req['path'], '/models/g-chat:generateContent')
        self.assertEqual(req['headers']['x-goog-api-key'], SECRET)
        decl = req['body']['tools'][0]['functionDeclarations'][0]
        self.assertEqual(decl['parameters']['properties']['args']['type'], 'STRING')   # free arguments travel as JSON text
        self.assertEqual(decl['parameters']['properties']['name']['type'], 'STRING')
        self.assertIn('co-pilot', req['body']['systemInstruction']['parts'][0]['text'])
        contents = req['body']['contents']
        self.assertEqual(contents[1]['role'], 'model')
        self.assertEqual(contents[2]['parts'][0]['functionResponse']['name'], 'mixer_context')
        nxt = CONVO + [turn['message'], dict(role='tool', tool_call_id=c['id'], name='run_command', content='ok')]
        copilot.chat(dict(messages=nxt, tools=TOOLS))
        self.assertEqual(svc.seen[-1]['body']['contents'][3]['parts'], parts)   # thought signature and all
        self.assertEqual(copilot.models({})['models'], ['g-chat'])

    def test_text_tool_mode(self):
        answer = 'I will look.\n```tool\n{"name": "mixer_context", "arguments": {"include": ["qa"]}}\n```'
        svc = self.serve(lambda *a: (200, dict(choices=[dict(message=dict(content=answer))])), provider='custom', tool_mode='text')
        turn = copilot.chat(dict(messages=CONVO, tools=TOOLS))
        self.assertEqual(turn['message']['content'], 'I will look.')
        self.assertEqual([(c['name'], c['args']) for c in turn['message']['tool_calls']], [('mixer_context', dict(include=['qa']))])
        b = svc.seen[-1]['body']
        self.assertNotIn('tools', b)
        self.assertIn('```tool', b['messages'][0]['content'])
        self.assertEqual(b['messages'][3]['role'], 'user')
        self.assertIn('Result of mixer_context', b['messages'][3]['content'])

    def test_service_errors_are_readable(self):
        self.serve(lambda *a: (401, dict(error=dict(message='invalid key'))), provider='openai')
        with self.assertRaises(ValueError) as cm:
            copilot.post(['chat'], dict(messages=[dict(role='user', content='x')]))
        self.assertIn('401', str(cm.exception))
        self.assertIn('invalid key', str(cm.exception))
        self.assertNotIn(SECRET, str(cm.exception))


class Rules(unittest.TestCase):
    def q(self, **kw):
        return {k: [str(v)] for k, v in kw.items()}

    def test_listing_section_and_search(self):
        r = copilot.rules({})
        self.assertEqual([f['file'] for f in r['files']], ['AGENTS.md', 'SKILL.md', 'CHECKLIST.md'])
        self.assertTrue(any(x.startswith('references/') for x in r['more']))
        sec = copilot.rules(self.q(file='AGENTS.md', heading='Constraints'))
        self.assertTrue(sec['text'].startswith('## 1. Constraints'))
        self.assertNotIn('## 2. Workflow', sec['text'])
        hits = copilot.rules(self.q(file='AGENTS.md', search='gate'))
        self.assertGreater(hits['count'], 0)

    def test_only_the_rules(self):
        for bad in ('scripts/pipeline.py', '../etc/passwd.md', 'references/../../x.md', 'mixer-ui/api/copilot.py', 'README.md'):
            with self.assertRaises((ValueError, KeyError), msg=bad):
                copilot.rules(self.q(file=bad))

    def test_system_prompt_carries_the_stance(self):
        p = copilot.system_prompt()
        self.assertIn('compose first', p.lower())
        self.assertIn('Sound design stays in presets', p)


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


@unittest.skipUnless(shutil.which('node'), 'Node is not installed')
class Page(unittest.TestCase):
    """The panel's loop end to end: the stand-in model reads the context, lists a command group, changes the first
    part's level, answers; the reply is undone."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

        def script(method, path, body, headers):
            msgs = body['messages']
            results = [m for m in msgs if m['role'] == 'tool']
            names = {t['function']['name'] for t in body.get('tools', [])}
            assert {'mixer_context', 'list_commands', 'run_command', 'read_rules', 'wait'} <= names, names
            call = lambda i, name, args: dict(id=f'call_{i}', type='function', function=dict(name=name, arguments=json.dumps(args)))
            if len(results) == 0:
                tc = [call(0, 'mixer_context', dict(include=['project', 'parts', 'qa']))]
            elif len(results) == 1:
                ctx = json.loads(results[0]['content'])
                cls.first_part = ctx['parts'][0]['name']
                tc = [call(1, 'list_commands', dict(group='track')), call(2, 'run_command', dict(name='ui.click', args=dict(key='#save')))]
            elif len(results) == 3:
                tc = [call(3, 'run_command', dict(name='track.set', args=dict(track=cls.first_part, gain_db=-7.5))),
                      call(4, 'run_command', dict(name='studio.state'))]
            else:
                return 200, dict(choices=[dict(message=dict(role='assistant', content=f'Turned {cls.first_part} down to -7.5 dB.'))])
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

    def test_panel_drives_the_page(self):
        pid = next((p['id'] for p in self.projects if os.path.basename(p.get('path') or p.get('dir') or '') == 'redline_apex'), self.projects[0]['id'])
        env = dict(os.environ, MIXER_SHIM_HTML=os.path.join(ROOT, 'mixer-ui', 'web', 'index.html'), MIXER_SHIM_BASE=self.base)
        args = ['node', '--import', './tests/js/dom_shim.mjs', 'tests/js/boot_page.mjs', 'mixer-ui/web', pid, 'tests/js/checks_copilot.mjs']
        out = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180).stdout
        line = [x for x in out.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, out[-2000:])
        rep = json.loads(line[-1][len('@@REPORT@@'):])
        self.assertTrue(rep['booted'] and rep['opened'], rep)
        self.assertEqual(rep['errors'], [])
        r = rep['results']
        self.assertTrue(r['button'])
        self.assertEqual(r['settings']['model'], 'stand-in')
        self.assertTrue(r['settings']['ready'])
        self.assertEqual(r['answer'], f'Turned {self.first_part} down to -7.5 dB.')
        self.assertAlmostEqual(r['gain_after'], -7.5)
        self.assertEqual(r['steps'], 1)                                   # one undo step for the reply
        self.assertTrue(r['refused_ui_click'])                            # ui.click is not offered to the model
        self.assertIn('open', r['studio_state'])
        self.assertAlmostEqual(r['gain_undone'], r['gain_before'])
        self.assertEqual(r['studio_get_closed'], 'refused')
        self.assertTrue(r['chat_kept'])
        room = r['studio_room']
        self.assertNotIn('error', room)
        self.assertTrue(room['has_design'], room)
        self.assertEqual(room['set'], 7)
        self.assertTrue(room['dirty'])
        self.assertTrue(room['back'])
        # the page sent the whole conversation, the tool results paired with their calls
        last = self.svc.seen[-1]['body']['messages']
        self.assertEqual([m['role'] for m in last][-3:], ['assistant', 'tool', 'tool'])


if __name__ == '__main__':
    unittest.main()
