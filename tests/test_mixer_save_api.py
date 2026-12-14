"""Mixer UI save API: saves never interleave or lose each other's changes, a stale page is refused, backups never share a
folder, a multi-file save lands whole or not at all, settings the page does not edit are refused, two parts on one
preset are reported, a broken file is never overwritten, sidecar posts that arrive late are dropped."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'mixer-ui', 'api')
SRC = os.path.join(ROOT, 'projects', 'redline_apex')
SCORE = 'main_score.json'
if API not in sys.path:
    sys.path.insert(0, API)


class Common(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_backup_folders_are_never_shared(self):
        import common
        a, b = common.backup_dir(self.tmp), common.backup_dir(self.tmp)
        self.assertNotEqual(a, b)
        self.assertTrue(os.path.isdir(a) and os.path.isdir(b))

    def test_write_all_lands_whole_or_not_at_all(self):
        import common
        one, two = os.path.join(self.tmp, 'a.json'), os.path.join(self.tmp, 'b.json')
        for p in (one, two):
            with open(p, 'w') as fh:
                json.dump({'v': 1}, fh)
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(dst)
            if dst == two:
                raise OSError('disk full')
            return real(src, dst)
        with mock.patch('common.os.replace', side_effect=flaky):
            with self.assertRaises(OSError):
                common.write_all(self.tmp, {one: {'v': 2}, two: {'v': 2}})
        self.assertEqual(json.load(open(one)), {'v': 1})          # restored from the backup
        self.assertEqual(json.load(open(two)), {'v': 1})
        self.assertFalse([f for f in os.listdir(self.tmp) if f.endswith('.tmp')])

    def test_a_broken_file_is_refused_not_overwritten(self):
        import common
        p = os.path.join(self.tmp, 'x.json')
        with open(p, 'w') as fh:
            fh.write('{broken')
        with self.assertRaises(ValueError):
            common.load_json_strict(p)
        self.assertIsNone(common.load_json_strict(os.path.join(self.tmp, 'none.json')))
        with open(p, 'w') as fh:
            fh.write('null')                           # valid JSON, but no document to edit
        with self.assertRaises(ValueError):
            common.load_json_strict(p)

    def test_a_same_length_rewrite_changes_the_version(self):
        import common
        os.makedirs(os.path.join(self.tmp, 'scores'))
        p = os.path.join(self.tmp, 'scores', 's.json')
        with open(p, 'w') as fh:
            fh.write('{"bpm": 90}')
        st = os.stat(p)
        v = common.project_version(self.tmp)
        with open(p, 'w') as fh:
            fh.write('{"bpm": 91}')
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))  # same size, same time
        self.assertNotEqual(v, common.project_version(self.tmp))


@unittest.skipUnless(os.path.isdir(os.path.join(SRC, 'scores')), 'needs projects/redline_apex')
class Save(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        for d in ('scores', 'presets'):
            shutil.copytree(os.path.join(SRC, d), os.path.join(self.pdir, d))
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _save(self, **kw):
        import edits
        return edits.save(self.pid, dict(dict(score=SCORE), **kw))

    def _gain(self, inst):
        return json.load(open(os.path.join(self.pdir, 'presets', 'instruments', f'{inst}.json'))).get('gain_db')

    def test_a_stale_page_is_refused_and_force_writes(self):
        import common
        v = common.project_version(self.pdir)
        with open(os.path.join(self.pdir, 'scores', SCORE)) as fh:
            score = json.load(fh)
        score['bpm'] = (score.get('bpm') or 100) + 1
        common._write_json(os.path.join(self.pdir, 'scores', SCORE), score)    # another tab saved
        r = self._save(base_version=v, tracks={'flute_melody': {'gain_db': -7.5}})
        self.assertFalse(r['ok'])
        self.assertTrue(r['conflict'])
        self.assertNotEqual(self._gain('lead_flute'), -7.5)
        r = self._save(base_version=v, force=True, tracks={'flute_melody': {'gain_db': -7.5}})
        self.assertTrue(r['ok'], r)
        self.assertEqual(self._gain('lead_flute'), -7.5)
        self.assertTrue(r['backup'])

    def test_concurrent_saves_both_land(self):
        errs = []

        def go(track, g):
            try:
                r = self._save(tracks={track: {'gain_db': g}})
                if not r['ok']:
                    errs.append(r['problems'])
            except Exception as exc:              # noqa: BLE001
                errs.append(exc)
        ts = [threading.Thread(target=go, args=a) for a in (('flute_melody', -3.25), ('piano_chords', -4.75))] * 1
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertFalse(errs, errs)
        self.assertEqual(self._gain('lead_flute'), -3.25)
        self.assertEqual(self._gain('warm_piano'), -4.75)

    def test_concurrent_saves_to_one_preset_both_land(self):
        # the same file, two keys: each save is slow to write, so without the project lock the second one plans from
        # the file before the first has written it, and its write drops the first one's key
        import time
        import edits
        real_write = edits.write_all

        def slow_write(pdir, files):
            time.sleep(0.3)
            return real_write(pdir, files)
        errs = []

        def go(ed):
            try:
                r = self._save(tracks={'flute_melody': ed})
                if not r['ok']:
                    errs.append(r['problems'])
            except Exception as exc:              # noqa: BLE001
                errs.append(exc)
        with mock.patch('edits.write_all', side_effect=slow_write):
            ts = [threading.Thread(target=go, args=(e,)) for e in ({'gain_db': -2.5}, {'send': 0.33})]
            for t in ts:
                t.start()
                time.sleep(0.05)
            for t in ts:
                t.join()
        self.assertFalse(errs, errs)
        d = json.load(open(os.path.join(self.pdir, 'presets', 'instruments', 'lead_flute.json')))
        self.assertEqual(d.get('gain_db'), -2.5)
        self.assertEqual(d.get('reverb'), 0.33)

    def test_mix_settings_outside_the_panel_are_refused(self):
        r = self._save(dry_run=True, mix_settings={'mastering': {'fx': [{'type': 'gain'}]}})
        self.assertFalse(r['ok'])
        r = self._save(dry_run=True, mix_settings={'nonsense': {'a': 1}})
        self.assertFalse(r['ok'])
        r = self._save(dry_run=True, mix_settings={'gain_staging': {'x': {'deep': {'er': 1}}}})
        self.assertFalse(r['ok'])

    def test_humanize_values_are_checked(self):
        r = self._save(dry_run=True, tracks={'flute_melody': {'humanize_cfg': {'swing': 3}}})
        self.assertFalse(r['ok'])
        r = self._save(dry_run=True, tracks={'flute_melody': {'humanize_cfg': {'ensemble': {'players': 1}}}})
        self.assertFalse(r['ok'])
        r = self._save(dry_run=True, tracks={'flute_melody': {'humanize_cfg': {'swing': 0.6, 'coupling': True}}})
        self.assertTrue(r['ok'], r)

    def test_two_parts_on_one_preset(self):
        import common
        path = os.path.join(self.pdir, 'scores', SCORE)
        score = json.load(open(path))
        twin = json.loads(json.dumps(next(t for t in score['tracks'] if t['name'] == 'flute_melody')))
        twin['name'] = 'flute_twin'
        score['tracks'].append(twin)
        common._write_json(path, score)
        r = self._save(dry_run=True, tracks={'flute_melody': {'gain_db': -6}})
        self.assertTrue(r['ok'], r)
        self.assertTrue(any('flute_twin' in w for w in r['warnings']), r['warnings'])
        r = self._save(dry_run=True, tracks={'flute_melody': {'gain_db': -6}, 'flute_twin': {'gain_db': -2}})
        self.assertFalse(r['ok'])

    def test_a_broken_mix_preset_is_not_overwritten(self):
        mix = os.path.join(self.pdir, 'presets', 'mix', 'redline_apex_mix.json')
        with open(mix, 'w') as fh:
            fh.write('{oops')
        with self.assertRaises(ValueError):
            self._save(tracks={'flute_melody': {'eq_mix': [{'type': 'peak', 'f': 1000, 'gain': 2, 'q': 1}]}})
        self.assertEqual(open(mix).read(), '{oops')


    def _score(self):
        return json.load(open(os.path.join(self.pdir, 'scores', SCORE)))

    def test_automation_lanes_are_saved_in_beats_lane_by_lane(self):
        r = self._save(score_meta={'automation': {'flute_melody': {'gain_db': [[0, -6, 's'], [8, 0]]}}})
        self.assertTrue(r['ok'], r)
        r = self._save(score_meta={'automation': {'piano_chords': {'send': [[4, 1.0, 'exp'], [6, 1.8, 'step'], [8, 1.0]]}}})
        self.assertTrue(r['ok'], r)
        auto = self._score()['automation']
        self.assertEqual(auto['flute_melody']['gain_db'], [[0.0, -6.0, 's'], [8.0, 0.0]])     # the first save kept
        self.assertEqual(auto['piano_chords']['send'][1], [6.0, 1.8, 'step'])
        r = self._save(score_meta={'automation': {'flute_melody': {'gain_db': None}}})      # null removes the lane
        self.assertTrue(r['ok'], r)
        self.assertNotIn('flute_melody', self._score()['automation'])

    def test_bad_automation_is_refused_and_nothing_is_written(self):
        before = self._score()
        for bad in ({'nobody': {'gain_db': [[0, 0]]}},
                    {'flute_melody': {'gain_db': [[0, 40]]}},
                    {'flute_melody': {'pan': [[0, 0, 'wobble']]}},
                    {'flute_melody': {'volume': [[0, 0]]}}):
            r = self._save(score_meta={'automation': bad})
            self.assertFalse(r['ok'], bad)
        self.assertEqual(self._score(), before)

    def test_clip_fades_are_saved_on_the_note_in_beats(self):
        notes = self._score()['tracks'][0]['notes']
        rows = [[n['t'], n['d'], n['p'], n['v'], i] for i, n in enumerate(notes)]
        rows[0] = rows[0] + [None, None, {'fade_in': 0.5, 'fade_shape': 's'}]
        r = self._save(notes={'flute_melody': rows})
        self.assertTrue(r['ok'], r)
        self.assertEqual(self._score()['tracks'][0]['notes'][0]['kw'], {'fade_in': 0.5, 'fade_shape': 's'})
        for bad in ({'fade_in': notes[0]['d']}, {'fade_out': 0.2, 'fade_shape': 'zigzag'}):
            rows[0] = rows[0][:7] + [bad]
            self.assertFalse(self._save(notes={'flute_melody': rows})['ok'], bad)
        rows[0] = rows[0][:7] + [{'fade_in': 0}]                       # no fade left: the shape goes too
        self.assertTrue(self._save(notes={'flute_melody': rows})['ok'])
        self.assertNotIn('kw', self._score()['tracks'][0]['notes'][0])

    def test_markers_and_loop_are_saved_in_beats(self):
        r = self._save(score_meta={'markers': [{'beat': 4, 'name': 'turn'}, {'beat': 1.5, 'name': ' '}], 'loop': {'a': 0, 'b': 4}})
        self.assertTrue(r['ok'], r)
        sc = self._score()
        self.assertEqual(sc['markers'], [{'beat': 1.5, 'name': 'mark 2'}, {'beat': 4.0, 'name': 'turn'}])
        self.assertEqual(sc['loop'], {'a': 0.0, 'b': 4.0})
        self.assertFalse(self._save(score_meta={'loop': {'a': 4, 'b': 2}})['ok'])
        self.assertFalse(self._save(score_meta={'markers': [{'name': 'nowhere'}]})['ok'])
        r = self._save(score_meta={'markers': [], 'loop': None})            # empty: the keys go
        self.assertTrue(r['ok'], r)
        self.assertNotIn('markers', self._score())
        self.assertNotIn('loop', self._score())

    def test_a_section_is_deleted_in_every_part(self):
        path = os.path.join(self.pdir, 'scores', SCORE)
        sc = self._score()
        sc['plan'] = {'sections': [{'name': 'A', 'start_bar': 1, 'end_bar': 1}, {'name': 'B', 'start_bar': 2, 'end_bar': 2}]}
        with open(path, 'w') as fh:
            json.dump(sc, fh)
        late = {t['name']: [n for n in t['notes'] if n['t'] >= 4] for t in sc['tracks']}
        r = self._save(score_meta={'section_op': {'op': 'delete', 'section': 'A'}}, dry_run=True)
        self.assertTrue(r['ok'], r)
        self.assertEqual(self._score(), sc)                                 # a dry run writes nothing
        r = self._save(score_meta={'section_op': {'op': 'delete', 'section': 'A'}})
        self.assertTrue(r['ok'], r)
        after = self._score()
        self.assertEqual([s['name'] for s in after['plan']['sections']], ['B'])
        for t in after['tracks']:
            self.assertEqual([n['t'] for n in t['notes']], [n['t'] - 4 for n in late[t['name']]])
        # a section move goes on its own: with a note edit beside it, it is refused
        rows = [[n['t'], n['d'], n['p'], n['v'], i] for i, n in enumerate(after['tracks'][0]['notes'])]
        r = self._save(notes={after['tracks'][0]['name']: rows}, score_meta={'section_op': {'op': 'copy', 'section': 'B'}})
        self.assertFalse(r['ok'])
        self.assertFalse(self._save(score_meta={'section_op': {'op': 'delete', 'section': 'nope'}})['ok'])


class Sidecar(unittest.TestCase):
    def setUp(self):
        import projects
        self.tmp = tempfile.mkdtemp()
        self.pdir = os.path.join(self.tmp, 'proj')
        os.makedirs(os.path.join(self.pdir, 'scores'))
        with open(os.path.join(self.pdir, 'scores', 's.json'), 'w') as fh:
            json.dump(dict(bpm=96, tracks=[]), fh)
        self.pid = projects.project_id(self.pdir)
        projects.project_manifest.create(self.pdir, 'test project')  # a project is a folder with a manifest
        projects.REGISTRY[self.pid] = self.pdir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_an_older_post_never_overwrites_a_newer_one(self):
        import jobs
        jobs.save_sidecar(self.pid, 'automation', {'a': 2}, {'page': '100-p1', 'n': 2})
        r = jobs.save_sidecar(self.pid, 'automation', {'a': 1}, {'page': '100-p1', 'n': 1})
        self.assertTrue(r.get('stale'))
        self.assertEqual(json.load(open(os.path.join(self.pdir, 'automation.json'))), {'a': 2})
        r = jobs.save_sidecar(self.pid, 'automation', {'a': 3}, {'page': '200-new', 'n': 1})    # a newer page session
        self.assertTrue(r['backup'])
        self.assertEqual(json.load(open(os.path.join(self.pdir, 'automation.json'))), {'a': 3})
        r = jobs.save_sidecar(self.pid, 'automation', {'a': 0}, {'page': '100-old', 'n': 9})    # a page loaded before it
        self.assertTrue(r.get('stale'))
        self.assertEqual(json.load(open(os.path.join(self.pdir, 'automation.json'))), {'a': 3})

    def test_a_failed_write_can_be_retried(self):
        import jobs
        with mock.patch('jobs._write_json', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                jobs.save_sidecar(self.pid, 'clip_fades', {'x': 1}, {'page': '5-a', 'n': 1})
        r = jobs.save_sidecar(self.pid, 'clip_fades', {'x': 1}, {'page': '5-a', 'n': 1})
        self.assertFalse(r.get('stale'))
        self.assertEqual(json.load(open(os.path.join(self.pdir, 'clip_fades.json'))), {'x': 1})


if __name__ == '__main__':
    unittest.main()
