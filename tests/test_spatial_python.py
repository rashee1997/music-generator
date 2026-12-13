# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version. See <https://www.gnu.org/licenses/>.

"""The engine features built on the shared spatial core, on their Python paths and against the Rust ones.

Each feature runs with or without the extension: the cascade decorrelator, the field dynamics, the direct HRTF
render and the sound-field map have a numpy/numba fallback with the same arithmetic, and where the extension is
built the two are compared. The rest (the coherence constraint, the two-band decoder, the schema) is Python only.
"""
import contextlib
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops, binaural, direct, io, sph  # noqa: E402

SR = 44100
need = lambda name: unittest.skipUnless(_rust_ops.have(name), f'musicgen_dsp_rs has no {name}')  # noqa: E731


@contextlib.contextmanager
def python_path():
    """Run the block as if the extension were not built."""
    was = _rust_ops.HAVE_RUST
    _rust_ops.HAVE_RUST = False
    try:
        yield
    finally:
        _rust_ops.HAVE_RUST = was


def _noise(n, seed=0):
    return np.random.default_rng(seed).standard_normal(n)


def _toy_set(q=240, taps=64):
    """A spherical grid whose HRIRs are one tap per ear: louder and earlier on the near side (sig.HRIRs layout)."""
    from spatial_hrtf import sig
    i = np.arange(q) + 0.5
    zen = np.arccos(1 - 2 * i / q)
    azi = (np.pi * (1 + 5 ** 0.5) * i) % (2 * np.pi)
    left, right = np.zeros((q, taps)), np.zeros((q, taps))
    y = np.sin(zen) * np.sin(azi)                                   # +1 = left
    for k in range(q):
        left[k, int(round(20 - 12 * y[k]))] = 1.0 + 0.5 * y[k]
        right[k, int(round(20 + 12 * y[k]))] = 1.0 - 0.5 * y[k]
    return sig.HRIRs(left, right, azi, zen, SR)


class Rotation(unittest.TestCase):
    def test_the_engine_matrix_is_the_wigner_d_on_either_path(self):
        from spatial_engine import rotate
        rotate._MATRICES.clear()
        got = rotate.matrix(4, 37.0, 12.0, -8.0)
        want = sph.sh_rotation_matrix(4, *np.radians([37.0, 12.0, -8.0]), 'real')
        np.testing.assert_allclose(got, want, atol=1e-10)
        _, after, corr = rotate.self_test()
        self.assertAlmostEqual(after[0], 60.0, delta=0.5)
        self.assertGreater(corr, 0.999999)


class CascadeDecorrelation(unittest.TestCase):
    def test_decorrelates_keeps_energy_and_leaves_the_front_alone(self):
        from spatial_engine import decorrelate
        x = _noise(SR)
        out = decorrelate.bus({'FL': x, 'SL': x.copy(), 'SR': x.copy()},
                              {'enabled': True, 'amount': 1.0, 'method': 'cascade', 'exempt': ['FL']}, SR)
        self.assertIs(out['FL'], x)
        self.assertLess(abs(np.corrcoef(out['SL'], out['SR'])[0, 1]), 0.5)
        for ch in ('SL', 'SR'):
            self.assertAlmostEqual(float(np.mean(out[ch] ** 2) / np.mean(x ** 2)), 1.0, delta=0.15)

    @need('decorrelate')
    def test_rust_and_python_draw_and_filter_the_same(self):
        from spatial_engine import decorrelate
        x = _noise(20000, 3)
        x[9000:9040] *= 30.0                                           # a transient, so the ducker acts
        a = decorrelate.cascade(x, 1009, SR, amount=0.8, sections=6)
        with python_path():
            b = decorrelate.cascade(x, 1009, SR, amount=0.8, sections=6)
        np.testing.assert_allclose(a, b, atol=1e-5)

    def test_a_layout_with_an_unknown_method_is_reported(self):
        from spatial_engine import decorrelate
        self.assertTrue(decorrelate.problems({'method': 'shuffle'}))
        self.assertTrue(decorrelate.problems({'f_lo_hz': 5000.0, 'f_hi_hz': 2000.0}))
        self.assertEqual(decorrelate.problems({'enabled': True, 'method': 'cascade', 'sections': 8}), [])


