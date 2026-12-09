"""hybrid_balance.py - the layer-level measurement of a hybrid, parameterised by the `hybrid_balance` mix section; and the model-range check."""
import copy
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import hybrid           # noqa: E402
import hybrid_balance   # noqa: E402
import mix_schema       # noqa: E402
import presets          # noqa: E402


def layer(source, gain, raw, slope=0.0, silent=(), gap=None):
    lo, hi = raw, raw + slope
    return dict(source=source, gain_db=gain, raw={45: lo, 110: hi}, silent_pitches=list(silent), gap_db=gap)


class Settings(unittest.TestCase):
    def test_the_measurement_numbers_are_data_not_code(self):
        sec = mix_schema.DEFAULTS['hybrid_balance']
        for key in ('probe_velocities', 'probe_pitch_fractions', 'fallback_range', 'probe_beats', 'probe_gap_beats', 'probe_bpm', 'probe_seed',
                    'probe_humanize', 'silent_db', 'slope_spread_warn_db', 'tolerance_db', 'anchor_layer'):
            self.assertIn(key, sec)
        self.assertEqual(mix_schema.validate({'hybrid_balance': {'tolerance_db': 3.0}}), [])

    def test_a_mix_preset_may_only_name_known_keys_and_sane_numbers(self):
        self.assertTrue(mix_schema.validate({'hybrid_balance': {'no_such_key': 1}}))
        self.assertTrue(mix_schema.validate({'hybrid_balance': {'tolerance_db': 99.0}}))

    def test_project_then_flag_override_the_shipped_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'presets', 'mix'))
            with open(os.path.join(d, 'presets', 'mix', 'x.json'), 'w') as f:
                json.dump(dict(name='x', character='test', carve_db=-4.0, max_boost_db=12.0,
                               hybrid_balance=dict(tolerance_db=4.0, probe_velocities=[30, 120])), f)
            cfg = hybrid_balance.settings(d)
            self.assertEqual(cfg['tolerance_db'], 4.0)
            self.assertEqual(cfg['probe_velocities'], [30, 120])
            self.assertEqual(cfg['silent_db'], mix_schema.DEFAULTS['hybrid_balance']['silent_db'])      # untouched keys keep the default
            cfg = hybrid_balance.settings(d, dict(probe_velocities=[60], tolerance_db=None))
            self.assertEqual(cfg['probe_velocities'], [60])
            self.assertEqual(cfg['tolerance_db'], 4.0)                                                    # None means "no override"


