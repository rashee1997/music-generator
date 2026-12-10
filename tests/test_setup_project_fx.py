# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""setup_project: a new project scaffolds the mandatory fx setup (presets/fx/ + fx_plan stub).

Run: python -m unittest tests.test_setup_project_fx
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import preflight_lint as pl  # noqa: E402
import setup_project  # noqa: E402


class FxScaffold(unittest.TestCase):
    def test_scaffold_creates_fx_dir_readme_and_fx_plan_stub(self):
        with tempfile.TemporaryDirectory() as d:
            proj = os.path.join(d, 'my_piece')
            setup_project.scaffold_project(proj, title='My Piece')
            self.assertTrue(os.path.isdir(os.path.join(proj, 'presets', 'fx')))
            self.assertTrue(os.path.isfile(os.path.join(proj, 'presets', 'fx', 'README.md')))
            with open(os.path.join(proj, 'STATUS.md'), encoding='utf-8') as fh:
                status = fh.read()
            self.assertIn('fx_plan', status)
            self.assertIn('TODO', status)
            # The stub is unfilled on purpose: preflight must FAIL it until the plan is written.
            rows = pl.fx_plan_rows({'tracks': []}, proj)
            self.assertEqual([r[0] for r in rows if r[1] == 'preflight.fx_plan'], ['FAIL'])

    def test_a_filled_fx_plan_passes(self):
        with tempfile.TemporaryDirectory() as d:
            proj = os.path.join(d, 'my_piece')
            setup_project.scaffold_project(proj, title='My Piece')
            with open(os.path.join(proj, 'STATUS.md'), 'w', encoding='utf-8') as fh:
                fh.write('## fx_plan\\n- lead / build: my_riser @ 10-24s; why: the build\\n')
            rows = pl.fx_plan_rows({'tracks': []}, proj)
            self.assertEqual([r[0] for r in rows if r[1] == 'preflight.fx_plan'], ['PASS'])


if __name__ == '__main__':
    unittest.main()
