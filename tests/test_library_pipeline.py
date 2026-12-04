#!/usr/bin/env python3
# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""The library pipeline and the model check: catalogue licences, the fetch gates, the ingested patch menu, and the
numbers that decide whether a modelled instrument can play the part it claims.

Nothing here touches the network or a downloaded library: the fetcher's decisions are tested at the function that
makes them, and the model check runs on the shipped presets.
"""
import json
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import library_catalog          # noqa: E402
import library_fetch            # noqa: E402
import library_ingest           # noqa: E402
import model_check              # noqa: E402


class CatalogueLicences(unittest.TestCase):
    def test_every_entry_declares_a_known_licence_class(self):
        cat = library_catalog.load()
        entries = cat['libraries'] if isinstance(cat, dict) else cat
        self.assertGreater(len(entries), 50)
        for e in entries:
            key = e.get('id') or e.get('name')
            self.assertIn('licence_class', e, key)
            self.assertIn(e['licence_class'], library_catalog.LICENCES, key)

    def test_unread_is_never_commercially_usable(self):
        r = library_catalog.rules('unread')
        self.assertFalse(r['commercial_ok'])
        self.assertFalse(r['bank_redistribute_ok'])

    def test_a_cc0_entry_can_be_redistributed_and_an_unread_one_cannot(self):
        self.assertTrue(library_catalog.rules('cc0')['bank_redistribute_ok'])
        self.assertTrue(library_catalog.rules('cc_by')['bank_redistribute_ok'])
        # SSO's Sampling Plus: music may be sold, the sample library may not be redistributed
        sp = library_catalog.rules('sampling_plus')
        self.assertTrue(sp['commercial_ok'])
        self.assertFalse(sp['bank_redistribute_ok'])

    def test_noncommercial_text_is_classified_unread_so_it_is_excluded(self):
        self.assertEqual(library_catalog.licence_class('CC BY-NC 4.0'), 'unread')
        self.assertEqual(library_catalog.licence_class('Creative Commons Attribution 4.0'), 'cc_by')

    def test_the_curated_entries_are_in_the_built_catalogue(self):
        entries = library_catalog.curated()          # {id: entry}
        cat = library_catalog.load()
        ids = {e.get('id') for e in (cat['libraries'] if isinstance(cat, dict) else cat)}
        self.assertGreater(len(entries), 3)
        for lid in entries:
            self.assertIn(lid, ids, f'{lid} is curated but missing from the built catalogue')


def _lib(lid, parts, mb, **over):
    e = {'id': lid, 'name': lid, 'description': ' '.join(parts), 'families': [], 'aliases': [],
         'licence_class': 'cc0', 'commercial_ok': True, 'bank_redistribute_ok': True,
         'parts': {p: {'what': p} for p in parts}, 'size': '%d MB' % mb, 'source_kind': 'git',
         'repo': 'https://example.invalid/' + lid}
    e.update(over)
    return e


class FetchGates(unittest.TestCase):
    def test_one_request_per_library_however_many_instruments(self):
        # a library is cloned once: asking for two instruments of the same library must not plan it twice
        doc = {'libraries': [_lib('a', ['cello', 'viola'], 300)]}
        picked, refused = library_fetch.plan(doc, ['cello', 'viola'], max_gb=5.0)
        self.assertEqual(len(picked), 1)
        self.assertEqual(sorted(picked[0][1]), ['cello', 'viola'])
        self.assertEqual(refused, [])

    def test_an_unread_licence_is_refused_with_the_page_to_read(self):
        doc = {'libraries': [_lib('x', ['cello'], 10, licence_class='unread', commercial_ok=True,
                                  homepage='https://example.invalid/x')]}
        picked, refused = library_fetch.plan(doc, ['cello'], max_gb=5.0)
        self.assertEqual(picked, [])
        self.assertIn('licence not read', refused[0][1])

    def test_a_library_over_the_budget_is_refused(self):
        doc = {'libraries': [_lib('big', ['cello'], 4000)]}
        picked, refused = library_fetch.plan(doc, ['cello'], max_gb=2.0)
        self.assertEqual(picked, [])
        self.assertIn('max-gb', refused[0][1])

    def test_a_bank_cannot_be_built_from_a_library_whose_licence_forbids_it(self):
        doc = {'libraries': [_lib('sso', ['cello'], 600, bank_redistribute_ok=False)]}
        picked, refused = library_fetch.plan(doc, ['cello'], max_gb=5.0, for_bank=True)
        self.assertEqual(picked, [])
        self.assertIn('redistribut', refused[0][1])

    def test_a_word_no_library_covers_is_refused_not_guessed(self):
        doc = {'libraries': [_lib('a', ['cello'], 100)]}
        picked, refused = library_fetch.plan(doc, ['theremin'], max_gb=5.0)
        self.assertEqual(picked, [])
        self.assertTrue(refused)


class IngestedPatches(unittest.TestCase):
    def test_the_patch_menu_is_relative_to_the_entry_folder(self):
        patches = [{'sfz': 'ganjo/ganjo.sfz', 'family': 'plucked', 'vel_layers': 1, 'keyswitch': False,
                    'release': False, 'rr': True, 'range': [38, 71]}]
        idx = library_ingest.patches_index(patches, 'ganjo')
        self.assertEqual(idx['plucked'][0]['patch'], 'ganjo.sfz')

    def test_a_sustained_patch_is_offered_before_a_short_one(self):
        patches = [{'sfz': 'lib/x/stacc.sfz', 'family': 'bowed'},
                   {'sfz': 'lib/x/sustain.sfz', 'family': 'bowed'},
                   {'sfz': 'lib/x/legato_sustain.sfz', 'family': 'bowed', 'vel_layers': 3}]
        idx = library_ingest.patches_index(patches, 'lib')
        self.assertEqual(len(idx['bowed']), 3)
        self.assertEqual(idx['bowed'][-1]['patch'], 'x/stacc.sfz')      # the short one is last
        self.assertTrue(all('sustain' in p['articulations'] for p in idx['bowed'][:2]))

    def test_a_family_the_sfzlib_vocabulary_rejects_is_mapped(self):
        self.assertEqual(library_ingest.families_for_sfzlib({'bowed': 3}), ['strings'])
        self.assertEqual(library_ingest.families_for_sfzlib({'blown_reed': 2}), ['woodwinds'])
        self.assertEqual(library_ingest.families_for_sfzlib({}), ['synth'])


class ModelLaws(unittest.TestCase):
    def test_every_shipped_model_declares_a_family(self):
        import glob
        names = [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(
            ROOT, 'references', 'data', 'presets', 'instruments', '*.json')) if not os.path.basename(f).startswith('_')]
        self.assertGreater(len(names), 10)
        for n in names:
            with open(os.path.join(ROOT, 'references', 'data', 'presets', 'instruments', n + '.json')) as fh:
                p = json.load(fh)
            self.assertTrue(p.get('family'), f'{n} declares no family, so no velocity law or air applies to it')

    def test_a_hard_blown_note_is_measurably_brighter(self):
        # the rolloff law: a periodic source's harmonic roll-off steepens at low velocity, so the above-2 kHz energy
        # must rise with velocity. This is the defect that made every blown preset read 0.0 dB.
        res = model_check.check('clarinet')
        self.assertTrue(res['ok'], res.get('fails'))
        self.assertGreater(res['velocity_brightness_db'], 1.5)

    def test_a_struck_model_stops(self):
        res = model_check.check('marimba')
        self.assertTrue(res['ok'], res.get('fails'))
        self.assertFalse(res['sustain'])

    def test_the_contact_pulse_has_no_spectral_notch(self):
        # the 1-cos pulse had a null at 1/tau; with tau_shorten the null moved with velocity and thinned a note whose
        # fundamental sat on it. The gamma pulse must be smooth across the band.
        import phys_core.excite as ex
        tau = 1.0 / 1244.0
        p = ex.impact_pulse(tau, 44100, 8192)
        sp = np.abs(np.fft.rfft(p, n=8192))
        f = np.fft.rfftfreq(8192, 1 / 44100)
        band = (f > 200) & (f < 6000)
        # no point in the audible band may be more than 30 dB below its local neighbourhood
        s = np.convolve(sp, np.ones(9) / 9, mode='same')
        dip = sp[band] / (s[band] + 1e-30)
        self.assertGreater(float(dip.min()), 10 ** (-30 / 20), 'the contact pulse has a deep notch in the band')


if __name__ == '__main__':
    unittest.main()
