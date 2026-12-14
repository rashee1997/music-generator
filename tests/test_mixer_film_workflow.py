"""The Film workflow on the page's server side: a video sent from the browser (film.receive_video, POST
picture/upload), the cue sheet edited on the page (spotting.py: purpose, music, silence, reel, the film's title and
start timecode, a cue taken off the sheet and put back), and a bar line fitted to a picture hit (barfit.py)."""
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
for p in (API, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import film  # noqa: E402

HAVE_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def _scaffold(fdir, cues, fps=24):
    subprocess.run([sys.executable, os.path.join(SCRIPTS, 'setup_project.py'), '--new-film', fdir, '--title', 'Test Film',
                    '--fps', str(fps), '--cues', ','.join(cues)], check=True, stdout=subprocess.DEVNULL, cwd=ROOT)


def _load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _score(bpm=96, beats=128, seed=7, **kw):
    return dict(title='t', bpm=bpm, ts=[4, 4], seed=seed, tracks=[
        dict(name='strings', instrument='strings', notes=[dict(t=float(i), d=1.0, p=60, v=80) for i in range(beats)])], **kw)


class _FilmCase(unittest.TestCase):
    """A two-cue film registered with the mixer's project list."""

    def setUp(self):
        import projects
        self.projects = projects
        self.tmp = tempfile.mkdtemp()
        self.fdir = os.path.join(self.tmp, 'film')
        _scaffold(self.fdir, ['1m1', '1m2'])
        self.saved = (list(projects.SCAN_ROOTS), list(projects.OPENED), projects.STATE_PATH, dict(projects.REGISTRY))
        projects.SCAN_ROOTS[:] = [self.tmp]
        projects.OPENED[:] = []
        projects.STATE_PATH = os.path.join(self.tmp, 'state.json')
        projects.REGISTRY.clear()
        self.cue1 = os.path.join(self.fdir, 'cues', '1m1')
        self.cue2 = os.path.join(self.fdir, 'cues', '1m2')
        self.pid1, self.pid2 = projects.project_id(self.cue1), projects.project_id(self.cue2)

    def tearDown(self):
        p = self.projects
        p.SCAN_ROOTS[:], p.OPENED[:], p.STATE_PATH = self.saved[:3]
        p.REGISTRY.clear()
        p.REGISTRY.update(self.saved[3])
        shutil.rmtree(self.tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ upload
@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg is not installed')
class UploadTests(_FilmCase):
    @classmethod
    def setUpClass(cls):
        cls.vtmp = tempfile.mkdtemp()
        cls.clip = os.path.join(cls.vtmp, 'a.mp4')
        cls.clip2 = os.path.join(cls.vtmp, 'b.mp4')
        for path, hz in ((cls.clip, 0), (cls.clip2, 60)):
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i', f'color=c=gray:s=64x36:r=24:d=2,geq=lum=\'{hz}+N\':cb=128:cr=128',
                            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', path], check=True)
        import server
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.vtmp, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.started = []
        patcher = mock.patch.object(film, 'analyse', side_effect=lambda pid, video=None: self.started.append(pid) or dict(id='job1', state='running'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _post(self, data, filename):
        from urllib.parse import quote
        conn = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=60)
        conn.request('POST', f'/api/project/{self.pid1}/picture/upload?filename={quote(filename)}', body=data,
                     headers={'Content-Type': 'application/octet-stream'})
        r = conn.getresponse()
        out = r.status, json.loads(r.read() or b'{}')
        conn.close()
        return out

    def _picture_dir(self):
        d = os.path.join(self.fdir, 'picture')
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_upload_keeps_the_file_in_the_film_and_makes_it_the_picture(self):
        data = open(self.clip, 'rb').read()
        status, r = self._post(data, 'C:\\Users\\me\\Reel 1 final.MP4')
        self.assertEqual(status, 202, r)
        self.assertEqual(r['file'], 'Reel 1 final.mp4')
        self.assertFalse(r['reused'])
        self.assertEqual(r['state'], 'running')                      # the analysis job, as Add video starts it
        self.assertEqual(self.started, [self.pid1])
        self.assertEqual(self._picture_dir(), ['Reel 1 final.mp4'])   # no .part left behind
        self.assertEqual(_load(os.path.join(self.fdir, 'film.json'))['video'], os.path.join('picture', 'Reel 1 final.mp4'))
        with open(os.path.join(self.fdir, 'picture', 'Reel 1 final.mp4'), 'rb') as fh:
            self.assertEqual(fh.read(), data)

    def test_same_file_again_is_reused_and_a_different_one_is_kept_beside_it(self):
        a, b = open(self.clip, 'rb').read(), open(self.clip2, 'rb').read()
        self._post(a, 'reel.mp4')
        status, r = self._post(a, 'reel.mp4')
        self.assertEqual(status, 202, r)
        self.assertTrue(r['reused'])
        self.assertIn('already in the film', r['notes'][0])
        status, r = self._post(b, 'reel.mp4')
        self.assertEqual((status, r['file'], r['reused']), (202, 'reel-2.mp4', False))
        self.assertEqual(self._picture_dir(), ['reel-2.mp4', 'reel.mp4'])

    def test_not_a_video_name_or_not_a_picture_is_refused_and_nothing_is_kept(self):
        status, r = self._post(b'hello', 'notes.txt')
        self.assertEqual(status, 400)
        self.assertIn('not a video file', r['error'])
        status, r = self._post(b'\x00' * 4096, 'fake.mp4')            # the right name, but no picture in it
        self.assertEqual(status, 400, r)
        self.assertEqual(self._picture_dir(), [])
        self.assertEqual(self.started, [])

    def test_a_body_that_stops_short_leaves_nothing(self):
        data = open(self.clip, 'rb').read()
        with self.assertRaises(ValueError) as cm:
            film.receive_video(self.pid1, io.BytesIO(data[:100]), len(data), 'reel.mp4')
        self.assertIn('nothing was kept', str(cm.exception))
        self.assertEqual(self._picture_dir(), [])

    def test_upload_name(self):
        self.assertEqual(film.upload_name('../../etc/x.MOV'), 'x.mov')
        self.assertEqual(film.upload_name('sc\u00e8ne 1 <final>.mxf'), 'sc_ne 1 _final.mxf')
        self.assertEqual(film.upload_name('<>.mp4'), 'picture.mp4')
        for bad in ('reel.exe', '.mp4', ''):
            with self.assertRaises(ValueError, msg=bad):
                film.upload_name(bad)


# ------------------------------------------------------------------------------------------------ the cue sheet
class CueSheetEditTests(_FilmCase):
    def test_purpose_music_silence_and_reel_are_saved_and_read_back(self):
        import spotting
        d = spotting.save_spotting(self.pid1, dict(cues=[dict(id='1m2', purpose='  carries her across the station ', music='solo cello',
                                                                silence=True, reel='2')]))
        c = next(c for c in d['cues'] if c['id'] == '1m2')
        self.assertEqual((c['purpose'], c['music'], c['silence'], str(c['reel'])), ('carries her across the station', 'solo cello', True, '2'))
        d = spotting.save_spotting(self.pid1, dict(cues=[dict(id='1m2', purpose='', silence=False)]))
        c = next(c for c in d['cues'] if c['id'] == '1m2')
        self.assertIsNone(c['purpose'])                               # an empty field takes the key away
        self.assertEqual(c['music'], 'solo cello')
        with self.assertRaises(ValueError):
            spotting.save_spotting(self.pid1, dict(cues=[dict(id='1m2', silence='yes')]))

    def test_film_title_and_start_timecode(self):
        import spotting
        d = spotting.save_spotting(self.pid1, dict(film=dict(title='Night Train', timecode_start='00:59:58:00')))
        self.assertEqual((d['film']['title'], d['film']['timecode_start']), ('Night Train', '00:59:58:00'))
        self.assertEqual(_load(os.path.join(self.fdir, 'film.json'))['title'], 'Night Train')
        for bad in (dict(timecode_start='01:00:00:30'), dict(title='  '), dict(fps=25)):
            with self.assertRaises(ValueError, msg=bad):
                spotting.save_spotting(self.pid1, dict(film=bad))

    def test_a_refused_cue_edit_leaves_the_film_as_it_was(self):
        import spotting
        before = _load(os.path.join(self.fdir, 'film.json'))
        with self.assertRaises(ValueError):
            spotting.save_spotting(self.pid1, dict(film=dict(title='Changed'), cues=[dict(id='nope', title='x')]))
        self.assertEqual(_load(os.path.join(self.fdir, 'film.json')), before)

    def test_remove_keeps_the_folder_and_add_puts_it_back(self):
        import spotting
        with self.assertRaises(ValueError):                           # the cue on screen cannot go
            spotting.remove_cue(self.pid1, dict(id='1m1'))
        d = spotting.remove_cue(self.pid1, dict(id='1m2'))
        self.assertEqual(d['removed'], dict(id='1m2', folder_kept=os.path.join('cues', '1m2')))
        self.assertEqual([c['id'] for c in d['cues']], ['1m1'])
        self.assertEqual(d['loose'], ['1m2'])
        self.assertTrue(os.path.isdir(self.cue2))
        d = spotting.add_cue(self.pid1, dict(id='1m2', in_s=30.0, out_s=40.0))
        self.assertTrue(d['added']['existing'])
        self.assertEqual(d['loose'], [])
        self.assertEqual(sorted(c['id'] for c in d['cues']), ['1m1', '1m2'])


# ------------------------------------------------------------------------------------------------ a bar on a hit
class BarFitTests(_FilmCase):
    def setUp(self):
        super().setUp()
        self.score = _score()
        with open(os.path.join(self.cue1, 'scores', 'score.json'), 'w', encoding='utf-8') as fh:
            json.dump(self.score, fh)
        from humanize_engine.timemap import tempo_map_for
        self.tmap = tempo_map_for

    def test_the_nearest_bar_lands_on_the_hit_and_sfx_stay_on_their_seconds(self):
        import barfit
        tm0 = self.tmap(self.score)
        was = float(tm0.sec(16.0))                                    # bar 5
        r = barfit.fit(self.pid1, dict(t=was + 0.4, keep={'hit_01': [16.0, 40.0]}))
        self.assertEqual((r['bar'], r['anchor_bar']), (5, 1))
        tm1 = self.tmap(dict(self.score, tempo_points=r['tempo_points']))
        self.assertAlmostEqual(float(tm1.sec(16.0)), was + 0.4, delta=0.001)       # the engine's own map agrees
        self.assertLess(abs(r['error_ms']), 1)
        self.assertLess(r['bpm'], 96)                                 # later bar line: slower
        for b0, b1 in zip([16.0, 40.0], r['keep']['hit_01']):
            self.assertAlmostEqual(float(tm1.sec(b1)), float(tm0.sec(b0)), delta=0.002)
        self.assertAlmostEqual(r['tempo_points'][-1][1], 96.0)       # the written tempo comes back after the bar
        # nothing is written: the page stages it and the save writes it
        self.assertNotIn('tempo_points', _load(os.path.join(self.cue1, 'scores', 'score.json')))

    def test_a_second_hit_keeps_the_first_one_in_place(self):
        import barfit
        tm0 = self.tmap(self.score)
        t1, t2 = float(tm0.sec(16.0)) + 0.4, float(tm0.sec(32.0)) + 0.9
        r1 = barfit.fit(self.pid1, dict(t=t1))
        r2 = barfit.fit(self.pid1, dict(t=t2, after_t=t1, tempo_points=r1['tempo_points']))
        self.assertEqual((r2['bar'], r2['anchor_bar']), (9, 5))
        tm2 = self.tmap(dict(self.score, tempo_points=r2['tempo_points']))
        self.assertAlmostEqual(float(tm2.sec(16.0)), t1, delta=0.001)
        self.assertAlmostEqual(float(tm2.sec(32.0)), t2, delta=0.001)

    def test_a_large_change_is_named_and_an_impossible_one_refused(self):
        import barfit
        tm0 = self.tmap(self.score)
        r = barfit.fit(self.pid1, dict(t=float(tm0.sec(8.0)) * 1.2, bar=3))
        self.assertTrue(r['notes'] and 'heard as a tempo change' in r['notes'][0])
        with self.assertRaises(ValueError):
            barfit.fit(self.pid1, dict(t=0.05, bar=9))                # 32 beats in 50 ms
        with self.assertRaises(ValueError):
            barfit.fit(self.pid1, dict(t=5.0, bar=1))                 # bar 1 is 0 s
        with self.assertRaises(ValueError):
            barfit.fit(self.pid1, dict(bar=3))

    def test_the_route_answers_without_writing(self):
        import server
        srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            before = os.path.getmtime(os.path.join(self.cue1, 'scores', 'score.json'))
            conn = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=60)
            conn.request('POST', f'/api/project/{self.pid1}/picture/fit', body=json.dumps(dict(t=11.0)), headers={'Content-Type': 'application/json'})
            resp = conn.getresponse()
            r = json.loads(resp.read())
            conn.close()
            self.assertEqual(resp.status, 200, r)
            self.assertAlmostEqual(r['t'], 11.0)
            self.assertEqual(os.path.getmtime(os.path.join(self.cue1, 'scores', 'score.json')), before)
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertIn('fit', server.READ_ACTIONS)


if __name__ == '__main__':
    unittest.main()
