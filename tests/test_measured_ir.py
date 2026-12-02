"""Measured room impulse responses in the shared reverb (mix_engine/measured_ir.py) and the array-to-stereo conversion
(scripts/helpers/ir_convert.py). Fixtures are synthesised: an IR with a direct sound, early reflections and a decaying
noise tail on a noise floor, and a plane wave across a six-capsule open array."""
import os
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts', 'helpers'))
import presets                         # noqa: E402
from mix_engine import measured_ir    # noqa: E402
from mix_engine import dsp_utils      # noqa: E402
import ir_convert                      # noqa: E402

SR = 48000


def synth_ir(rt60=1.6, sr=SR, seconds=3.0, floor_db=-70.0, seed=1):
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    x = np.zeros((n, 2))
    on = int(0.010 * sr)
    x[on] = [1.0, 0.9]                                             # the direct sound
    tail = rng.standard_normal((n, 2)) * np.exp(-6.9078 * t / rt60)[:, None] * 0.05
    tail[:on + int(0.004 * sr)] = 0.0
    x += tail
    x += rng.standard_normal((n, 2)) * 10 ** (floor_db / 20.0)      # the measurement's noise floor
    return x.astype(np.float32)


class TestLoad(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='irproj_')
        os.makedirs(os.path.join(self.dir, 'presets', 'spaces', 'ir'))
        self.rel = 'ir/hall.wav'
        sf.write(os.path.join(self.dir, 'presets', 'spaces', self.rel), synth_ir(), SR, subtype='FLOAT')
        self._roots = list(presets.PROJECT_ROOTS)
        presets.PROJECT_ROOTS.append(os.path.join(self.dir, 'presets'))
        measured_ir.clear()

    def tearDown(self):
        presets.PROJECT_ROOTS[:] = self._roots

    def block(self, **kw):
        b = {'file': self.rel, 'source': 'synthetic test fixture', 'licence': 'CC0 1.0'}
        b.update(kw)
        return b

    def test_resolves_project_relative_path_and_returns_unit_energy_stereo(self):
        ir = measured_ir.load(self.block(), 44100)
        self.assertEqual(ir.shape[1], 2)
        self.assertEqual(ir.dtype, np.float32)
        e = float(np.mean((ir.astype(np.float64) ** 2).sum(axis=0)))
        self.assertAlmostEqual(e, 1.0, places=3)

    def test_direct_sound_is_removed(self):
        ir = measured_ir.load(self.block(direct_cut_ms=2.0), SR)
        first = int(np.argmax(np.abs(ir).max(axis=1) > 1e-6))
        self.assertLess(float(np.abs(ir[:int(0.002 * SR)]).max()), 1e-6)   # the dry signal is not doubled by the send
        self.assertGreater(float(np.abs(ir).max()), 0.0)
        raw = synth_ir()
        ratio_raw = np.abs(raw).max() / np.sqrt(np.mean(raw[:int(0.2 * SR)] ** 2))
        ratio_ir = np.abs(ir).max() / np.sqrt(np.mean(ir[:int(0.2 * SR)] ** 2))
        self.assertLess(ratio_ir, 0.25 * ratio_raw)                       # no single spike left on top of the room
        self.assertGreaterEqual(first, 0)

    def test_tail_stops_at_the_noise_floor(self):
        ir = measured_ir.load(self.block(), SR)
        # 3.0 s file; the tail starts 26 dB under full scale and the floor is at -70 dB, so it meets the floor
        # 44 dB down: 44 / 60 x 1.6 s = 1.17 s after the onset
        self.assertLess(len(ir) / SR, 1.6)
        self.assertGreater(len(ir) / SR, 0.9)
        self.assertLess(float(np.abs(ir[-64:]).max()), 1e-3)              # faded, not cut

    def test_keeps_the_measured_decay(self):
        ir = measured_ir.load(self.block(), SR)
        self.assertAlmostEqual(measured_ir.t30(ir.mean(axis=1), SR), 1.6, delta=0.2)

    def test_provenance_is_required(self):
        with self.assertRaises(ValueError):
            measured_ir.load({'file': self.rel, 'licence': 'CC0'}, SR)
        with self.assertRaises(ValueError):
            measured_ir.load({'file': self.rel, 'source': 'x'}, SR)
        with self.assertRaises(ValueError):
            measured_ir.load(self.block(cutoff=3), SR)                     # an unknown key is an error, not a default
        with self.assertRaises(FileNotFoundError):
            measured_ir.load(self.block(file='ir/missing.wav'), SR)

    def test_make_ir_uses_the_measured_file(self):
        room = {'room': {'rt60': 1.6, 'pre_delay_ms': 20, 'hf_decay': 0.6, 'early_level': 0.3, 'ir': self.block()}}
        got = dsp_utils.make_ir(room, 44100)
        want = measured_ir.load(self.block(), 44100)
        self.assertEqual(got.shape, want.shape)
        self.assertTrue(np.allclose(got, want))


class TestArrayToStereo(unittest.TestCase):
    """Six omni capsules 10 cm apart (front, back, right, left, top, bottom): W is their mean, Y the integrated
    left-right gradient, and the virtual cardioids W +/- Y point left and right."""

    def plane_wave(self, azimuth_deg, f=500.0, sr=SR, d=0.1, c=343.0):
        n = sr
        t = np.arange(n) / sr
        az = np.radians(azimuth_deg)
        pos = {'front': (d / 2, 0), 'back': (-d / 2, 0), 'right': (0, -d / 2), 'left': (0, d / 2), 'top': (0, 0), 'bottom': (0, 0)}
        u = np.array([np.cos(az), np.sin(az)])
        chans = []
        for name in ('front', 'back', 'right', 'left', 'top', 'bottom'):
            delay = -np.dot(pos[name], u) / c                          # a capsule nearer the source hears it earlier
            chans.append(np.sin(2 * np.pi * f * (t - delay)))
        return np.stack(chans, axis=1)

    def level(self, x):
        return 20 * np.log10(np.sqrt(np.mean(x[SR // 4:] ** 2)) + 1e-12)

    def test_left_source_is_louder_left(self):
        st = ir_convert.array_to_stereo(self.plane_wave(90), SR, spacing_m=0.1)
        self.assertGreater(self.level(st[:, 0]) - self.level(st[:, 1]), 10.0)

    def test_front_source_is_centred(self):
        st = ir_convert.array_to_stereo(self.plane_wave(0), SR, spacing_m=0.1)
        self.assertLess(abs(self.level(st[:, 0]) - self.level(st[:, 1])), 0.5)

    def test_right_source_is_louder_right(self):
        st = ir_convert.array_to_stereo(self.plane_wave(-90), SR, spacing_m=0.1)
        self.assertGreater(self.level(st[:, 1]) - self.level(st[:, 0]), 10.0)


if __name__ == '__main__':
    unittest.main()
