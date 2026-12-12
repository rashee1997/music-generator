"""Tests for skill-local libs/ discovery (no symlinks) and setup_skill.py --check."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / 'scripts'
for p in (str(SCRIPTS),):
    if p not in sys.path:
        sys.path.insert(0, p)


class SkillLibsDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.fake_skill = self.tmp / 'skill'
        self.proj = self.tmp / 'my_project'
        self.proj.mkdir(parents=True)
        (self.fake_skill / 'libs' / 'engine' / 'sfizz' / 'bin').mkdir(parents=True)
        exe_name = 'sfizz_render.exe' if os.name == 'nt' else 'sfizz_render'
        self.fake_exe = self.fake_skill / 'libs' / 'engine' / 'sfizz' / 'bin' / exe_name
        self.fake_exe.write_bytes(b'stub')

        import sfz_libs
        reg = sfz_libs.registry()
        vsco = reg['vsco2_ce']
        self.patch_rel = 'Strings/Violin.sfz'
        lib_dir = sfz_libs.entry_dir(self.fake_skill / 'libs' / 'sfz', 'vsco2_ce', vsco)
        (lib_dir / 'Strings').mkdir(parents=True)
        self.fake_patch = lib_dir / 'Strings' / 'Violin.sfz'
        self.fake_patch.write_text('<region> sample=x.wav\n', encoding='utf-8')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_search_roots_and_skill_libs_fallback_without_symlinks(self):
        import sfz_libs
        with mock.patch.object(sfz_libs, 'SKILL_ROOT', self.fake_skill), \
             mock.patch.dict(os.environ, {'SFIZZ_RENDER': ''}):
            roots = sfz_libs.search_roots(self.proj)
            self.assertEqual(roots[0].resolve(), self.proj.resolve())
            self.assertEqual(roots[-1].resolve(), self.fake_skill.resolve())

            found_exe = sfz_libs.find_engine(self.proj)
            self.assertIsNotNone(found_exe)
            self.assertEqual(found_exe.resolve(), self.fake_exe.resolve())

            found_patch = sfz_libs.find_patch('vsco2_ce', 'Strings/Violin', self.proj)
            self.assertEqual(found_patch.resolve(), self.fake_patch.resolve())

            ed = sfz_libs.resolve_entry_dir('vsco2_ce', project=self.proj)
            self.assertIsNotNone(ed)
            self.assertTrue(ed.exists())


if __name__ == '__main__':
    unittest.main()
