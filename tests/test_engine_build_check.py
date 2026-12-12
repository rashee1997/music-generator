"""engine_build_check: what the Rust extension must export is read from its source, and the WASM preview's ABI agrees
between the engine and the worklet that loads it."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import engine_build_check as ebc  # noqa: E402


class RustExportsTests(unittest.TestCase):
    def test_reads_functions_classes_and_renames_from_lib_rs(self):
        names = ebc.rust_exports()
        self.assertIn('version', names)                 # #[pyfunction(name = "version")] fn version_py
        self.assertNotIn('version_py', names)
        self.assertIn('sfz_voice_f32', names)
        self.assertIn('stem_chain_f32', names)
        self.assertIn('GainedBinauralStream', names)

    def test_a_new_kernel_in_the_source_is_required_without_editing_the_check(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Path(d) / 'lib.rs'
            lib.write_text('m.add_function(wrap_pyfunction!(modal::resonator_sum_f64, m)?)?;\n'
                           'm.add_class::<stream::BinauralStream>()?;\n', encoding='utf-8')
            self.assertEqual(ebc.rust_exports(lib), ['resonator_sum_f64', 'BinauralStream'])

    def test_status_names_what_is_missing(self):
        st = ebc.rust_status()
        self.assertIn('ok', st)
        if not st['ok']:
            self.assertIn('setup_skill.py', st['message'])


class WasmStatusTests(unittest.TestCase):
    def test_worklet_and_engine_speak_one_abi(self):
        st = ebc.wasm_status(Path('/nonexistent/preview_dsp.wasm'))
        self.assertIsNotNone(st['abi_source'])
        self.assertEqual(st['abi_source'], st['abi_worklet'])
        self.assertFalse(st['ok'])                       # not built
        self.assertIn('setup_skill.py', st['message'])

    def test_a_build_older_than_its_source_is_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 'preview_dsp.wasm'
            out.write_bytes(b'\0asm')
            old = time.time() - 10 ** 6
            os.utime(out, (old, old))
            self.assertFalse(ebc.wasm_status(out)['ok'])
            os.utime(out, None)
            self.assertTrue(ebc.wasm_status(out)['ok'])


if __name__ == '__main__':
    unittest.main()
