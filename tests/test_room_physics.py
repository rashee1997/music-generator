# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The room physics pass, measured: scattering, absorbers, Eyring agreement, the geometry-built IR, the return band,
the late field's level, the verified measured IR, and the parts an ambience is exported as.

Every number here is one the audit (references/spatial/room-physics-audit.md) measured, so a change that quietly
moves one fails here instead of in a render.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

SK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SK / 'scripts'))

import presets
from spatial_hrtf import room

SR = 44100
GEOMETRY_SPACES = ('hall', 'large_hall', 'cathedral', 'chamber', 'concert_hall_3d')


def _geom(**over):
    g = dict(width_m=20.0, depth_m=25.0, height_m=12.0, listener=dict(x=10.0, y=8.0, z=1.5),
             materials=dict(floor='wood', ceiling='plaster', walls='plaster'),
             material_set='room_materials', max_order=1, max_taps=8, min_level_db=-30.0)
    g.update(over)
    return g


class EyringAndAbsorbers(unittest.TestCase):

    def test_every_geometry_space_declares_a_room_its_box_can_make(self):
        for name in GEOMETRY_SPACES:
            sp = presets.find_space(name)
            declared = float(sp['room']['rt60'])
            bands, t60 = room.eyring_rt60(sp['reflections']['geometry'])
            mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0]))
            self.assertLess(abs(mid / declared - 1.0), 0.30, f'{name}: Eyring {mid:.2f} s vs declared {declared:g} s')

    def test_an_audience_is_what_makes_a_hall(self):
        empty = _geom()
        full = _geom(absorbers=[dict(surface='audience', area_m2=700.0)])
        _, a = room.eyring_rt60(empty)
        _, b = room.eyring_rt60(full)
        self.assertGreater(float(a[3]) / float(b[3]), 2.0,
                           'an audience has to shorten the room by more than 2x, or the absorber term is ignored')

    def test_schroeder_and_critical_distance_follow_the_box(self):
        g = _geom(width_m=8.0, depth_m=6.0, height_m=3.0)
        fs = room.schroeder_hz(g, 0.55)
        self.assertGreater(fs, 100.0)                 # a small dead room is modal well above the bass
        hall = presets.find_space('concert_hall_3d')['reflections']['geometry']
        self.assertLess(room.schroeder_hz(hall, 2.1), 40.0)
        rc = room.critical_distance(hall, 2.1)
        self.assertTrue(3.0 < rc < 7.0, f'critical distance {rc:.2f} m is not a hall')


class Scattering(unittest.TestCase):

    def test_the_library_states_a_coefficient_and_zero_means_unchanged(self):
        table = room.material_table('room_materials')
        plaster = room.scattering_coefficient(table, 'plaster')
        self.assertGreater(float(plaster[0]), 0.0)
        self.assertEqual(float(room.scattering_coefficient(table, 'open')[0]), 0.0)

    def test_a_scattering_surface_takes_energy_out_of_the_mirror_image(self):
        g = _geom()
        table = room.material_table('room_materials')
        zero = dict(table, scattering={k: 0.0 for k in table['surfaces']})
        orig = room.material_table
        try:
            room.material_table = lambda name=None: zero
            before = sum(t['level'] for t in room.taps(g))
            room.material_table = lambda name=None: table
            after = sum(t['level'] for t in room.taps(g))
        finally:
            room.material_table = orig
        self.assertLess(after, before * 0.98, 'scattering has to remove energy from the image taps')
        self.assertTrue(any(float(np.mean(t.get('scatter', 0.0))) > 0.0 for t in room.taps(g)),
                        'each tap reports the share it scattered')

    def test_scattered_energy_is_reported_for_the_late_field(self):
        lost, spec = room.scattered_energy(_geom(), 30.0, 0.0, 2.0)
        self.assertGreater(lost, 0.0)
        self.assertGreater(spec, 0.0)


