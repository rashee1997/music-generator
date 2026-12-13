# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Soft, intimate vocal delivery (references/instruments-and-vocals/vocal-engine.md section 5c).

Measured on the signal, same seed before/after, never on the config that asked for it:

  * consonant softness gains lower burst/aspiration/fricative level (and fricative length)
  * a note's own `breath` is honoured mid-phrase (it used to be read from the first note only)
  * portamento grows with the interval, a step does not
  * a presence dip darkens a loud note (centroid falls) without moving its level
  * timing wander widens the timing spread; phrase-final lengthening extends the group-last note
  * `syl` / `breath` survive the humanizer and the designer audition note parser
  * shipped defaults are neutral, and `phrasing.amount = 0` still reproduces the previous phrase

None of this proves the result *sounds* intimate: that needs ears (`listen.py`), which these tests do not have.
"""
import copy
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'scripts'), os.path.join(HERE, '..', 'mixer-ui', 'api')]
from vocal_engine import config, data                          # noqa: E402
from vocal_engine import performance as pf                     # noqa: E402
from vocal_engine.consonant import render as consonant_render  # noqa: E402
from vocal_engine.utils import rms                             # noqa: E402

SR = 22050


def _cfg(amount=None, **sections):
    c = data.defaults()
    if amount is not None:
        c['phrasing']['amount'] = amount
    for name, block in sections.items():
        c[name].update(block)
    return c


def _phrase(notes, cfg, seed=4):
    return pf.render_phrase(notes, SR, np.random.default_rng(seed), cfg)


def _band_ratio(sig, a, b, hz=4000.0):
    x = np.asarray(sig[a:b]) * np.hanning(b - a)
    spec = np.abs(np.fft.rfft(x))
    fr = np.fft.rfftfreq(len(x), 1.0 / SR)
    return float(spec[fr > hz].sum() / (spec.sum() + 1e-20))


def _centroid(sig, a, b):
    x = np.asarray(sig[a:b]) * np.hanning(b - a)
    spec = np.abs(np.fft.rfft(x))
    fr = np.fft.rfftfreq(len(x), 1.0 / SR)
    return float((spec * fr).sum() / (spec.sum() + 1e-20))


def _glide_width(r, p_lo, p_hi):
    """Samples spent between the two note pitches (inside a +-0.3 st corridor) around the join."""
    bd = int(r['s'][1])
    seg = np.asarray(r['f0'])[max(bd - 6000, 0):bd + 6000]
    midi = 69.0 + 12.0 * np.log2(np.maximum(seg, 1.0) / 440.0)
    return int(np.sum((midi > p_lo + 0.3) & (midi < p_hi - 0.3)))


class NeutralDefaults(unittest.TestCase):
    def test_shipped_defaults_are_neutral(self):
        d = data.defaults()
        cn = d['consonants']
        for k in ('burst_gain', 'aspiration_gain', 'voiced_gain', 'fricative_gain', 'fricative_dur'):
            self.assertEqual(cn[k], 1.0, k)
        self.assertEqual(cn['softness_db'], 0.0)
        self.assertEqual(d['dynamics']['presence_dip_db'], 0.0)
        self.assertEqual(d['source']['breath_level_coupling'], 0.0)
        self.assertEqual(d['source']['breath_phrase_end'], 0.0)
        self.assertEqual(d['performance']['portamento_interval_ms'], 0.0)
        self.assertEqual(d['articulation']['onset_scoop_cents'], 0.0)
        self.assertEqual(d['phrasing']['timing']['wander_ms'], 0.0)
        self.assertEqual(d['phrasing']['timing']['final_lengthen_frac'], 0.0)

    def test_soft_profiles_resolve_without_warnings(self):
        for name in ('intimate', 'gentle', 'melancholic', 'ethereal'):
            cfg, warn = config.resolve(dict(expression=name))
            self.assertEqual(warn, [], name)
            self.assertLess(cfg['consonants']['softness_db'], 0.0, name)
            self.assertGreater(cfg['dynamics']['presence_dip_db'], 0.0, name)

    def test_amount_zero_ignores_the_new_terms(self):
        notes = [dict(t=0.0, dur=1.0, p=60, v=80), dict(t=1.0, dur=1.0, p=64, v=85),
                 dict(t=3.0, dur=1.0, p=62, v=80)]
        plain = _cfg(amount=0.0)
        soft = _cfg(amount=0.0, source=dict(breath_level_coupling=0.9, breath_phrase_end=0.5))
        soft['phrasing']['timing'].update(wander_ms=20.0, final_lengthen_frac=0.4)
        a, b = _phrase(notes, plain), _phrase([dict(n, breath=0.3) for n in notes], soft)
        self.assertTrue(np.array_equal(a['s'], b['s']))
        self.assertTrue(np.array_equal(a['e'], b['e']))
        self.assertLess(float(np.max(np.abs(b['timing_ms']))), 1e-9)


class ConsonantSoftness(unittest.TestCase):
    def _pair(self, code, **soft):
        cn = dict(data.defaults()['consonants'])
        a, _ = consonant_render(code, cn, SR, np.random.default_rng(7))
        cn.update(soft)
        b, _ = consonant_render(code, cn, SR, np.random.default_rng(7))
        return a, b

    def test_stop_burst_and_aspiration_get_quieter(self):
        a, b = self._pair('t', burst_gain=0.5, aspiration_gain=0.5)
        self.assertLess(float(rms(b)), 0.65 * float(rms(a)))

    def test_fricative_gets_quieter_and_shorter(self):
        a, b = self._pair('sh', fricative_gain=0.5, fricative_dur=0.5)
        self.assertLess(float(rms(b)), 0.65 * float(rms(a)))
        self.assertLess(len(b), 0.7 * len(a))

    def test_per_inventory_row_override_wins(self):
        cn = dict(data.defaults()['consonants'])
        inv = copy.deepcopy(cn['inventory'])
        inv['sh']['fricative_gain_db'] = -12.0
        cn['inventory'] = inv
        a, _ = consonant_render('sh', dict(data.defaults()['consonants']), SR, np.random.default_rng(7))
        b, _ = consonant_render('sh', cn, SR, np.random.default_rng(7))
        self.assertLess(float(rms(b)), 0.4 * float(rms(a)))


class BreathContour(unittest.TestCase):
    NOTES = [dict(t=0.0, dur=1.0, p=62, v=80), dict(t=1.0, dur=1.0, p=64, v=76),
             dict(t=2.0, dur=1.0, p=65, v=84)]

    def test_mid_phrase_breath_is_honoured(self):
        base = _phrase(self.NOTES, _cfg(amount=0.0))
        wet = [dict(n) for n in self.NOTES]
        wet[0]['breath'] = wet[2]['breath'] = 0.02
        wet[1]['breath'] = 0.30
        r = _phrase(wet, _cfg(amount=0.0))
        ratios = []
        for sig in (base['signal'], r['signal']):
            row = []
            for a, b in zip(r['s'], r['e']):
                row.append(_band_ratio(sig, a + int(0.3 * (b - a)), a + int(0.8 * (b - a))))
            ratios.append(row)
        self.assertGreater(ratios[1][1], 2.0 * ratios[0][1])       # the breathy note gained air
        self.assertLess(ratios[1][0], ratios[0][0])                # the dry neighbours did not

    def test_level_coupling_makes_soft_notes_breathier(self):
        # coupling is amount-gated like every phrasing term, and multiplies the note's own breath base
        notes = [dict(t=0.0, dur=1.5, p=62, v=45, breath=0.2), dict(t=1.5, dur=1.5, p=64, v=120, breath=0.2)]
        plain = _phrase(notes, _cfg(amount=1.0))
        coup = _phrase(notes, _cfg(amount=1.0, source=dict(breath_level_coupling=1.2)))
        def ratio(r, i):
            a, b = r['s'][i], r['e'][i]
            return _band_ratio(r['signal'], a + int(0.3 * (b - a)), a + int(0.8 * (b - a)))
        self.assertGreater(ratio(coup, 0) / max(ratio(plain, 0), 1e-9), 1.3)   # quiet note: more air
        self.assertLess(ratio(coup, 1), ratio(plain, 1))                        # loud note: clearer


class PresenceDip(unittest.TestCase):
    def test_loud_note_darkens_without_changing_level(self):
        notes = [dict(t=0.0, dur=2.0, p=62, v=127)]
        plain = _phrase(notes, _cfg(amount=0.0))
        dip = _phrase(notes, _cfg(amount=0.0, dynamics=dict(presence_dip_db=8.0, presence_dip_start=0.5)))
        a = int(plain['s'][0]) + 1000
        b = a + 6000
        self.assertLess(_centroid(dip['signal'], a, b), 0.93 * _centroid(plain['signal'], a, b))
        self.assertAlmostEqual(float(rms(dip['signal'][a:b])), float(rms(plain['signal'][a:b])), delta=0.15 * float(rms(plain['signal'][a:b])))


class PortamentoByInterval(unittest.TestCase):
    def _pair(self, p1):
        notes = [dict(t=0.0, dur=1.0, p=60, v=80), dict(t=1.0, dur=1.0, p=p1, v=80)]
        off = _phrase(notes, _cfg(amount=0.0))
        on = _phrase(notes, _cfg(amount=0.0, performance=dict(portamento_interval_ms=15.0)))
        return _glide_width(off, 60, p1), _glide_width(on, 60, p1)

    def test_octave_glides_longer_when_enabled(self):
        off, on = self._pair(72)
        self.assertGreater(on, off)

    def test_step_does_not_change(self):
        off, on = self._pair(62)
        self.assertEqual(off, on)


class TimingWanderAndFinalLengthening(unittest.TestCase):
    LINE = [dict(t=i * 0.25, dur=0.2, p=60 + (i % 8), v=80) for i in range(24)]

    def test_wander_widens_timing_spread(self):
        base = _cfg(amount=1.0)
        wet = _cfg(amount=1.0)
        wet['phrasing']['timing']['wander_ms'] = 25.0
        off = np.mean([np.std(_phrase(self.LINE, base, seed=s)['timing_ms'][1:]) for s in (5, 6, 8)])
        on = np.mean([np.std(_phrase(self.LINE, wet, seed=s)['timing_ms'][1:]) for s in (5, 6, 8)])
        self.assertGreater(on, 1.15 * off)

    def test_final_lengthening_extends_group_last_note_only(self):
        notes = [dict(t=0.0, dur=1.0, p=60, v=80), dict(t=1.0, dur=1.0, p=62, v=80),
                 dict(t=3.0, dur=1.0, p=64, v=80)]
        plain = _phrase(notes, _cfg(amount=1.0))
        wet_cfg = _cfg(amount=1.0)
        wet_cfg['phrasing']['timing']['final_lengthen_frac'] = 0.5
        wet = _phrase(notes, wet_cfg)
        # notes 0-1 are one legato group, so note 1 is the group-final note and alone grows
        self.assertGreater(int(wet['e'][1]) - int(wet['s'][1]), int(plain['e'][1]) - int(plain['s'][1]))
        self.assertEqual(int(wet['e'][0]) - int(wet['s'][0]), int(plain['e'][0]) - int(plain['s'][0]))
        self.assertLess(int(wet['e'][1]), int(wet['s'][2]))


class NoteExtrasSurviveThePipeline(unittest.TestCase):
    def test_expand_syllable(self):
        ev = pf.expand_syllable(dict(syl='sha', p=60), data.defaults())
        self.assertEqual(ev['consonant'], 'sh')
        self.assertEqual(ev['vowel'], 'a')

    def test_humanizer_passes_syllable_and_breath_through(self):
        import humanize as hz
        tm = hz.tempo_map_for(dict(bpm=96, tracks=[]), seed=1)
        notes = [dict(t=0.0, d=1.0, p=62, v=0.5, syl='la', breath=0.18),
                 dict(t=1.0, d=1.0, p=64, v=0.5, syl='sha', breath=0.1)]
        ev = hz.humanize_track(notes, tm, 'natural', role='melody', seed=3)
        by_syl = {e.get('syl'): e for e in ev}
        self.assertIn('la', by_syl)
        self.assertAlmostEqual(float(by_syl['la']['breath']), 0.18)
        self.assertIn('sha', by_syl)

    def test_audition_note_parser_validates_extras(self):
        import designer
        ok = designer._audition_note(0, 1, 60, 0.5, {'syl': 'la', 'breath': 0.2}, 'x')
        self.assertEqual(ok['syl'], 'la')
        for bad in ({'syl': ''}, {'breath': 'x'}, {'nope': 1}):
            with self.assertRaises(ValueError):
                designer._audition_note(0, 1, 60, 0.5, bad, 'x')


if __name__ == '__main__':
    unittest.main()
