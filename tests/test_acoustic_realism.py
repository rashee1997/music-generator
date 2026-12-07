"""Acoustic realism upgrades (renderer natural-12): the zero-copy Voice render, per-note strike response (pitch droop and
CC74), the waveguide string course and the santoor preset, the expressive humanizer defaults, the sympathetic bed that
switches itself on, and the speaker-safe stereo room."""
import os
import sys
import unittest

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import jit_compat            # noqa: E402
import sound_model           # noqa: E402
import strike_response       # noqa: E402
import humanize as hz        # noqa: E402
import render_natural as rn  # noqa: E402

SR = 44100


def hz_of(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def peak_hz(y, lo, hi, sr=SR):
    n = 1 << 18
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y)), n=n))
    f = np.fft.rfftfreq(n, 1.0 / sr)
    i = int(np.where((f > lo) & (f < hi))[0][np.argmax(spec[(f > lo) & (f < hi)])])
    a, b, c = np.log(spec[i - 1:i + 2] + 1e-30)
    return float(f[i] + 0.5 * (a - c) / (a - 2 * b + c) * (f[1] - f[0]))


def course(**over):
    rs = {k: (v[0] if isinstance(v, tuple) else v) for k, v in sound_model.RESONATOR['waveguide'].items()}
    rs.update(kind='waveguide', f1=330.0)
    rs.update(over)
    return rs


def pluck(n=SR * 2):
    x = np.zeros(n)
    t = np.arange(100) / SR
    x[:100] = np.sin(np.pi * t / t[-1])
    return x


class JitCompat(unittest.TestCase):
    def test_the_compiled_and_the_python_kernel_agree(self):
        x = pluck(SR)
        comp, lg = sound_model._loop_budget(330.0, SR, -0.16, 0.3, 2.0)
        args = (x, 330.0, float(SR), comp, -0.16, 0.3, lg, 7.5, 0.045, len(x))
        fast = sound_model._waveguide_string_jit(*args)
        slow = getattr(sound_model._waveguide_string_jit, 'py_func', sound_model._waveguide_string_jit)(*args)
        self.assertTrue(np.allclose(fast, slow, rtol=1e-5, atol=1e-7))

    def test_without_numba_the_decorator_is_the_identity(self):
        import importlib
        old = os.environ.get('MUSICGEN_NO_JIT')
        os.environ['MUSICGEN_NO_JIT'] = '1'
        try:
            mod = importlib.reload(jit_compat)
            self.assertFalse(mod.HAVE_NUMBA)

            @mod.njit(fastmath=True)
            def f(a):
                return a + 1

            @mod.njit
            def g(a):
                return a + 2
            self.assertEqual((f(1), g(1)), (2, 3))
        finally:
            if old is None:
                os.environ.pop('MUSICGEN_NO_JIT', None)
            else:
                os.environ['MUSICGEN_NO_JIT'] = old
            importlib.reload(jit_compat)


