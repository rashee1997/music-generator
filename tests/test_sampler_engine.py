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

    def test_a_decrescendo_inside_a_soft_note_stays_inside_the_expression_range(self):
        # a soft held chord under a falling curve: the layer darkens and the level follows the expression range
        # (dyn_range_db, as CC11 on the sfizz path), it does not fall through the floor of the velocity curve
        dyn = lambda t: np.interp(np.asarray(t, dtype=float), [0.0, 1.2], [0.95, 0.25])
        y = se.render_events(self.patch, [ev(0.0, 1.3, v=40)], SR, dyn_level=dyn,
                             cfg={'dyn_xfade': True, 'dyn_depth': 0.6, 'dyn_range_db': 18.0, 'round_robin': False})
        a = 20 * np.log10(np.sqrt(np.mean(y[int(0.02 * SR):int(0.12 * SR)] ** 2)))
        b = 20 * np.log10(np.sqrt(np.mean(y[int(1.1 * SR):int(1.25 * SR)] ** 2)))
        self.assertLess(a - b, 18.0 * 0.7 + 3.0)                         # about the curve's 0.7 of the 18 dB range
        self.assertGreater(a - b, 6.0)                                   # but it does get softer

    def test_held_note_past_the_recording_keeps_sounding_without_clicks(self):
        fx = Fixture(sustain_s=0.8)
        patch = se.Patch(fx.path)
        y = se.render_events(patch, [ev(0.0, 3.0, v=40)], SR, cfg={'round_robin': False})
        seg = y[int(0.5 * SR):int(2.9 * SR), 0]
        env = np.array([np.sqrt(np.mean(seg[i:i + 2205] ** 2)) for i in range(0, len(seg) - 2205, 2205)])
        self.assertGreater(env.min(), 0.4 * env.max())                   # never drops out
        d = np.abs(np.diff(seg))
        self.assertLess(d.max(), 6.0 * np.percentile(d, 99.9))           # no seam step

    def test_recorded_release_is_not_played_inside_a_held_note(self):
        # a sustain recording that holds for 60 % of its length and then dies (its own release): a held note longer than the
        # steady part must keep sounding, looped inside the steady part, not fall into the recorded release
        d = tempfile.mkdtemp()
        x = tone(440, 2.0, 6, 0.4)
        n = len(x)
        x[int(0.6 * n):] *= np.exp(-np.arange(n - int(0.6 * n)) / (0.05 * SR))[:, None]
        sf.write(os.path.join(d, 'sus.wav'), x, SR, subtype='PCM_24')
        with open(os.path.join(d, 'S.sfz'), 'w') as fh:
            fh.write('<region> sample=sus.wav key=69 ampeg_release=0.2\n')
        y = se.render_events(se.Patch(os.path.join(d, 'S.sfz')), [ev(0.0, 2.5, v=100)], SR, cfg={'round_robin': False})
        seg = y[int(0.3 * SR):int(2.4 * SR), 0]
        env = np.array([np.sqrt(np.mean(seg[i:i + 2205] ** 2)) for i in range(0, len(seg) - 2205, 2205)])
        self.assertGreater(env.min(), 0.5 * env.max())

    def test_a_decaying_note_is_never_looped(self):
        d = tempfile.mkdtemp()
        sf.write(os.path.join(d, 'hit.wav'), tone(440, 1.0, 6, 0.5, decay=0.4), SR, subtype='PCM_24')
        with open(os.path.join(d, 'H.sfz'), 'w') as fh:
            fh.write('<region> sample=hit.wav key=69 ampeg_release=0.2\n')
        y = se.render_events(se.Patch(os.path.join(d, 'H.sfz')), [ev(0.0, 3.0, v=100)], SR, cfg={'round_robin': False})
        late = float(np.sqrt(np.mean(y[int(2.0 * SR):int(2.8 * SR)] ** 2)))
        early = float(np.sqrt(np.mean(y[int(0.05 * SR):int(0.3 * SR)] ** 2)))
        self.assertLess(late, 0.05 * early)                               # it decays as recorded, no pumping loop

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


