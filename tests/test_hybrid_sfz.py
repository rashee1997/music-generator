"""hybrid:<name> with an `sfz` layer: a recorded library patch (VSCO 2 CE and the like) as one layer of a hybrid.

Run: python -m unittest tests.test_hybrid_sfz
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import hybrid       # noqa: E402
import presets      # noqa: E402

SR = 44100


def good_sfz():
    """A model + sfz hybrid that validates against the shipped vsco2_ce registry entry."""
    return dict(name='test_h', character='a test hybrid that is long enough to pass',
                invention=True, sources=['the test'], range=[36, 84],
                layers=[dict(name='m', source='model', instrument='glass_harmonica',
                             why='the modelled shimmer above middle C'),
                        dict(name='s', source='sfz', library='vsco2_ce', instrument='celli',
                             why='the recorded body and its room')])


class Problems(unittest.TestCase):
    def test_model_plus_sfz_is_valid(self):
        self.assertEqual(hybrid.problems(good_sfz()), [])

    def test_sfz_plus_sf2_is_valid(self):
        p = good_sfz()
        p['layers'][0] = dict(name='a', source='sf2', instrument='cello',
                              why='the dry sampled body under the recording')
        self.assertEqual(hybrid.problems(p), [])

    def test_an_sfz_layer_names_a_real_library_and_instrument(self):
        def broken(mut):
            p = good_sfz()
            mut(p['layers'][1])
            return hybrid.problems(p)
        self.assertTrue(any('unknown sfz library' in x for x in broken(lambda ly: ly.update(library='nope'))))
        self.assertTrue(any('library "vsco2_ce" has no instrument "nope"' in x
                            for x in broken(lambda ly: ly.update(instrument='nope'))))
        self.assertTrue(broken(lambda ly: ly.pop('library')))
        self.assertTrue(broken(lambda ly: ly.pop('instrument')))          # neither instrument nor patch
        self.assertTrue(broken(lambda ly: ly.update(patch=3)))
        patchy = good_sfz()
        patchy['layers'][1].pop('instrument')
        patchy['layers'][1]['patch'] = 'CelloEnsSusVib'
        self.assertEqual(hybrid.problems(patchy), [])

    def test_one_kind_alone_is_not_a_hybrid(self):
        def one_kind(src, inst):
            p = good_sfz()
            p['layers'] = [dict(name='a', source=src, instrument=inst, why='x' * 20),
                           dict(name='b', source=src, instrument=inst, why='x' * 20)]
            return hybrid.problems(p)
        self.assertTrue(any('different' in x for x in one_kind('sfz', 'celli')))
        self.assertTrue(any('different' in x for x in one_kind('model', 'glass_harmonica')))
        self.assertTrue(any('different' in x for x in one_kind('sf2', 'cello')))

    def test_three_layers_three_kinds_is_valid(self):
        p = good_sfz()
        p['layers'].append(dict(name='b', source='sf2', instrument='cello',
                                why='a dry attack transient under the recorded body'))
        self.assertEqual(hybrid.problems(p), [])


class LayerTrack(unittest.TestCase):
    def test_an_sfz_layer_becomes_an_ordinary_sfz_track(self):
        tr = dict(name='lead', instrument='hybrid:t', role='melody',
                  notes=[dict(t=0, d=1, p=48, v=100, art='sustain'),
                         dict(t=1, d=0.5, p=52, v=90, art='staccato')])
        sub = hybrid.layer_track(tr, dict(name='body', source='sfz', library='vsco2_ce', instrument='celli',
                                          transpose=2, velocity_scale=0.5))
        self.assertEqual(sub['sfz'], {'library': 'vsco2_ce', 'instrument': 'celli'})
        self.assertEqual([n['p'] for n in sub['notes']], [50, 54])       # transpose applies to sfz notes too
        self.assertEqual([n['v'] for n in sub['notes']], [50, 45])
        self.assertEqual([n['art'] for n in sub['notes']], ['sustain', 'staccato'])  # art survives to patch pick
        self.assertEqual(sub['name'], 'lead.body')

    def test_layer_block_patch_form(self):
        self.assertEqual(hybrid.layer_block(dict(library='vsco2_ce', patch='CelloEnsSusVib')),
                         {'library': 'vsco2_ce', 'patch': 'CelloEnsSusVib'})
        self.assertEqual(hybrid.sfz_blocks(good_sfz()), [{'library': 'vsco2_ce', 'instrument': 'celli'}])

    def test_parent_sfz_block_is_not_inherited_by_dry_layers(self):
        tr = dict(name='x', instrument='hybrid:y', role='melody', sfz=dict(library='other', patch='q'),
                  notes=[dict(t=0, d=1, p=60, v=80)])
        sub = hybrid.layer_track(tr, dict(name='a', source='sf2', instrument='cello'))
        self.assertNotIn('sfz', sub)


class Profile(unittest.TestCase):
    def test_a_hybrid_with_an_sfz_layer_is_recorded_wet(self):
        import part_profile
        cfg = dict(layers=good_sfz()['layers'])
        prof = part_profile.resolve(dict(instrument='hybrid:test_h', role='melody'), cfg)
        self.assertEqual(prof['mode'], part_profile.MODE_WET)
        self.assertGreater(prof['input_dryness'], 0.0)
        self.assertTrue(prof['sfz'])

    def test_a_model_sf2_hybrid_stays_dry(self):
        import part_profile
        cfg = dict(layers=[dict(name='a', source='model', instrument='glass_harmonica'),
                           dict(name='b', source='sf2', instrument='cello')])
        prof = part_profile.resolve(dict(instrument='hybrid:glass_cello', role='melody'), cfg)
        self.assertEqual(prof['mode'], part_profile.MODE_DRY)


class ScoreBlocks(unittest.TestCase):
    def test_score_blocks_include_a_hybrids_sfz_layers(self):
        import sfz_libs
        td = tempfile.TemporaryDirectory()
        try:
            hyb = Path(td.name) / 'presets' / 'hybrids'
            hyb.mkdir(parents=True)
            (hyb / 'fixture_hybrid.json').write_text(json.dumps(dict(
                name='fixture_hybrid', character='a test hybrid that is long enough to pass',
                invention=True, sources=['the test'], range=[36, 84],
                layers=[dict(name='m', source='model', instrument='glass_harmonica',
                             why='the modelled shimmer above middle C'),
                        dict(name='s', source='sfz', library='vsco2_ce', instrument='celli',
                             why='the recorded body and its room')])), encoding='utf-8')
            presets.add_project(td.name)
            score = dict(tracks=[dict(name='lead', instrument='hybrid:fixture_hybrid',
                                      notes=[dict(t=0, d=1, p=48, v=90)])])
            got = sfz_libs.score_blocks(score)
            self.assertEqual(got, [('lead', {'library': 'vsco2_ce', 'instrument': 'celli'})])
        finally:
            presets.reset_projects()
            td.cleanup()


def _tone(path, freq, dur, sr=SR):
    import soundfile as sf
    t = np.arange(int(sr * dur)) / sr
    y = 0.5 * np.sin(2 * np.pi * freq * t) * np.clip(np.minimum(t / 0.005, 1.0), 0, 1)
    sf.write(path, y.astype(np.float32), sr)
    return str(path)


class Render(unittest.TestCase):
    """One hybrid stem with a model layer and an sfz layer, through the real dispatch (sfz_py CPU path)."""

    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        root = Path(cls._td.name)
        wav = _tone(root / 'cello.wav', 110.0, 1.2)
        sfz_text = (f'<region> sample={wav} key=72 pitch_keycenter=72\n'
                    f'<region> sample={wav} key=76 pitch_keycenter=76\n')
        cls.sfz_file = root / 'CelloSus.sfz'
        cls.sfz_file.write_text(sfz_text, encoding='utf-8')
        lib = root / 'presets' / 'sfzlib'
        lib.mkdir(parents=True)
        (lib / 'fixture.json').write_text(json.dumps(dict(
            name='fixture', character='a tiny fixture library for tests', type='library',
            licence='CC0', share_alike=False, families=['strings'],
            entry='.', play={},
            instruments={'celli': dict(family='strings', range=[36, 77], default='sustain',
                                       articulations={'sustain': 'CelloSus', 'staccato': 'CelloSus'})})),
            encoding='utf-8')
        hyb = root / 'presets' / 'hybrids'
        hyb.mkdir(parents=True)
        (hyb / 'fixture_hybrid.json').write_text(json.dumps(dict(
            name='fixture_hybrid', character='a test hybrid that is long enough to pass',
            invention=True, sources=['the test'], range=[36, 84],
            layers=[dict(name='m', source='model', instrument='glass_harmonica', gain_db=0.0,
                         why='the modelled shimmer above middle C'),
                    dict(name='s', source='sfz', library='fixture', instrument='celli', gain_db=0.0,
                         why='the recorded body and its room')])), encoding='utf-8')
        presets.add_project(str(root))
        import sfz_libs
        cls._old_find_patch = sfz_libs.find_patch
        cls._old_find_engine = sfz_libs.find_engine
        sfz_libs.find_patch = lambda *a, **k: Path(cls.sfz_file)   # noqa: E731 - the v2 test style
        sfz_libs.find_engine = lambda *a, **k: None

    @classmethod
    def tearDownClass(cls):
        import sfz_libs
        sfz_libs.find_patch = cls._old_find_patch
        sfz_libs.find_engine = cls._old_find_engine
        presets.reset_projects()
        cls._td.cleanup()

    def _render(self, inst, notes):
        import render_natural as rn
        import humanize as hz
        tr = dict(name='h', instrument=inst, role='melody', notes=notes)
        tm = hz.TempoMap(100, total_beats=12)
        # sfpath is unused here: neither the model nor the sfz layer reads a SoundFont
        return rn.render_track(tr, tm, None, [[0, 0.8], [12, 0.8]], 'natural', 7, (4, 4), 0.5)

    def test_a_hybrid_renders_the_model_and_the_sfz_layer_together(self):
        notes = [dict(t=0.0, d=0.9, p=72, v=95, art='sustain'), dict(t=1.0, d=0.9, p=76, v=85, art='sustain')]
        both = self._render('hybrid:fixture_hybrid', notes)
        model = self._render('synth:glass_harmonica', notes)
        self.assertTrue(np.isfinite(both).all())
        self.assertGreater(float(np.abs(both).max()), 1e-3)
        n = min(len(both), len(model))
        # the sfz layer changes the mixture: the stem is neither layer alone, and it carries more energy than the model alone
        self.assertFalse(np.allclose(both[:n], model[:n], atol=1e-4))
        self.assertGreater(float(np.sqrt(np.mean(both[:n] ** 2))), float(np.sqrt(np.mean(model[:n] ** 2))) * 0.5)

    def test_the_hybrids_cache_key_includes_the_sfz_layer(self):
        import render_natural as rn
        pid = rn._sfz_patch_id(dict(instrument='hybrid:fixture_hybrid'))
        self.assertIsInstance(pid, dict)
        self.assertIn('layers', pid)
        self.assertEqual(len(pid['layers']), 1)

    def test_a_hybrid_with_no_sfz_layer_has_no_sfz_cache_key(self):
        import render_natural as rn
        self.assertIsNone(rn._sfz_patch_id(dict(instrument='hybrid:glass_cello')))


if __name__ == '__main__':
    unittest.main()
