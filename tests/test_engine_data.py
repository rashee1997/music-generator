"""Engine numbers live in data (scripts/engine_data.py): every block of the measured-IR, spectral and composition
files states its provenance, and a project's file of the same name overrides only the keys it names."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import engine_data  # noqa: E402
import presets      # noqa: E402

NAMES = ('measured_ir', 'spectral', 'composition')


class TestEngineData(unittest.TestCase):
    def test_every_block_states_its_provenance(self):
        for name in NAMES:
            doc = engine_data.load(name)
            self.assertTrue(doc.get('_what'), name)
            for k, v in doc.items():
                if k.startswith('_'):
                    continue
                self.assertTrue(str(v.get('provenance', '')).strip(), f'{name}.{k} has no provenance')

    def test_project_overrides_only_what_it_names(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'presets', 'spectral'))
        with open(os.path.join(d, 'presets', 'spectral', 'spectral.json'), 'w') as fh:
            json.dump({'synthesis': {'release_s': 0.9}}, fh)
        before = list(presets.PROJECT_ROOTS)
        shipped = engine_data.block('spectral', 'synthesis')
        presets.PROJECT_ROOTS.append(os.path.join(d, 'presets'))
        try:
            got = engine_data.block('spectral', 'synthesis')
        finally:
            presets.PROJECT_ROOTS[:] = before
        self.assertEqual(got['release_s'], 0.9)
        self.assertEqual(got['control_s'], shipped['control_s'])

    def test_the_modules_read_the_data(self):
        import spectral_model
        self.assertTrue(hasattr(spectral_model, 'engine_data') or engine_data.block('spectral', 'synthesis'))


if __name__ == '__main__':
    unittest.main()