class TestSplit(unittest.TestCase):
    def test_a_split_takes_the_notes_above_the_section(self):
        low, high = Fixture(), Fixture()
        p_low, p_high = se.Patch(low.path), se.Patch(high.path)
        # the "section" covers 57-71; a second patch, transposed up an octave in the file's eyes, covers 72-83
        for r in p_high.regions:
            r['lokey'], r['hikey'], r['pitch_keycenter'] = r['lokey'] + 12, r['hikey'] + 12, r['pitch_keycenter'] + 12
        notes = [ev(0.0, 0.5, p=69, v=40), ev(1.0, 0.5, p=81, v=40), ev(2.0, 0.5, p=100, v=40)]
        y, missing = se.render_split([(p_high, 72, 83), (p_low, 0, 127)], notes, SR, report=True,
                                     cfg={'round_robin': False})
        self.assertEqual(missing, [100])
        f_a = f0_of(y[int(0.05 * SR):int(0.45 * SR)], 400, 480)
        f_b = f0_of(y[int(1.05 * SR):int(1.45 * SR)], 820, 940)
        self.assertLess(abs(1200 * np.log2(f_a / 440.0)), 2.0)
        self.assertLess(abs(1200 * np.log2(f_b / 880.0)), 2.0)


class TestDurationSplit(unittest.TestCase):
    def test_a_long_note_takes_the_sustain_patch(self):
        fx = Fixture()
        sus, short = se.Patch(fx.path), se.Patch(fx.path)
        for r in short.regions:
            r['sample'] = os.path.join(fx.dir, 'Samples', 'Sus', 'pizz.wav')
        notes = [ev(0.0, 0.2, v=100), ev(1.0, 1.0, v=100)]
        y = se.render_split([(sus, 0, 127, 0.6), (short, 0, 127)], notes, SR, cfg={'round_robin': False})
        held = float(np.sqrt(np.mean(y[int(1.7 * SR):int(1.95 * SR)] ** 2)))
        self.assertGreater(held, 0.02)                                     # the 1 s note is bowed, not a dying pizzicato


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



def bow_fixture(sustain_s=2.0, rise_s=0.25, burst_s=0.05, noise=0.35):
    """A sustained 'bowed' recording: a bow-noise burst and a slow swell at the start, then a steady 440 Hz tone."""
    d = tempfile.mkdtemp(prefix='bow_')
    rng = np.random.default_rng(1)
    t = np.arange(int(sustain_s * SR)) / SR
    tone_ = 0.3 * sum(np.sin(2 * np.pi * 440 * h * t) / h for h in (1, 2, 3, 4))
    env = np.minimum(t / rise_s, 1.0) ** 2
    hf = rng.standard_normal(len(t)) * noise * (t < burst_s)
    y = (tone_ * env + hf).astype(np.float32)
    sf.write(os.path.join(d, 'bow.wav'), np.stack([y, y], 1), SR, subtype='PCM_24')
    with open(os.path.join(d, 'B.sfz'), 'w') as fh:
        fh.write('<region> sample=bow.wav lokey=40 hikey=100 pitch_keycenter=69 ampeg_release=0.3\n')
    return se.Patch(os.path.join(d, 'B.sfz'))


def hf_burst_db(y, t, sr=SR):
    from scipy.signal import butter, sosfilt
    m = sosfilt(butter(4, 3000, 'high', fs=sr, output='sos'), np.asarray(y, dtype=float).mean(axis=1))
    a = np.sqrt(np.mean(m[int(t * sr):int((t + 0.04) * sr)] ** 2)) + 1e-12
    b = np.sqrt(np.mean(m[int((t + 0.4) * sr):int((t + 0.6) * sr)] ** 2)) + 1e-12
    return 20 * np.log10(a / b)


def rms_db(y, a, b, sr=SR):
    seg = np.asarray(y, dtype=float)[int(a * sr):int(b * sr)]          # past the end of a render is silence
    return 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12) if len(seg) else -120.0


