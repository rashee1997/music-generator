"""The Instruments tab's server side (mixer-ui/api/instlib.py): what a part can play, and the free library catalog with
the checks a download must pass. No network: the downloads tested here are the ones that are refused."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
if API not in sys.path:
    sys.path.insert(0, API)


class InstrumentCatalog(unittest.TestCase):
    def setUp(self):
        import instlib
        self.lib = instlib
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'empty_song')
        os.makedirs(self.pdir)
        self._pd = instlib.project_dir
        instlib.project_dir = lambda pid: self.pdir

    def tearDown(self):
        self.lib.project_dir = self._pd
        shutil.rmtree(self.tmp, ignore_errors=True)

    def libraries(self):
        return {e['id']: e for e in self.lib._catalog_doc().get('libraries') or [] if e.get('id')}

    def test_catalog_shape(self):
        c = self.lib.catalog('x')
        self.assertEqual(set(c), {'presets', 'installed', 'libraries'})
        self.assertTrue(c['presets'], 'the shipped presets are listed')
        for p in c['presets']:
            self.assertIn(p['group'], ('Modelled', 'Hybrid', 'Sampled'))
            self.assertEqual(p['value'].startswith('hybrid:'), p['kind'] == 'hybrids')
            self.assertEqual(p['origin'], 'shipped')
        self.assertEqual(c['installed'], [], 'an empty project has no library on disk')
        rows = c['libraries']
        self.assertEqual(len(rows), sum(1 for e in self.lib._catalog_doc().get('libraries') or [] if e.get('id')))
        for r in rows:
            for k in ('id', 'licence_class', 'commercial_ok', 'verified', 'fetchable', 'parts', 'installed', 'playable'):
                self.assertIn(k, r)
            self.assertFalse(r['installed'])
            if r['commercial_ok']:
                self.assertNotIn(r['licence_class'], ('unread', 'commercial', 'nc'))

    def test_curated_counts_as_read(self):
        curated = self.lib._curated_ids()
        for lid, e in self.libraries().items():
            if e.get('verified') is None:
                self.assertEqual(self.lib._verified(e, curated), lid in curated)
            else:
                self.assertEqual(self.lib._verified(e, curated), e.get('verified') is True)

    def refused(self, body, *words):
        with self.assertRaises(ValueError) as cm:
            self.lib.fetch('x', body)
        for w in words:
            self.assertIn(w, str(cm.exception))
        self.assertFalse(any(j.get('kind') == 'library' for j in self.lib.JOBS_RUNNING.values() if j.get('path') == self.pdir))

    def safe_fetchable(self):
        import library_fetch
        curated = self.lib._curated_ids()
        for lid, e in sorted(self.libraries().items()):
            if e.get('commercial_ok') and self.lib._verified(e, curated) and library_fetch.fetchable(e) and e.get('parts'):
                return lid
        self.skipTest('no downloadable library in the catalog')

    def test_licence_must_be_read(self):
        lid = self.safe_fetchable()
        self.refused({'id': lid}, 'confirm you read it')
        self.refused({'id': lid, 'licence_read': 'yes'}, 'confirm you read it')

    def test_unknown_part(self):
        lid = self.safe_fetchable()
        self.refused({'id': lid, 'parts': ['zz_no_such_part'], 'licence_read': True}, 'no part named zz_no_such_part')

    def test_not_for_paid_music(self):
        bad = [lid for lid, e in self.libraries().items() if not e.get('commercial_ok')]
        if not bad:
            self.skipTest('every library allows paid music')
        self.refused({'id': bad[0], 'licence_read': True}, bad[0])

    def test_manual_download(self):
        import library_fetch
        manual = [lid for lid, e in self.libraries().items() if e.get('commercial_ok') and not library_fetch.fetchable(e)]
        if not manual:
            self.skipTest('no library downloaded by hand')
        self.refused({'id': manual[0], 'licence_read': True}, 'by hand')

    def test_unknown_library(self):
        with self.assertRaises(KeyError):
            self.lib.fetch('x', {'id': 'zz_no_such_library', 'licence_read': True})


if __name__ == '__main__':
    unittest.main()
