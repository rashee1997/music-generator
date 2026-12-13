"""A film's structure in the mixer: one picture per film (film.json), each cue scoring only its own window of it
(scripts/film_layout.py, scripts/video_score.py --analyse-only), the film's cues listed together, a new film from the
page, a video added from the page as a job, and the cut list kept in reel time."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
for p in (API, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import film_layout  # noqa: E402

HAVE_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
FPS, SECONDS = 25, 4
GREY = lambda n: 2 * n * 255 / 219   # noqa: E731  frame n's grey (16 + 2n coded) as decoded to full-range gray


def _ffmpeg(*args):
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', *args], check=True)


def _picture(path, timecode=None):
    """Frame n is one flat grey (16 + 2n), so a frame of a clip names the frame of the source it came from."""
    _ffmpeg('-f', 'lavfi', '-i', f"nullsrc=s=64x36:r={FPS}:d={SECONDS},geq=lum='16+2*N':cb=128:cr=128",
            '-f', 'lavfi', '-i', f'sine=frequency=440:sample_rate=48000:duration={SECONDS}',
            '-c:v', 'libx264', '-g', '250', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest',
            *(['-timecode', timecode] if timecode else []), path)


def _frames_luma(path):
    """Mean grey of every frame of a file, as ffmpeg's gray output gives it (full range: 16-235 -> 0-255)."""
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         stdout=subprocess.PIPE, check=True).stdout
    n = 64 * 36
    return [sum(raw[i:i + n]) / n for i in range(0, len(raw), n)]


def _scaffold(fdir, cues, fps=24):
    subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-film', fdir, '--title', 'Test Film',
                    '--fps', str(fps), '--cues', ','.join(cues)], check=True, stdout=subprocess.DEVNULL, cwd=ROOT)


def _cuesheet(fdir, **by_id):
    path = os.path.join(fdir, 'spotting', 'cuesheet.json')
    data = json.load(open(path, encoding='utf-8'))
    for c in data['cues']:
        c.update(by_id.get(c['id'], {}))
    json.dump(data, open(path, 'w', encoding='utf-8'), indent=2)


