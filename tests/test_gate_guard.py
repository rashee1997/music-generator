# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""The stop condition: five attempts that do not lower the FAIL count stop the loop.

`scripts/gate_guard.py` is CHECKLIST.md 8.2 as a check. These tests hold the three things that make it useful rather than
decorative: it counts the gate's own FAIL rows, it stops when the count stops coming down, and it refuses to count the
same render twice as progress.

Run: python -m unittest tests.test_gate_guard
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import gate_guard               # noqa: E402


class StopCondition(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, 'presets', 'gate', 'data')
        os.makedirs(self.data)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def render(self, rows):
        """The gate data a render would leave: one FAIL line per row given as (row, stem|None)."""
        with open(os.path.join(self.data, 'level.json'), 'w', encoding='utf-8') as f:
            json.dump(dict(rows=[dict(row=r, stem=s, level='FAIL', detail='measured') for r, s in rows]), f)

    def record(self):
        return gate_guard.main([self.d])

    def test_it_counts_the_gate_own_fail_rows(self):
        self.render([('roughness', None), ('dropout', 'pad'), ('balance.vs_lead', 'bass')])
        self.assertEqual(len(gate_guard.failing(self.d)), 3)
        self.assertEqual(self.record(), gate_guard.GO)

    def test_five_attempts_without_a_lower_count_stop(self):
        # the same count every time, but never the same rows: a real loop that knobs one row at a time
        for n in range(1, 5):
            self.render([(f'row{n}a', None), (f'row{n}b', None)])
            self.assertEqual(self.record(), gate_guard.GO)
        self.render([('row5a', None), ('row5b', None)])
        self.assertEqual(self.record(), gate_guard.STOP)

    def test_a_improving_count_keeps_the_loop_alive(self):
        for n in (5, 4, 3, 2, 1):
            self.render([(f'row{i}', None) for i in range(n)])
            self.assertEqual(self.record(), gate_guard.GO)

    def test_the_same_render_twice_is_not_progress(self):
        self.render([('roughness', None), ('dropout', 'pad')])
        self.assertEqual(self.record(), gate_guard.GO)
        self.assertEqual(self.record(), gate_guard.STOP)          # nothing changed between the two

    def test_a_fix_that_is_undone_stops_the_loop(self):
        for n in (5, 3, 2, 3, 5):
            self.render([(f'row{i}', None) for i in range(n)])
            self.record()
        self.assertEqual(self.record(), gate_guard.STOP)

    def test_history_prints_and_reset_forgets(self):
        self.render([('roughness', None)])
        self.record()
        self.assertEqual(gate_guard.main([self.d, '--history']), gate_guard.GO)
        self.assertEqual(gate_guard.main([self.d, '--reset']), gate_guard.GO)
        self.assertEqual(gate_guard.failing(self.d), {('roughness', '')})       # reset forgets the attempts, not the render

    def test_an_unusable_limit_is_refused(self):
        self.assertEqual(gate_guard.main([self.d, '--limit', '1']), gate_guard.USAGE)


if __name__ == '__main__':
    unittest.main()
