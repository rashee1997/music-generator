"""phys_core/coupled.py and the presets it unlocked: a bridge contact, a reed sustained by its bore, modes and formants that
move over the note, a buzzing barrier. Each kernel must be the linear model when its new parameter is off, and the
instruments built on them must play the written pitch across their whole range."""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts', 'helpers'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import sound_model  # noqa: E402
import validate_world_instruments as v  # noqa: E402
from instrument_engine import render, resonate, schema  # noqa: E402
from phys_core import coupled  # noqa: E402

SR = 44100.0


def _pulse(n):
    x = np.zeros(n)
    x[:30] = np.hanning(30)
    return x


def _cents(y, midi):
    f, clarity = v.pitch_of(y[int(0.04 * SR):int(0.29 * SR)], SR)
    return 1200.0 * math.log2(f / (440.0 * 2 ** ((midi - 69) / 12.0))), clarity


class Kernels(unittest.TestCase):
    def test_a_string_with_no_contact_is_the_linear_string(self):
        n = 20000
        for f in (220.0, 1100.0):
            bk = sound_model._open_loss(f, SR, 0.3, 2.0)
            comp, lg = sound_model._loop_budget(f, SR, -0.12, bk, 2.0)
            a = sound_model._waveguide_string_jit(_pulse(n), f, SR, comp, -0.12, bk, lg, 5.0, 0.045, n)
            b = coupled.contact_string(_pulse(n), f, SR, comp, -0.12, bk, lg, 5.0, 0.045, 0.0, 0.0, 0.02, n)
            self.assertLess(float(np.max(np.abs(a - b))), 1e-9, f)

    def test_the_contact_moves_energy_into_the_upper_partials(self):
        t = np.arange(200) / SR
        pluck = np.zeros(int(1.0 * SR))
        pluck[:200] = (t / 0.0012) * np.exp(1 - t / 0.0012)                # the impact pulse of a 1.2 ms pluck

        def upper_db(contact, t0):
            rs = resonate.build_stage({'kind': 'waveguide', 'f1': 'note', 't60': 3.5, 't60_at_hz': 440, 'strings': 1,
                                       'stiffness': -0.12, 'strike_ratio': 0.15,
                                       'contact': contact, 'contact_offset': 0.1}, 146.8)    # the sitar's string
            y = sound_model.resonate(pluck, rs, SR, np.random.default_rng(1), vel_norm=0.8)
            seg = y[int(t0 * SR):int(t0 * SR) + 8192]
            s = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
            fr = np.fft.rfftfreq(len(seg), 1 / SR)
            lo = s[(fr > 0.5 * 146.8) & (fr < 5.5 * 146.8)].sum()
            hi = s[(fr > 5.5 * 146.8) & (fr < 20.5 * 146.8)].sum()
            return 10 * math.log10(hi / lo)
        for t0 in (0.05, 0.4):                                              # the attack and the ring
            self.assertGreater(upper_db(0.12, t0) - upper_db(0.0, t0), 4.0, t0)

    def test_still_modes_are_the_fixed_bank(self):
        n, ratios, d, g = 20000, np.array([1.0, 2.0, 3.0]), np.array([5.0, 8.0, 12.0]), np.array([1.0, 0.5, 0.3])
        y = coupled.sweep_modes(_pulse(n), 300.0, ratios, d, g, np.ones(n), SR)
        from scipy.signal import lfilter
        ref = np.zeros(n)
        for fn, dn, an in zip(300.0 * ratios, d, g):
            r, th = math.exp(-dn / SR), 2 * math.pi * fn / SR
            ref += an * lfilter([0.0, r * math.sin(th)], [1.0, -2 * r * math.cos(th), r * r], _pulse(n))
        self.assertLess(float(np.max(np.abs(y - ref))), 1e-6)

    def test_a_drooping_drum_starts_sharp_and_settles(self):
        rs = resonate.build_stage({'kind': 'modal', 'f1': 'note', 'ratios': [1.0], 't60': 1.0,
                                   'pitch_droop_cents': 100.0, 'droop_tau': 0.1}, 200.0)
        y = sound_model.resonate(_pulse(int(1.0 * SR)), rs, SR, np.random.default_rng(1), vel_norm=1.0)
        early, _ = v.pitch_of(y[200:200 + 2048], SR)
        late, _ = v.pitch_of(y[int(0.7 * SR):int(0.7 * SR) + 2048], SR)
        self.assertGreater(1200 * math.log2(early / 200.0), 40.0)
        self.assertLess(abs(1200 * math.log2(late / 200.0)), 5.0)

    def test_the_barrier_only_touches_what_crosses_it(self):
        t = np.arange(4410) / SR
        x = np.sin(2 * math.pi * 220 * t)
        y = coupled.barrier(x, 0.5, 0.7, 1.0, SR)  # a slow release, so the running peak holds the level between cycles
        x, y = x[441:], y[441:]                    # after the first cycles, once the running peak has the level
        below = x < 0.49
        self.assertTrue(np.allclose(x[below], y[below]))
        self.assertLess(float(y.max()), 0.51)


