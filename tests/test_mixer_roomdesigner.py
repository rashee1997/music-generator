"""The Room designer on the physical room engine: the catalog carries the engine's own schema (shapes, knob ranges,
built materials), a physical geometry is analysed by the tracer (faces with outlines, traced decay against Eyring,
per-band EDC, late directions, image taps, coupled volumes), a built material's curves come from the impedance model,
the outdoor path is the engine's, and the live preview gets the render's own impulse response (and the WASM engine
can hand its room send to it: ABI 4)."""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
for p in (API, os.path.join(ROOT, 'scripts')):
    if p not in sys.path:
        sys.path.insert(0, p)
SRC = os.path.join(ROOT, 'projects', 'alarm_dawn')
SPACES = os.path.join(ROOT, 'references', 'data', 'presets', 'spaces')


def space(name):
    with open(os.path.join(SPACES, name + '.json')) as fh:
        return json.load(fh)


class Schema(unittest.TestCase):
    def test_every_shape_builds_with_its_own_defaults(self):
        import rooms_physical as RP
        from room_engine import geometry
        s = RP.schema()
        self.assertGreaterEqual(len(s['physical_materials']), 20)
        for name, sh in s['shapes'].items():
            g = dict(engine='physical', shape=name, **sh['keys'])
            if name == 'polyhedron':
                g['vertices'] = [[0, 0, 0], [6, 0, 0], [3, 5, 0], [3, 2, 4]]
            self.assertEqual(RP.problems(g), [], name)
            self.assertGreater(geometry.Room(g).volume, 1.0, name)
        for k in s['kinds'].values():
            for lo_hi in k.values():
                self.assertLess(lo_hi[0], lo_hi[1])

    def test_problems_name_the_field(self):
        import rooms_physical as RP
        self.assertTrue(any('radius_m' in p for p in RP.problems(dict(shape='dome', radius_m=0.01))))
        self.assertTrue(any('listener' in p for p in RP.problems(dict(shape='box', width_m=4, depth_m=4, height_m=3,
                                                                      listener=dict(x=9, y=1, z=1)))))
        self.assertTrue(any('decay_shape' in p for p in RP.problems(dict(shape='box', physics=dict(decay_shape='melt')))))
        self.assertTrue(any('coupled[0]' in p for p in RP.problems(dict(shape='box', coupled=[dict(aperture_m2=3)]))))


class Material(unittest.TestCase):
    def test_built_material_curves(self):
        import rooms_physical as RP
        thick = RP.material(dict(kind='porous', flow_resistivity=12000, thickness_m=0.1, air_gap_m=0.1))
        thin = RP.material(dict(kind='porous', flow_resistivity=12000, thickness_m=0.01))
        self.assertEqual(len(thick['alpha']), len(thick['f_hz']))
        self.assertGreater(thick['octaves']['alpha'][2], thin['octaves']['alpha'][2], 'thicker wool absorbs more at 250 Hz')
        self.assertIn('75', thick['by_angle'])
        panel = RP.material(dict(kind='panel', mass_kg_m2=10, air_gap_m=0.1))
        a = np.array(panel['alpha'])
        f0 = panel['f_hz'][int(np.argmax(a))]
        self.assertTrue(40 < f0 < 120, f'a 10 kg/m2 panel on 100 mm resonates near 60 Hz (got {f0})')
        with self.assertRaises(ValueError):
            RP.material(dict(kind='glue'))


class Analyse(unittest.TestCase):
    def test_dome_faces_decay_and_taps(self):
        import rooms_physical as RP
        g = space('stone_dome')['reflections']['geometry']
        a = RP.analyze(g, rays=8000)
        self.assertEqual(a['engine'], 'physical')
        self.assertEqual(len(a['faces']), len(a['faces'][0]['alpha']) and len(a['faces']))
        self.assertTrue(all(len(f['poly']) >= 3 for f in a['faces']))
        self.assertAlmostEqual(sum(f['area_m2'] for f in a['faces']), a['surface_m2'], delta=1.0)
        self.assertEqual(len(a['traced']), len(a['bands_hz']))
        self.assertLess(abs(a['traced_mid'] / a['eyring_mid'] - 1), 0.3, 'a stone dome is near diffuse')
        self.assertAlmostEqual(sum(d['share'] for d in a['late_directions']), 1.0, places=2)
        self.assertTrue(a['taps'] and all(t['delay_ms'] > 0 for t in a['taps']))
        lo, hi = a['bounds']
        self.assertTrue(all(lo[i] < a['listener'][i] < hi[i] for i in range(3)))

    def test_coupled_room_is_reported_and_slower(self):
        import rooms_physical as RP
        g = space('nave_and_chapel')['reflections']['geometry']
        a = RP.analyze(g, rays=8000)
        self.assertEqual(len(a['coupled']), 1)
        self.assertGreater(a['coupled'][0]['volume_m3'], 1000)
        self.assertTrue(a['coupled'][0]['faces'])
        alone = RP.analyze({k: v for k, v in g.items() if k != 'coupled'}, rays=8000)
        self.assertGreater(a['traced_mid'], alone['traced_mid'], 'the chapel adds a slower second slope')