def _encoded(order=3, az=40.0, el=10.0, n=30000):
    s = _noise(n, 1) * np.r_[np.full(n // 2, 0.05), np.full(n - n // 2, 0.8)]
    return (s[:, None] * binaural.gains(order, az, el)[0][None, :]).astype(np.float32)


class FieldDynamics(unittest.TestCase):
    BLOCK = {'enabled': True, 'bands': ({'threshold_db': -30.0},) * 3}

    def test_compresses_the_loud_part_without_moving_the_source(self):
        from spatial_engine import field_dynamics
        f = _encoded()
        with python_path():
            y, trace = field_dynamics.process(f, SR, self.BLOCK)
        self.assertEqual(y.shape, f.shape)
        self.assertLess(float(trace[-1].min()), -3.0)                  # the loud half is turned down
        ratio_in = f[-5000:, 1:] / f[-5000:, :1]
        ratio_out = y[-5000:, 1:] / np.where(np.abs(y[-5000:, :1]) > 1e-6, y[-5000:, :1], np.nan)
        np.testing.assert_allclose(np.nanmedian(ratio_out, axis=0), np.median(ratio_in, axis=0), rtol=1e-3)

    @need('ambi_dynamics')
    def test_rust_and_python_are_the_same_arithmetic(self):
        from spatial_engine import field_dynamics
        f = _encoded()
        a, ta = field_dynamics.process(f, SR, self.BLOCK)
        with python_path():
            b, tb = field_dynamics.process(f, SR, self.BLOCK)
        np.testing.assert_allclose(a, b, atol=1e-5)
        np.testing.assert_allclose(ta, tb, atol=1e-4)

    def test_problems_name_the_bad_keys(self):
        from spatial_engine import field_dynamics
        self.assertEqual(field_dynamics.problems(field_dynamics.DEFAULTS), [])
        bad = field_dynamics.problems({'crossovers_hz': [2000.0, 500.0], 'bands': [{}, {}], 'gain': 1})
        self.assertEqual(len(bad), 3)


class CoherenceConstraint(unittest.TestCase):
    def test_brings_the_decoder_coherence_to_the_head_sets(self):
        from spatial_hrtf import decoder
        hrirs = io.load_hrirs(48000, 'dummy')
        dec = decoder.magls_bin(hrirs, 2, f_trans=1500.0)
        out, m = binaural.covariance_constraint(dec, hrirs, 48000)
        self.assertEqual(out.shape, dec.shape)
        self.assertTrue(np.isfinite(out).all())
        self.assertLess(m['coherence_after'], 0.5 * m['coherence_before'])

    def test_the_cache_tag_only_changes_when_it_is_on(self):
        from spatial_hrtf import decoder
        base = binaural._magls_tag(decoder.__file__, 3, 1500.0, True, False)
        self.assertEqual(base, binaural._magls_tag(decoder.__file__, 3, 1500.0, True, False, False))
        self.assertNotEqual(base, binaural._magls_tag(decoder.__file__, 3, 1500.0, True, False, True))


class TwoBandDecoder(unittest.TestCase):
    def test_two_bands_keep_the_level_and_the_direction(self):
        from spatial_engine import config, hoa
        sp = config.speakers('itu_bs2051_system_d')
        x = np.zeros((22050, 1), np.float32)
        x[100] = 1.0
        out = {}
        for on in (False, True):
            bus = hoa.HoaBus(SR, 3, 'speakers', {'decoder_bands': {'enabled': on, 'crossover_hz': 400.0}},
                             None, None, speakers=sp)
            bus.add('probe', x, dict(role='melody', spatial=dict(azimuth=30.0, elevation=0.0, distance=2.0)))
            self.assertEqual(bus.sink_channels(), len(sp) * (2 if on else 1))
            out[on] = bus.result()
            self.assertEqual(out[on].shape, (len(x), len(sp)))
        e0, e1 = (np.sum(out[k] ** 2, axis=0) for k in (False, True))
        self.assertAlmostEqual(float(e1.sum() / e0.sum()), 1.0, delta=0.1)
        self.assertEqual(int(np.argmax(e0)), int(np.argmax(e1)))

    def test_the_basic_decoder_has_no_order_weights(self):
        from spatial_engine import config, hoa
        sp = config.speakers('itu_bs2051_system_d')
        self.assertFalse(np.allclose(hoa.allrad2_matrix(sp, 3), hoa.allrad2_matrix(sp, 3, max_re=False)))


class DirectHrtf(unittest.TestCase):
    def setUp(self):
        self.set = direct.align(_toy_set())

    def test_alignment_keeps_the_onset_as_a_delay(self):
        aligned, delays, dirs = self.set[:3]
        self.assertTrue(np.all(np.argmax(np.abs(aligned), axis=2) == direct.LEAD))
        left = int(np.argmax(dirs[:, 1]))
        self.assertLess(delays[left, 0], delays[left, 1])               # the left ear hears a left source first

    def test_a_left_source_is_louder_and_earlier_on_the_left(self):
        x = np.zeros(2000, np.float32)
        x[200] = 1.0
        y = direct._static(x, direct.unit(-80.0, 0.0)[0], self.set, SR)    # engine azimuth -80 = left
        self.assertGreater(np.max(np.abs(y[:, 0])), np.max(np.abs(y[:, 1])))
        self.assertLess(np.argmax(np.abs(y[:, 0])), np.argmax(np.abs(y[:, 1])))

    @need('hrtf_render')
    def test_the_rust_renderer_matches_the_static_fallback(self):
        x = _noise(6000, 4).astype(np.float32)
        for az, el in ((60.0, 10.0), (-130.0, -20.0)):
            d = direct.unit(az, el)[0]
            r = _rust_ops.hrtf_render(x, *self.set, np.tile(d, (30, 1)), 256)
            s = direct._static(x, d, self.set, SR)
            lat = _rust_ops.HRTF_READ_LATENCY
            np.testing.assert_allclose(r[lat + 300:], s[300:-lat], atol=1e-4)


class DirectInTheBus(unittest.TestCase):
    @need('hrtf_render')
    def test_a_direct_part_is_rendered_from_the_head_set_on_its_side(self):
        from unittest import mock

        from spatial_engine import hoa
        direct._SETS.clear()
        x = _noise(SR // 2, 5).astype(np.float32)[:, None]
        with mock.patch.object(binaural, '_load_hrirs', lambda sr: io.load_hrirs(sr, 'dummy')), \
                mock.patch.object(direct, 'render', wraps=direct.render) as spy:
            bus = hoa.HoaBus(SR, 3, 'binaural', {}, None, None)
            bus.add('lead', x, dict(role='melody', spatial=dict(azimuth=90.0, elevation=0.0, distance=3.0,
                                                               render='direct')))
            y = bus.result()
        direct._SETS.clear()
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(y.shape, (len(x), 2))
        self.assertGreater(float(np.sum(y[:, 1] ** 2)), 2.0 * float(np.sum(y[:, 0] ** 2)))   # +90 = right


class NearFieldReference(unittest.TestCase):
    @need('dvf_magnitude_db')
    def test_the_rust_dvf_matches_the_engine_table_at_its_reference(self):
        dists, table = binaural._dvf_table(0.0875, 1.0, SR)
        bins = np.maximum(np.fft.rfftfreq(binaural.DVF_BLOCK, 1.0 / SR), 30.0)
        pick = np.searchsorted(bins, [100.0, 500.0, 2000.0, 8000.0, 15000.0])
        for di in (0, 4, 8):
            for ci in (0, 12, 24):
                theta = float(np.degrees(np.arccos(binaural.DVF_COS[ci])))
                got = _rust_ops.dvf_magnitude_db(dists[di], theta, bins[pick], 0.0875, 1.0)
                want = 20.0 * np.log10(table[di, ci, pick])
                np.testing.assert_allclose(got, want, atol=0.1)


class SoundFieldMap(unittest.TestCase):
    def test_finds_an_encoded_source_and_reports_the_offset(self):
        import spatial_map
        f = _encoded(az=60.0, el=20.0, n=SR // 2)
        with python_path():
            r = spatial_map.analyse(f, SR)
        for band in r['bands']:
            self.assertAlmostEqual(band['direction']['azimuth'], 60.0, delta=1.0)
            self.assertAlmostEqual(band['direction']['elevation'], 20.0, delta=1.0)
            self.assertLess(band['diffuseness'], 0.01)
            self.assertEqual((band['peaks'][0]['azimuth'], band['peaks'][0]['elevation']), (60.0, 20.0))
        row = spatial_map.compare(r, [(30.0, 0.0, 'lead')])[0]
        self.assertGreater(row['error_deg'], 30.0)

    @need('field_power_map')
    def test_rust_and_numpy_maps_agree(self):
        import spatial_map
        f = _encoded(az=-100.0, el=-10.0, n=SR // 4)
        a = spatial_map.analyse(f, SR)
        with python_path():
            b = spatial_map.analyse(f, SR)
        np.testing.assert_allclose(a['maps'], b['maps'], rtol=1e-3, atol=1e-6 * float(a['maps'].max()))

    def test_the_cli_reads_ambix_and_writes_json(self):
        import json

        import soundfile as sf
        import spatial_map
        from spatial_engine import hoa
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'field.wav')
            sf.write(path, hoa.ambix(_encoded(az=-40.0, el=0.0, n=SR // 4)), SR, subtype='FLOAT')
            spatial_map.main([path, '--json', os.path.join(d, 'm.json'), '--expect=-40,0,lead'])
            with open(os.path.join(d, 'm.json'), encoding='utf-8') as fh:
                doc = json.load(fh)
        self.assertEqual(doc['placed_vs_heard'][0]['error_deg'], 0.0)
        self.assertEqual(len(doc['maps_db']), len(doc['bands']))


class Schema(unittest.TestCase):
    def test_the_new_keys_ship_off_and_validate(self):
        import mix_schema
        imm = mix_schema.DEFAULTS['immersive']
        self.assertFalse(imm['hrtf']['covariance_constraint'])
        self.assertFalse(imm['decoder_bands']['enabled'])
        self.assertFalse(imm['field_dynamics']['enabled'])
        self.assertEqual(mix_schema.immersive_block_problems(imm), [])
        bad = mix_schema.immersive_block_problems({'decoder_bands': {'crossover_hz': 20.0},
                                                   'hrtf': {'covariance_constraint': 'yes'}})
        self.assertEqual(len(bad), 2)


if __name__ == '__main__':
    unittest.main()
