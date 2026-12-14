"""The mixer page's control API (web/js/control.js, wiring/commands.js) and the server's UI bridge (api/uibridge.py).

The bridge is tested on its own (a fake page answers commands). The page test boots the real page under a small
DOM stand-in (tests/js/dom_shim.mjs) with Node, opens a project, runs every safe command and one round trip through
the bridge; it is skipped where Node is not installed."""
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class Bridge(unittest.TestCase):
    def setUp(self):
        import uibridge
        self.b = uibridge
        with uibridge._lock:
            uibridge._clients.clear(); uibridge._results.clear()

    def test_round_trip(self):
        b = self.b
        b.hello(dict(client='page1', title='Mixer', commands=[dict(name='transport.seek'), dict(name='track.set')]))
        self.assertEqual(b.clients()['clients'][0]['client'], 'page1')
        self.assertEqual(len(b.commands()['commands']), 2)
        with self.assertRaises(KeyError):
            b.command(dict(name='nope.cmd'))

        def page():
            job = b.next_job('page1', 5)
            b.done(dict(client='page1', id=job['id'], ok=True, result=dict(beat=job['args']['beat'])))
        threading.Thread(target=page, daemon=True).start()
        r = b.command(dict(name='transport.seek', args=dict(beat=4), wait=5))
        self.assertTrue(r['ok']); self.assertEqual(r['result'], dict(beat=4))

        q = b.command(dict(name='track.set', args=dict(track='x')))
        self.assertTrue(q['queued'])
        job = b.next_job('page1', 1)
        b.done(dict(client='page1', id=job['id'], ok=False, error='no part "x"'))
        self.assertEqual(b.result(q['id'], 0), dict(id=q['id'], ok=False, error='no part "x"'))
        self.assertIsNone(b.next_job('page1', 0))

    def test_refuses_bad_input(self):
        b = self.b
        for bad in ('', 'a b', 'x' * 80, '../x'):
            with self.assertRaises(ValueError):
                b.hello(dict(client=bad))
        with self.assertRaises(KeyError):
            b.command(dict(name='transport.play'))           # no page open
        b.hello(dict(client='p'))
        with self.assertRaises(ValueError):
            b.command(dict(name='transport.play', args=[1]))


