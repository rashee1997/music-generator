"""Compatibility checks for shared scripts modules moved behind the root import paths."""
import importlib
import os
import sys
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

MOVED_MODULES = {
    'affect': 'music_analysis',
    'auditory': 'music_analysis',
    'expectation': 'music_analysis',
    'realism_cinema': 'music_analysis',
    'mpe': 'composition',
    'patterns': 'composition',
    'film_layout': 'media',
    'film_sections': 'media',
    'dsp': 'mixing',
    'family_dsp': 'mixing',
    'live_fx': 'mixing',
    'loudness': 'mixing',
    'mix_context': 'mixing',
    'part_profile': 'mixing',
    'channel_qa': 'quality',
    'chem_rows': 'quality',
    'cut_windows': 'quality',
    'ear_rows': 'quality',
    'gate_audio': 'quality',
    'gate_checks': 'quality',
    'gate_clock': 'quality',
    'gate_report': 'quality',
    'lint_coverage': 'quality',
    'mics_gate': 'quality',
    'spatial_choice_gate': 'quality',
    'spatial_gate': 'quality',
    'stem_cache': 'quality',
    'articulation_map': 'rendering',
    'bank_performance': 'rendering',
    'env_parts': 'rendering',
    'sf2_read': 'rendering',
    'airabs': 'sounddesign',
    'mechanics': 'sounddesign',
    'note_fx': 'sounddesign',
    'texture': 'sounddesign',
    'audio_clip': 'timeline',
    'automation': 'timeline',
    'clip_layers': 'timeline',
    'comping': 'timeline',
    'daw_automation': 'timeline',
    'freeze': 'timeline',
    'modifiers': 'timeline',
    'warp': 'timeline',
    'daw_session': 'timeline',
    'daw_export': 'timeline',
    'daw_import': 'timeline',
    'cli_util': 'workflow',
    'resources': 'workflow',
    'deep_merge': 'mixing',
    'jit_compat': 'mixing',
    'preset_schema': 'quality',
    'preset_probe': 'quality',
    'voice_gate': 'quality',
    'hybrid': 'rendering',
    'strike_response': 'sounddesign',
    'preflight_levels': 'quality',
    'grid_engine': 'mixing',
    'theory': 'composition',
    'roles': 'composition',
    'world': 'composition',
    'arrange': 'composition',
    'clone_instrument': 'rendering',
    'mix_diagnostics': 'mixing',
    'ambience_reference': 'quality',
    'low_end_check': 'quality',
    'candidates': 'composition',
    'composer_brief': 'composition',
    'counterpoint': 'composition',
    'harmony_fit': 'composition',
    'idioms': 'composition',
    'motivic': 'composition',
    'music_critique': 'composition',
    'phrase': 'composition',
    'form': 'composition',
    'raga': 'composition',
    'section_feel': 'composition',
    'sketch': 'composition',
    'theory_tables': 'composition',
    'variation': 'composition',
    'env_rows': 'quality',
    'gate_constants': 'quality',
    'scene_gate': 'quality',
    'scene_timeline': 'quality',
    'stem_gate': 'quality',
    'gate_profiles': 'quality',
    'gate_tiers': 'quality',
    'gate_feedback': 'quality',
    'gate_guard': 'quality',
    'humanize_report': 'quality',
    'bwf': 'workflow',
    'session_launcher': 'workflow',
}


class ScriptModuleCompatibility(unittest.TestCase):
    def test_root_import_is_the_domain_module(self):
        for name, package in MOVED_MODULES.items():
            with self.subTest(module=name):
                root_module = importlib.import_module(name)
                domain_module = importlib.import_module(f'{package}.{name}')
                self.assertIs(root_module, domain_module)


if __name__ == '__main__':
    unittest.main()