class TestPedal(unittest.TestCase):
    def test_pedal_release_is_the_next_lift_when_the_pedal_is_down(self):
        ped = [(0.0, 127), (2.0, 0), (2.1, 127), (4.0, 0)]
        self.assertEqual(se.pedal_release(1.0, ped), 2.0)             # ends under the pedal: held to the lift
        self.assertEqual(se.pedal_release(2.05, ped), 2.05)           # ends in the lift gap: lets go at once
        self.assertEqual(se.pedal_release(3.0, ped), 4.0)
        self.assertEqual(se.pedal_release(1.0, []), 1.0)
        self.assertEqual(se.pedal_release(5.0, ped), 5.0)             # after the last lift

    def test_a_short_note_rings_while_the_pedal_is_down(self):
        patch = bow_fixture()
        notes = [ev(0.0, 0.2, v=100)]
        dry = se.render_events(patch, notes, SR, cfg={'round_robin': False})
        ped = se.render_events(patch, notes, SR, cfg={'round_robin': False}, pedal=[(0.0, 127), (1.5, 0)])
        self.assertLess(rms_db(dry, 0.8, 1.0), -50.0)                 # released at 0.2 s, gone by 0.8 s
        self.assertGreater(rms_db(ped, 0.8, 1.0), rms_db(ped, 0.1, 0.18) - 6.0)    # still sounding at 1 s
        self.assertLess(rms_db(ped, 2.2, 2.4), -40.0)                 # and let go after the lift at 1.5 s

    def test_no_pedal_is_bit_identical(self):
        patch = bow_fixture()
        notes = [ev(0.0, 0.5, v=90), ev(0.6, 0.5, p=71, v=70)]
        a = se.render_events(patch, notes, SR, cfg={'round_robin': False})
        b = se.render_events(patch, notes, SR, cfg={'round_robin': False}, pedal=None)
        self.assertTrue(np.array_equal(a, b))


class TestBend(unittest.TestCase):
    """A note written with `gl` (cents) and `gs` (seconds) slides into its pitch, as on the General MIDI path."""
    off = {'round_robin': False, 'vel_xfade': 0}

    def test_no_bend_is_bit_identical(self):
        patch = bow_fixture()
        a = se.render_events(patch, [ev(0.0, 1.0)], SR, cfg=self.off)
        b = se.render_events(patch, [ev(0.0, 1.0, gl=0.0)], SR, cfg=self.off)
        self.assertTrue(np.array_equal(a, b))
        self.assertIsNone(se.bend_ratio(0.0, 0.1, SR, 100))

    def test_ratio_starts_off_pitch_and_settles(self):
        r = se.bend_ratio(-200.0, 0.14, SR, int(0.5 * SR))
        self.assertAlmostEqual(float(r[0]), 2 ** (-200 / 1200), places=6)
        self.assertTrue(np.allclose(r[int(0.14 * SR) + 1:], 1.0))
        self.assertTrue(np.all(np.diff(r) >= -1e-12))                        # rises monotonically to the note's pitch

    def test_a_bent_note_starts_flat_and_ends_on_its_pitch(self):
        patch = bow_fixture()
        y = se.render_events(patch, [ev(0.0, 1.2, p=69, gl=-200.0, gs=0.3)], SR, cfg=self.off)
        early = f0_of(y[int(0.01 * SR):int(0.06 * SR)], 360, 470)
        late = f0_of(y[int(0.8 * SR):int(1.1 * SR)], 420, 460)
        self.assertLess(early, 440.0 * 2 ** (-100 / 1200))                   # well under the written pitch at the start
        self.assertLess(abs(1200 * np.log2(late / 440.0)), 2.0)              # and on it once the glide is over

    def test_the_default_length_and_the_range_come_from_data(self):
        cfg = se.bend_config()
        r = se.bend_ratio(100.0, None, SR, SR)
        self.assertTrue(np.allclose(r[int(cfg['glide_s'] * SR) + 1:], 1.0))
        big = se.bend_ratio(5000.0, 0.1, SR, 10)
        self.assertAlmostEqual(float(big[0]), 2 ** (cfg['max_cents'] / 1200), places=6)