class Preload(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is not installed')
    def test_note_transforms(self):
        res = subprocess.run(['node', 'tests/js/unit_notetools.mjs'], cwd=ROOT, capture_output=True, text=True, timeout=60)
        line = [x for x in res.stdout.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, res.stderr)
        rep = json.loads(line[0][len('@@REPORT@@'):])
        self.assertEqual(rep['bad'], {})
        self.assertGreaterEqual(len(rep['ok']), 15)

    def test_modulepreload_current(self):
        sys.path.insert(0, os.path.join(ROOT, 'mixer-ui'))
        import modulepreload
        self.assertEqual(modulepreload.main(['--check']), 0, 'run: python mixer-ui/modulepreload.py')


def _free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


@unittest.skipUnless(shutil.which('node'), 'Node is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base = f'http://127.0.0.1:{cls.port}'
        cls.tmp = tempfile.mkdtemp(prefix='mgp_page_')
        cls.env = dict(os.environ, MUSICGEN_PLUGIN_STATE=os.path.join(cls.tmp, 'plugins.json'))   # the manager's switches stay here
        cls.proc = subprocess.Popen([sys.executable, os.path.join(API, 'server.py'), '--projects', os.path.join(ROOT, 'projects'),
                                     '--port', str(cls.port), '--no-state'], cwd=ROOT, env=cls.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        cls.proc.terminate(); cls.proc.wait(10)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def pid(self):
        return next((p['id'] for p in self.projects if os.path.basename(p.get('path') or p.get('dir') or '') == 'redline_apex'), self.projects[0]['id'])

    def boot(self, checks=None, **extra):
        pid = self.pid()
        env = dict(os.environ, **extra, MIXER_SHIM_HTML=os.path.join(ROOT, 'mixer-ui', 'web', 'index.html'), MIXER_SHIM_BASE=self.base)
        args = ['node', '--import', './tests/js/dom_shim.mjs', 'tests/js/boot_page.mjs', 'mixer-ui/web', pid] + ([checks] if checks else [])
        out = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=180).stdout
        line = [x for x in out.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, out[-2000:])
        rep = json.loads(line[-1][len('@@REPORT@@'):])
        self.assertTrue(rep['booted'] and rep['opened'], rep)
        self.assertEqual(rep['errors'], [])
        return rep

    def test_commands_and_bridge(self):
        r = self.boot('tests/js/checks_control.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertGreaterEqual(r['commands'], 40)
        self.assertEqual(r['unsaved_after'], 0)                  # every probe edit was undone
        self.assertEqual(r['notes']['undone'], r['notes']['before'])
        self.assertTrue(r['bridge']['seek']['ok'], r['bridge'])
        self.assertEqual(r['bridge']['seek']['result']['beat'], 4)
        self.assertFalse(r['bridge']['refused']['ok'])
        self.assertIn('meter:analyzer:0', r['plugins'])           # the shipped example plugins, read by the page
        self.assertIn('tilt:processor:0', r['plugins'])

    def test_plugin_manager(self):
        probe = os.path.join(self.tmp, 'more', 'probe_added')      # a plugin in a folder the person adds
        os.makedirs(probe)
        with open(os.path.join(probe, 'plugin.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(format='mgp', format_version=1, id='probe_added', name='Probe', version='0.1.0', kind='panel',
                           description='a test panel', params=[], panel='panel.html'), fh)
        with open(os.path.join(probe, 'panel.html'), 'w', encoding='utf-8') as fh:
            fh.write('<!doctype html><title>probe</title>')
        r = self.boot('tests/js/checks_plugins.mjs', MGP_TEST_FOLDER=os.path.dirname(probe))['results']
        self.assertEqual(r['failed'], {})
        self.assertTrue(r['open'])
        self.assertGreaterEqual(r['rows'], 15)                    # every shipped plugin has a row
        self.assertTrue(r['tiltOnBefore'])
        self.assertTrue(r['tiltOffAfterClick'])
        self.assertTrue(r['switchShowsOff'])
        self.assertTrue(r['tiltOnByCommand'])
        self.assertIn('Parameters', r['settingsText'])
        self.assertEqual(r['added'][0]['plugins'], ['probe_added'])
        self.assertFalse(r['addedEnabled'])                       # a plugin from an added folder starts off
        self.assertEqual(r['addedSource'], 'added')
        self.assertFalse(r['offPanelOpened'])                     # a switched-off plugin opens no panel
        self.assertEqual(r['afterRemove'], 0)
        self.assertTrue(r['goneAfterRemove'])
        self.assertTrue(r['filesProject'] and r['filesIsList'])

    def test_film_workspace(self):
        r = self.boot('tests/js/checks_film.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertEqual(r['buttons'], dict(upload=True, fit=True, file=True))
        for n in ('film.picture', 'film.add_video', 'film.upload', 'film.cancel_upload', 'film.analyse', 'film.hits', 'film.fit_bar',
                  'spotting.list', 'spotting.set_cue', 'spotting.set_film', 'spotting.save', 'spotting.add_cue', 'spotting.remove_cue'):
            self.assertIn(n, r['commands'])
        self.assertIn('not a cue of a film', r['spottingRefused'])
        self.assertEqual(r['fit']['bar'], 3)
        self.assertAlmostEqual(r['fit']['at'], r['fit']['want'], places=2)
        self.assertLess(abs(r['fit']['error_ms']), 2)
        self.assertTrue(r['fit']['staged'])
        self.assertGreater(r['fit']['unsaved'], 0)
        self.assertEqual(r['unsaved_after'], 0)                  # the fit was one undo step

    def test_panels_open_on_call(self):
        r = self.boot('tests/js/checks_panels.mjs')['results']
        self.assertEqual(len(r['toggles']), 11)
        self.assertGreaterEqual(r['closes'], 4)
        self.assertEqual(r['afterMixer'], dict(dock=True, tab='mixer'))
        self.assertFalse(r['afterSameTab'])         # the open tab clicked again closes the bottom panel
        self.assertFalse(r['afterClose'])

    def test_instruments_tab(self):
        r = self.boot('tests/js/checks_instruments.mjs')['results']
        self.assertTrue(r['toggle'])
        self.assertEqual(r['open'], dict(dock=True, tab='instruments'))
        self.assertGreater(r['rows'], 0)
        self.assertEqual(len(r['tabs']), 3)
        self.assertTrue(r['hybrid'])
        self.assertIn('violin', r['filtered'])
        self.assertTrue(r['libraries']['safeOnlyPaid'])
        self.assertLess(r['libraries']['safe'], r['libraries']['all'])
        self.assertIn('licence_read must be true', r['unread'])
        self.assertIn('by hand', r['manual'])
        self.assertIn('no part named', r['noPart'])
        self.assertFalse(r['closed'])

    def test_timeline_rows(self):
        r = self.boot('tests/js/checks_timeline.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertEqual(r['rows'], r['parts'])
        self.assertEqual(r['headers'], r['parts'])          # one header per part
        self.assertEqual(r['autoHead'], 1)                  # the opened automation lane has its own header

    def test_bus_effects_and_group_folding(self):
        r = self.boot('tests/js/checks_busfx.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertEqual(r['fxButtons'], 2)                 # the group and the aux have a rack; the VCA has none
        self.assertEqual(r['afterAdd'], 3)                  # an effect added from the rack's list
        self.assertEqual(r['headers'], 1)                   # one header for the group on the timeline
        self.assertEqual(r['left']['unsaved'], 0)           # every probe edit was undone

    def test_buses_and_routing(self):
        r = self.boot('tests/js/checks_buses.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertEqual(r['busStrips'], 3)

    def test_note_editor(self):
        r = self.boot('tests/js/checks_editor.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertTrue(r['toolbar']['slice'])
        self.assertEqual(r['toolbar']['views'], 3)          # Fold, Ghosts, Follow
        self.assertGreaterEqual(r['transforms'], 10)
        self.assertEqual(r['unsaved'], 0)                    # every probe edit was undone

    def test_console(self):
        r = self.boot('tests/js/checks_console.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertEqual(r['strips'], r['parts'])
        self.assertEqual(r['master'], 1)
        self.assertTrue(r['showButton'])                     # a hidden strip offers the way back
        self.assertEqual(r['level'], -4)
        self.assertEqual(r['unsaved'], 0)

    def test_render_window(self):
        r = self.boot('tests/js/checks_render.mjs')['results']
        self.assertEqual(r['failed'], {})
        self.assertTrue(r['toggle'])
        self.assertTrue(r['first'].endswith('_mix_1s-3.5s.wav'))
        self.assertEqual(r['row']['state'], 'failed')          # nothing on disk: the row says so, nothing is written
        self.assertEqual(r['renders'], 0)

    def test_browser_lists_and_places(self):
        d = os.path.join(ROOT, 'projects', 'redline_apex', 'sounds')
        made = [os.path.join(d, 'generated', 'zz_test_take.wav'), os.path.join(d, 'sfx', 'zz_test', 'zz_boom.wav')]
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_mixer_sounds import wav_bytes
        for m in made:
            os.makedirs(os.path.dirname(m), exist_ok=True)
            with open(m, 'wb') as f:
                f.write(wav_bytes())
        try:
            r = self.boot('tests/js/checks_browser.mjs')['results']
        finally:
            for m in made:
                os.remove(m)
            for x in (os.path.join(d, 'sfx', 'zz_test'), os.path.join(d, 'sfx'), os.path.join(d, 'generated'), d):
                try:
                    os.rmdir(x)                          # only folders this test left empty
                except OSError:
                    pass
        self.assertTrue(r['toggle'])
        self.assertEqual(r['open'], dict(dock=True, tab='browser'))
        self.assertIn('sounds/generated/zz_test_take.wav', r['listed'])
        self.assertGreaterEqual(r['rows'], 2)
        self.assertTrue(any(g.startswith('Generated takes') for g in r['groups']), r['groups'])
        self.assertEqual(r['filtered'], 0)
        self.assertIn('Nothing matches', r['emptyText'])
        self.assertGreaterEqual(r['cleared'], 2)
        self.assertIn('one of the two', r['both'])
        self.assertIn('licence', r['unlicensed'])
        self.assertFalse(r['closed'])


if __name__ == '__main__':
    unittest.main()
