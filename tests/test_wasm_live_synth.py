"""Tests for PR 5: Live WASM synth auditioning and scope ring-buffer wiring."""
import os
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'mixer-ui', 'web', 'js')


class WasmLiveSynthTest(unittest.TestCase):
    def test_wasm_preview_compiles_with_live_synth(self):
        r = subprocess.run(
            ['cargo', 'check', '--manifest-path', os.path.join(ROOT, 'scripts', 'rust_engine', 'wasm_preview', 'Cargo.toml'),
             '--target', 'wasm32-unknown-unknown'],
            capture_output=True, text=True,
        )
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_js_live_synth_wiring_syntax(self):
        for name in ('preview-worklet.js', 'audio.js'):
            p = os.path.join(JS, name)
            r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        audio_txt = open(os.path.join(JS, 'audio.js'), encoding='utf-8').read()
        self.assertIn('liveNoteOn', audio_txt)
        self.assertIn('liveNoteOff', audio_txt)


if __name__ == '__main__':
    unittest.main()
