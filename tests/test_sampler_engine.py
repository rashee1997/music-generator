"""The native CPU SFZ sampler (scripts/sampler_engine): parsing, layer choice, velocity and expression crossfades, round
robin, keyswitches, pitch, held notes past the end of a recording, and the release. Every fixture is synthesised in a
temporary folder, so nothing here needs a downloaded library."""
import os
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import sampler_engine as se        # noqa: E402
from sampler_engine import sfz as sfzp   # noqa: E402

SR = 44100


def centroid(x, sr=SR):
    x = np.asarray(x, dtype=float)
    if x.ndim == 2:
        x = x.mean(axis=1)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    return float((spec * f).sum() / (spec.sum() + 1e-12))


def f0_of(x, lo, hi, sr=SR):
    x = np.asarray(x, dtype=float)
    if x.ndim == 2:
        x = x.mean(axis=1)
    n = 1 << 19
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), n=n))
    f = np.fft.rfftfreq(n, 1.0 / sr)
    m = (f > lo) & (f < hi)
    i = int(np.where(m)[0][np.argmax(spec[m])])
    a, b, c = np.log(spec[i - 1:i + 2] + 1e-30)
    return float(f[i] + 0.5 * (a - c) / (a - 2 * b + c) * (f[1] - f[0]))


def tone(hz, sec, harmonics, level=0.3, sr=SR, decay=None):
    t = np.arange(int(sec * sr)) / sr
    y = sum(np.sin(2 * np.pi * hz * h * t) / h for h in range(1, harmonics + 1))
    y = y / np.abs(y).max() * level
    if decay:
        y = y * np.exp(-t / decay)
    return np.stack([y, y * 0.98], axis=1).astype(np.float32)


class Fixture:
    """A library folder with two velocity layers (soft = 2 harmonics, loud = 20), two round robins on the loud layer
    and a keyswitched pizzicato group, all rooted on A4 (440 Hz)."""

    def __init__(self, sustain_s=1.5):
        self.dir = tempfile.mkdtemp(prefix='sfz_fixture_')
        os.makedirs(os.path.join(self.dir, 'Samples', 'Sus'))
        w = lambda name, x: sf.write(os.path.join(self.dir, 'Samples', 'Sus', name), x, SR, subtype='PCM_24')
        w('soft.wav', tone(440, sustain_s, 2, 0.2))
        w('loud_rr1.wav', tone(440, sustain_s, 20, 0.6))
        w('loud_rr2.wav', tone(440, sustain_s, 20, 0.6) * np.float32(0.9))
        w('pizz.wav', tone(440, 0.4, 8, 0.5, decay=0.08))
        self.path = os.path.join(self.dir, 'Test.sfz')
        with open(self.path, 'w') as fh:
            fh.write(
                '// a comment line\r\n<control>\ndefault_path=Samples\\Sus\\\n'
                '<global>\nampeg_attack=0.002\nampeg_release=0.3 /* block comment */\n'
                '<group> sw_lokey=24 sw_hikey=25 sw_last=24 sw_default=24\n'
                '<region> sample=soft.wav lokey=a3 hikey=b4 pitch_keycenter=69 lovel=0 hivel=63 volume=6\n'
                '<group> sw_lokey=24 sw_hikey=25 sw_last=24 sw_default=24 seq_length=2 seq_position=1\n'
                '<region> sample=loud_rr1.wav lokey=57 hikey=71 pitch_keycenter=69 lovel=64 hivel=127\n'
                '<group> sw_lokey=24 sw_hikey=25 sw_last=24 sw_default=24 seq_length=2 seq_position=2\n'
                '<region> sample=loud_rr2.wav lokey=57 hikey=71 pitch_keycenter=69 lovel=64 hivel=127\n'
                '<group> sw_lokey=24 sw_hikey=25 sw_last=25 ampeg_release=0.05\n'
                '<region> sample=pizz.wav lokey=57 hikey=71 pitch_keycenter=69 lovel=0 hivel=127\n')


def ev(t, dur, p=69, v=100, **kw):
    return dict(t=t, dur=dur, p=p, v=v, **kw)


