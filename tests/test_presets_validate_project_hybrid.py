"""`presets.py --project <dir> validate` must see a project's model preset from a project hybrid's layer.

Run as a script, presets.py is `__main__` and the hybrid check imports a second copy of the module that had no project
roots, so a hybrid layer naming a project's own instrument was reported as an unknown preset.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ProjectHybridValidate(unittest.TestCase):
    def test_project_model_layer_is_found(self):
        shipped = json.load(open(os.path.join(ROOT, 'references/data/presets/instruments/handpan.json'), encoding='utf-8'))
        shipped['name'] = 'tmp_pan'
        hybrid = {'name': 'tmp_hyb', 'character': 'a test hybrid of a project model and a sampled program', 'invention': True,
                  'sustain': False, 'range': [48, 79],
                  'layers': [{'name': 'm', 'source': 'model', 'instrument': 'tmp_pan', 'gain_db': 0.0, 'why': 'model'},
                             {'name': 's', 'source': 'sf2', 'instrument': 'marimba', 'gain_db': -6.0, 'why': 'body'}],
                  'sources': ['references/data/presets/instruments/handpan.json']}
        with tempfile.TemporaryDirectory() as d:
            for kind, obj in (('instruments', shipped), ('hybrids', hybrid)):
                os.makedirs(os.path.join(d, 'presets', kind))
                json.dump(obj, open(os.path.join(d, 'presets', kind, obj['name'] + '.json'), 'w'))
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'presets.py'), '--project', d, 'validate'],
                               capture_output=True, text=True)
        self.assertNotIn('no virtual instrument preset', r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
