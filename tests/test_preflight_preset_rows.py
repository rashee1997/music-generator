"""preflight.preset_fields and preflight.preset_keys: a project's preset extensions and a lazy kind's ignored keys."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import preflight_lint as pl
import presets


class PresetRowsTests(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp(prefix='preset_rows_')
        os.makedirs(os.path.join(self.proj, 'presets', 'vocals'))
        presets.reset_projects()
        presets.add_project(self.proj)

    def tearDown(self):
        presets.reset_projects()

    def _score(self, **track):
        return {'ts': [4, 4], 'tracks': [dict(name='v1', instrument='myvoice', role='vocal',
                                             notes=[[0, 1, 60, 0.5]], **track)]}

    def test_an_unread_field_in_a_project_extension_is_a_warning(self):
        with open(os.path.join(self.proj, 'presets', 'vocals', '_fields.json'), 'w', encoding='utf-8') as fh:
            json.dump({'fields': [{'path': 'bogus_field'}]}, fh)
        rows = [r for r in pl.preset_rows(self._score(), self.proj, lambda k, n: {}) if r[1] == 'preflight.preset_fields']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 'WARN')
        self.assertIn('bogus_field', rows[0][2])

    def test_a_broken_extension_is_a_warning_not_a_crash(self):
        with open(os.path.join(self.proj, 'presets', 'vocals', '_fields.json'), 'w', encoding='utf-8') as fh:
            fh.write('{"fields": [')
        rows = [r for r in pl.preset_rows(self._score(), self.proj, lambda k, n: {}) if r[1] == 'preflight.preset_fields']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 'WARN')
        self.assertIn('could not be read', rows[0][2])

    def test_an_ignored_preset_key_is_a_warning_once(self):
        rows = [r for r in pl.preset_rows(self._score(), self.proj, lambda k, n: {'nonsense_key': 1, 'source': {}})
                if r[1] == 'preflight.preset_keys']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], 'WARN')
        self.assertIn('nonsense_key', rows[0][2])

    def test_a_known_preset_key_is_quiet(self):
        rows = [r for r in pl.preset_rows(self._score(), self.proj, lambda k, n: {'source': {}, 'character': 'x'})
                if r[1] == 'preflight.preset_keys']
        self.assertEqual(rows, [])

    def test_no_project_no_rows(self):
        self.assertEqual(pl.preset_rows(self._score(), None, lambda k, n: {'nonsense_key': 1}), [])


if __name__ == '__main__':
    unittest.main()
