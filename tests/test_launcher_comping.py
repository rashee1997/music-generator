"""Tests for PR 6: Clip Launcher (session_launcher.py), take-lane comping (comping.py), and launcher.js."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import comping  # noqa: E402
import session_launcher  # noqa: E402


class LauncherCompingTest(unittest.TestCase):
    def test_compile_scenes_with_loop_and_next(self):
        scenes = [
            {'name': 'Intro', 'beats': 4.0, 'follow_action': 'next',
             'clips': {'bass': {'loop_beats': 2.0, 'notes': [{'t': 0.0, 'd': 1.0, 'p': 36, 'v': 90}]}}},
            {'name': 'Drop', 'beats': 4.0, 'follow_action': 'stop',
             'clips': {'bass': {'notes': [{'t': 0.0, 'd': 2.0, 'p': 48, 'v': 110}]}}},
        ]
        tracks = session_launcher.compile_scenes(scenes)
        self.assertEqual([n['t'] for n in tracks['bass']], [0.0, 2.0, 4.0])
        self.assertEqual([n['p'] for n in tracks['bass']], [36, 36, 48])

    def test_compile_comp_across_takes(self):
        takes = [
            [{'t': 0.0, 'd': 1.0, 'p': 60, 'v': 80}, {'t': 2.0, 'd': 1.0, 'p': 62, 'v': 80}],
            [{'t': 0.0, 'd': 1.0, 'p': 64, 'v': 95}, {'t': 2.0, 'd': 1.0, 'p': 67, 'v': 95}],
        ]
        comped = comping.compile_comp(takes, [[0.0, 2.0, 0], [2.0, 4.0, 1]])
        self.assertEqual([n['p'] for n in comped], [60, 67])

    def test_launcher_js_syntax(self):
        p = os.path.join(ROOT, 'mixer-ui', 'web', 'js', 'launcher.js')
        r = subprocess.run(['node', '--check', p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == '__main__':
    unittest.main()