class Waveguide(unittest.TestCase):
    def test_pitch_is_within_a_few_cents_across_the_range(self):
        for m in (48, 60, 72, 84):
            f0 = hz_of(m)
            y = sound_model.waveguide_course(pluck(SR * 2), course(f1=f0, strings=1, pitch_droop_cents=0.0), SR,
                                             np.random.default_rng(1), vel_norm=0.6)
            f = peak_hz(y[int(0.1 * SR):int(1.5 * SR)], f0 * 0.9, f0 * 1.1)
            self.assertLess(abs(1200 * np.log2(f / f0)), 4.0, f'note {m}: {f:.2f} Hz against {f0:.2f} Hz')

    def test_a_course_beats_where_one_string_does_not(self):
        f0 = 330.0
        sos = butter(4, [f0 * 0.97, f0 * 1.03], btype='band', fs=SR, output='sos')

        def depth(strings):
            y = sound_model.waveguide_course(pluck(), course(strings=strings, detune_cents=4.0, detune_drift_cents=0.0,
                                                             pitch_droop_cents=0.0), SR, np.random.default_rng(2), vel_norm=0.6)
            env = np.abs(hilbert(sosfiltfilt(sos, y)))[int(0.15 * SR):int(0.9 * SR)]
            return float(env.std() / env.mean())
        self.assertGreater(depth(3), depth(1) * 1.5)

    def test_a_hard_strike_starts_sharp_and_a_soft_one_does_not(self):
        f0 = 330.0

        def early(vel, droop):
            y = sound_model.waveguide_course(pluck(), course(strings=1, pitch_droop_cents=droop), SR,
                                             np.random.default_rng(3), vel_norm=vel)
            return peak_hz(y[int(0.01 * SR):int(0.06 * SR)], f0 * 0.9, f0 * 1.1), peak_hz(y[int(0.5 * SR):int(1.2 * SR)], f0 * 0.9, f0 * 1.1)
        hard_early, hard_late = early(1.0, 30.0)
        self.assertGreater(1200 * np.log2(hard_early / hard_late), 4.0)
        soft_early, soft_late = early(0.4, 30.0)           # below droop_vel_floor: no droop at all
        self.assertLess(abs(1200 * np.log2(soft_early / soft_late)), 2.5)

    def test_a_harder_strike_is_brighter(self):
        def high_share(v):
            y = sound_model.waveguide_course(pluck(), course(strings=1, pitch_droop_cents=0.0), SR, np.random.default_rng(4), vel_norm=v)
            sp = np.abs(np.fft.rfft(y[:SR // 2] * np.hanning(SR // 2))) ** 2          # windowed: an edge would leak the fundamental upward
            f = np.fft.rfftfreq(SR // 2, 1.0 / SR)
            return float(sp[f > 1000.0].sum() / sp.sum())
        self.assertGreater(high_share(1.0), 5.0 * high_share(0.2))

    def test_the_strike_position_notches_its_partials(self):
        f0 = 300.0
        y = sound_model.waveguide_course(pluck(), course(f1=f0, strings=1, pitch_droop_cents=0.0, stiffness=0.0,
                                                          strike_ratio=0.125, strike_jitter=0.0), SR, np.random.default_rng(5), vel_norm=0.6)
        y = y[int(0.05 * SR):int(1.0 * SR)]

        spec = np.abs(np.fft.rfft(y * np.hanning(len(y)), n=1 << 17))
        df = SR / float(1 << 17)

        def level(k):
            return float(spec[int(k * f0 / df) - 40:int(k * f0 / df) + 40].max())
        self.assertLess(level(8), 0.2 * level(7))        # beta = 1/8: the eighth partial has a node under the mallet


class SantoorPreset(unittest.TestCase):
    def test_the_preset_validates_and_renders(self):
        import json
        from instrument_engine import schema, render
        p = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'references', 'data', 'presets', 'instruments', 'santoor.json')))
        self.assertEqual(schema.problems(p), [])
        y = render.render_note('santoor', 62, dur=1.0, vel=100, seed=1)
        self.assertEqual(y.ndim, 2)
        self.assertGreater(float(np.abs(y).max()), 1e-3)
        mono = y.mean(axis=1)[int(0.1 * SR):int(1.0 * SR)]
        self.assertLess(abs(1200 * np.log2(peak_hz(mono, hz_of(62) * 0.9, hz_of(62) * 1.1) / hz_of(62))), 5.0)

    def test_the_schema_refuses_a_bad_waveguide(self):
        from instrument_engine import schema
        import json
        p = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'references', 'data', 'presets', 'instruments', 'santoor.json')))
        for key, bad in (('strings', 9), ('stiffness', 0.4), ('detune_cents', -1.0), ('nonsense', 1)):
            q = json.loads(json.dumps(p))
            q['voices'][1]['resonators'][0][key] = bad
            self.assertTrue(schema.problems(q), key)
        q = json.loads(json.dumps(p))
        q['range'] = [48, 120]
        self.assertTrue(any('waveguide' in s for s in schema.problems(q)))


class VoiceRender(unittest.TestCase):
    class Synth:
        """A player that makes a different, deterministic block each time it is asked, so any copy or reorder shows."""

        def __init__(self):
            self.log, self.k = [], 0

        def generate(self, n):
            self.k += 1
            return (np.random.default_rng(self.k).standard_normal((n, 2)).astype(np.float32)).tobytes()

        def noteon(self, *a):
            self.log.append(('on',) + a)

        noteoff = control_change = pitchbend = program_select = noteon

    def _voice(self, os_=1):
        v = rn.Voice.__new__(rn.Voice)
        v.synth, v.sfid, v.sr, v.os, v.events, v.prog = self.Synth(), 0, SR, os_, [], {}
        return v

    def _reference(self, voice, tail):
        """The pre-allocation algorithm: a list of copied blocks joined at the end."""
        s, chunks, pos = voice.synth, [], 0
        for smp, _, kind, ch, a, b in sorted(voice.events, key=lambda e: (e[0], e[1])):
            if smp > pos:
                chunks.append(np.frombuffer(bytes(s.generate(smp - pos)), dtype=np.float32).reshape(-1, 2).copy())
                pos = smp
        chunks.append(np.frombuffer(bytes(s.generate(int(tail * voice.sr * voice.os))), dtype=np.float32).reshape(-1, 2).copy())
        return np.concatenate(chunks)

    def test_the_preallocated_buffer_is_the_same_samples(self):
        for os_ in (1, 2):
            a, b = self._voice(os_), self._voice(os_)
            for v in (a, b):
                v.add(0.0, 'on', 0, 60, 90)
                v.add(0.5, 'off', 0, 60)
                v.add(0.75, 'on', 0, 64, 70)
            got = a._render(tail=0.3)
            want = self._reference(b, 0.3)
            if os_ > 1:
                from scipy.signal import resample_poly
                want = resample_poly(want, 1, os_, axis=0).astype(np.float32)
            self.assertEqual(got.shape[0], want.shape[0] + 1)       # the buffer holds one extra, silent, sample
            if os_ == 1:
                self.assertEqual(float(np.abs(got[-1]).max()), 0.0)
            got = got[:len(want)]
            self.assertEqual(got.dtype, np.float32)
            self.assertTrue(np.array_equal(got, want))

    def test_no_events_is_a_silent_tail(self):
        v = self._voice()
        out = v._render(tail=0.1)
        self.assertEqual(out.shape[1], 2)
        self.assertEqual(len(out), int(0.1 * SR) + 1)


