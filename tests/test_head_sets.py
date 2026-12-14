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

"""Which head set a preset name means (spatial_hrtf/head_sets.py) and how hrtf_libs.py stores SADIE II rates.

No head data is needed: the sets are empty files in temporary folders, because only the resolution is under test.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
from spatial_hrtf import head_sets  # noqa: E402
import hrtf_libs  # noqa: E402


def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'wb').close()
    return path


class HeadSetResolution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = os.path.join(self.tmp.name, 'libs', 'hrtf')
        os.makedirs(self.store)
        self.proj = os.path.join(self.tmp.name, 'proj')
        self.root = os.path.join(self.proj, 'presets')          # presets.PROJECT_ROOTS holds <project>/presets
        os.makedirs(os.path.join(self.root, 'hrtf'))

    def tearDown(self):
        self.tmp.cleanup()

    def r(self, name):
        return head_sets.resolve(name, project_roots=[self.root], store=self.store)

    def test_primary_is_sadie_h11(self):
        self.assertEqual(head_sets.PRIMARY, 'sadie_h11')
        self.assertEqual(head_sets.PRIMARY_SUBJECT, 'H11')

    def test_default_uses_the_primary_set_when_it_is_installed(self):
        p = _touch(os.path.join(self.store, 'sadie_h11.sofa'))
        for name in ('', None, 'default', ' Default '):
            self.assertEqual(self.r(name), (p, 'sadie_h11'))
        path, used, note = head_sets.explain('', project_roots=[self.root], store=self.store)
        self.assertEqual((path, used, note), (p, 'sadie_h11', ''))

    def test_default_falls_back_to_fabian_and_says_so(self):
        self.assertEqual(self.r(''), (None, 'fabian'))
        _path, used, note = head_sets.explain('', project_roots=[self.root], store=self.store)
        self.assertEqual(used, 'fabian')
        self.assertIn('hrtf_libs.py get h11', note)

    def test_fabian_is_pinned_by_name_even_when_the_primary_set_is_installed(self):
        _touch(os.path.join(self.store, 'sadie_h11.sofa'))
        self.assertEqual(self.r('fabian'), (None, 'fabian'))
        self.assertEqual(self.r('bundled'), (None, 'fabian'))
        self.assertEqual(head_sets.explain('fabian', [self.root], self.store)[2], '')

    def test_a_named_set_that_is_missing_is_an_error_not_a_fallback(self):
        with self.assertRaises(FileNotFoundError) as cm:
            self.r('sadie_h11')
        self.assertIn('hrtf_libs.py get h11', str(cm.exception))
        with self.assertRaises(FileNotFoundError):
            self.r('my_ears')

    def test_a_project_set_shadows_the_skill_store(self):
        _touch(os.path.join(self.store, 'sadie_h11.sofa'))
        own = _touch(os.path.join(self.root, 'hrtf', 'sadie_h11.sofa'))
        self.assertEqual(self.r(''), (own, 'sadie_h11'))
        mat = _touch(os.path.join(self.root, 'hrtf', 'my_ears.mat'))
        self.assertEqual(self.r('my_ears'), (mat, 'my_ears'))

    def test_a_path_is_used_as_given(self):
        p = _touch(os.path.join(self.tmp.name, 'elsewhere', 'listener.sofa'))
        self.assertEqual(self.r(p), (p, 'listener'))

    def test_the_file_at_the_render_rate_is_found(self):
        p = _touch(os.path.join(self.store, 'sadie_h11.sofa'))
        r48 = _touch(os.path.join(self.store, 'rates', 'sadie_h11_48000.sofa'))
        self.assertEqual(head_sets.rate_file(p, 48000), r48)
        self.assertIsNone(head_sets.rate_file(p, 96000))
        self.assertIsNone(head_sets.rate_file(None, 48000))

    def test_store_and_rates_folder_agree_with_hrtf_libs(self):
        self.assertEqual(os.path.abspath(head_sets.STORE), os.path.abspath(str(hrtf_libs.DEST)))
        self.assertEqual(hrtf_libs.rate_path('sadie_h11', 48000).parent.name, head_sets.RATES_DIR)
        self.assertEqual(hrtf_libs.normalize_subject(head_sets.PRIMARY_SUBJECT.lower()), ('H11', head_sets.PRIMARY))


class SadieRates(unittest.TestCase):
    def test_rate_is_read_from_the_archive_file_names(self):
        cases = {'H11_44K_16bit_256tap_FIR_SOFA.sofa': 44100, 'H11_48K_24bit_256tap_FIR_SOFA.sofa': 48000,
                 'H11_96K_24bit_512tap_FIR_SOFA.sofa': 96000, 'H11_44.1kHz.sofa': 44100, 'H11.sofa': None,
                 'H148K.sofa': None}
        for name, want in cases.items():
            self.assertEqual(hrtf_libs.rate_of_filename(name), want, name)

    def test_one_file_per_rate(self):
        from pathlib import Path
        files = [Path('a/H11_96K_24bit.sofa'), Path('a/H11_44K_16bit.sofa'), Path('a/H11_48K_24bit.sofa'),
                 Path('b/H11_48K_copy.sofa'), Path('a/readme.sofa')]
        got = hrtf_libs.pick_rates(files)
        self.assertEqual(sorted(got), [44100, 48000, 96000])
        self.assertEqual(got[48000], Path('a/H11_48K_24bit.sofa'))

    def test_licence_is_recorded(self):
        self.assertIn('Apache-2.0', hrtf_libs.LICENCE)


class GateHeadSet(unittest.TestCase):
    """project_gate.head_set_problems: a piece that names a missing set is a problem, a default piece is not."""

    def setUp(self):
        try:
            import project_gate
        except Exception as exc:                     # the gate's own imports need the full requirements
            self.skipTest(f'project_gate not importable here ({exc})')
        self.pg = project_gate

    def test_named_missing_set_is_a_problem(self):
        out = self.pg.head_set_problems({'enabled': True, 'hrtf': {'dataset': 'nobody_has_this_head'}}, 'm')
        self.assertEqual(len(out), 1)
        self.assertIn('nobody_has_this_head', out[0])

    def test_default_never_names_a_missing_set(self):
        out = self.pg.head_set_problems({'enabled': True, 'hrtf': {'dataset': ''}}, 'm')
        self.assertFalse(any('immersive.hrtf.dataset' in line for line in out))


def _synthetic_sofa(path, fs=44100, n=256, taps=128):
    """A spherical-head stand-in (time and level difference only), written in the SOFA fields the reader needs."""
    import h5py
    import numpy as np
    i = np.arange(n) + 0.5
    el = np.degrees(np.arcsin(1 - 2 * i / n))
    az = np.degrees(np.pi * (1 + 5 ** 0.5) * i) % 360
    a = np.radians(az)
    lat = np.sin(a) * np.cos(np.radians(el))
    t = np.arange(taps)
    ir = np.zeros((n, 2, taps))
    for k in range(n):
        for ear, sgn in ((0, 1), (1, -1)):
            d = 16 + max(0.0, -sgn * lat[k]) * 0.0875 / 343.0 * fs
            ir[k, ear] = 10 ** (sgn * 6.0 * lat[k] / 20) * np.sinc(t - d) * np.hanning(taps)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with h5py.File(path, 'w') as f:
        f['Data.IR'] = ir
        f['Data.SamplingRate'] = np.array([float(fs)])
        f['SourcePosition'] = np.stack([az, el, np.full(n, 1.2)], 1)
    return path


class PrimarySetWithoutFabian(unittest.TestCase):
    """A machine with only the primary set (no FABIAN download, so no spatial_hrtf/data folder) must still render."""

    def setUp(self):
        try:
            import h5py  # noqa: F401
            from spatial_hrtf import binaural
        except Exception as exc:
            self.skipTest(f'the binaural route needs the full requirements ({exc})')
        self.b = binaural
        self.tmp = tempfile.TemporaryDirectory()
        self.prev = dict(binaural._dataset)

    def tearDown(self):
        self.b._dataset.update(self.prev)
        self.tmp.cleanup()

    def test_decoder_is_built_and_cached_where_no_data_folder_exists(self):
        from unittest import mock
        import numpy as np
        store = os.path.join(self.tmp.name, 'libs', 'hrtf')
        main = _synthetic_sofa(os.path.join(store, 'sadie_h11.sofa'))
        _synthetic_sofa(os.path.join(store, 'rates', 'sadie_h11_48000.sofa'), fs=48000)
        path, used = head_sets.resolve('', project_roots=[], store=store)
        self.assertEqual((path, used), (main, 'sadie_h11'))
        self.b.set_dataset(path, used)
        self.assertEqual(int(self.b._load_hrirs(48000).fs), 48000)        # the 48 kHz measurement, not a resample
        missing = os.path.join(self.tmp.name, 'no_fabian', 'HRIRs')
        with mock.patch.object(self.b.data, 'HRIR_DIR', missing):
            dec = np.asarray(self.b.magls(1))
        self.assertEqual(dec.shape[:2], (2, 4))
        self.assertTrue(np.isfinite(dec).all())
        self.assertTrue(os.path.isdir(os.path.dirname(missing)))           # the cache folder was made


if __name__ == '__main__':
    unittest.main()
