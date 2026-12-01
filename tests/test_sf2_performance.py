"""The SoundFont performance features: the declaration, the bank layout, and the renderer's events.

Synthetic samples only (two tones, a click and a sweep): these tests prove the declaration is checked, that the builder
lays out the banks it says it did, that the player reads them, and that the renderer sends the events. They say nothing
about how a recording sounds.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import bank_performance as bp   # noqa: E402
import humanize as hz           # noqa: E402
import presets                  # noqa: E402
import render_natural as rn     # noqa: E402
import sf2_read                 # noqa: E402
import soundbank_build as sbb   # noqa: E402

SR = 44100


def _wav(d, name, freq):
    t = np.arange(SR) / SR
    x = (np.sin(2 * np.pi * freq * t) * 20000).astype('<i2')
    with wave.open(os.path.join(d, name), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(x.tobytes())


def _zone(wav, **kw):
    z = dict(wav=wav, source='s', root=60, keys=[0, 127], vel=[0, 127])
    z.update(kw)
    return z


def _spec(**over):
    spec = dict(name='feat', sources=[dict(id='s', licence='CC0 1.0', licence_read=True)],
                banks=dict(release=8, legato=9),
                programs=[dict(bank=0, program=42, name='Cello', round_robin=2,
                               mics=[{'name': 'close', 'bank': 0}, {'name': 'room', 'bank': 1}],
                               zones=[_zone('rr0.wav', rr=0, mic='close'), _zone('rr1.wav', rr=1, mic='close'),
                                      _zone('room.wav', rr=0, mic='room'), _zone('room.wav', rr=1, mic='room')],
                               release=dict(zones=[_zone('rel.wav')]),
                               legato=dict(base_key=60, zones=[dict(wav='up2.wav', source='s', root=60,
                                                                   vel=[0, 127], direction='up', interval=2)]))])
    spec.update(over)
    return spec


def _peak(path, bank, program=42, key=60):
    import tinysoundfont
    s = tinysoundfont.Synth(samplerate=SR, gain=0)
    sf = s.sfload(path)
    s.program_select(0, sf, bank, program)
    s.noteon(0, key, 100)
    x = np.frombuffer(bytes(s.generate(22050)), dtype=np.float32).reshape(-1, 2).mean(1)
    if not np.any(x):
        return 0.0
    sp = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return round(float(np.fft.rfftfreq(len(x), 1.0 / SR)[sp.argmax()]))


class Declaration(unittest.TestCase):
    def test_shipped_defaults_are_valid(self):
        d = bp.doc()
        self.assertEqual(bp.validate(d), [])
        for block in ('round_robin', 'release', 'legato', 'mics', 'audit'):
            self.assertIn(block, d)

    def test_unknown_key_is_refused(self):
        d = bp.doc()
        d['release']['gain'] = -3.0
        self.assertTrue(any('unknown key' in w for w in bp.validate(d)))

    def test_out_of_range_is_refused(self):
        d = bp.doc()
        d['legato']['window_s'] = 9.0
        self.assertTrue(any('window_s' in w and 'outside' in w for w in bp.validate(d)))
        d = bp.doc()
        d['mics']['max_passes'] = 1.5
        self.assertTrue(any('whole number' in w for w in bp.validate(d)))

    def test_a_role_must_exist(self):
        d = bp.doc()
        d['round_robin']['roles'] = ['melody', 'kazoo']
        self.assertTrue(any('kazoo' in w for w in bp.validate(d)))

    def test_a_channel_must_be_midi(self):
        d = bp.doc()
        d['release']['channels'] = [16]
        self.assertTrue(any('channel' in w for w in bp.validate(d)))

    def test_a_project_overrides_only_what_it_writes(self):
        proj = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(proj, 'presets', 'performance'))
            with open(os.path.join(proj, 'presets', 'performance', 'performance.json'), 'w', encoding='utf-8') as fh:
                json.dump({'name': 'performance', 'character': 'this piece slurs its strings',
                           'release': {'gain_db': -12.0}}, fh)
            root = presets.add_project(proj)
            try:
                d = bp.doc()
                self.assertEqual(d['release']['gain_db'], -12.0)
                self.assertEqual(d['release']['hold_ms'], bp.doc()['release']['hold_ms'])   # inherited
                self.assertIn('melody', d['round_robin']['roles'])
            finally:
                if root in presets.PROJECT_ROOTS:
                    presets.PROJECT_ROOTS.remove(root)
        finally:
            shutil.rmtree(proj, ignore_errors=True)

    def test_presets_validate_checks_the_kind(self):
        proj = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(proj, 'presets', 'performance'))
            with open(os.path.join(proj, 'presets', 'performance', 'bad.json'), 'w', encoding='utf-8') as fh:
                json.dump({'name': 'bad', 'character': 'x', 'legato': {'nope': 1}}, fh)
            root = presets.add_project(proj)
            try:
                self.assertTrue(any('performance/bad' in w for w in presets.validate()))
            finally:
                if root in presets.PROJECT_ROOTS:
                    presets.PROJECT_ROOTS.remove(root)
        finally:
            shutil.rmtree(proj, ignore_errors=True)


class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        for name, f in (('rr0.wav', 220), ('rr1.wav', 880), ('room.wav', 440), ('rel.wav', 2000), ('up2.wav', 660)):
            _wav(cls.d, name, f)
        data, cls.layout = sbb.build_bank(_spec(), cls.d)
        cls.path = os.path.join(cls.d, 'feat.sf2')
        with open(cls.path, 'wb') as fh:
            fh.write(data)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def test_layout_names_every_bank_it_wrote(self):
        entry = self.layout['programs']['42']
        self.assertEqual(entry['rr_banks'], [0, 2])
        self.assertEqual([m['bank'] for m in entry['mics']], [0, 1])
        self.assertEqual(self.layout['release']['bank'], 8)
        self.assertEqual(self.layout['legato']['bank'], 9)

    def test_the_player_hears_the_variants(self):
        self.assertEqual(_peak(self.path, 0), 220)       # round robin 1, close mic
        self.assertEqual(_peak(self.path, 2), 880)       # round robin 2, close mic
        self.assertEqual(_peak(self.path, 1), 440)       # the room mic's own recording

    def test_release_and_legato_live_in_their_own_banks(self):
        self.assertEqual(_peak(self.path, 8), 2000)      # the key-off set, at the released pitch
        self.assertEqual(_peak(self.path, 9, key=62), 740)   # the up-a-tone transition, transposed from key 60

    def test_reader_counts_every_preset(self):
        self.assertEqual(sorted(sf2_read.read(self.path)), [(0, 42), (1, 42), (2, 42), (3, 42), (8, 42), (9, 42)])

    def test_24_bit_input(self):
        x = (np.sin(2 * np.pi * 220 * np.arange(SR) / SR) * 0.5 * (1 << 23)).astype(np.int32)
        b = np.stack([x & 255, (x >> 8) & 255, (x >> 16) & 255], axis=1).astype(np.uint8)
        p = os.path.join(self.d, '24.wav')
        with wave.open(p, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(3)
            w.setframerate(SR)
            w.writeframes(b.tobytes())
        y, rate, bits = sbb.read_wav(p)
        self.assertEqual((bits, rate), (24, SR))
        self.assertAlmostEqual(float(np.max(np.abs(y))), 0.5, places=3)

    def test_a_short_licence_is_still_refused(self):
        spec = _spec()
        spec['sources'][0]['licence_read'] = False
        with self.assertRaises(sbb.BuildError):
            sbb.build_bank(spec, self.d)

    def test_a_bad_round_robin_index_is_refused(self):
        spec = _spec()
        spec['programs'][0]['zones'][0].pop('rr')
        with self.assertRaises(sbb.BuildError):
            sbb.build_bank(spec, self.d)

    def test_a_collision_with_the_release_bank_is_refused(self):
        spec = _spec()
        spec['banks'] = dict(release=1, legato=9)     # 1 is the room mic's bank
        with self.assertRaises(sbb.BuildError):
            sbb.build_bank(spec, self.d)


class Resolve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        for name, f in (('rr0.wav', 220), ('rr1.wav', 880), ('room.wav', 440), ('rel.wav', 2000), ('up2.wav', 660)):
            _wav(cls.d, name, f)
        data, cls.layout = sbb.build_bank(_spec(), cls.d)
        cls.path = os.path.join(cls.d, 'feat.sf2')
        with open(cls.path, 'wb') as fh:
            fh.write(data)
        with open(bp.sidecar_path(cls.path), 'w', encoding='utf-8') as fh:
            json.dump(cls.layout, fh)
        cls.plain = os.path.join(cls.d, 'plain.sf2')
        with open(cls.plain, 'wb') as fh:
            fh.write(sbb.build(_spec(banks={}, programs=[dict(bank=0, program=42, name='Cello',
                                                          zones=[_zone('rr0.wav')])]), cls.d))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def test_every_feature_resolves_from_the_bank(self):
        p = bp.for_track({'role': 'melody'}, None, self.path, 42)
        self.assertEqual(p['round_robin']['banks'], [0, 2])
        self.assertEqual(p['release']['bank'], 8)
        self.assertEqual(p['legato']['base_key'], 60)
        self.assertEqual([m['bank'] for m in p['mics']['layers']], [0, 1])

    def test_a_bank_without_a_layout_offers_nothing(self):
        p = bp.for_track({'role': 'melody'}, None, self.plain, 42)
        self.assertEqual([p['round_robin'], p['release'], p['legato'], p['mics']], [None, None, None, None])

    def test_a_role_outside_the_declaration_gets_no_feature(self):
        p = bp.for_track({'role': 'pad'}, None, self.path, 42)
        self.assertIsNone(p['round_robin'])
        self.assertIsNone(p['release'])

    def test_a_part_can_switch_one_feature_off(self):
        p = bp.for_track({'role': 'melody', 'performance': {'round_robin': {'enabled': False}}}, None, self.path, 42)
        self.assertIsNone(p['round_robin'])
        self.assertIsNotNone(p['release'])

    def test_an_unknown_override_key_is_an_error(self):
        with self.assertRaises(ValueError):
            bp.for_track({'role': 'melody', 'name': 'vln', 'performance': {'legatto': {}}}, None, self.path, 42)


class RoundRobin(unittest.TestCase):
    def test_it_never_repeats_the_same_variant(self):
        rr = rn._RoundRobin(dict(banks=[0, 2, 4], min_gap_s=0.0, avoid_immediate_repeat=True))
        got = [rr.pick(60, i * 5.0) for i in range(4)]
        self.assertEqual(got, [0, 2, 4, 0])

    def test_the_variants_turn_per_pitch(self):
        rr = rn._RoundRobin(dict(banks=[0, 1], min_gap_s=0.0, avoid_immediate_repeat=True))
        self.assertEqual([rr.pick(60, 0.0), rr.pick(62, 1.0), rr.pick(60, 2.0)], [0, 0, 1])

    def test_a_restrike_inside_the_gap_keeps_the_sounding_variant(self):
        rr = rn._RoundRobin(dict(banks=[0, 1], min_gap_s=0.1, avoid_immediate_repeat=True))
        self.assertEqual([rr.pick(60, 0.0), rr.pick(60, 0.02), rr.pick(60, 0.5)], [0, 0, 1])


class MicPass(unittest.TestCase):
    def test_gain_and_delay(self):
        x = np.ones((100, 2), np.float32)
        y = rn._mic_treat(x, dict(gain_db=-6.0, delay_ms=10.0))
        self.assertEqual(y.shape, (100 + int(0.01 * SR), 2))
        self.assertTrue(np.all(y[:int(0.01 * SR)] == 0))
        self.assertAlmostEqual(float(y[-1, 0]), 10 ** (-6.0 / 20.0), places=5)

    def test_a_flat_pass_is_the_identity(self):
        x = np.linspace(-0.5, 0.5, 64, dtype=np.float32).reshape(-1, 1)
        self.assertTrue(np.allclose(rn._mic_treat(x, {}), x))


class RendererEvents(unittest.TestCase):
    """The events a track would send, with the player replaced by a recorder."""

    class Fake:
        made = []

        def __init__(self, sfpath, sr=SR, oversample=1):
            self.events, self.prog = [], {}
            RendererEvents.Fake.made.append(self)

        def program(self, ch, bank, preset, drums=False):
            self.prog[ch] = (bank, preset)

        def add(self, t, kind, ch, a=0, b=0):
            self.events.append((round(float(t), 4), kind, int(ch), int(a), int(b)))

        def render(self, tail=2.5):
            return np.zeros((int(0.1 * SR), 2), np.float32)

        def _release(self):
            pass

    PERF = dict(round_robin=dict(banks=[0, 2], min_gap_s=0.0, avoid_immediate_repeat=True),
                release=dict(bank=8, program_offset=0, gain_db=-6.0, hold_ms=100.0, delay_ms=0.0,
                             min_note_s=0.05, channels=[14, 15]),
                legato=dict(bank=9, base_key=60, window_s=0.04, max_interval=12, crossfade_ms=30.0,
                            sustain_delay_ms=40.0, start_cc=12, hold_ms=200.0, articulations={'legato'},
                            channels=[12, 13]),
                mics=None)

    def _render(self, notes):
        tm = hz.TempoMap(100, total_beats=16)
        tr = dict(name='vln', instrument='cello', role='melody', notes=notes)
        old_voice, old_perf = rn.Voice, rn.bank_performance.for_track
        rn.Voice = RendererEvents.Fake
        rn.bank_performance.for_track = lambda *a, **k: self.PERF
        RendererEvents.Fake.made = []
        try:
            rn._render_track(tr, tm, 'unused.sf2', [[0, 0.8], [16, 0.8]], 'natural', 7, (4, 4), 0.5)
        finally:
            rn.Voice, rn.bank_performance.for_track = old_voice, old_perf
        return RendererEvents.Fake.made[0].events

    def test_a_repeated_note_selects_the_next_variant(self):
        ev = self._render([dict(t=0, d=1, p=60, v=90), dict(t=2, d=1, p=60, v=90)])
        progs = [(e[3], e[4]) for e in ev if e[1] == 'prog']
        self.assertIn((2, 42), progs)              # the second 60 took the other recording

    def test_a_note_off_gets_its_key_off_sample(self):
        ev = self._render([dict(t=0, d=1, p=60, v=90)])
        on = [e for e in ev if e[1] == 'on' and e[2] in (14, 15)]
        self.assertEqual(len(on), 1)
        self.assertEqual(on[0][3], 60)
        self.assertLessEqual(on[0][4], 90)          # `release.gain_db` below the note's own velocity

    def test_a_legato_join_plays_the_transition(self):
        ev = self._render([dict(t=0, d=1, p=60, v=90), dict(t=1, d=1, p=62, v=90, art='legato')])
        trans = [e for e in ev if e[1] == 'on' and e[2] in (12, 13)]
        self.assertEqual([e[3] for e in trans], [62])     # base_key 60 + an upward tone
        self.assertGreater(trans[0][4], 0)
        self.assertTrue(any(e[1] == 'prog' and e[3] == 9 for e in ev))


if __name__ == '__main__':
    unittest.main()
