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

"""stereo_cues.py - what a plain two-speaker stereo mix can still say about height, size and the room.

Two cues work on any pair of loudspeakers without head filters:

- height (mix preset `stereo_cues`, off by default): a placed track above the listener gets a peak around 7.5 kHz,
  scaled by the sine of its elevation. Blauert's directional bands put a narrow band near 8 kHz "above" for most
  listeners whatever the true direction (Blauert, Spatial Hearing, 1997, section 2.3.1). It is a nudge, not a
  position: the gain is a starting value.
- size: a track's `spatial.object` `width_deg` widens the pair and its `diffuse` share is decorrelated (the
  placement stage's own width and widen), so a large or diffuse sound is wider than a point on stereo too.

One more is for a known speaker pair only (output target `stereo_xtc`, never the default master): crosstalk
cancellation. Each speaker's sound also reaches the far ear, a little later and duller; cancelling that lets the
pair place sound outside the speakers. The filters invert a two-path head model (Woodworth delay, one-pole head
shadow) on the sum and difference of the channels, regularised so no band is boosted past `max_gain_db`, and only
between `low_hz` and `high_hz`. Off-axis or on headphones it sounds worse than plain stereo, which is why it is a
separate file.
"""
import numpy as np
from scipy import signal

SPEED_OF_SOUND = 343.0


def height_cue(x, elevation_deg, sr, cfg):
    """`x` (n, c) with the height band raised by cfg height_db * sin(elevation), or `x` itself when the track is at
    or below the listener's ear."""
    el = float(elevation_deg)
    gain_db = float(cfg.get('height_db', 3.0)) * np.sin(np.radians(np.clip(el, 0.0, 90.0)))
    if gain_db <= 1e-3:
        return x
    b, a = _peak(float(cfg.get('height_hz', 7500.0)), float(cfg.get('height_q', 1.0)), gain_db, sr)
    return signal.lfilter(b, a, np.asarray(x, np.float64), axis=0).astype(np.float32)


def _peak(f0, q, gain_db, sr):
    """RBJ cookbook peaking biquad."""
    A = 10.0 ** (gain_db / 40.0)
    w = 2.0 * np.pi * min(f0, 0.45 * sr) / sr
    alpha = np.sin(w) / (2.0 * q)
    b = np.array([1.0 + alpha * A, -2.0 * np.cos(w), 1.0 - alpha * A])
    a = np.array([1.0 + alpha / A, -2.0 * np.cos(w), 1.0 - alpha / A])
    return b / a[0], a / a[0]


def object_size(obj):
    """(extra spread 0..1, widen 0..1) for a track's `spatial.object` block: width over the half circle a stereo
    pair can show, and the diffuse share as decorrelation."""
    obj = obj or {}
    return (float(np.clip(float(obj.get('width_deg', 0.0)) / 180.0, 0.0, 1.0)),
            float(np.clip(float(obj.get('diffuse', 0.0)), 0.0, 1.0)))


def head_paths(freqs, cfg):
    """The far-ear path relative to the near-ear path for a speaker at +-`speaker_deg`, per frequency: a gain,
    the Woodworth extra delay a(theta + sin theta)/c, and a one-pole head shadow."""
    th = np.radians(float(cfg.get('speaker_deg', 30.0)))
    tau = float(cfg.get('head_radius_m', 0.0875)) * (th + np.sin(th)) / SPEED_OF_SOUND
    shadow = 1.0 / (1.0 + 1j * freqs / float(cfg.get('shadow_hz', 1500.0)))
    return float(cfg.get('far_gain', 0.85)) * np.exp(-2j * np.pi * freqs * tau) * shadow


def xtc_filters(sr, cfg, n_fft=4096):
    """(sum filter, difference filter, delay): FIR filters for the shuffler form of the regularised inverse, and the
    bulk delay they carry (removed again by `xtc`)."""
    f = np.fft.rfftfreq(n_fft, 1.0 / sr)
    far = head_paths(f, cfg)
    max_gain = 10.0 ** (float(cfg.get('max_gain_db', 9.0)) / 20.0)
    beta = 1.0 / (4.0 * max_gain ** 2)                   # |l| / (|l|^2 + beta) peaks at 1 / (2 sqrt(beta))
    lo, hi = float(cfg.get('low_hz', 200.0)), float(cfg.get('high_hz', 6000.0))
    # a raised-cosine blend to a plain pass outside the band: below it the head is transparent, above it the model
    # and the listener's position are too uncertain to cancel anything
    band = np.clip((np.log2(np.maximum(f, 1.0)) - np.log2(lo / 2.0)) / 1.0, 0.0, 1.0) \
        * np.clip((np.log2(hi * 2.0) - np.log2(np.maximum(f, 1.0))) / 1.0, 0.0, 1.0)
    band = 0.5 - 0.5 * np.cos(np.pi * band)
    delay = n_fft // 2                                    # the middle of the window, where it is 1
    bulk = np.exp(-2j * np.pi * f * delay / sr)
    out = []
    for lam in (1.0 + far, 1.0 - far):                    # the head model's eigenvalues: the sum and the difference
        inv = np.conj(lam) / (np.abs(lam) ** 2 + beta)
        h = np.fft.irfft((band * inv + (1.0 - band)) * bulk, n_fft)
        out.append(h * np.hanning(n_fft))
    return out[0], out[1], delay


def xtc(x, sr, cfg):
    """(n, 2) stereo with crosstalk cancellation for a speaker pair at +-`speaker_deg` (see the module notes)."""
    x = np.asarray(x, np.float64)
    hs, hd, delay = xtc_filters(sr, cfg)
    mid, side = 0.5 * (x[:, 0] + x[:, 1]), 0.5 * (x[:, 0] - x[:, 1])
    mid = signal.fftconvolve(mid, hs)[delay:delay + len(x)]
    side = signal.fftconvolve(side, hd)[delay:delay + len(x)]
    return np.stack([mid + side, mid - side], axis=1).astype(np.float32)
