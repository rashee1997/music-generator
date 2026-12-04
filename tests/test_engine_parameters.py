"""The engine's starting values are data (references/data/presets/engine/engine.json): the humanizer, the SoundFont
renderer and the family treatments read them through scripts/engine_data.py, and a project's own file of the same
name overrides only the keys it names. A misspelled key is refused rather than silently ignored."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import engine_data  # noqa: E402
import family_dsp  # noqa: E402
import humanize_engine.config as hcfg  # noqa: E402
import presets  # noqa: E402
import render_natural as rn  # noqa: E402


def _project(name, doc):
    """A temporary project whose presets/<name>/<name>.json is `doc`."""
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'presets', name))
    with open(os.path.join(d, 'presets', name, name + '.json'), 'w', encoding='utf-8') as fh:
        json.dump(doc, fh)
    return d


class TestEnginePreset(unittest.TestCase):
    def test_every_block_states_its_provenance(self):
        doc = engine_data.load('engine')
        blocks = [k for k in doc if not k.startswith('_') and k != 'character']
        self.assertEqual(sorted(blocks), ['dsp', 'family', 'humanize', 'instrument', 'render'])
        for k in blocks:
            self.assertTrue(str(doc[k].get('provenance', '')).strip(), f'{k} has no provenance')

    def test_the_humanizer_reads_its_tables(self):
        data = engine_data.block('engine', 'humanize')
        self.assertEqual(hcfg.PRESETS, data['presets'])
        self.assertEqual(hcfg.TIMING, data['timing'])
        self.assertEqual(hcfg.JUST[1], data['just']['1'])
        self.assertEqual(hcfg.DRUM_PUSH[38], data['drum_push']['38'])
        self.assertEqual(hcfg.DRUM_LIMB[35], 'kick')
        self.assertEqual(hcfg.SWING_FLOOR_S, data['swing']['floor_s'])
        self.assertEqual(list(hcfg.VEL_LEAD_WORDS), data['vel_lead_words'])
        self.assertEqual(hcfg.resolve('loose')['timing_ms'], data['presets']['loose']['timing_ms'])

    def test_the_renderer_reads_its_numbers(self):
        data = engine_data.block('engine', 'render')
        self.assertEqual(rn.DYN_RANGE_DB, data['dyn_range_db'])
        self.assertEqual(rn.CONTROL_STEP_S, data['control_step_s'])
        self.assertEqual(rn.GLIDE_S, data['glide_s'])
        self.assertEqual(rn.PLUCK_TAIL_S, data['pluck_tail_s'])
        self.assertEqual(rn.VIBRATO_DEFAULT['flute'], tuple(data['vibrato_default']['flute']))
        self.assertEqual(rn.ALT_KEY[60], tuple(data['alt_key']['60']))
        self.assertEqual(sorted(rn.SINGLE_HIT), sorted(data['single_hit']))
        fam = engine_data.block('engine', 'family')
        self.assertEqual(family_dsp.NOISE_BANDS['bow'], tuple(fam['noise_bands']['bow']))
        import dsp
        import instrument_engine.render as inst_render
        self.assertEqual(dsp._TILT, engine_data.block('engine', 'dsp')['dynamic_tilt'])
        self.assertEqual(inst_render._RAMP, engine_data.block('engine', 'instrument')['ramp'])

    def test_no_module_keeps_a_copy_of_a_parameter(self):
        before = rn.lvl2cc(0.5)
        old = rn.DYN_RANGE_DB
        try:
            rn.DYN_RANGE_DB = old * 2.0
            self.assertLess(rn.lvl2cc(0.5), before)     # the curve reads the module value, not a local copy
        finally:
            rn.DYN_RANGE_DB = old

    def test_a_project_override_reaches_the_module(self):
        d = _project('engine', {'humanize': {'timing': {'anticipate_ms': 3.0}}, 'render': {'glide_s': 0.2}})
        code = ('import sys; sys.path.insert(0, %r); import presets; presets.add_project(%r); '
                'import humanize_engine.config as c, render_natural as rn; '
                'print(c.TIMING["anticipate_ms"], c.TIMING["bar_breath_ms"], c.SWING_FLOOR_S, rn.GLIDE_S)'
                % (os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'), d))
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(float(out[0]), 3.0)          # the project's value
        self.assertEqual(float(out[1]), 18.0)         # only the named key moved
        self.assertEqual(float(out[2]), 0.095)
        self.assertEqual(float(out[3]), 0.2)          # a second block, in a fresh process

    def test_a_misspelled_override_is_refused(self):
        d = _project('engine', {'render': {'dyn_range_dbb': 20.0}})
        root = os.path.join(d, 'presets')
        presets.PROJECT_ROOTS.append(root)
        try:
            with self.assertRaises(ValueError) as ctx:
                engine_data.block('engine', 'render')
            self.assertIn('dyn_range_dbb', str(ctx.exception))
        finally:
            presets.PROJECT_ROOTS.remove(root)
        self.assertEqual(len(engine_data.problems('engine', d)), 1)

    def test_the_scaffolded_template_validates(self):
        """setup_project.py writes this shape: documentation keys plus empty blocks, and it passes `check`."""
        d = _project('engine', {'character': 'x', 'note': 'y', 'render': {}, 'humanize': {}})
        self.assertEqual(engine_data.problems('engine', d), [])


if __name__ == '__main__':
    unittest.main()