class Reeds(unittest.TestCase):
    def _reed(self, bore):
        return {'kind': 'instrument', 'name': 't', 'engine': 'instrument/2', 'range': [44, 96], 'sources': ['test'],
                'voices': [{'name': 'reed', 'excite': {'kind': 'blow'}, 'events': {'kind': 'continuous'},
                            'resonators': [{'kind': 'reed_bore', 'f1': 'note', 'bore': bore}]}]}

    def test_the_bore_sets_the_pitch_at_every_velocity(self):
        for bore in ('conical', 'cylindrical'):
            p = self._reed(bore)
            self.assertEqual(schema.problems(p), [])
            for midi in (48, 64, 80, 92):
                for vel in (35, 127):
                    y = render.render_note(p, midi, dur=0.6, vel=vel, seed=3).mean(axis=1)
                    cents, clarity = _cents(y, midi)
                    self.assertLess(abs(cents), 30.0, (bore, midi, vel, cents))
                    self.assertGreater(clarity, v.SCAN_MIN_CLARITY, (bore, midi, vel))

    def test_a_blow_needs_a_bore_and_a_bore_needs_a_blow(self):
        p = self._reed('conical')
        p['voices'][0]['resonators'] = [{'kind': 'formant', 'formants': [[1000, 300]]}]
        self.assertTrue(any('reed_bore' in m for m in schema.problems(p)))
        p = self._reed('conical')
        p['voices'][0]['excite'] = {'kind': 'periodic', 'f0': 'note'}
        self.assertTrue(any('blow' in m for m in schema.problems(p)))
        p = self._reed('oval')
        self.assertTrue(any('bore' in m for m in schema.problems(p)))


class Presets(unittest.TestCase):
    """Spot checks of the full-range scan (validate_world_instruments.py --scan) on the notes that used to fail."""

    def test_the_top_of_the_plucked_range_speaks(self):
        doc = v.load()
        by = {e['id']: e for e in doc['instruments']}
        for iid in ('harp_concert', 'koto', 'charango', 'steelpan', 'sitar', 'shehnai'):
            p = v.as_preset(by[iid])
            hi = p['range'][1]
            bad = [b for b in v.scan_preset(dict(p, range=[hi - 2, hi]), velocities=(35, 127), step=2)]
            self.assertEqual(bad, [], iid)

    def test_the_conical_reeds_hold_the_first_register(self):
        # with the reed at 0.2 of the loop these low and middle notes jumped to the octave
        doc = v.load()
        by = {e['id']: e for e in doc['instruments']}
        for iid, lo, hi in (('nadaswaram', 53, 60), ('suona', 57, 65), ('uilleann_pipes', 57, 65)):
            p = v.as_preset(by[iid])
            bad = v.scan_preset(dict(p, range=[lo, hi]), velocities=(35, 127), step=1)
            self.assertEqual(bad, [], iid)

    def test_no_entry_is_left_for_later(self):
        doc = v.load()
        self.assertEqual([e['id'] for e in doc['instruments']
                          if e['engine_synthesis_blueprint']['feasibility'] == 'closed_loop_future'], [])


if __name__ == '__main__':
    unittest.main()