class TestParse(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def test_inheritance_paths_and_note_names(self):
        regions = sfzp.parse(self.fx.path)
        self.assertEqual(len(regions), 4)
        soft = regions[0]
        self.assertEqual((soft['lokey'], soft['hikey']), (57, 71))           # a3 = 57, b4 = 71
        self.assertAlmostEqual(soft['ampeg_release'], 0.3)                    # inherited from <global>
        self.assertAlmostEqual(soft['volume'], 6.0)
        self.assertTrue(os.path.exists(soft['sample']))                       # default_path with backslashes resolved
        self.assertEqual(regions[1]['seq_position'], 1)
        self.assertEqual(regions[3]['sw_last'], 25)
        self.assertAlmostEqual(regions[3]['ampeg_release'], 0.05)             # the group overrides the global

    def test_unknown_opcode_is_reported_not_silently_used(self):
        path = os.path.join(self.fx.dir, 'Odd.sfz')
        with open(path, 'w') as fh:
            fh.write('<region> sample=Samples/Sus/soft.wav key=69 fil_type=lpf_2p cutoff=500\n')
        regions = sfzp.parse(path)
        self.assertEqual((regions[0]['lokey'], regions[0]['hikey'], regions[0]['pitch_keycenter']), (69, 69, 69))
        self.assertIn('cutoff', sfzp.ignored_opcodes(path))

    def test_missing_sample_raises(self):
        path = os.path.join(self.fx.dir, 'Bad.sfz')
        with open(path, 'w') as fh:
            fh.write('<region> sample=nope.wav key=60\n')
        with self.assertRaises(FileNotFoundError):
            se.Patch(path)


class TestPlay(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()
        self.patch = se.Patch(self.fx.path)

    def test_velocity_crossfade_is_monotonic_and_has_no_jump(self):
        cents = []
        for v in range(30, 110, 4):
            y = se.render_events(self.patch, [ev(0.0, 0.6, v=v)], SR, cfg={'vel_xfade': 24, 'round_robin': False})
            cents.append(centroid(y[int(0.1 * SR):int(0.5 * SR)]))
        cents = np.array(cents)
        self.assertTrue(np.all(np.diff(cents) >= -1.0), cents)            # brighter as velocity rises (a real layer)
        self.assertGreater(cents[-1], 2.0 * cents[0])                     # the loud layer really is another recording
        self.assertLess(np.max(np.diff(cents)), 0.5 * (cents[-1] - cents[0]))   # crossfaded: no single step carries the change

    def test_hard_switch_when_crossfade_is_off(self):
        lo = se.render_events(self.patch, [ev(0.0, 0.5, v=62)], SR, cfg={'vel_xfade': 0, 'round_robin': False})
        hi = se.render_events(self.patch, [ev(0.0, 0.5, v=65)], SR, cfg={'vel_xfade': 0, 'round_robin': False})
        self.assertGreater(centroid(hi[2000:20000]), 2.0 * centroid(lo[2000:20000]))

    def test_pitch_follows_key_within_one_cent(self):
        y = se.render_events(self.patch, [ev(0.0, 1.0, p=71, v=40)], SR)
        f = f0_of(y[int(0.1 * SR):int(0.9 * SR)], 440, 560)
        want = 440.0 * 2 ** (2 / 12)
        self.assertLess(abs(1200 * np.log2(f / want)), 1.0)

    def test_round_robin_alternates_takes(self):
        notes = [ev(i * 1.0, 0.3, v=110) for i in range(4)]        # 1 s apart: no release tail under the next take
        y = se.render_events(self.patch, notes, SR, cfg={'vel_xfade': 0})
        peaks = [float(np.abs(y[int(i * SR) + 2000:int(i * SR) + 8000]).max()) for i in range(4)]
        self.assertNotAlmostEqual(peaks[0], peaks[1], places=3)          # take 1 then take 2
        self.assertAlmostEqual(peaks[0], peaks[2], places=3)             # then take 1 again
        y2 = se.render_events(self.patch, notes, SR, cfg={'vel_xfade': 0})
        self.assertTrue(np.array_equal(y, y2))                           # deterministic

    def test_keyswitch_by_articulation(self):
        cfg = {'keyswitches': {'pizz': 25}, 'round_robin': False}
        arco = se.render_events(self.patch, [ev(0.0, 0.6, v=100)], SR, cfg=cfg)
        pizz = se.render_events(self.patch, [ev(0.0, 0.6, v=100, art='pizz')], SR, cfg=cfg)
        e_arco = float(np.sqrt(np.mean(arco[int(0.4 * SR):int(0.55 * SR)] ** 2)))
        e_pizz = float(np.sqrt(np.mean(pizz[int(0.4 * SR):int(0.55 * SR)] ** 2)))
        self.assertLess(e_pizz, 0.1 * e_arco)                            # the plucked sample has died away; the bowed one has not

    def test_expression_curve_moves_the_layer_inside_a_held_note(self):
        dyn = lambda t: np.clip(np.asarray(t, dtype=float) / 1.2, 0.0, 1.0)   # a crescendo across the note
        y = se.render_events(self.patch, [ev(0.0, 1.3, v=40)], SR,
                             cfg={'vel_xfade': 24, 'dyn_xfade': True, 'dyn_depth': 1.0, 'round_robin': False}, dyn_level=dyn)
        early = centroid(y[int(0.02 * SR):int(0.10 * SR)])        # position still under 50: the soft layer
        late = centroid(y[int(1.0 * SR):int(1.2 * SR)])
        self.assertGreater(late, 1.8 * early)                            # timbre swells, not only level
        rms_early = float(np.sqrt(np.mean(y[int(0.02 * SR):int(0.10 * SR)] ** 2)))
        rms_late = float(np.sqrt(np.mean(y[int(1.0 * SR):int(1.2 * SR)] ** 2)))
        self.assertGreater(rms_late, rms_early)

    def test_held_note_past_the_recording_keeps_sounding_without_clicks(self):
        fx = Fixture(sustain_s=0.8)
        patch = se.Patch(fx.path)
        y = se.render_events(patch, [ev(0.0, 3.0, v=40)], SR, cfg={'round_robin': False})
        seg = y[int(0.5 * SR):int(2.9 * SR), 0]
        env = np.array([np.sqrt(np.mean(seg[i:i + 2205] ** 2)) for i in range(0, len(seg) - 2205, 2205)])
        self.assertGreater(env.min(), 0.4 * env.max())                   # never drops out
        d = np.abs(np.diff(seg))
        self.assertLess(d.max(), 6.0 * np.percentile(d, 99.9))           # no seam step

    def test_release_rings_then_stops(self):
        y = se.render_events(self.patch, [ev(0.0, 0.5, v=40)], SR, cfg={'round_robin': False})
        tail = y[int(0.52 * SR):int(0.62 * SR)]
        late = y[int(0.5 * SR + 0.3 * SR * 1.5):]
        self.assertGreater(float(np.abs(tail).max()), 1e-3)              # the release rings past the note-off
        self.assertLess(float(np.abs(late).max()) if len(late) else 0.0, 2e-3)   # and has faded by ~1.5 release times

    def test_cents_offset_bends_the_note(self):
        y = se.render_events(self.patch, [ev(0.0, 1.0, v=40, c=50)], SR)
        f = f0_of(y[int(0.1 * SR):int(0.9 * SR)], 430, 470)
        self.assertLess(abs(1200 * np.log2(f / (440 * 2 ** (50 / 1200)))), 1.5)

    def test_no_region_for_a_key_is_reported(self):
        y, missing = se.render_events(self.patch, [ev(0.0, 0.3, p=30)], SR, report=True)
        self.assertEqual(missing, [30])
        self.assertLess(float(np.abs(y).max()), 1e-9)


class TestSfzRenderEngine(unittest.TestCase):
    """sfz_render chooses the native engine when sfizz is absent (or when asked) instead of failing."""

    def test_engine_choice(self):
        import sfz_render
        self.assertEqual(sfz_render.engine_for({'engine': 'native'}, sfizz_path=None), 'native')
        self.assertEqual(sfz_render.engine_for({}, sfizz_path=None), 'native')
        self.assertEqual(sfz_render.engine_for({}, sfizz_path='/bin/sfizz_render'), 'sfizz')
        self.assertEqual(sfz_render.engine_for({'engine': 'native'}, sfizz_path='/bin/sfizz_render'), 'native')
        with self.assertRaises(sfz_render.SfzUnavailable):
            sfz_render.engine_for({'engine': 'sfizz'}, sfizz_path=None)
        with self.assertRaises(ValueError):
            sfz_render.engine_for({'engine': 'fluid'}, sfizz_path=None)


if __name__ == '__main__':
    unittest.main()
