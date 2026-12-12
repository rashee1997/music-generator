"""Stage 0 wire tests: extension import/version, MUSICGEN_NO_RUST fallback,
missing-extension fallback, and the existing binaural JIT parity path.

The extension is optional: every test here must pass with or without it.
"""
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

from spatial_hrtf import _rust_ops  # noqa: E402


def _fresh_process(env_extra, code):
    env = dict(os.environ)
    env.pop('MUSICGEN_NO_RUST', None)
    scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts')
    env['PYTHONPATH'] = os.path.abspath(scripts)
    env.update(env_extra)
    return subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True, text=True, env=env, timeout=120,
    )


class TestRustWire(unittest.TestCase):
    def test_shim_imports_without_extension(self):
        # Never raises, whatever the build state.
        self.assertIn(_rust_ops.version(), ('python',) if not _rust_ops.HAVE_RUST else (_rust_ops.version(),))
        self.assertIsInstance(_rust_ops.HAVE_RUST, bool)
        self.assertIsInstance(_rust_ops.threads(), int)

    @unittest.skipUnless(_rust_ops.HAVE_RUST, 'musicgen_dsp_rs not built (maturin develop --release)')
    def test_extension_reports_version_when_built(self):
        import musicgen_dsp_rs
        self.assertEqual(musicgen_dsp_rs.version(), _rust_ops.version())
        self.assertNotEqual(musicgen_dsp_rs.version(), 'python')
        self.assertRegex(musicgen_dsp_rs.version(), r'^\d+\.\d+')

    def test_no_rust_env_forces_python_path(self):
        r = _fresh_process(
            {'MUSICGEN_NO_RUST': '1'},
            'from spatial_hrtf import _rust_ops; print(_rust_ops.HAVE_RUST, _rust_ops.version())',
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('False python', r.stdout)

    def test_missing_extension_falls_back_cleanly(self):
        # Simulate a machine without the built wheel: block the import.
        code = (
            'import sys, builtins\n'
            '_real = builtins.__import__\n'
            'def fake(name, *a, **k):\n'
            '    if name == "musicgen_dsp_rs": raise ImportError("no wheel")\n'
            '    return _real(name, *a, **k)\n'
            'builtins.__import__ = fake\n'
            'from spatial_hrtf import _rust_ops\n'
            'assert _rust_ops.HAVE_RUST is False and _rust_ops.version() == "python"\n'
            'print("fallback ok")'
        )
        r = _fresh_process({}, code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('fallback ok', r.stdout)

    def test_threads_env_parsed(self):
        r = _fresh_process(
            {'MUSICGEN_RUST_THREADS': '4'},
            'from spatial_hrtf import _rust_ops; print(_rust_ops.threads())',
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('4', r.stdout)


if __name__ == '__main__':
    unittest.main()
