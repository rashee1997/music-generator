"""The AI guides ride inside each designer's example JSON (mixer-ui/api/guides.py) and must not promise
what the engine ignores."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mixer-ui', 'api'))

import guides


class GuideTests(unittest.TestCase):
    def test_every_kind_has_a_guide_with_every_section(self):
        for kind in guides.STRICTNESS:
            lines = guides.guide(kind)
            text = '\n'.join(lines)
            for section in ('GOAL', 'RESEARCH FIRST', 'CHOOSE', 'WRITE', 'RULES'):
                self.assertIn(section, text, f'{kind}: no {section}')

    def test_every_preset_kind_has_a_guide_and_a_template(self):
        import presets
        for kind in presets.KINDS:
            text = '\n'.join(guides.guide(kind))
            for section in ('WRITE', 'RULES'):
                self.assertIn(section, text, f'{kind}: no {section}')
            self.assertTrue(presets.load(kind, only=[presets.SKILL_PRESETS]), f'{kind}: no shipped template')
        self.assertEqual(guides.strictness('hybrids'), guides.STRICTNESS['hybrid'])   # a folder name reads as its kind

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            guides.guide('no_such_kind')

    def test_the_guide_lists_keys_the_engine_accepts(self):
        from instrument_engine import schema
        text = '\n'.join(guides.guide('model'))
        for k in ('range', 'voices', 'sources', 'excite.kind', 'resonators[].kind'):
            self.assertIn(k, text)
        for kind in schema.EXCITERS_V2:
            self.assertIn(kind, text)

    def test_the_strictness_is_the_engines_own(self):
        # vocals clamp and warn, sfx refuses: the guide says what the validator does
        self.assertIn('clamped', '\n'.join(guides.guide('vocal')))
        self.assertIn('unknown key is an error', '\n'.join(guides.guide('sfx')))

    def test_the_environment_guide_has_the_window_and_sfx_hits(self):
        text = '\n'.join(guides.guide('environment'))
        for k in ('start_s', 'end_s', 'fade_s', 'sfx_hits', 'at_s', 'gain_db'):
            self.assertIn(k, text)

    def test_singers_have_a_guide_like_the_other_kinds(self):
        text = '\n'.join(guides.guide('singers'))
        for section in ('GOAL', 'RESEARCH FIRST', 'CHOOSE', 'WRITE', 'RULES', 'NAMING'):
            self.assertIn(section, text)
        self.assertEqual(guides.guide('vocal_arrangements'), guides.guide('singers'))
        self.assertIn('error', guides.strictness('singers')[0])

    def test_an_example_is_named(self):
        text = '\n'.join(guides.guide('sfx', {'character': 'x'}, 'coin'))
        self.assertIn('"coin"', text)

    def test_the_sfz_rows_name_layer_span_and_engine(self):
        # A0: the sfz rows say which engine plays and which opcodes it skips, and the declared fields carry both
        # layer_span and engine (BLOCK_KEYS in sfz_render.py, registered in preset_schema).
        import preset_schema
        rows = {r['path']: r for r in preset_schema.fields('sfz')}
        self.assertIn('layer_span', rows)
        self.assertIn('engine', rows)
        lines = guides.sfz_lines()
        self.assertTrue(any('playing on' in l for l in lines), lines)


if __name__ == '__main__':
    unittest.main()