class StrikeResponse(unittest.TestCase):
    class Fake:
        made = []

        def __init__(self, sfpath, sr=SR, oversample=1):
            self.events, self.prog = [], {}
            StrikeResponse.Fake.made.append(self)

        def program(self, ch, bank, preset, drums=False):
            self.prog[ch] = (bank, preset)

        def add(self, t, kind, ch, a=0, b=0):
            self.events.append((round(float(t), 4), kind, int(ch), int(a), int(b)))

        def render(self, tail=2.5):
            return np.zeros((int(0.1 * SR), 2), np.float32)

        def _release(self):
            pass

    def _events(self, vel, track=None, preset=None, role='melody', instrument='nylon_guitar'):
        tm = hz.TempoMap(100, total_beats=16)
        tr = dict(name='gtr', instrument=instrument, role=role, per_note_channels=True, expression='pluck',
                  notes=[dict(t=0, d=1, p=60, v=vel)])
        tr.update(track or {})
        old, old_perf, old_find = rn.Voice, rn.bank_performance.for_track, rn.presets.find_instrument
        rn.Voice = StrikeResponse.Fake
        rn.bank_performance.for_track = lambda *a, **k: dict(round_robin=None, release=None, legato=None, mics=None)
        if preset is not None:
            rn.presets.find_instrument = lambda name: preset
        StrikeResponse.Fake.made = []
        try:
            rn._render_track(tr, tm, 'unused.sf2', [[0, 0.8], [16, 0.8]], 'natural', 7, (4, 4), 0.5)
        finally:
            rn.Voice, rn.bank_performance.for_track, rn.presets.find_instrument = old, old_perf, old_find
        return StrikeResponse.Fake.made[0].events

    def test_a_hard_strike_bends_sharp_then_settles_and_a_soft_one_does_not(self):
        hard = [e for e in self._events(120) if e[1] == 'bend']
        soft = [e for e in self._events(60) if e[1] == 'bend']
        self.assertGreater(len(hard), 2)
        self.assertEqual(max(e[3] for e in hard), hard[0][3])            # the first bend value is the highest: sharp
        self.assertGreater(hard[0][3], hard[-1][3])                      # and it settles
        self.assertTrue(all(e[3] == soft[0][3] for e in soft))

    def test_droop_can_be_switched_off_per_track(self):
        a = [e for e in self._events(120, track=dict(pitch_droop_cents=0.0)) if e[1] == 'bend']
        self.assertTrue(all(e[3] == a[0][3] for e in a))
        b = [e for e in self._events(120, track=dict(strike_response=dict(pitch_droop=False))) if e[1] == 'bend']
        self.assertTrue(all(e[3] == b[0][3] for e in b))

    def test_cc74_opens_with_velocity_and_eases_off(self):
        def cc74(v, **kw):
            return [e for e in self._events(v, **kw) if e[1] == 'cc' and e[3] == 74]
        loud, quiet = cc74(120), cc74(40)
        vel = [e for e in self._events(120) if e[1] == 'on'][0][4]          # the humanized velocity the note really played
        self.assertEqual(loud[0][4], int(np.clip(38 + 89 * (vel / 127.0) ** 0.85, 1, 127)))
        self.assertGreater(loud[0][4], quiet[0][4])
        self.assertTrue(all(b[4] != a[4] for a, b in zip(loud, loud[1:])))      # only changes are sent
        self.assertLessEqual(loud[-1][4], loud[0][4])
        self.assertEqual(cc74(120, track=dict(strike_response=dict(cutoff_cc74=False))), [])

    def test_a_bowed_part_has_no_strike_transient(self):
        s = strike_response.resolve(dict(), dict(), 'melody', 'bow')
        self.assertIsNone(s['droop'])
        self.assertIsNotNone(strike_response.resolve(dict(), dict(), 'melody', 'flat')['droop'])
        self.assertIsNotNone(strike_response.resolve(dict(), dict(), 'chord', 'mallet')['droop'])
        self.assertIsNone(strike_response.resolve(dict(), dict(), 'pad', 'flat')['droop'])

    def test_unknown_keys_and_ranges_are_errors(self):
        for blk in (dict(pitch_dropp=1), dict(pitch_droop=dict(cents=99.0)), dict(cutoff_cc74=dict(wat=1))):
            with self.assertRaises(ValueError):
                strike_response.resolve(dict(strike_response=blk), dict(), 'melody', 'flat')
        with self.assertRaises(ValueError):
            strike_response.resolve(dict(pitch_droop_cents=-1), dict(), 'melody', 'flat')


