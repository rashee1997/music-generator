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

"""Track A, PR A1: the filter opcodes, measured on white noise.

  * `fil_veltrack`: cutoff 1000 Hz moves to ~4000 Hz at velocity 127 (the SSO fix);
  * `fil_keycenter` / `fil_keytrack`: key 84 over key centre 72 doubles the cutoff;
  * `cutoff_oncc1` with a CC1 ramp: the centroid rises and the filter does not click.

Run: python -m unittest tests.test_sfz_filters
"""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))

import sfz_libs
import sfz_py

SR = 22050


def _noise(path, dur=1.5, sr=SR):
    import soundfile as sf
    rng = np.random.default_rng(7)
    x = (0.25 * rng.standard_normal(int(sr * dur))).astype(np.float32)
    sf.write(str(path), np.stack([x, x], 1), sr)
    return str(path)


def _render(sfz, notes, blk=None):
    """Render notes on a fixture patch through sfz_py (the Python engine)."""
    ev = [dict(n) for n in notes]
    offs = [float(n['t']) + float(n['d']) for n in notes]
    b = dict({'library': 'fixture', 'patch': 'p', 'tail_s': 0.2}, **(blk or {}))
    old = sfz_libs.find_patch
    sfz_libs.find_patch = lambda *a, **k: Path(sfz)
    try:
        return sfz_py.render_track(ev, offs, b, lambda t: 1.0, SR)
    finally:
        sfz_libs.find_patch = old


def _cutoff_hz(x, y, sr, lo=80.0, hi=6000.0):
    """-3 dB point of |Y/ X| on white noise: the first frequency (smoothed) where the gain falls to 1/sqrt(2) of
    the passband gain."""
    n = len(x)
    xw = x * np.hanning(n)
    yw = y * np.hanning(n)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    h = np.abs(np.fft.rfft(yw)) / (np.abs(np.fft.rfft(xw)) + 1e-12)
    # smooth over ~25 Hz to tame the noise
    w = max(3, int(25.0 * n / sr) | 1)
    hs = np.convolve(h, np.ones(w) / w, mode='same')
    sel = (f >= lo) & (f <= hi)
    f, hs = f[sel], hs[sel]
    passband = float(np.median(hs[f < lo * 2.5]))
    target = passband / math.sqrt(2.0)
    below = np.where(hs < target)[0]
    if not len(below):
        return float('nan')
    i = int(below[0])
    if i == 0:
        return float(f[0])
    # linear interpolation between the two bins
    a, b = hs[i - 1], hs[i]
    t = (a - target) / max(a - b, 1e-12)
    return float(f[i - 1] + t * (f[i] - f[i - 1]))


class TestFilterOpcodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory()
        cls.root = Path(cls._td.name)
        cls.noise = _noise(cls.root / 'noise.wav')

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def setUp(self):
        sfz_py.clear_cache()

    def _sfz(self, body, name):
        p = self.root / name
        p.write_text(body, encoding='utf-8')
        return p

    def _noise_check(self, sfz, key, vel, t=0.0):
        y = _render(sfz, [dict(t=t, p=key, v=vel, d=1.0)])
        # steady-state window, after the attack and before the release
        import soundfile as sf
        x, _ = sf.read(self.noise, dtype='float32', always_2d=True)
        i0 = int((t + 0.15) * SR)
        n = int(0.8 * SR)
        xw = x[i0:i0 + n, 0]
        yw = y[i0:i0 + n, 0]
        return xw, yw

    def test_fil_veltrack_opens_the_cutoff(self):
        sfz = self._sfz(f'<region> sample={self.noise} key=60 pitch_keycenter=60 cutoff=1000 fil_type=lpf_2p '
                        f'fil_veltrack=2400 resonance=0 ampeg_release=0.01\n', 'veltrack.sfz')
        x, y_lo = self._noise_check(sfz, 60, 1)
        fc_lo = _cutoff_hz(x, y_lo, SR)
        _, y_hi = self._noise_check(sfz, 60, 127)
        fc_hi = _cutoff_hz(x, y_hi, SR)
        # vel 1: 1000 * 2^(2400*1/127/1200) ~ 1001 Hz; vel 127: 1000 * 2^(2400/1200) = 4000 Hz
        self.assertAlmostEqual(fc_lo, 1001.0, delta=1001.0 * 0.05, msg=f'fc_lo {fc_lo}')
        self.assertAlmostEqual(fc_hi, 4000.0, delta=4000.0 * 0.05, msg=f'fc_hi {fc_hi}')

    def test_fil_keycenter_and_keytrack(self):
        # key == pitch_keycenter in each patch, so the sample plays at unity rate and only the filter changes
        sfz72 = self._sfz(f'<region> sample={self.noise} key=72 pitch_keycenter=72 cutoff=1000 fil_type=lpf_2p '
                          f'fil_keytrack=100 fil_keycenter=72 resonance=0 ampeg_release=0.01\n', 'keytrack72.sfz')
        x, y72 = self._noise_check(sfz72, 72, 100)
        fc72 = _cutoff_hz(x, y72, SR)
        sfz84 = self._sfz(f'<region> sample={self.noise} key=84 pitch_keycenter=84 cutoff=1000 fil_type=lpf_2p '
                          f'fil_keytrack=100 fil_keycenter=72 resonance=0 ampeg_release=0.01\n', 'keytrack84.sfz')
        _, y84 = self._noise_check(sfz84, 84, 100)
        fc84 = _cutoff_hz(x, y84, SR)
        # key 72 (the centre): 1000 Hz; key 84: 1000 * 2^(12*100/1200) = 2000 Hz
        self.assertAlmostEqual(fc72, 1000.0, delta=1000.0 * 0.05, msg=f'fc72 {fc72}')
        self.assertAlmostEqual(fc84, 2000.0, delta=2000.0 * 0.05, msg=f'fc84 {fc84}')

    def test_cutoff_oncc_ramp_rises_without_click(self):
        sfz = self._sfz(f'<region> sample={self.noise} key=60 pitch_keycenter=60 cutoff=400 fil_type=lpf_2p '
                        f'cutoff_oncc1=3600 resonance=0 ampeg_release=0.01\n', 'ccramp.sfz')
        cc = {'1': [[0.0, 0.0], [1.0, 127.0]]}
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=1.0, cc=cc)])
        dry = _render(self._sfz(f'<region> sample={self.noise} key=60 pitch_keycenter=60 ampeg_release=0.01\n',
                                'dry.sfz'), [dict(t=0.0, p=60, v=100, d=0.3)])
        # centroid per 0.2 s window from 0.1 s to 0.9 s: monotonic rise as CC1 opens the filter
        cents = []
        for k in range(1, 5):
            seg = y[int(k * 0.2 * SR):int((k * 0.2 + 0.15) * SR), 0].astype(np.float64)
            sp = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
            fr = np.fft.rfftfreq(len(seg), 1.0 / SR)
            cents.append(float((sp * fr).sum() / (sp.sum() + 1e-12)))
        self.assertTrue(all(cents[i] < cents[i + 1] for i in range(len(cents) - 1)), cents)
        # no click: the largest sample-to-sample step stays under the dry noise floor + 6 dB
        step_y = float(np.abs(np.diff(y[:, 0])).max())
        step_dry = float(np.abs(np.diff(dry[:int(0.25 * SR), 0])).max())
        self.assertLess(step_y, 2.0 * step_dry, f'step {step_y:.4f} dry {step_dry:.4f}')

    def test_unsupported_fil_type_plays_unfiltered_and_is_reported(self):
        sfz = self._sfz(f'<region> sample={self.noise} key=60 pitch_keycenter=60 cutoff=300 fil_type=comb '
                        f'ampeg_release=0.01\n', 'comb.sfz')
        patch = sfz_py.parse_patch(sfz)
        self.assertEqual(patch.unread.get('fil_type=comb'), 1)
        y = _render(sfz, [dict(t=0.0, p=60, v=100, d=0.3)])
        x, yw = self._noise_check(sfz, 60, 100)
        # the unfiltered noise keeps its high band: centroid well above the 300 Hz cutoff
        sp = np.abs(np.fft.rfft(yw * np.hanning(len(yw))))
        fr = np.fft.rfftfreq(len(yw), 1.0 / SR)
        centroid = float((sp * fr).sum() / (sp.sum() + 1e-12))
        self.assertGreater(centroid, 2000.0)


if __name__ == '__main__':
    unittest.main()
