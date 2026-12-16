"""layouts.js vbap on a speaker layout: the hull-facet search gives the all-triplets answer, fast enough for a path."""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PageVbapTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_hull_search_matches_every_triplet_and_is_fast(self):
        res = subprocess.run(['node', 'tests/js/unit_vbap.mjs'], cwd=ROOT, capture_output=True, text=True, timeout=120)
        line = [x for x in res.stdout.splitlines() if x.startswith('@@REPORT@@')]
        self.assertTrue(line, res.stdout + res.stderr)
        rep = json.loads(line[-1][len('@@REPORT@@'):])
        self.assertEqual(rep['bad'], {})
        self.assertGreaterEqual(len(rep['ok']), 4)


if __name__ == '__main__':
    unittest.main()