class HumanizeDefaults(unittest.TestCase):
    def test_the_expressive_defaults_are_on_and_a_zero_switches_them_off(self):
        c = hz.config.resolve(None)
        self.assertEqual((c['anticipate_ms'], c['bar_breath_ms'], c['ic_agogic_ms'], c['ic_vel']), (14.0, 18.0, 12.0, 3.5))
        z = hz.config.resolve({'anticipate_ms': 0.0, 'bar_breath_ms': 0.0, 'ic_agogic_ms': 0.0, 'ic_vel': 0.0})
        self.assertEqual((z['anticipate_ms'], z['bar_breath_ms'], z['ic_agogic_ms'], z['ic_vel']), (0.0, 0.0, 0.0, 0.0))
        t = hz.config.resolve('tight')
        self.assertEqual((t['anticipate_ms'], t['bar_breath_ms'], t['ic_agogic_ms'], t['ic_vel']), (0.0, 0.0, 0.0, 0.0))

    def test_a_melody_leans_into_the_beat_by_default_and_not_when_asked_not_to(self):
        notes = [dict(t=float(i) * 0.5, d=0.5, p=60 + (i * 3) % 7, v=80) for i in range(24)]
        notes = [dict(n, t=n['t'] + (0.25 if i % 3 == 0 else 0.0)) for i, n in enumerate(notes)]
        tm = hz.TempoMap(120, total_beats=16)
        on = hz.humanize_track(notes, tm, 'natural', role='melody', seed=3)
        off = hz.humanize_track(notes, tm, dict(preset='natural', anticipate_ms=0.0, bar_breath_ms=0.0, ic_agogic_ms=0.0, ic_vel=0.0),
                                role='melody', seed=3)
        self.assertNotEqual([e['t'] for e in on], [e['t'] for e in off])

    def test_coupling_defaults_to_soft_and_off_is_respected(self):
        c = hz.coupling.resolve_block({'tracks': []})
        self.assertEqual((c['mode'], c['gain']), ('soft', 0.30))
        self.assertEqual(hz.coupling.resolve_block({'coupling': {'mode': 'off'}})['mode'], 'off')
        self.assertEqual(hz.coupling.resolve_block({'coupling': {'mode': 'phase', 'gain': 0.5}})['gain'], 0.5)
        self.assertEqual(hz.coupling.resolve_block({'coupling': {'mode': 'soft', 'strength': 0.2}})['gain'], 0.2)
        with self.assertRaises(ValueError):
            hz.coupling.resolve_block({'coupling': {'mode': 'soft', 'strength': 9}})

    def test_a_soft_coupling_pulls_a_late_part_toward_the_anchor(self):
        kick = [dict(beat=float(b), t=float(b) * 0.5, p=36) for b in range(8)]
        late = [dict(beat=float(b), t=float(b) * 0.5 + 0.02, p=60) for b in range(8)]
        curves, stats = hz.coupling.phase_correction({'kick': kick, 'pad': late}, None, dict(mode='soft', gain=0.3, anchor='kick', window_beats=0.0, cap_ms=25.0))
        self.assertEqual(stats['mode'], 'soft')
        self.assertLess(stats['per_part']['pad']['deviation_ms_rms_after'], stats['per_part']['pad']['deviation_ms_rms_before'])
        self.assertTrue(all(abs(c) <= 0.025 for _, c in curves['pad']))

    def test_asynchrony_defaults_for_an_ensemble_and_zero_is_respected(self):
        tracks = [dict(name='a', instrument='cello'), dict(name='b', instrument='flute')]
        field, sig = hz.ensemble.asynchrony_field(dict(tracks=tracks), seed=1)
        self.assertEqual(set(field), {'a', 'b'})
        self.assertTrue(any(abs(v) > 0.1 for v in field.values()))
        self.assertEqual(hz.ensemble.asynchrony_field(dict(tracks=tracks, asynchrony={'amount_ms': 0.0}), 1), ({}, None))
        self.assertEqual(hz.ensemble.asynchrony_field(dict(tracks=tracks[:1]), 1), ({}, None))


