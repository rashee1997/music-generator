# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The physical room engine (scripts/room_engine), measured against the physics it claims.

Materials against published behaviour (a porous layer absorbs more when thicker or spaced off the wall, a panel
resonates where 60/sqrt(m d) says), the tracer against Eyring in the one room where Eyring is exact (uniform,
fully diffuse), Rust against the Python fallbacks, image sources against the legacy shoebox, coupled rooms against
the double slope they must show, the outdoor ground against its classic dip, and the wiring: a legacy space renders
exactly as before, a physical one goes through the engine.
"""
import os
import sys
import unittest
from pathlib import Path

import numpy as np

SK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SK / 'scripts'))

from room_engine import geometry as geo  # noqa: E402
from room_engine import ism, late, materials as mat, outdoor, tracer  # noqa: E402
from spatial_hrtf import room  # noqa: E402

SR = 44100


def _uniform(alpha, s, **over):
    m = {'kind': 'rigid', 'alpha': alpha, 'scattering': s}
    g = dict(width_m=10.0, depth_m=12.0, height_m=5.0, engine='physical', materials=dict(default=m, floor=m),
             physics=dict(rays=20000))
    g.update(over)
    return g


class Materials(unittest.TestCase):

    def test_thicker_and_spaced_porous_layers_absorb_lower(self):
        thin = mat.alpha_bands({'base': 'glass_wool_50'}, [125, 250])
        thick = mat.alpha_bands({'base': 'glass_wool_50', 'thickness_m': 0.1}, [125, 250])
        gap = mat.alpha_bands({'base': 'glass_wool_50', 'air_gap_m': 0.1}, [125, 250])
        self.assertTrue((thick > thin).all() and (gap > thin).all())

    def test_glass_wool_is_broadband_above_its_quarter_wave(self):
        a = mat.alpha_bands('glass_wool_50', [125, 1000, 4000])
        self.assertLess(a[0], 0.2)
        self.assertGreater(a[1], 0.6)
        self.assertGreater(a[2], 0.8)

    def test_panel_resonates_where_the_mass_spring_law_says(self):
        f = np.geomspace(40, 1000, 400)
        a = mat.alpha_random({'kind': 'panel', 'mass_kg_m2': 5.0, 'air_gap_m': 0.05, 'loss_rayl': 150.0}, f)
        f0 = 60.0 / np.sqrt(5.0 * 0.05)
        self.assertLess(abs(np.log2(f[np.argmax(a)] / f0)), 0.35)

    def test_grazing_incidence_differs_from_normal(self):
        a = mat.alpha_angle('glass_wool_50', [500.0], np.radians([0.0, 85.0]))
        self.assertGreater(abs(a[0, 0] - a[0, 1]), 0.1)

    def test_relief_scatters_more_at_high_frequency(self):
        s = mat.scattering('rough_stone', [125, 4000])
        self.assertLess(s[0], 0.1)
        self.assertGreater(s[1], 0.8)

    def test_table_names_keep_their_table_numbers(self):
        table = room.material_table(None)
        a = mat.alpha_random('carpet', np.asarray(table['bands_hz'], float))
        self.assertTrue(np.allclose(a, table['surfaces']['carpet']))

    def test_legacy_room_reads_a_physical_material(self):
        g = dict(width_m=8, depth_m=6, height_m=3, materials=dict(floor='glass_wool_50', ceiling='plaster', walls='plaster'))
        _, t = room.eyring_rt60(g)                    # still the legacy (Eyring) path: no engine switch in g
        self.assertTrue(np.all(np.isfinite(t)))


class Geometry(unittest.TestCase):

    def test_shapes_close_and_label(self):
        for g in (dict(shape='box'), dict(shape='dome'), dict(shape='vault'), dict(shape='wedge'),
                  dict(shape='hexagonal'), dict(shape='ellipsoid'), dict(shape='cylinder')):
            r = geo.Room(g)
            self.assertGreater(r.volume, 10.0)
            self.assertIn('floor', r.labels)
            self.assertTrue(r.inside(r.listener()))

    def test_box_volume_and_surface(self):
        r = geo.Room(dict(width_m=10, depth_m=12, height_m=5))
        self.assertAlmostEqual(r.volume, 600.0)
        self.assertAlmostEqual(r.surface, 2 * 120 + 2 * 5 * 22)


class Tracer(unittest.TestCase):

    def test_matches_eyring_in_a_uniform_diffuse_room(self):
        for a in (0.1, 0.3):
            g = _uniform(a, 1.0)
            r = geo.Room(g)
            air = tracer.air_np_per_m()[4]
            ey = 24 * np.log(10) / tracer.speed_of_sound(g) * r.volume / (-r.surface * np.log(1 - a) + 4 * air * r.volume)
            got = tracer.trace(g).t30[4]
            self.assertLess(abs(got / ey - 1), 0.12, f'alpha {a}: traced {got:.2f} s vs Eyring {ey:.2f} s')

    def test_concentrated_absorption_decays_slower_than_eyring(self):
        g = dict(width_m=20, depth_m=25, height_m=10, engine='physical',
                 materials=dict(floor='audience_seated', ceiling='plaster', walls='plaster'))
        _, ey = room.eyring_rt60({k: v for k, v in g.items() if k != 'engine'} | dict(materials=dict(floor='audience', ceiling='plaster', walls='plaster')))
        self.assertGreater(tracer.trace(g).t30[4], 1.3 * ey[3])

    @unittest.skipUnless(tracer.HAVE_RUST, 'Rust extension not built')
    def test_rust_and_numpy_agree(self):
        g = _uniform(0.2, 0.3, physics=dict(rays=30000))      # Monte Carlo: agreement to a few % needs the rays
        a = tracer.trace(g)
        b = tracer.trace(g, force_python=True)
        self.assertTrue(np.allclose(a.t30[2:7], b.t30[2:7], rtol=0.12))
        self.assertTrue(np.allclose(a.hist.sum(1), b.hist.sum(1), rtol=0.1))

    def test_repeatable(self):
        g = _uniform(0.2, 0.3, physics=dict(rays=3000, seed=4))
        tracer._CACHE.clear()
        a = tracer.trace(g).hist.copy()
        tracer._CACHE.clear()
        self.assertTrue(np.array_equal(a, tracer.trace(g).hist))

    def test_directional_late_energy(self):
        d = tracer.trace(_uniform(0.2, 0.5)).late_directions(6)
        self.assertEqual(len(d), 6)
        self.assertAlmostEqual(sum(w for _, _, w in d), 1.0, places=6)


class ImageSources(unittest.TestCase):

    def test_box_delays_match_the_legacy_shoebox(self):
        g = dict(width_m=20, depth_m=25, height_m=12, listener=dict(x=10, y=8, z=1.5),
                 materials=dict(floor='wood', ceiling='plaster', walls='plaster'), max_order=1, max_taps=50,
                 min_level_db=-90)
        # the legacy max_order bounds each axis (|i|, |j|, |k| <= 1, so up to three bounces); the engine's bounds the
        # total: every one of its first-order images is one of the legacy ones, at the same delay
        old = {round(float(t['delay_ms']), 6) for t in room.taps(g, -30, 10, 4)}
        new = [round(float(t['delay_ms']), 6) for t in ism.taps(g, -30, 10, 4)]
        self.assertEqual(len(new), 6)
        self.assertTrue(set(new) <= old)

    def test_coeffs_are_absorption_equivalent(self):
        g = dict(engine='physical', width_m=10, depth_m=10, height_m=4, max_order=1, max_taps=10, min_level_db=-90,
                 materials=dict(default={'kind': 'rigid', 'alpha': 0.36, 'scattering': 0.0}))
        for t in ism.taps(g, 0, 0, 2):
            self.assertTrue(np.allclose(t['coeffs'], 0.36))          # one bounce: absorption_fir gives sqrt(0.64)

    @unittest.skipUnless(tracer.HAVE_RUST, 'Rust extension not built')
    def test_rust_matches_python(self):
        g = dict(shape='dome', radius_m=8, wall_h_m=5, segments=12, max_order=2, max_taps=20, min_level_db=-60,
                 materials=dict(default='rough_stone', floor='glass_wool_50'))
        a = ism.taps(g, 20, 0, 3)
        tracer.HAVE_RUST = False
        try:
            b = ism.taps(g, 20, 0, 3)
        finally:
            tracer.HAVE_RUST = True
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertAlmostEqual(x['delay_ms'], y['delay_ms'], places=9)
            self.assertTrue(np.allclose(x['coeffs'], y['coeffs']))


class LateField(unittest.TestCase):

    def test_tail_follows_the_traced_decay(self):
        g = _uniform(0.2, 1.0)
        ir = late.late_ir(dict(geometry=g), SR)
        e = np.cumsum(ir[::-1].astype(float) ** 2)[::-1]
        edc = 10 * np.log10(e / e[0])
        t = np.arange(len(ir)) / SR
        sel = (edc < -5) & (edc > -35)
        got = -60 / np.polyfit(t[sel], edc[sel], 1)[0]
        mid = tracer.trace(g).mid_t30()
        self.assertLess(abs(got / mid - 1), 0.2)

    def test_coupled_room_has_a_double_slope(self):
        g = dict(width_m=20, depth_m=25, height_m=12, engine='physical',
                 materials=dict(floor='audience_seated', ceiling='plaster', walls='rough_stone'),
                 coupled=[dict(geometry=dict(width_m=10, depth_m=10, height_m=20, materials=dict(default='marble')),
                               aperture_m2=8)])
        rt = tracer.trace(g)
        t, env = late.band_envelopes(rt, min_s=late.needed_s(g, rt))
        cp = late.apply_physics(t, env, g, rt=rt)[4]
        e = np.cumsum(cp[::-1])[::-1]
        edc = 10 * np.log10(e / e[0])
        early = np.polyfit(t[(edc < -2) & (edc > -12)], edc[(edc < -2) & (edc > -12)], 1)[0]
        late_s = np.polyfit(t[(edc < -30) & (edc > -50)], edc[(edc < -30) & (edc > -50)], 1)[0]
        self.assertGreater(early / late_s, 2.0, 'the coupled decay must bend: fast first, slow later')

    def test_surreal_shapes_change_the_tail(self):
        g = _uniform(0.2, 1.0)
        base = late.late_ir(dict(geometry=g), SR)
        for phys in (dict(decay_shape='bloom'), dict(decay_shape='reverse'), dict(decay_shape='gate', gate_s=0.3),
                     dict(dispersion=0.3), dict(drift_hz_per_s=30.0), dict(inner_scale=2.0)):
            ir = late.late_ir(dict(geometry=dict(g, physics=dict(g['physics'], **phys))), SR)
            n = min(len(ir), len(base))
            self.assertGreater(float(np.mean((ir[:n] - base[:n]) ** 2)), 1e-3, phys)
            self.assertTrue(np.all(np.isfinite(ir)))

    def test_gain_walls_stay_bounded(self):
        g = _uniform(0.05, 0.5, physics=dict(rays=4000, reflection_gain=1.5, max_tail_s=8.0))
        ir = late.late_ir(dict(geometry=g), SR)
        self.assertTrue(np.all(np.isfinite(ir)))
        self.assertLessEqual(len(ir) / SR, 8.5)


class Outdoor(unittest.TestCase):

    def test_grass_has_its_ground_dip(self):
        f = np.array([125.0, 500.0, 2000.0])
        h, _, _ = outdoor.response(dict(distance_m=40, ground='grass_ground', turbulence=0.0), f)
        db = 20 * np.log10(np.abs(h))
        self.assertLess(db[1], db[0] - 6)
        self.assertLess(db[1], db[2] - 6)

    def test_upward_refraction_makes_a_shadow(self):
        f = np.array([1000.0])
        calm, _, _ = outdoor.response(dict(distance_m=600), f)
        warm, _, _ = outdoor.response(dict(distance_m=600, temp_gradient_k_per_m=-0.1), f)
        self.assertLess(abs(warm[0]), abs(calm[0]) / 2)

    def test_apply_keeps_length(self):
        x = np.random.default_rng(0).standard_normal(SR)
        y = outdoor.apply(x, SR, dict(distance_m=80, reflectors=[dict(distance_m=200)]))
        self.assertEqual(y.shape, x.shape)
        self.assertTrue(np.all(np.isfinite(y)))


class LegacyReflections(unittest.TestCase):

    def test_a_hard_wall_reflects_louder_and_brighter_than_carpet(self):
        def gain(material):
            g = dict(width_m=10, depth_m=10, height_m=4, materials=dict(floor=material, ceiling=material, walls=material),
                     max_order=1, max_taps=1)
            t = room.taps(g, 0, 0, 2)[0]
            h = np.abs(np.fft.rfft(room.absorption_fir(t['coeffs']), 4096))
            f = np.fft.rfftfreq(4096, 1 / SR)
            return 20 * np.log10(h[np.argmin(abs(f - 250))]), 20 * np.log10(h[np.argmin(abs(f - 4000))])
        hard, soft = gain('plaster'), gain('carpet')
        self.assertGreater(hard[0], -1.0)                         # plaster gives back nearly all of it
        self.assertGreater(hard[1], soft[1] + 6.0)                 # carpet eats the highs
        self.assertGreater(soft[0], soft[1])                       # ...and so is darker than it is bright


class Wiring(unittest.TestCase):

    def test_legacy_geometry_is_not_physical(self):
        import presets
        for name in ('hall', 'large_hall', 'cathedral', 'chamber', 'concert_hall_3d'):
            self.assertFalse(room.physical(presets.find_space(name)['reflections']['geometry']), name)

    def test_shipped_physical_spaces_agree_with_their_rt60(self):
        import presets
        for name in ('treated_live_room', 'stone_dome', 'barrel_vault_tunnel', 'liquid_glass_hall'):
            sp = presets.find_space(name)
            g = sp['reflections']['geometry']
            self.assertTrue(room.physical(g))
            bands, t60 = room.eyring_rt60(g)
            mid = float(np.mean([v for b, v in zip(bands, t60) if 400 <= b <= 1250]))
            self.assertLess(abs(mid / float(sp['room']['rt60']) - 1), 0.3, name)

    def test_physical_space_builds_a_stereo_ir(self):
        import presets
        from mix_engine import dsp_utils
        ir = dsp_utils.make_ir(presets.find_space('treated_live_room'), SR)
        self.assertEqual(ir.shape[1], 2)
        self.assertTrue(np.all(np.isfinite(ir)))
        self.assertAlmostEqual(float((ir.astype(float) ** 2).sum(0).mean()), 1.0, places=3)


if __name__ == '__main__':
    unittest.main()
