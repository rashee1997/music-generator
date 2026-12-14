# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Tests for mixer-ui wiring of Instrument Designer swells, WASM stemSwell, and SFX Trailer Kit."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, 'mixer-ui', 'web', 'js')
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class UiSwellTrailerTest(unittest.TestCase):
    def test_js_files_syntax_and_wiring(self):
        for name in ('designer.js', 'audio.js', 'sfxdesigner.js', 'preview-worklet.js'):
            path = os.path.join(JS, name)
            r = subprocess.run(['node', '--check', path], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        designer_txt = open(os.path.join(JS, 'designer.js'), encoding='utf-8').read()
        self.assertIn('phase_align', designer_txt)
        self.assertIn('expression_bloom', designer_txt)
        self.assertIn('expression_bloom_db', designer_txt)
        audio_txt = open(os.path.join(JS, 'audio.js'), encoding='utf-8').read()
        self.assertIn('setStemSwell', audio_txt)
        self.assertIn("'stemSwell'", audio_txt)
        sfx_txt = open(os.path.join(JS, 'sfxdesigner.js'), encoding='utf-8').read()
        self.assertIn('trailerEditor', sfx_txt)
        self.assertIn("way === 'trailer'", sfx_txt)


if __name__ == '__main__':
    unittest.main()