class SympatheticDefault(unittest.TestCase):
    def _bed(self, mix_preset_extra=None, roles=('melody', 'chord'), key=('D', 'dorian')):
        import mix_context
        import mixer
        from mix_engine import theatrical
        mx = mix_context.mix_for('default')
        if mix_preset_extra is not None:
            mx['sympathetic_resonance'] = mix_preset_extra
        score = dict(key=key[0], mode=key[1], tracks=[dict(name=f't{i}', role=r, notes=[dict(t=0, d=1, p=60 + i)]) for i, r in enumerate(roles)])
        n = SR * 2
        t = np.arange(n) / SR
        stems = {f't{i}': np.stack([np.sin(2 * np.pi * hz_of(60 + i) * t)] * 2, 1).astype(np.float32) * 0.2 for i in range(len(roles))}
        specs = {f't{i}': dict(role=r) for i, r in enumerate(roles)}
        return theatrical.sympathetic_bed(score, stems, specs, mx, SR), theatrical

    EXPLICIT = dict(enabled=True, tuning='score_key', low_hz=110.0, strings=7, partials=3, q=300.0,
                    level_db=-34.0, width=0.5, sources=[])

    def test_a_preset_that_never_mentions_it_gets_no_bed(self):
        # 2026-12-04: the auto bed is gone. It added a tuned resonator layer no score declared, and the mix preset
        # is where a piece says what it wants.
        bed, _ = self._bed()
        self.assertIsNone(bed)

    def test_a_preset_that_names_it_gets_a_quiet_bed(self):
        bed, _ = self._bed(dict(self.EXPLICIT))
        self.assertIsNotNone(bed)
        self.assertEqual(bed.shape[1], 2)

    def test_false_and_enabled_false_are_respected(self):
        self.assertIsNone(self._bed(False)[0])
        self.assertIsNone(self._bed({'enabled': False})[0])

    def test_no_pitched_part_no_bed(self):
        self.assertIsNone(self._bed(roles=('drum', 'environment'))[0])

    def test_the_strings_are_the_notes_of_the_score_key(self):
        _, th = self._bed()
        cfg = dict(low_hz=110.0, strings=7)
        f = th._key_strings(dict(key='D', mode='dorian'), cfg)
        self.assertEqual(sorted({int(round(12 * np.log2(x / 440.0) + 69)) % 12 for x in f}), sorted((2 + s) % 12 for s in (0, 2, 3, 5, 7, 9, 10)))
        self.assertEqual(th._key_strings(dict(key='D'), cfg), [])
        self.assertTrue(all(x >= 110.0 - 1e-6 for x in f))

    def test_the_bed_is_quiet(self):
        bed, _ = self._bed(dict(self.EXPLICIT))
        ref = np.sqrt(np.mean(np.sin(2 * np.pi * 261.6 * np.arange(SR * 2) / SR) ** 2)) * 0.2
        self.assertLess(float(np.sqrt(np.mean(bed ** 2))), ref * 10 ** (-30.0 / 20.0))


class StereoRoom(unittest.TestCase):
    def _place(self, az, dist, on, space='hall', role='melody', extra=None, pan=None):
        import mix_context
        import mixer
        from mix_engine import placement
        from mix_engine.core import STATE
        rng = np.random.default_rng(1)
        from scipy.signal import lfilter
        pink = lfilter([0.049922035, -0.095993537, 0.050612699, -0.004408786], [1, -2.494956002, 2.017265875, -0.522189400],
                       rng.standard_normal(SR * 3))
        src = np.stack([pink, pink], 1).astype(np.float32) * 0.1
        ctx = mix_context.resolve({'space': space}, space_resolver=mixer.resolve_space)
        ctx.mix['stereo_room']['enabled'] = on
        STATE.pop('unplaced', None)
        sp = dict(azimuth=az, distance=dist, elevation=0.0, **(extra or {}))
        if pan is not None:
            sp['pan'] = pan
        return placement._place('t', src.copy(), dict(role=role, spatial=sp, width=1.0, widen=0), ctx.mix, SR), src

    def test_the_time_difference_is_capped_and_sits_on_the_far_ear(self):
        from mix_engine import placement
        x = np.random.default_rng(2).standard_normal((SR, 2)).astype(np.float32)
        x[:, 1] = x[:, 0]
        y = placement.micro_itd(x.copy(), 1.0, 0.24, 1000.0, SR)
        self.assertTrue(np.array_equal(y[:, 1], x[:, 1]))                  # pan right: the near (right) ear is untouched
        sos = butter(4, 400.0, btype='low', fs=SR, output='sos')            # the time difference lives below the crossover
        lo = lambda v: sosfiltfilt(sos, v)
        lag = int(np.argmax(np.correlate(lo(y[:, 0])[2000:8000], lo(x[:, 0])[2000:8000], 'full'))) - 5999
        self.assertLessEqual(abs(lag) / SR * 1000.0, 0.26)
        self.assertGreater(abs(lag), 0)
        self.assertTrue(np.array_equal(placement.micro_itd(x.copy(), 0.0, 0.24, 1000.0, SR), x))   # a centred part has none

    def test_a_mono_sum_stays_within_three_db_in_every_band(self):
        import spatial_gate
        worst = 0.0
        for space in ('hall', 'studio'):
            for az in (-90, -60, -30, 30, 60, 90):
                for dist in (1.0, 3.0, 6.0):
                    a, _ = self._place(az, dist, False, space)
                    b, _ = self._place(az, dist, True, space)
                    dev, _ = spatial_gate.fold_timbre(0.5 * (a[:, 0] + a[:, 1]), 0.5 * (b[:, 0] + b[:, 1]), SR, 30.0)
                    worst = max(worst, abs(dev))
        self.assertLess(worst, 3.0)

    def test_the_room_is_quiet_and_shared(self):
        a, _ = self._place(40, 2.0, False)
        b, _ = self._place(40, 2.0, True)
        added = b - a
        ratio_db = 10 * np.log10(np.mean(added ** 2) / np.mean(a ** 2))
        self.assertLess(ratio_db, -10.0)
        self.assertGreater(float(np.abs(added).max()), 0.0)

    def test_it_stays_out_of_a_sub_a_lfe_an_environment_and_an_opt_out(self):
        for role in ('sub', 'lfe', 'environment'):
            a, _ = self._place(40, 2.0, False, role=role)
            b, _ = self._place(40, 2.0, True, role=role)
            self.assertTrue(np.array_equal(a, b), role)
        a, _ = self._place(40, 2.0, False)
        b, _ = self._place(40, 2.0, True, extra=dict(stereo_room=False))
        self.assertTrue(np.array_equal(a, b))

    def test_the_schema_caps_the_delay(self):
        import mix_schema
        self.assertEqual(mix_schema.validate({'stereo_room': {'itd_max_ms': 0.2}}), [])
        self.assertTrue(mix_schema.validate({'stereo_room': {'itd_max_ms': 0.66}}))