class TestLegato(unittest.TestCase):
    cfg = {'round_robin': False, 'vel_xfade': 0, 'legato': True}
    off = {'round_robin': False, 'vel_xfade': 0}

    def pair(self, p2=71, gap=0.0, dur=1.0, **kw):
        return [ev(0.0, dur, p=69, v=90), ev(dur + gap, dur, p=p2, v=90)]

    def test_off_by_default_and_bit_identical(self):
        patch = bow_fixture()
        a = se.render_events(patch, self.pair(), SR, cfg=self.off)
        b = se.render_events(patch, self.pair(), SR, cfg=dict(self.off, legato=False))
        self.assertTrue(np.array_equal(a, b))
        c = se.render_events(patch, self.pair(), SR, cfg=self.cfg)
        self.assertFalse(np.array_equal(a, c))

    def test_a_joined_note_has_no_bow_attack(self):
        patch = bow_fixture()
        plain = se.render_events(patch, self.pair(), SR, cfg=self.off)
        leg = se.render_events(patch, self.pair(), SR, cfg=self.cfg)
        self.assertGreater(hf_burst_db(plain, 1.0), 8.0)              # each note restarts with its recorded bow noise
        self.assertLess(hf_burst_db(leg, 1.0), 3.0)                   # a joined note starts where the recording has settled

    def test_the_level_is_continuous_across_the_join(self):
        patch = bow_fixture()
        leg = se.render_events(patch, self.pair(), SR, cfg=self.cfg)
        held = rms_db(leg, 0.7, 0.9)
        for a in np.arange(0.9, 1.3, 0.02):
            self.assertGreater(rms_db(leg, a, a + 0.02), held - 3.0, a)       # no dip anywhere through the join
            self.assertLess(rms_db(leg, a, a + 0.02), held + 3.0, a)          # and no bump

    def test_a_gap_is_filled(self):
        patch = bow_fixture()
        notes = self.pair(gap=0.08)
        plain = se.render_events(patch, notes, SR, cfg=self.off)
        leg = se.render_events(patch, notes, SR, cfg=self.cfg)
        self.assertLess(rms_db(plain, 1.02, 1.07), rms_db(plain, 0.7, 0.9) - 6.0)       # the gap dips even with a 0.3 s release
        self.assertGreater(rms_db(leg, 1.02, 1.07), rms_db(leg, 0.7, 0.9) - 3.0)

    def test_a_repeated_pitch_stays_level(self):
        patch = bow_fixture()
        leg = se.render_events(patch, self.pair(p2=69), SR, cfg=self.cfg)
        held = rms_db(leg, 0.7, 0.9)
        self.assertGreater(rms_db(leg, 1.0, 1.05), held - 3.0)
        self.assertLess(rms_db(leg, 1.0, 1.05), held + 3.0)

    def test_a_phrase_start_keeps_its_attack(self):
        patch = bow_fixture()
        notes = self.pair(gap=0.6)                                     # a rest between the notes: a new bow
        leg = se.render_events(patch, notes, SR, cfg=self.cfg)
        self.assertGreater(hf_burst_db(leg, 1.6), 8.0)

    def test_chord_changes_join_voice_by_voice(self):
        items = [dict(t=0.0, end=2.0, dur=2.0, p=60), dict(t=0.0, end=2.0, dur=2.0, p=64), dict(t=0.0, end=2.0, dur=2.0, p=67),
                 dict(t=2.0, end=4.0, dur=2.0, p=62), dict(t=2.0, end=4.0, dur=2.0, p=65), dict(t=2.0, end=4.0, dur=2.0, p=69)]
        joins = se.find_joins(items, se.legato_config(True))
        self.assertEqual({items[i]['p']: items[j]['p'] for i, j in joins.items()}, {62: 60, 65: 64, 69: 67})

    def test_leaps_short_notes_and_staccato_do_not_join(self):
        lg = se.legato_config(True)
        a = dict(t=0.0, end=1.0, dur=1.0, p=60)
        self.assertEqual(se.find_joins([a, dict(t=1.0, end=2.0, dur=1.0, p=60 + 14)], lg), {})            # a leap: a new bow
        self.assertEqual(se.find_joins([a, dict(t=1.0, end=1.1, dur=0.1, p=62)], lg), {})                 # too short to slur
        self.assertEqual(se.find_joins([a, dict(t=1.0, end=2.0, dur=1.0, p=62, art='staccato')], lg), {})
        self.assertEqual(se.find_joins([a, dict(t=1.6, end=2.6, dur=1.0, p=62)], lg), {})                 # a rest between
        self.assertEqual(list(se.find_joins([a, dict(t=1.0, end=2.0, dur=1.0, p=62)], lg).items()), [(1, 0)])

    def test_glide_ratio_slides_from_the_previous_pitch(self):
        r = se.glide_ratio(0.07, 2.0, SR, 4000)
        self.assertAlmostEqual(float(r[0]), 2 ** (2 / 12), places=4)           # starts on the previous note's pitch
        self.assertAlmostEqual(float(r[-1]), 1.0, places=6)                     # ends on its own
        self.assertTrue(np.all(np.diff(r) <= 1e-9))                             # monotonic, no wobble
        self.assertTrue(np.allclose(r[int(0.07 * SR) + 1:], 1.0))               # and stays there

    def test_the_pitch_settles_on_the_written_note(self):
        patch = bow_fixture()
        y = se.render_events(patch, self.pair(), SR, cfg=self.cfg)
        f = f0_of(y[int(1.4 * SR):int(1.9 * SR)], 470, 520)
        self.assertLess(abs(1200 * np.log2(f / (440 * 2 ** (2 / 12)))), 1.5)

    def test_unknown_legato_keys_are_an_error(self):
        with self.assertRaises(ValueError):
            se.legato_config({'crossfade': 0.1})
        self.assertEqual(se.legato_config({'crossfade_s': 0.05})['crossfade_s'], 0.05)
        self.assertIsNone(se.legato_config(False))