class Suggest(unittest.TestCase):
    def cfg(self, **kw):
        return dict(mix_schema.DEFAULTS['hybrid_balance'], **kw)

    def test_the_written_gap_becomes_the_measured_gap(self):
        res = {'lead': layer('sfz', -2.0, -40.0), 'support': layer('sf2', -9.0, -28.0)}   # written: support 7 dB under; raw: 12 dB hotter
        out = hybrid_balance.suggest(res, self.cfg())
        self.assertEqual(out['_anchor'], 'lead')
        self.assertEqual(out['lead']['suggested_gain_db'], -2.0)
        self.assertAlmostEqual(out['support']['suggested_gain_db'], -21.0)     # -9 - (raw gap 12): effective gap is now the written 7 dB
        eff_gap = out['lead']['mean_raw'] + (-2.0) - (out['support']['mean_raw'] + out['support']['suggested_gain_db'])
        self.assertAlmostEqual(eff_gap, 7.0, places=1)

    def test_running_the_tool_on_its_own_output_changes_nothing(self):
        first = hybrid_balance.suggest({'lead': layer('sfz', -2.0, -40.0), 'support': layer('sf2', -9.0, -28.0)}, self.cfg())
        applied = first['support']['suggested_gain_db']
        again = hybrid_balance.suggest({'lead': layer('sfz', -2.0, -40.0, gap=0.0),
                                        'support': layer('sf2', applied, -28.0, gap=first['support']['intent_gap_db'])}, self.cfg())
        self.assertEqual(again['support']['suggested_gain_db'], applied)
        self.assertTrue(again['support']['balanced'])
        self.assertEqual(again['support']['intent_gap_db'], -7.0)

    def test_a_stated_gap_beats_the_written_gain_difference(self):
        out = hybrid_balance.suggest({'lead': layer('sfz', -2.0, -40.0), 'support': layer('sf2', -30.0, -40.0, gap=-12.0)}, self.cfg())
        self.assertEqual(out['support']['intent_gap_db'], -12.0)
        self.assertEqual(out['support']['suggested_gain_db'], -14.0)

    def test_a_layer_already_in_tolerance_is_called_balanced(self):
        res = {'lead': layer('sfz', -2.0, -40.0), 'support': layer('sf2', -9.0, -40.5)}          # equal raw levels (0.5 off): the written 7 dB gap holds
        out = hybrid_balance.suggest(res, self.cfg(tolerance_db=1.5))
        self.assertTrue(out['support']['balanced'])
        out = hybrid_balance.suggest({'lead': layer('sfz', -2.0, -40.0), 'support': layer('sf2', -9.0, -28.0)}, self.cfg(tolerance_db=1.5))
        self.assertFalse(out['support']['balanced'])

    def test_the_anchor_is_a_parameter(self):
        res = {'a': layer('sfz', -2.0, -40.0), 'b': layer('sf2', -9.0, -28.0)}
        out = hybrid_balance.suggest(res, self.cfg(anchor_layer='b'))
        self.assertEqual(out['_anchor'], 'b')
        self.assertEqual(out['b']['suggested_gain_db'], -9.0)

    def test_a_layer_that_played_nothing_is_left_out_and_named(self):
        res = {'a': layer('sfz', -2.0, -40.0), 'b': dict(source='sf2', gain_db=-9.0, raw={45: None, 110: None}, silent_pitches=[93])}
        out = hybrid_balance.suggest(res, self.cfg())
        self.assertIsNone(out['b']['mean_raw'])
        self.assertIn('no probe pitch', hybrid_balance.report(out, [82, 93], self.cfg()))

    def test_a_silent_pitch_is_reported(self):
        res = {'a': layer('sfz', -2.0, -40.0, silent=[93]), 'b': layer('sf2', -9.0, -30.0)}
        text = hybrid_balance.report(hybrid_balance.suggest(res, self.cfg()), [82, 93], self.cfg())
        self.assertIn('plays nothing at MIDI [93]', text)

    def test_the_slope_warning_follows_the_threshold(self):
        res = {'a': layer('sfz', -2.0, -40.0, 15), 'b': layer('sf2', -9.0, -30.0, 7)}
        self.assertIn('apart in how much', hybrid_balance.report(hybrid_balance.suggest(copy.deepcopy(res), self.cfg(slope_spread_warn_db=6.0)),
                                                                 [60], self.cfg(slope_spread_warn_db=6.0)))
        self.assertNotIn('apart in how much', hybrid_balance.report(hybrid_balance.suggest(copy.deepcopy(res), self.cfg(slope_spread_warn_db=20.0)),
                                                                    [60], self.cfg(slope_spread_warn_db=20.0)))


class Apply(unittest.TestCase):
    def test_apply_writes_only_the_projects_own_preset(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'presets', 'hybrids'))
            path = os.path.join(d, 'presets', 'hybrids', 'demo.json')
            with open(path, 'w') as f:
                json.dump(dict(name='demo', layers=[dict(name='a', gain_db=-2.0), dict(name='b', gain_db=-9.0)]), f)
            res = hybrid_balance.suggest({'a': layer('sfz', -2.0, -40.0), 'b': layer('sf2', -9.0, -28.0)}, dict(mix_schema.DEFAULTS['hybrid_balance']))
            self.assertEqual(hybrid_balance.apply(res, 'hybrid:demo', d), path)
            doc = json.load(open(path))
            self.assertEqual([ly['gain_db'] for ly in doc['layers']], [-2.0, -21.0])
            self.assertTrue(doc['balance']['measured'])
            self.assertEqual([ly['gap_db'] for ly in doc['layers']], [0.0, -7.0])
            with self.assertRaises(SystemExit):
                hybrid_balance.apply(res, 'missing', d)

    def test_a_gain_outside_the_layer_range_is_refused_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'presets', 'hybrids'))
            with open(os.path.join(d, 'presets', 'hybrids', 'demo.json'), 'w') as f:
                json.dump(dict(name='demo', layers=[dict(name='a', gain_db=-2.0), dict(name='b', gain_db=-9.0)]), f)
            res = hybrid_balance.suggest({'a': layer('sfz', -2.0, -80.0), 'b': layer('sf2', -9.0, -10.0)}, dict(mix_schema.DEFAULTS['hybrid_balance']))
            with self.assertRaises(SystemExit):
                hybrid_balance.apply(res, 'demo', d)


class ModelRange(unittest.TestCase):
    def test_a_transposed_model_layer_outside_the_models_range_is_refused(self):
        p = copy.deepcopy(presets.exact('hybrids', 'glass_cello'))
        model = next(ly for ly in p['layers'] if ly['source'] == 'model')
        model['pitch_range'] = [20, 30]
        model['transpose'] = -24
        self.assertTrue(any('outside the model' in x for x in hybrid.problems(p)))


if __name__ == '__main__':
    unittest.main()
