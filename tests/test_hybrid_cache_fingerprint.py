# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""A hybrid's cached stem must change when the project model preset one of its layers plays through is edited."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

SK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SK / 'scripts'))

import presets
import render_natural as rn


class HybridCacheFingerprint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / 'presets'
        (root / 'instruments').mkdir(parents=True)
        (root / 'hybrids').mkdir()
        self.inst = root / 'instruments' / 'my_model.json'
        self.write_model(0.5)
        (root / 'hybrids' / 'my_hybrid.json').write_text(json.dumps({
            'name': 'my_hybrid', 'character': 'x', 'sustain': True,
            'layers': [{'name': 'm', 'source': 'model', 'instrument': 'my_model', 'gain_db': 0.0},
                       {'name': 's', 'source': 'sf2', 'instrument': 'cello', 'gain_db': -6.0}]}))
        presets.reset_projects()
        presets.add_project(self.tmp.name)

    def tearDown(self):
        presets.reset_projects()
        self.tmp.cleanup()

    def write_model(self, t60):
        self.inst.write_text(json.dumps({
            'kind': 'instrument', 'name': 'my_model', 'engine': 'instrument/2', 'range': [48, 72], 'sustain': True,
            'voices': [{'name': 'v', 'excite': {'kind': 'impact', 'tau': 0.003},
                        'resonators': [{'kind': 'modal', 'f1': 'note', 'n': 3, 't60': t60}], 'events': {'kind': 'single'}}]}))

    def test_editing_the_layer_model_changes_the_fingerprint(self):
        tr = {'name': 'p', 'instrument': 'hybrid:my_hybrid', 'role': 'melody', 'notes': []}
        before = json.dumps(rn._preset_fingerprint(tr), sort_keys=True, default=str)
        self.write_model(2.5)
        after = json.dumps(rn._preset_fingerprint(tr), sort_keys=True, default=str)
        self.assertIn('layer_models', rn._preset_fingerprint(tr))
        self.assertNotEqual(before, after)


if __name__ == '__main__':
    unittest.main()