class PlayingTechnique(unittest.TestCase):
    """A modelled instrument slides and is stopped by hand: a written `gl` and a damped articulation are no longer ignored."""

    def _f(self, y, a, b):
        m = y.mean(axis=1)[int(a * SR):int(b * SR)]
        spec = np.abs(np.fft.rfft(m * np.hanning(len(m)), n=1 << 17))
        f = np.fft.rfftfreq(1 << 17, 1.0 / SR)
        k = (f > 200) & (f < 400)
        return float(f[k][np.argmax(spec[k])])

    def test_a_glide_starts_off_pitch_and_lands_on_it(self):
        from instrument_engine import render
        plain = render.render_note('santoor', 62, dur=0.5, vel=100, seed=1)
        gl = render.render_note('santoor', 62, dur=0.5, vel=100, seed=1, glide_cents=-300, glide_s=0.3)
        self.assertAlmostEqual(self._f(plain, 0.02, 0.1), self._f(plain, 0.8, 1.4), delta=2.0)
        self.assertLess(self._f(gl, 0.02, 0.1), self._f(plain, 0.02, 0.1) * 0.93)        # starts flat
        self.assertAlmostEqual(self._f(gl, 0.8, 1.4), self._f(plain, 0.8, 1.4), delta=2.0)  # and arrives

    def test_the_glide_law_is_the_sampled_paths(self):
        from instrument_engine import render
        y = np.sin(2 * np.pi * 300 * np.arange(SR) / SR)
        out = render.glide(y, 200.0, 0.2, SR)
        self.assertEqual(len(out), len(y))
        self.assertAlmostEqual(float(out[0]), float(y[0]), places=6)             # the attack stays where it was
        self.assertEqual(render.glide(y, 0.0, 0.2, SR).tolist(), y.tolist())

    def test_a_damped_note_stops_and_an_undamped_one_rings(self):
        from instrument_engine import render
        ring = lambda y: float(np.sqrt((y[int(1.0 * SR):int(1.5 * SR)] ** 2).mean()))
        free = render.render_note('santoor', 62, dur=0.5, vel=100, seed=1)
        held = render.render_note('santoor', 62, dur=0.5, vel=100, seed=1, damp_t60=0.12)
        self.assertGreater(ring(free), 20 * max(ring(held), 1e-9))

    def test_the_events_carry_gl_and_art_through_the_performance_declaration(self):
        import bank_performance as bp
        from instrument_engine import preset, render
        perf = bp.for_model({'role': 'melody'}, preset.preset('santoor'))
        self.assertIn('staccato', perf['damping']['articulations'])
        plain = render.render_events('santoor', [dict(t=0.0, dur=0.4, p=62, v=100)], performance=perf)
        slid = render.render_events('santoor', [dict(t=0.0, dur=0.4, p=62, v=100, gl=-200, gs=0.2)], performance=perf)
        damped = render.render_events('santoor', [dict(t=0.0, dur=0.4, p=62, v=100, art='staccato')], performance=perf)
        n = min(len(plain), len(slid), len(damped))
        self.assertFalse(np.allclose(plain[:n], slid[:n], atol=1e-3))
        self.assertGreater(float(np.abs(plain[int(1.2 * SR):n]).max()), 5 * float(np.abs(damped[int(1.2 * SR):n]).max()) + 1e-9)

    def test_the_damping_block_is_validated(self):
        import bank_performance as bp
        self.assertEqual(bp.validate({'damping': {'enabled': True, 'articulations': ['damped'], 'release_t60_s': 0.2}}), [])
        self.assertTrue(bp.validate({'damping': {'release_t60_s': 9.0}}))
        self.assertTrue(bp.validate({'damping': {'articulations': []}}))
        self.assertTrue(bp.validate({'damping': {'nope': 1}}))