@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg is not installed')
class FilmLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.video = os.path.join(cls.tmp, 'source.mp4')
        _picture(cls.video, timecode='10:00:00:00')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.fdir = tempfile.mkdtemp(dir=self.tmp)
        shutil.rmtree(self.fdir)
        _scaffold(self.fdir, ['1m1', '1m2'])
        self.cue = os.path.join(self.fdir, 'cues', '1m2')

    def test_a_fresh_cue_is_the_whole_film_and_a_plain_project_is_none(self):
        w = film_layout.cue_window(self.cue)
        self.assertEqual((w['cue'], w['reel'], w['in_s'], w['out_s'], w['whole'], w['video']), ('1m2', 1, 0.0, None, True, None))
        self.assertIsNone(film_layout.cue_window(self.tmp))
        self.assertEqual([os.path.basename(c) for c in film_layout.cue_dirs(self.fdir)], ['1m1', '1m2'])
        self.assertTrue(film_layout.is_film(self.fdir))

    def test_attach_video_records_path_rate_length_and_timecode(self):
        inside = os.path.join(self.fdir, 'picture', 'reel1.mp4')
        os.makedirs(os.path.dirname(inside))
        shutil.copy(self.video, inside)
        film, notes = film_layout.attach_video(self.fdir, inside)
        self.assertEqual(film['video'], os.path.join('picture', 'reel1.mp4'))   # relative: the film folder can move
        self.assertEqual(film['fps'], FPS)                                         # the picture's rate wins over 24
        self.assertAlmostEqual(film['duration_s'], SECONDS, delta=0.05)
        self.assertEqual(film['timecode_start'], '10:00:00:00')
        self.assertTrue(any('25.000 fps' in n for n in notes) and any('10:00:00:00' in n for n in notes), notes)
        film, _ = film_layout.attach_video(self.fdir, self.video)
        self.assertEqual(film['video'], self.video)                                # outside: absolute
        self.assertEqual(film['timecode_start'], '10:00:00:00')                    # kept, not taken twice
        with self.assertRaises(ValueError):
            film_layout.attach_video(self.fdir, os.path.join(self.tmp, 'nothing.mp4'))
        with self.assertRaises(ValueError):
            film_layout.attach_video(self.tmp, self.video)                         # not a film

    def test_window_snaps_to_frames_and_carries_reel_and_no_music(self):
        film_layout.attach_video(self.fdir, self.video)
        _cuesheet(self.fdir, **{'1m2': dict(in_s=1.01, out_s=3.0, reel=2, no_music=[[0.5, 1.5], [2.5, 9]])})
        w = film_layout.cue_window(self.cue)
        self.assertEqual((w['in_frame'], w['reel'], w['whole'], w['off_frame']), (25, 2, False, True))
        self.assertAlmostEqual(w['in_s'], 1.0)
        self.assertEqual(w['no_music'], [(0.0, 0.5), (1.5, 2.0)])                 # cue time, clipped to the window
        _cuesheet(self.fdir, **{'1m2': dict(in_s=1.0, out_s=None, no_music=[])})
        w = film_layout.cue_window(self.cue)
        self.assertAlmostEqual(w['out_s'], SECONDS, delta=0.05)                   # unfilled out_s: to the end
        for bad in (dict(in_s=2.0, out_s=1.0), dict(in_s=-1.0), dict(in_s=60.0, out_s=None)):
            _cuesheet(self.fdir, **{'1m2': bad})
            with self.assertRaises(ValueError, msg=bad):
                film_layout.cue_window(self.cue)
        data = json.load(open(os.path.join(self.fdir, 'spotting', 'cuesheet.json'), encoding='utf-8'))
        data['cues'] = [c for c in data['cues'] if c['id'] != '1m2']
        json.dump(data, open(os.path.join(self.fdir, 'spotting', 'cuesheet.json'), 'w', encoding='utf-8'))
        with self.assertRaises(ValueError):
            film_layout.cue_window(self.cue)

    def test_window_clip_is_frame_exact_and_made_once(self):
        film_layout.attach_video(self.fdir, self.video)
        _cuesheet(self.fdir, **{'1m2': dict(in_s=1.0, out_s=2.2)})
        w = film_layout.cue_window(self.cue)
        out = film_layout.window_clip(w, os.path.join(self.cue, 'analysis'))
        luma = _frames_luma(out)
        self.assertEqual(len(luma), 30)                                            # frames 25 .. 54
        self.assertAlmostEqual(luma[0], GREY(25), delta=1.0)                   # a neighbour is 2.3 away
        self.assertAlmostEqual(luma[-1], GREY(54), delta=1.0)
        facts = film_layout.probe_facts(out)
        self.assertTrue(facts['has_audio'])
        made = os.path.getmtime(out)
        time.sleep(0.05)
        self.assertEqual(film_layout.window_clip(w, os.path.join(self.cue, 'analysis')), out)
        self.assertEqual(os.path.getmtime(out), made)                              # same window: not cut again
        _cuesheet(self.fdir, **{'1m2': dict(in_s=2.0, out_s=2.2)})
        out2 = film_layout.window_clip(film_layout.cue_window(self.cue), os.path.join(self.cue, 'analysis'))
        self.assertEqual(len(_frames_luma(out2)), 5)
        _cuesheet(self.fdir, **{'1m2': dict(in_s=0.0, out_s=None)})
        self.assertEqual(film_layout.window_clip(film_layout.cue_window(self.cue), self.cue), self.video)

    def test_video_score_analyse_only_reads_the_cue_window(self):
        _cuesheet(self.fdir, **{'1m2': dict(in_s=1.0, out_s=3.0, reel=2)})
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'video_score.py'), '--project', self.cue,
                            '--video', self.video, '--analyse-only', '--quiet'], cwd=ROOT,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        probe = json.load(open(os.path.join(self.cue, 'reports', 'video_probe.json'), encoding='utf-8'))
        self.assertAlmostEqual(probe['source']['duration_s'], 2.0, delta=0.05)
        self.assertTrue(probe['path'].endswith(os.path.join('analysis', 'window.mov')))
        self.assertTrue(os.path.isfile(os.path.join(self.cue, 'analysis', 'reel_2_context.json')))
        video = json.load(open(os.path.join(self.cue, 'direction', 'direction_sheet.json'), encoding='utf-8'))['video']
        self.assertEqual((video['in_s'], video['film']['cue'], video['film']['reel']), (1.0, '1m2', 2))
        self.assertAlmostEqual(video['out_s'], 3.0, delta=0.05)
        self.assertEqual(film_layout.load_film(self.fdir)['video'], self.video)    # --video became the film's picture
        self.assertFalse([f for f in os.listdir(os.path.join(self.cue, 'out')) if f.endswith('.wav') and f != 'dialogue.wav'])
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'video_score.py'), '--project', self.tmp,
                            '--analyse-only'], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('--video is required', r.stderr)