class GeometryIR(unittest.TestCase):

    def test_the_stereo_bus_builds_the_room_the_binaural_route_has(self):
        import mixer
        from mix_engine import measured_ir
        for name in ('hall', 'concert_hall_3d'):
            sp = presets.find_space(name)
            ir = mixer.make_ir(sp)
            self.assertEqual(ir.shape[1], 2)
            # mid band, because room.rt60 is the mid-band decay (Eyring's 400-1250 Hz mean)
            from scipy import signal
            mono = np.asarray(ir, np.float64).mean(axis=1)
            sos = signal.butter(2, [400.0, 1600.0], 'band', fs=SR, output='sos')
            got = measured_ir.t30(signal.sosfilt(sos, mono), SR)
            declared = float(sp['room']['rt60'])
            self.assertLess(abs(got / declared - 1.0), 0.25, f'{name}: IR decays in {got:.2f} s, declared {declared:g}')

    def test_a_space_without_geometry_builds_the_ir_it_always_did(self):
        import mixer
        sp = presets.find_space('studio')
        self.assertNotIn('geometry', sp.get('reflections') or {})
        ir = mixer.make_ir(sp)
        self.assertGreater(len(ir) / SR, 0.5)


class ReturnBand(unittest.TestCase):

    def test_a_hall_keeps_its_low_end_and_a_dry_space_keeps_the_default(self):
        ret = dict(highpass_hz=150.0, lowpass_hz=7500.0)
        hall = presets.find_space('hall')
        hp, lp, low = room.return_band(hall, ret)
        self.assertLess(hp, 150.0, 'a geometry room sets its own high-pass below the fixed default')
        self.assertEqual(lp, 7500.0)
        studio = presets.find_space('studio')
        self.assertEqual(room.return_band(studio, ret), (150.0, 7500.0, 0.0))

    def test_the_preset_can_set_the_low_band(self):
        sp = dict(presets.find_space('hall'))
        sp['room'] = dict(sp['room'], reverb_low_db=-9.0)
        hp, lp, low = room.return_band(sp, dict(highpass_hz=150.0, lowpass_hz=7500.0))
        self.assertEqual(low, -9.0)


class LateLevel(unittest.TestCase):

    def test_auto_is_the_critical_distance_law(self):
        g = presets.find_space('concert_hall_3d')['reflections']['geometry']
        bands, t60 = room.eyring_rt60(g)
        mid = float(np.mean([v for b, v in zip(bands, t60) if 400.0 <= b <= 1250.0]))
        want = -20.0 * np.log10(room.critical_distance(g, mid))
        self.assertAlmostEqual(room.late_level_db(dict(level_db='auto'), g), want, places=3)
        self.assertEqual(room.late_level_db(dict(level_db='auto', offset_db=-3.0), g), want - 3.0)

    def test_auto_without_a_room_is_an_error(self):
        with self.assertRaises(ValueError):
            room.late_level_db(dict(level_db='auto'), None)

    def test_a_number_is_used_as_written(self):
        self.assertEqual(room.late_level_db(dict(level_db=-17.0), None), -17.0)
        with self.assertRaises(ValueError):
            room.late_level_db(dict(level_db='wet'), None)


class MeasuredRoom(unittest.TestCase):
    """A recorded IR is a fact: it is measured at load and compared with what the preset declares."""

    def _block(self, decay_s, declared, length_s=2.5):
        import soundfile as sf
        from mix_engine import measured_ir
        d = tempfile.mkdtemp()
        n = int(length_s * SR)
        t = np.arange(n) / SR
        x = np.random.default_rng(0).standard_normal(n) * np.exp(-6.9078 * t / decay_s)
        p = os.path.join(d, 'room.wav')
        sf.write(p, np.stack([x, x], 1).astype(np.float32) * 0.1, SR)
        block = dict(file=p, source='a synthetic decay, for the test', licence='test only')
        measured_ir.clear()
        return measured_ir, block, declared

    def test_a_matching_room_passes(self):
        measured_ir, block, _ = self._block(1.8, 1.8)
        measured_ir.load(block, SR, declared_rt60=1.8)
        rep = measured_ir.REPORT[block['file']]
        self.assertTrue(rep['agrees'], rep)
        self.assertLess(abs(rep['t30_s'] / 1.8 - 1.0), 0.15)

    def test_a_room_that_disagrees_is_flagged_and_measured(self):
        measured_ir, block, _ = self._block(3.0, 1.2)
        measured_ir.load(block, SR, declared_rt60=1.2)
        rep = measured_ir.REPORT[block['file']]
        self.assertFalse(rep['agrees'])
        self.assertGreater(rep['t30_s'], 2.0)