class TestRetrigger(unittest.TestCase):
    """A key struck again while it is still down is a new strike, not a second voice stacked on the first (GM replaces the
    voice, and the sfizz path guards the same case): three copies of one pitch, out of phase, beat and add 10 dB."""
    cfg = {'round_robin': False, 'vel_xfade': 0}

    def test_a_struck_again_pitch_does_not_stack(self):
        patch = bow_fixture()
        alone = se.render_events(patch, [ev(1.0, 1.0, v=90)], SR, cfg=self.cfg)
        stacked = se.render_events(patch, [ev(0.0, 3.0, v=90), ev(0.5, 2.5, v=90), ev(1.0, 1.0, v=90)], SR, cfg=self.cfg)
        self.assertLess(abs(rms_db(stacked, 1.4, 1.9) - rms_db(alone, 1.4, 1.9)), 1.5)      # the same level as the last strike alone
        off = se.render_events(patch, [ev(0.0, 3.0, v=90), ev(0.5, 2.5, v=90), ev(1.0, 1.0, v=90)], SR,
                               cfg=dict(self.cfg, retrigger_release_s=0))
        self.assertGreater(rms_db(off, 1.4, 1.9), rms_db(alone, 1.4, 1.9) + 4.0)             # switched off, they pile up

    def test_the_earlier_strike_lets_go_quickly(self):
        patch = bow_fixture()
        a = se.render_events(patch, [ev(0.0, 3.0, v=90)], SR, cfg=self.cfg)
        b = se.render_events(patch, [ev(0.0, 3.0, v=90), ev(1.0, 0.5, v=1)], SR, cfg=self.cfg)      # an almost silent re-strike at 1.0 s
        self.assertGreater(rms_db(a, 1.3, 1.5), -40.0)
        self.assertLess(rms_db(b, 1.2, 1.5), rms_db(a, 1.3, 1.5) - 20.0)                      # the first note was cut at 1.0 s

    def test_a_different_pitch_is_not_cut(self):
        patch = bow_fixture()
        a = se.render_events(patch, [ev(0.0, 3.0, v=90)], SR, cfg=self.cfg)
        b = se.render_events(patch, [ev(0.0, 3.0, v=90), ev(1.0, 0.5, p=76, v=1)], SR, cfg=self.cfg)
        self.assertLess(abs(rms_db(a, 1.3, 1.5) - rms_db(b, 1.3, 1.5)), 1.0)

    def test_the_pedal_does_not_carry_a_note_through_its_own_re_strike(self):
        patch = bow_fixture()
        notes = [ev(0.0, 0.3, v=90), ev(1.0, 0.3, v=1)]
        b = se.render_events(patch, notes, SR, cfg=self.cfg, pedal=[(0.0, 127), (3.0, 0)])
        self.assertLess(rms_db(b, 1.2, 1.5), rms_db(b, 0.1, 0.25) - 20.0)

    def test_notes_that_overlap_a_long_way_are_a_chord_not_a_join(self):
        lg = se.legato_config(True)
        long_ = dict(t=0.0, end=6.0, dur=6.0, p=57)
        nxt = dict(t=1.0, end=7.0, dur=6.0, p=62)
        self.assertEqual(se.find_joins([long_, nxt], lg), {})                                  # held together: chord tones
        near = dict(t=5.9, end=8.0, dur=2.1, p=59)
        self.assertEqual(se.find_joins([long_, near], lg), {1: 0})                             # a hand-over within max_overlap_s


if __name__ == '__main__':
    unittest.main()
