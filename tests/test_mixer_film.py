"""The Film workspace's server side (mixer-ui/api/film.py and the picture routes): timecode, Range requests, the
all-intra proxy, exact stills, the filmstrip, the guide envelope and the reviewed cut list."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SCRIPTS = os.path.join(ROOT, 'scripts')
for p in (API, SCRIPTS):
    if p not in sys.path:
        sys.path.insert(0, p)

import film  # noqa: E402
import server  # noqa: E402

HAVE_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
FPS, SECONDS = 25, 3
LUMA = lambda n: 16 + 3 * n          # noqa: E731  each fixture frame is one flat grey, so a still names its frame
STILL = lambda n: 3 * n * 255 / 219  # noqa: E731  the same grey in a JPEG, which is full range (16-235 -> 0-255)


class TimecodeTests(unittest.TestCase):
    def test_non_drop_round_trip(self):
        for fps in (24, 25, 30, 23.976, 50):
            for f in (0, 1, 23, 24, 1439, 86399, 1295999):
                tc = film.frames_to_tc(f, fps)
                self.assertEqual(film.tc_to_frames(tc, fps), f, (fps, f, tc))
        self.assertEqual(film.frames_to_tc(25 * 3600 + 25 * 61 + 3, 25), '01:01:01:03')
        self.assertEqual(film.nominal_rate(23.976), 24)

    def test_drop_frame_29_97(self):
        # The labels 00:01:00;00 and ;01 do not exist; minute 10 keeps them.
        self.assertEqual(film.frames_to_tc(1799, 29.97, True), '00:00:59;29')
        self.assertEqual(film.frames_to_tc(1800, 29.97, True), '00:01:00;02')
        self.assertEqual(film.frames_to_tc(17982, 29.97, True), '00:10:00;00')
        self.assertEqual(film.frames_to_tc(107892, 29.97, True), '01:00:00;00')   # 29.97 x 3600, rounded
        for f in range(0, 40000, 7):
            self.assertEqual(film.tc_to_frames(film.frames_to_tc(f, 29.97, True), 29.97), f)
        self.assertTrue(film.is_drop_rate(59.94))
        self.assertEqual(film.tc_to_frames(film.frames_to_tc(215784, 59.94, True), 59.94), 215784)

    def test_bad_timecode_is_refused(self):
        for bad in ('1:2:3', '00:00:00:25', '00:60:00:00', '00:01:00;00', 'xx:00:00:00'):
            with self.assertRaises(ValueError, msg=bad):
                film.tc_to_frames(bad, 29.97 if ';' in bad else 25)


class ByteRangeTests(unittest.TestCase):
    def test_ranges(self):
        br = server.byte_range
        self.assertEqual(br('bytes=0-99', 1000), (0, 99))
        self.assertEqual(br('bytes=500-', 1000), (500, 999))
        self.assertEqual(br('bytes=-100', 1000), (900, 999))
        self.assertEqual(br('bytes=900-5000', 1000), (900, 999))
        self.assertEqual(br('bytes=-5000', 1000), (0, 999))
        self.assertEqual(br('bytes=1000-', 1000), 'unsatisfiable')
        self.assertEqual(br('bytes=5-4', 1000), 'unsatisfiable')
        self.assertEqual(br('bytes=-0', 1000), 'unsatisfiable')
        for none in (None, '', 'bytes=-', 'items=0-1', 'bytes=0-1,5-6'):
            self.assertIsNone(br(none, 1000), none)


def _ffmpeg(*args):
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', *args], check=True)


def _mean_luma(jpg):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', jpg, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         stdout=subprocess.PIPE, check=True).stdout
    return sum(raw) / len(raw)


@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg is not installed')
class PictureProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import projects
        cls.tmp = tempfile.mkdtemp()
        cls.pdir = os.path.join(cls.tmp, 'film', 'cues', 'reel_1')
        for d in ('scores', 'reports'):
            os.makedirs(os.path.join(cls.pdir, d))
        with open(os.path.join(cls.pdir, 'scores', 's.json'), 'w', encoding='utf-8') as fh:
            json.dump({'bpm': 100, 'tracks': []}, fh)
        cls.video = os.path.join(cls.tmp, 'film', 'picture.mp4')
        # Long GOP on purpose: a still that lands on the nearest keyframe instead of frame n would show the wrong grey.
        _ffmpeg('-f', 'lavfi', '-i', f"nullsrc=s=64x36:r={FPS}:d={SECONDS},geq=lum='16+3*N':cb=128:cr=128",
                '-f', 'lavfi', '-i', f'sine=frequency=440:sample_rate=48000:duration={SECONDS}',
                '-c:v', 'libx264', '-g', '250', '-bf', '2', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', cls.video)
        with open(os.path.join(cls.tmp, 'film', 'film.json'), 'w', encoding='utf-8') as fh:
            json.dump({'fps': FPS, 'timecode_start': '01:00:00:00', 'video': 'picture.mp4'}, fh)
        os.makedirs(os.path.join(cls.tmp, 'film', 'spotting'))
        with open(os.path.join(cls.tmp, 'film', 'spotting', 'cuesheet.json'), 'w', encoding='utf-8') as fh:
            json.dump({'cues': [{'id': 'reel_1', 'reel': 1, 'in_s': 0.0, 'out_s': None}]}, fh)     # the whole picture
        probe = dict(path=cls.video, cut_source='scdet', analysis_fps=10.0,
                     source=dict(duration_s=float(SECONDS), fps=float(FPS), width=64, height=36, has_audio=True,
                                 video_codec='h264'),
                     cuts=[dict(t=1.2, score=31.5), dict(t=2.0, score=12.0)], motion_curve=[0.1, 0.3, 0.2],
                     motion_peaks=[])
        with open(os.path.join(cls.pdir, 'reports', 'video_probe.json'), 'w', encoding='utf-8') as fh:
            json.dump(probe, fh)
        with open(os.path.join(cls.pdir, 'reports', 'video_rows.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(rows=[dict(level='WARN', check='video.sync', detail='a hit is 2 frames late', extra=1)],
                           video=dict(hits=[dict(t=1.2, event_t=1.2, kind='accent', sync='cut', **{'class': 'dead_on'})])), fh)
        cls.pid = projects.project_id(cls.pdir)
        projects.project_manifest.create(cls.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[cls.pid] = cls.pdir
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.srv.server_address[1], timeout=120)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers=dict(headers or {}, **({'Content-Type': 'application/json'} if data else {})))
        resp = conn.getresponse()
        out = resp, resp.read()
        conn.close()
        return out

    def _prepared(self):
        resp, body = self._req('POST', f'/api/project/{self.pid}/picture/prepare', {})
        self.assertEqual(resp.status, 200, body)
        return json.loads(body)

    def test_picture_json(self):
        resp, body = self._req('GET', f'/api/project/{self.pid}/picture')
        self.assertEqual(resp.status, 200, body)
        pic = json.loads(body)
        self.assertTrue(pic['ok'], pic['problems'])
        self.assertEqual(pic['source']['fps'], FPS)
        self.assertEqual(pic['timecode']['start'], '01:00:00:00')
        self.assertEqual(pic['timecode']['start_frame'], 90000)
        self.assertEqual(pic['timecode']['origin'], 'film.json')
        self.assertEqual([c['t'] for c in pic['cuts']], [1.2, 2.0])
        self.assertEqual(pic['motion']['curve'], [0.1, 0.3, 0.2])
        self.assertEqual(pic['gate'], [dict(level='WARN', check='video.sync', detail='a hit is 2 frames late')])
        hit = pic['hits'][0]
        self.assertEqual((hit['t'], hit['cls']), (1.2, 'dead_on'))
        self.assertEqual(len(hit['window_s']), 2)            # from the film hits preset, not written here

    def test_prepare_makes_an_all_intra_proxy_strip_and_guide(self):
        self._prepared()
        pic = os.path.join(self.pdir, 'analysis', 'picture')
        out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'frame=key_frame',
                              '-of', 'csv=p=0', os.path.join(pic, 'proxy.mp4')], stdout=subprocess.PIPE, check=True)
        keys = [ln.strip().strip(',') for ln in out.stdout.decode().split() if ln.strip()]
        self.assertEqual(len(keys), FPS * SECONDS)          # every frame kept ...
        self.assertTrue(all(k == '1' for k in keys))         # ... and every one a keyframe
        strip = json.load(open(os.path.join(pic, 'filmstrip.json'), encoding='utf-8'))
        self.assertEqual(strip['count'], SECONDS)
        self.assertTrue(os.path.getsize(os.path.join(pic, 'filmstrip.jpg')) > 0)
        env = json.load(open(os.path.join(pic, 'guide_env.json'), encoding='utf-8'))
        self.assertAlmostEqual(env['hop_s'], film.GUIDE_HOP_S, places=3)
        self.assertGreater(len(env['db']), SECONDS / film.GUIDE_HOP_S * 0.9)
        self.assertGreater(min(env['db'][2:-2]), -40.0)      # the fixture's sine (about -24 dB RMS), not silence
        again = self._prepared()
        self.assertEqual(again['made'], [])                  # made once

    def test_proxy_serves_byte_ranges(self):
        self._prepared()
        url = f'/api/project/{self.pid}/picture/proxy.mp4'
        resp, whole = self._req('GET', url)
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.getheader('Accept-Ranges'), 'bytes')
        size = len(whole)
        resp, part = self._req('GET', url, headers={'Range': 'bytes=10-19'})
        self.assertEqual(resp.status, 206)
        self.assertEqual(resp.getheader('Content-Range'), f'bytes 10-19/{size}')
        self.assertEqual(part, whole[10:20])
        resp, tail = self._req('GET', url, headers={'Range': 'bytes=-7'})
        self.assertEqual((resp.status, tail), (206, whole[-7:]))
        resp, _ = self._req('GET', url, headers={'Range': f'bytes={size}-'})
        self.assertEqual(resp.status, 416)
        self.assertEqual(resp.getheader('Content-Range'), f'bytes */{size}')
        resp, body = self._req('GET', url, headers={'Range': 'bytes=0-3', 'If-Range': '"stale"'})
        self.assertEqual((resp.status, len(body)), (200, size))
        resp, _ = self._req('GET', f'/api/project/{self.pid}/picture/secrets.txt')
        self.assertEqual(resp.status, 404)

    def test_frame_is_exact_on_a_long_gop(self):
        for n in (0, 7, 31, 62, 70):
            resp, body = self._req('GET', f'/api/project/{self.pid}/picture/frame?n={n}')
            self.assertEqual(resp.status, 200, body)
            self.assertEqual(resp.getheader('Content-Type'), 'image/jpeg')
            got = _mean_luma(os.path.join(self.pdir, 'analysis', 'picture', 'frames', f'{n}.jpg'))
            self.assertAlmostEqual(got, STILL(n), delta=1.5, msg=f'frame {n}')   # a neighbour is 3.5 away
        resp, _ = self._req('GET', f'/api/project/{self.pid}/picture/frame?n=500')
        self.assertEqual(resp.status, 404)
        resp, _ = self._req('GET', f'/api/project/{self.pid}/picture/frame?n=-1')
        self.assertEqual(resp.status, 400)

    def test_reviewed_cuts_become_the_film_cut_list(self):
        resp, body = self._req('POST', f'/api/project/{self.pid}/picture/cuts', {'cuts': [2.0, 1.2], 'threshold': 20})
        self.assertEqual(resp.status, 200, body)
        path = os.path.join(self.tmp, 'film', 'spotting', 'cutlist.json')   # the film's list, shared by its cues
        data = json.load(open(path, encoding='utf-8'))
        self.assertEqual(data['cuts'], [1.2, 2.0])
        self.assertEqual(data['threshold'], 20.0)
        self.assertIn('accepted in the mixer cut review', data['provenance']['cuts'])
        pic = json.loads(self._req('GET', f'/api/project/{self.pid}/picture')[1])
        self.assertEqual(pic['accepted']['cuts'], [1.2, 2.0])
        resp, _ = self._req('POST', f'/api/project/{self.pid}/picture/cuts', {'cuts': ['soon']})
        self.assertEqual(resp.status, 400)


class TimecodeJsParityTests(unittest.TestCase):
    """The page's timecode (web/js/timecode.js) labels frames exactly as film.py does."""

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_js_matches_python(self):
        js = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'timecode.js')
        cases = [(f, fps, drop) for fps, drop in ((24, False), (25, False), (23.976, False), (29.97, True),
                                                   (29.97, False), (59.94, True), (30, False))
                 for f in (0, 1, 1799, 1800, 17982, 17983, 107891, 107892, 215784, 1295999)]
        script = ("import(process.argv[1]).then(m => { const cases = JSON.parse(process.argv[2]);"
                  "console.log(JSON.stringify(cases.map(([f, fps, d]) => { const tc = m.framesToTc(f, fps, d);"
                  "return [tc, m.tcToFrames(tc, fps)]; }))); })")
        out = subprocess.run(['node', '--input-type=module', '-e', script, 'file://' + js, json.dumps(cases)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
        got = json.loads(out)
        for (f, fps, drop), (tc, back) in zip(cases, got):
            self.assertEqual(tc, film.frames_to_tc(f, fps, drop), (f, fps, drop))
            self.assertEqual(back, f, (f, fps, drop, tc))


if __name__ == '__main__':
    unittest.main()
