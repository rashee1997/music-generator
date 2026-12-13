"""The Browser's Sounds (mixer-ui/api/sounds.py): the project's WAVs listed from their headers, served only from
sounds/ and stems/, and placed on the timeline as recorded parts, a generated take stating its own source and licence.

The place test copies a real project to a temporary folder. Where the soundfile package is not installed, a small
stand-in reads and writes float WAVs, so the test runs the same code path the server does."""
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)
import common  # noqa: E402,F401  (puts scripts/ on sys.path)
import sounds  # noqa: E402


def wav_bytes(n=8000, rate=16000, ch=1):
    data = b''.join(struct.pack('<f', 0.3 * math.sin(i * 0.05)) for i in range(n * ch))
    fmt = struct.pack('<HHIIHH', 3, ch, rate, rate * ch * 4, ch * 4, 32)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'LIST' + struct.pack('<I', 4) + b'INFO' \
        + b'data' + struct.pack('<I', len(data)) + data
    return b'RIFF' + struct.pack('<I', len(body)) + body


def fake_soundfile():
    """read/write for float WAVs, enough for uploads.add_recording when the real package is missing."""
    import numpy as np
    m = types.ModuleType('soundfile')

    def read(src, dtype='float32', always_2d=True):
        raw = src.read() if hasattr(src, 'read') else open(src, 'rb').read()
        tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
        tmp.write(raw); tmp.close()
        try:
            secs, rate, ch = sounds.wav_info(tmp.name)
        finally:
            os.remove(tmp.name)
        i = raw.index(b'data') + 8
        x = np.frombuffer(raw[i:i + int(round(secs * rate)) * ch * 4], '<f4').reshape(-1, ch)
        return x.astype(dtype), rate

    def write(path, x, fs, subtype='FLOAT'):
        x = np.asarray(x, '<f4').reshape(len(x), -1)
        fmt = struct.pack('<HHIIHH', 3, x.shape[1], fs, fs * x.shape[1] * 4, x.shape[1] * 4, 32)
        data = x.tobytes()
        body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(data)) + data
        with open(path, 'wb') as f:
            f.write(b'RIFF' + struct.pack('<I', len(body)) + body)
    m.read, m.write = read, write
    return m


class Sounds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'redline_apex')
        shutil.copytree(os.path.join(ROOT, 'projects', 'redline_apex'), self.pdir,
                        ignore=shutil.ignore_patterns('sounds', 'stems', 'out', '.ui_backups'))
        for rel, ch in (('sounds/generated/riser_take1.wav', 2), ('sounds/sfx/boom/boom.wav', 1), ('stems/lead.wav', 2),
                        ('stems/components/lead__hit01.wav', 1)):
            p = os.path.join(self.pdir, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(wav_bytes(ch=ch))
        with open(os.path.join(self.pdir, 'sounds', 'sfx', 'boom', 'notes.txt'), 'w') as f:
            f.write('not audio')
        self._pd = sounds.project_dir
        sounds.project_dir = lambda pid: self.pdir
        import uploads
        self._upd = uploads.project_dir
        uploads.project_dir = lambda pid: self.pdir

    def tearDown(self):
        import uploads
        sounds.project_dir = self._pd
        uploads.project_dir = self._upd
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_listing_reads_headers_and_skips_components(self):
        r = sounds.listing('x')
        files = {it['file']: it for it in r['items']}
        self.assertEqual(set(files), {'sounds/generated/riser_take1.wav', 'sounds/sfx/boom/boom.wav', 'stems/lead.wav'})
        self.assertEqual(files['sounds/generated/riser_take1.wav']['channels'], 2)
        self.assertAlmostEqual(files['sounds/sfx/boom/boom.wav']['seconds'], 0.5)
        self.assertEqual(files['stems/lead.wav']['group'], 'rendered')
        self.assertTrue(files['sounds/generated/riser_take1.wav']['states_licence'])
        self.assertFalse(files['sounds/sfx/boom/boom.wav']['states_licence'])
        self.assertEqual({g['id']: g['count'] for g in r['groups']}['generated'], 1)

    def test_audio_stays_inside_the_project(self):
        self.assertTrue(sounds.audio('x', 'sounds/sfx/boom/boom.wav').startswith(b'RIFF'))
        for bad in ('../x.wav', 'scores/main_score.json', 'sounds/sfx/boom/notes.txt', '/etc/passwd', 'stems/../../x.wav'):
            with self.assertRaises(KeyError):
                sounds.audio('x', bad)

    def test_licence_from_the_preset_that_recorded_it(self):
        d = os.path.join(self.pdir, 'presets', 'sfx')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'boom.json'), 'w') as f:
            json.dump({'recorded': {'files': ['sounds/sfx/boom/boom.wav'], 'source': 'my field recorder', 'licence': 'own work'}}, f)
        self.assertEqual(sounds._licence_of(self.pdir, 'sounds/sfx/boom/boom.wav'), ('my field recorder', 'own work'))

    def test_place_asks_for_a_licence_then_adds_a_part(self):
        r = sounds.place('x', dict(file='sounds/sfx/boom/boom.wav', at_beats=4))
        self.assertFalse(r['ok']); self.assertEqual(r['needs'], ['source', 'licence'])
        real = sys.modules.get('soundfile')
        try:
            import soundfile  # noqa: F401
        except ImportError:
            sys.modules['soundfile'] = fake_soundfile()
        try:
            r = sounds.place('x', dict(file='sounds/generated/riser_take1.wav', at_beats=4))
        finally:
            if real is None:
                sys.modules.pop('soundfile', None)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['track'], 'riser_take1')
        score = json.load(open(os.path.join(self.pdir, 'scores', 'main_score.json'))) if r['written'][-1].endswith('main_score.json') \
            else json.load(open(os.path.join(self.pdir, r['written'][-1])))
        t = [t for t in score['tracks'] if t['name'] == 'riser_take1'][0]
        self.assertEqual(t['instrument'], 'audio:riser_take1'); self.assertEqual(t['role'], 'fx')
        self.assertAlmostEqual(t['notes'][0]['t'], 4.0)
        pre = json.load(open(os.path.join(self.pdir, 'presets', 'instruments', 'riser_take1.json')))
        self.assertEqual((pre['audio']['source'], pre['audio']['licence']), sounds.GENERATED)
        self.assertTrue(os.path.isfile(os.path.join(self.pdir, 'stems', 'custom', 'riser_take1.wav')))


if __name__ == '__main__':
    unittest.main()