class GateRows(unittest.TestCase):

    def test_the_room_row_passes_on_the_declared_room(self):
        import quality_gate
        out = []
        quality_gate.room_rt60_row(dict(space='hall'), out)
        self.assertEqual(len(out), 1, out)
        self.assertEqual(out[0][1], 'mix_room_rt60')
        self.assertEqual(out[0][0], 'PASS', out[0][2])

    def test_a_preset_that_declares_the_wrong_decay_is_caught(self):
        import quality_gate
        out = []
        quality_gate.room_rt60_row(dict(space='studio'), out)      # 0.55 s declared, synthetic IR is built from it
        self.assertEqual(out[0][0], 'PASS')
        # a space whose decay comes from its geometry, declaring something else entirely: the IR is built from the
        # box (2.3 s) while the preset says 6.0 s, and that is what the row exists to catch
        import mixer
        orig = mixer.resolve_space

        def wrong(name):
            sp = dict(orig(name))
            sp['room'] = dict(sp['room'], rt60=6.0)
            return sp
        mixer.resolve_space = wrong
        try:
            bad = []
            quality_gate.room_rt60_row(dict(space='hall'), bad)
            self.assertEqual(bad[0][0], 'WARN', bad[0][2])
        finally:
            mixer.resolve_space = orig

    def test_the_project_gate_warns_when_eyring_disagrees(self):
        import project_gate
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'presets' / 'spaces'
            p.mkdir(parents=True)
            sp = dict(presets.find_space('hall'))
            sp['room'] = dict(sp['room'], rt60=6.5)           # declared, while the box says 2.3
            sp['character'] = 'a hall, for the warning test'
            (p / 'wrong_room.json').write_text(json.dumps(sp), encoding='utf-8')
            presets.add_project(d)
            try:
                got = project_gate.space_acoustics_warnings({'space': 'wrong_room'}, d)
            finally:
                presets._PROJECTS.remove(os.path.abspath(d)) if hasattr(presets, '_PROJECTS') else None
            self.assertTrue(any('Eyring' in w for w in got), got)


class AmbienceParts(unittest.TestCase):
    """An ambience or a biome is exported as its parts, and the parts make up the bed."""

    def test_the_parts_sum_to_the_bed(self):
        import environment
        for name in ('woodland_dawn', 'western_ghats_monsoon'):
            cfg = presets.find_environment(name)
            parts = environment.render_environment_parts(cfg, duration_s=1.5, sr=SR, seed=5)
            self.assertGreaterEqual(len(parts), 2, name)
            bed = environment.render_environment_preset(cfg, duration_s=1.5, sr=SR, seed=5)
            total = sum(np.asarray(p['audio']) for p in parts.values())
            n = min(len(total), len(bed))
            self.assertLess(float(np.sqrt(np.mean((total[:n] - bed[:n]) ** 2))), 1e-6, name)

    def test_a_biome_part_records_where_it_sits(self):
        import environment
        cfg = presets.find_environment('western_ghats_monsoon')
        parts = environment.render_environment_parts(cfg, duration_s=1.0, sr=SR, seed=5)
        placed = [p for p in parts.values() if p.get('spatial')]
        self.assertTrue(placed, 'a biome source has an azimuth and a distance')
        self.assertTrue(all(p['placed'] for p in parts.values()))

    def test_the_parts_are_written_as_components_with_their_track(self):
        import env_parts
        env_parts.clear()
        env_parts.register('place', {'wind': dict(audio=np.zeros((SR, 2), np.float32), placed=True,
                                                  kind='layer', spatial=dict(azimuth=10.0))},
                           sr=SR, t0_s=1.0, span_s=1.0, env='env:woodland_dawn')
        with tempfile.TemporaryDirectory() as d:
            man = env_parts.write_components(d)
            self.assertIn('place__wind', man)
            self.assertTrue(os.path.isfile(os.path.join(d, 'components', 'place__wind.wav')))
            on_disk = json.loads((Path(d) / 'components.json').read_text(encoding='utf-8'))
            self.assertEqual(on_disk['place__wind']['track'], 'place')
            self.assertEqual(on_disk['place__wind']['start_s'], 1.0)
        env_parts.clear()


if __name__ == '__main__':
    unittest.main()