class MicArray(unittest.TestCase):
    """A modelled instrument through simulated microphones: physics of position, not a claim of a recording."""

    def test_every_shipped_mic_setup_is_valid_and_validate_covers_the_kind(self):
        import presets
        from instrument_engine import mic_array
        found = presets.load('mics')
        self.assertGreaterEqual(len(found), 5)
        for name, p in found.items():
            self.assertEqual(mic_array.problems(p), [], name)
        self.assertEqual([x for x in presets.validate() if x.startswith('mics/')], [])

    def test_a_named_setup_replaces_the_default_and_the_piece_overrides_it(self):
        import bank_performance as bp
        from instrument_engine import preset
        p = preset.preset('santoor')
        names = lambda perf: [m['name'] for m in bp.for_model({'role': 'melody', 'performance': {'mic_array': perf}}, p)['mic_array']['mics']]
        self.assertEqual(names({}), ['close', 'stage', 'room'])
        self.assertEqual(names({'setup': 'percussion_close'}), ['close', 'overhead', 'room'])
        got = bp.for_model({'role': 'melody', 'performance': {'mic_array': {'setup': 'solo_intimate', 'room_db': -40.0}}}, p)['mic_array']
        self.assertEqual((got['room_db'], [m['name'] for m in got['mics']]), (-40.0, ['close', 'air']))
        self.assertNotIn('setup', got)
        with self.assertRaises(ValueError) as cm:
            bp.for_model({'role': 'melody', 'performance': {'mic_array': {'setup': 'nope'}}}, p)
        self.assertIn('drone_distant', str(cm.exception))

    def test_a_setup_that_is_not_there_fails_validation(self):
        import bank_performance as bp
        self.assertTrue(bp.validate({'mic_array': {'enabled': True, 'setup': 'nope'}}))
        self.assertEqual(bp.validate({'mic_array': {'enabled': True, 'setup': 'solo_stage'}}), [])

    def _cfg(self, **over):
        import bank_performance as bp
        c = dict(bp.doc()['mic_array'])
        c.update(over)
        return c

    def test_the_shipped_declaration_is_valid_and_on_for_a_model(self):
        import bank_performance as bp
        from instrument_engine import preset
        self.assertEqual(bp.validate({'mic_array': self._cfg()}), [])
        got = bp.for_model({'role': 'melody'}, preset.preset('santoor'))
        self.assertEqual([m['name'] for m in got['mic_array']['mics']], ['close', 'stage', 'room'])
        self.assertNotIn('mics', got['unsupported'])              # a bank's recorded sets are still not offered to a model
        off = bp.for_model({'role': 'melody', 'performance': {'mic_array': {'enabled': False}}}, preset.preset('santoor'))
        self.assertIsNone(off['mic_array'])

    def test_a_bad_microphone_is_refused(self):
        import bank_performance as bp
        for bad in (dict(mics=[]), dict(mics=[dict(name='a', distance_m=0.0)]), dict(mics=[dict(name='a', distance_m=1.0, wat=1)]),
                    dict(mics=[dict(name='a', distance_m=1.0), dict(name='a', distance_m=2.0)]), dict(space='cathedral_of_nowhere'),
                    dict(source_radius_m=9.0), dict(align_to='nobody'),
                    dict(mics=[dict(name='a', distance_m=1.0, capsule='ribbon')])):
            self.assertTrue(bp.validate({'mic_array': self._cfg(**bad)}), bad)

    def test_the_far_mic_is_later_quieter_and_duller_and_mostly_room(self):
        from instrument_engine import mic_array
        x = np.zeros((SR, 2), np.float32)
        x[0, :] = 1.0
        x = x + np.random.default_rng(1).standard_normal((SR, 2)).astype(np.float32) * 0.0
        none = dict(room_db=-60.0, align_to='', source_radius_m=0.0)
        one = lambda **m: mic_array.apply(x, self._cfg(mics=[dict(name='m', capsule='omni', **m)], **none), SR)
        near = one(distance_m=0.35, azimuth_deg=0.0)
        far = one(distance_m=4.5, azimuth_deg=0.0)
        both = mic_array.apply(x, self._cfg(mics=[dict(name='n', distance_m=0.35, azimuth_deg=0.0, capsule='omni'),
                                                  dict(name='f', distance_m=4.5, azimuth_deg=0.0, capsule='omni')], **none), SR)
        lag = int(round((4.5 - 0.35) / 343.0 * SR))
        self.assertEqual(len(both) - len(near), lag)
        self.assertGreater(float(np.abs(near[:50]).max()), 5.0 * float(np.abs(far).max()))      # 1/r: 4.5/0.35 = 12.9x
        self.assertLess(float(np.abs(both[5:lag - 5]).max()), 0.01 * float(np.abs(both[:5]).max()) + 0.05)   # quiet before the far mic arrives
        self.assertGreater(float(np.abs(both[lag - 2:lag + 60]).max()), 0.02)                               # and it does arrive
        aligned = mic_array.apply(x, self._cfg(align_to='f', mics=[dict(name='n', distance_m=0.35, capsule='omni'),
                                                                   dict(name='f', distance_m=4.5, capsule='omni')], room_db=-60.0, source_radius_m=0.0), SR)
        self.assertEqual(len(aligned), len(near))                    # the near mic waits for the far one: no inter-mic delay left

    def test_off_axis_loses_its_highs_and_the_room_keeps_its_level_with_distance(self):
        from instrument_engine import mic_array
        n = np.random.default_rng(2).standard_normal((SR, 2)).astype(np.float32) * 0.1
        hf = lambda y: float(np.abs(np.fft.rfft(y[:SR, 0]))[8000:].sum() / np.abs(np.fft.rfft(y[:SR, 0])).sum())
        base = dict(room_db=-60.0, align_to='')
        on = mic_array.apply(n, self._cfg(mics=[dict(name='m', distance_m=1.0, azimuth_deg=0.0, capsule='omni')], **base), SR)
        off = mic_array.apply(n, self._cfg(mics=[dict(name='m', distance_m=1.0, azimuth_deg=80.0, capsule='omni')], **base), SR)
        power = lambda y: np.sqrt(np.abs(np.fft.rfft(y[:SR, 0])) ** 2 + np.abs(np.fft.rfft(y[:SR, 1])) ** 2)     # both channels: the mic pans too
        band = lambda y: float(power(y)[5000:10000].sum())
        self.assertLess(20 * np.log10(band(off) / band(on)), -8.0)      # the highs leave the beam: 1.086 (k a sin az)^2 dB, floored at -12 dB
        lo = lambda y: float(power(y)[100:400].sum())
        self.assertLess(abs(20 * np.log10(lo(off) / lo(on))), 1.5)      # below ~1 kHz an off-axis mic hears almost the same
        room = lambda r: float(np.sqrt(np.mean(mic_array.apply(n, self._cfg(mics=[dict(name='m', distance_m=r, capsule='omni', gain_db=-40.0)], room_db=-6.0, align_to=''), SR)[SR // 2:] ** 2)))
        self.assertAlmostEqual(room(8.0) / room(1.0), 1.0, delta=0.15)  # the direct sound is gone (-40 dB trim); the room is the same at every distance

    def test_proximity_follows_the_gradient_law_and_an_omni_has_none(self):
        from instrument_engine import mic_array
        f = np.array([40.0, 100.0, 1000.0])
        card = mic_array.proximity_db(f, 0.35, 'cardioid')
        fig8 = mic_array.proximity_db(f, 0.35, 'figure8')
        self.assertTrue(np.all(fig8 > card) and np.all(np.diff(card) < 0))
        self.assertAlmostEqual(float(card[0]), 8.0, delta=0.2)           # 20 log10((1 + sqrt(1 + 1/(kr)^2)) / 2) at 40 Hz, 0.35 m
        self.assertLess(float(card[2]), 0.1)
        self.assertEqual(float(mic_array.proximity_db(f, 0.35, 'omni').max()), 0.0)
        self.assertLessEqual(float(mic_array.proximity_db(np.array([20.0]), 0.05, 'figure8').max()), 12.0)

    def test_a_santoor_through_the_array_differs_and_stays_mono_safe(self):
        import bank_performance as bp
        import spatial_gate
        from instrument_engine import preset, render
        p = preset.preset('santoor')
        ev = [dict(t=i * 0.4, dur=0.35, p=57 + (i * 3) % 12, v=60 + i * 5) for i in range(10)]
        dry = render.render_events('santoor', ev)
        wet = render.render_events('santoor', ev, performance=bp.for_model({'role': 'melody'}, p))
        self.assertGreater(len(wet), len(dry) - 1)
        self.assertFalse(np.allclose(dry[:len(dry)], wet[:len(dry)]))
        # cancellation, not tone: the mono sum against the average of the two channels' own band energies (equal when nothing cancels)
        edges = spatial_gate._erb_bands()
        lo = spatial_gate.band_levels(wet.mean(axis=1), SR, edges)
        ref = 0.5 * (spatial_gate.band_levels(wet[:, 0], SR, edges) + spatial_gate.band_levels(wet[:, 1], SR, edges))
        keep = ref > ref.max() * 10 ** (-3.0)
        dev = np.abs(10 * np.log10((lo[keep] + 1e-30) / (ref[keep] + 1e-30)))
        self.assertLess(float(dev.max()), 6.0)       # the fold.mono band limit


if __name__ == '__main__':
    unittest.main()