class Outdoor(unittest.TestCase):
    def test_ground_dip_and_upwind_shadow(self):
        import rooms_physical as RP
        calm = RP.outdoor_response(dict(ground='grass_ground', distance_m=100))
        self.assertTrue(150 < calm['dip_hz'] < 1500 and calm['dip_db'] < -5, calm)
        up = RP.outdoor_response(dict(ground='grass_ground', distance_m=300, wind_m_s=8, wind_angle_deg=180))
        self.assertGreater(max(up['shadow_db']), 5, 'upwind at 300 m is in the refraction shadow')
        self.assertLess(up['gradient'], 0)


@unittest.skipUnless(os.path.isdir(os.path.join(SRC, 'scores')), 'needs projects/alarm_dawn')
class Endpoints(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('scores', 'presets'):
            shutil.copytree(os.path.join(SRC, d), os.path.join(self.pdir, d))
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_catalog_start_analyse_and_impulse(self):
        import rooms
        import soundfile as sf
        cat = rooms.catalog(self.pid)
        self.assertIn('physical', cat)
        dome = next(s for s in cat['spaces'] if s['name'] == 'stone_dome')
        self.assertTrue(dome['physical'])
        self.assertEqual(dome['shape'], 'dome')
        r = rooms.start(self.pid, dict(blank=True, shape='octagonal'))
        g = r['preset']['reflections']['geometry']
        self.assertEqual((g['engine'], g['shape']), ('physical', 'octagonal'))
        self.assertNotIn('width_m', g)
        res = rooms.analyze(self.pid, dict(preset=dict(r['preset'], name='octo_room', character='an octagonal plaster hall for the test, wooden floor'), rays=6000))
        self.assertEqual(res['geometry']['engine'], 'physical')
        self.assertEqual(len(res['geometry']['faces']), 10, 'an octagon: 8 walls, floor, ceiling')
        self.assertIn('ir', res)
        wav = rooms.impulse(self.pid, dict(space='stone_dome', sr=48000))
        ir, sr = sf.read(io.BytesIO(wav))
        self.assertEqual((sr, ir.shape[1]), (48000, 2))
        self.assertGreater(len(ir) / sr, 4.0, 'a 6 s dome rings for seconds')
        self.assertAlmostEqual(float((ir ** 2).sum(0).mean()), 1.0, delta=0.05, msg='the render convolves a unit-energy IR')
        self.assertTrue(rooms.outdoor(self.pid, dict(cfg=dict(distance_m=50)))['f_hz'])
        with self.assertRaises(ValueError):
            rooms.outdoor(self.pid, dict(cfg=dict(distance_m=1e6)))

    def test_audition_signals_upload_instrument_and_raw_ir(self):
        """A room is heard with the person's own file, an engine instrument played dry, or its IR alone for a live convolver."""
        import base64
        import rooms
        import soundfile as sf
        preset = space('chamber')
        sr = 44100
        t = np.arange(int(1.0 * sr)) / sr
        buf = io.BytesIO()
        sf.write(buf, (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr, format='WAV')
        b64 = base64.b64encode(buf.getvalue()).decode()
        y, _ = sf.read(io.BytesIO(rooms.audition(self.pid, dict(preset=preset, signal='upload', audio_b64=b64, send=0.5))))
        self.assertGreater(len(y), sr, 'the file plus its tail')
        self.assertGreater(float(np.abs(y[int(1.2 * sr):]).max()), 1e-4, 'the room rings after the file ends')
        y, _ = sf.read(io.BytesIO(rooms.audition(self.pid, dict(preset=preset, signal='instrument', instrument='theremin'))))
        self.assertGreater(float(np.abs(y).max()), 0.05, 'the engine instrument plays')
        info = sf.info(io.BytesIO(rooms.audition(self.pid, dict(preset=preset, signal='ir', ir_only=True))))
        self.assertEqual((info.subtype, info.channels), ('FLOAT', 2))
        for bad in (dict(signal='upload'), dict(signal='upload', audio_b64='bm90IGF1ZGlv'), dict(signal='instrument', instrument='no_such_thing')):
            with self.assertRaises(ValueError):
                rooms.audition(self.pid, dict(preset=preset, **bad))


class PreviewWiring(unittest.TestCase):
    """The live preview and the WASM engine agree on ABI 4: a second worklet output carries the room send."""

    def test_abi_and_outputs_match(self):
        src = open(os.path.join(ROOT, 'scripts', 'rust_engine', 'wasm_preview', 'src', 'lib.rs')).read()
        wk = open(os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'preview-worklet.js')).read()
        au = open(os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'audio.js')).read()
        abi = int(re.search(r'fn\s+abi_version\s*\(\s*\)\s*->\s*u32\s*\{\s*(\d+)', src).group(1))
        self.assertEqual(abi, int(re.search(r'const\s+ABI\s*=\s*(\d+)', wk).group(1)))
        self.assertGreaterEqual(abi, 4)
        for fn in ('set_room_external', 'send_left_ptr', 'send_right_ptr'):
            self.assertIn(f'pub extern "C" fn {fn}', src)
        self.assertIn("'room-external'", wk)
        self.assertIn('numberOfOutputs: 2', au)
        self.assertIn('/room/impulse', au)


if __name__ == '__main__':
    unittest.main()
