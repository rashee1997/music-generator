"""Render two short briefs on the real stack (pedalboard, tinysoundfont) and check them inside windows.

The windows come from measured renders (2026-12-03: melancholy seed 3 -16.0 LUFS / -3.3 dBTP, joyful seed 3 -14.4 LUFS / -1.5 dBTP,
a second render of each identical to 1e-6) and are wide enough for a different SoundFont build, narrow enough to catch a broken
mix. They measure; they do not say the music sounds good. Skipped when the render stack is missing (scripts/doctor.py says why).
"""
import os, sys, tempfile
import numpy as np
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import doctor

pytestmark = pytest.mark.skipif(any(l == 'FAIL' for l, _, _ in doctor.problems()), reason='render stack missing: python scripts/doctor.py')

CASES = [({'emotion': 'melancholy', 'seed': 3, 'duration_s': 20}, (-17.5, -14.5), 1.0),
         ({'emotion': 'joyful', 'seed': 3, 'duration_s': 20}, (-16.0, -13.0), 1.0)]


def _render(brief, path):
    import compose, presets, render_natural as rn, mixer, soundfile as sf
    presets.reset_projects()
    sc = compose.compose(brief)
    stems, _ = rn.build_stems(sc)
    mixer.mix_and_master(sc, stems, path)
    return sf.read(path)


@pytest.mark.parametrize('brief,lufs_window,_', CASES)
def test_render_lands_inside_its_windows_and_repeats(brief, lufs_window, _):
    import pyloudnorm as pn
    from scipy import signal
    with tempfile.TemporaryDirectory() as d:
        a, sr = _render(brief, os.path.join(d, 'a.wav'))
        b, _sr = _render(brief, os.path.join(d, 'b.wav'))
    assert np.abs(a - b).max() < 1e-4, 'the same brief and seed must give the same samples'
    lufs = pn.Meter(sr).integrated_loudness(a)
    assert lufs_window[0] <= lufs <= lufs_window[1], lufs
    tp = 20 * np.log10(np.abs(signal.resample_poly(a, 4, 1, axis=0)).max())
    assert tp <= -1.0, tp
    f, p = signal.welch(a.mean(1), sr, nperseg=8192)
    assert 250 <= (f * p).sum() / p.sum() <= 1500            # a mix that lost its low or its top moves the centroid out of this band