@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg is not installed')
class FilmInTheMixerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import projects
        import server
        cls.projects = projects
        cls.tmp = tempfile.mkdtemp()
        cls.root = os.path.join(cls.tmp, 'projects')
        os.makedirs(cls.root)
        cls.video = os.path.join(cls.tmp, 'reel1.mp4')
        _picture(cls.video)
        cls.saved = (list(projects.SCAN_ROOTS), list(projects.OPENED), projects.STATE_PATH)
        projects.SCAN_ROOTS[:] = [cls.root]
        projects.OPENED[:] = []
        projects.STATE_PATH = os.path.join(cls.tmp, 'state.json')
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.projects.SCAN_ROOTS[:], cls.projects.OPENED[:], cls.projects.STATE_PATH = cls.saved
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _req(self, method, path, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=600)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers={'Content-Type': 'application/json'} if data else {})
        resp = conn.getresponse()
        out = resp.status, json.loads(resp.read() or b'null')
        conn.close()
        return out

    def _wait(self, job):
        deadline = time.time() + 600
        while job['state'] == 'running' and time.time() < deadline:
            time.sleep(0.5)
            job = self._req('GET', f'/api/jobs/{job["id"]}')[1]
        self.assertEqual(job['state'], 'done', '\n'.join(job['log'][-30:]))
        return job

    def test_new_film_add_video_and_cut_list(self):
        code, res = self._req('POST', '/api/films/new', dict(name='my_film', title='My Film', fps=24, cues='1m1, 1m2'))
        self.assertEqual(code, 200, res)
        fdir = res['path']
        self.assertEqual(res['opened']['kind'], 'film')
        self.assertEqual([p['film']['cue'] for p in res['opened']['projects']], ['1m1', '1m2'])
        code, bad = self._req('POST', '/api/films/new', dict(name='other', fps=26))
        self.assertEqual(code, 400, bad)

        # the film's cues are listed, each saying which film it belongs to; the film folder itself is not a project
        listed = self._req('GET', '/api/projects')[1]
        cues = {p['film']['cue']: p for p in listed if p.get('film')}
        self.assertEqual(sorted(cues), ['1m1', '1m2'])
        self.assertEqual(cues['1m2']['film']['title'], 'My Film')
        self.assertFalse(cues['1m2']['film']['has_video'])
        pid = cues['1m2']['id']

        code, pic = self._req('GET', f'/api/project/{pid}/picture')
        self.assertFalse(pic['ok'])
        self.assertTrue(pic['can']['add'])
        self.assertFalse(pic['can']['analyse'])
        self.assertIn('no picture yet', ' '.join(pic['problems']))

        _cuesheet(fdir, **{'1m2': dict(in_s=1.0, out_s=3.0, reel=1)})
        code, job = self._req('POST', f'/api/project/{pid}/picture/add', dict(path=self.video))
        self.assertEqual(code, 202, job)
        self.assertTrue(any('25.000 fps' in n for n in job['notes']), job['notes'])
        job = self._wait(job)
        self.assertIn('[ui] picture ready', job['log'])

        code, pic = self._req('GET', f'/api/project/{pid}/picture')
        self.assertTrue(pic['ok'], pic['problems'])
        self.assertFalse(pic['stale'])
        self.assertEqual((pic['film']['cue'], pic['film']['in_s'], pic['film']['whole']), ('1m2', 1.0, False))
        self.assertAlmostEqual(pic['source']['duration_s'], 2.0, delta=0.05)
        self.assertEqual(pic['timecode']['start'], '00:00:01:00')                 # the film's frame 25
        self.assertTrue(pic['prepared']['proxy'])
        self.assertTrue(self._req('GET', '/api/projects')[1][0]['film']['has_video'])

        # the cut list is the film's, in reel time; a cue replaces only the cuts inside its own window
        clist = os.path.join(fdir, 'spotting', 'cutlist.json')
        data = json.load(open(clist, encoding='utf-8'))
        data['cuts'] = [0.4, 1.5, 3.6]
        json.dump(data, open(clist, 'w', encoding='utf-8'))
        code, res = self._req('POST', f'/api/project/{pid}/picture/cuts', dict(cuts=[0.2, 1.4]))
        self.assertEqual(code, 200, res)
        self.assertEqual(json.load(open(clist, encoding='utf-8'))['cuts'], [0.4, 1.2, 2.4, 3.6])
        self.assertEqual(self._req('GET', f'/api/project/{pid}/picture')[1]['accepted']['cuts'], [0.2, 1.4])

        # moving the cue in the cue sheet makes its analysis stale, and Analyse again fixes it
        _cuesheet(fdir, **{'1m2': dict(in_s=2.0, out_s=3.0)})
        pic = self._req('GET', f'/api/project/{pid}/picture')[1]
        self.assertTrue(pic['stale'])
        self.assertTrue(pic['can']['analyse'])
        code, job = self._req('POST', f'/api/project/{pid}/picture/analyse', {})
        self.assertEqual(code, 202, job)
        self._wait(job)
        pic = self._req('GET', f'/api/project/{pid}/picture')[1]
        self.assertFalse(pic['stale'])
        self.assertAlmostEqual(pic['source']['duration_s'], 1.0, delta=0.05)

        # a plain project takes a video as its own picture
        code, res = self._req('POST', '/api/projects/new', dict(name='plain', title='Plain'))
        self.assertEqual(code, 200, res)
        ppid = res['opened']['project']['id']
        self.assertIsNone(res['opened']['project']['film'])
        code, job = self._req('POST', f'/api/project/{ppid}/picture/add', dict(path=os.path.join(self.tmp, 'none.mp4')))
        self.assertEqual(code, 400, job)


if __name__ == '__main__':
    unittest.main()
