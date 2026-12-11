# Copyright (C) 2026 rasheedh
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

"""texture.py - recorded sound, granular clouds, drones and a feedback-delay-network space, shared by the ambience
(environment.py), biome (biome/generators.py), sound-effect (sfx_engine/oneshot.py) and vocal (vocals.py) engines.

    load(path, sr)                 a recording as (n, 2) float32 at sr (cached)
    resolve(files, source)         absolute paths of a preset's files (relative ones from the project holding the preset)
    provenance_problems(...)       a recording names its source and licence, and the files exist and decode
    TextureStream / shuffle_bed    an endless bed from recordings: random segments, equal-power crossfades, no segment
                                   played twice in a row (the "random container" of game audio), so a 20 s take never
                                   loops audibly
    scatter                        one-shots from recordings at Poisson times, each with its own level, varispeed,
                                   side and distance (inverse distance and ISO 9613-1 air)
    granulate                      asynchronous granular cloud from a recording or from band noise
    drone                          slowly breathing, detuned partials: the sustained layer of an ethereal bed
    fdn / space                    an 8-line Jot feedback delay network (Hadamard feedback, mutually prime delays,
                                   per-line absorption for a two-band T60), with an optional shimmer (the tail pitch
                                   shifted and fed back through the network)

The research and the numbers are in references/spatial/ambience-texture.md. Every default below that is not from a
source is a starting value and its docstring says so; a preset sets its own.
"""
import functools
import math
import os

import numpy as np
import scipy.signal as signal

SR = 44100
MAX_FILE_S = 600.0                 # a recorded bed may be long (ten minutes); a one-shot is checked by its own engine
SPACE_KEYS = {'rt60_s', 'hf_ratio', 'mix', 'predelay_ms', 'size', 'shimmer_semitones', 'shimmer_feedback',
              'shimmer_passes', 'diffusion', 'low_cut_hz'}


# ------------------------------------------------------------------------------------------------ recordings
@functools.lru_cache(maxsize=32)
def _load(path, mtime, sr):
    import soundfile as sf
    x, fs = sf.read(path, dtype='float32', always_2d=True)
    if x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    elif x.shape[1] > 2:
        x = x[:, :2]
    if fs != sr:
        g = math.gcd(int(fs), int(sr))
        x = signal.resample_poly(x, sr // g, fs // g, axis=0).astype(np.float32)
    x.setflags(write=False)
    return x


def load(path, sr=SR):
    """(n, 2) float32 at sr; mono files are doubled, extra channels dropped. Cached by path and modification time."""
    return _load(os.path.abspath(path), os.path.getmtime(path), int(sr))


def resolve(files, source=None):
    """Absolute paths of `files`: an absolute path as it is; a relative one from the project that holds the preset
    (`source` is the preset's file, <project>/presets/<kind>/<name>.json), else from a project the session registered."""
    import presets
    roots = []
    if source:
        roots.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(source)))))
    roots += [os.path.dirname(r) for r in reversed(presets.PROJECT_ROOTS)]
    out = []
    for f in files or []:
        f = str(f)
        if os.path.isabs(f):
            out.append(f)
            continue
        out.append(next((os.path.join(r, f) for r in roots if os.path.isfile(os.path.join(r, f))),
                        os.path.join(roots[0] if roots else os.getcwd(), f)))
    return out


def provenance_problems(where, files, source_text, licence, paths, max_s=MAX_FILE_S):
    """A recording is used only with its source and licence written down, and only if it exists and decodes."""
    import soundfile as sf
    out = []
    if not isinstance(files, list) or not files or not all(isinstance(f, str) and f.strip() for f in files):
        return [f'{where}: "files" lists at least one recording (WAV/FLAC/AIFF/OGG in the project)']
    if not str(source_text or '').strip():
        out.append(f'{where}: "source" says where the recording comes from (your own, or the library and its page)')
    if not str(licence or '').strip():
        out.append(f'{where}: "licence" names the licence the recording is used under (read it before you use it)')
    for f, p in zip(files, paths):
        if not os.path.isfile(p):
            out.append(f'{where}: file "{f}" not found ({p})')
            continue
        try:
            info = sf.info(p)
        except Exception as e:                         # noqa: BLE001 - a file that does not decode is the problem itself
            out.append(f'{where}: "{f}" does not decode ({e})')
            continue
        if info.frames / max(1, info.samplerate) > max_s:
            out.append(f'{where}: "{f}" is {info.frames / info.samplerate:.0f} s; the limit is {max_s:.0f} s')
    return out


def _rms(x):
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) if np.size(x) else 0.0


class Bag:
    """Shuffle bag: every item once before any repeats, and never the same item twice in a row across refills."""

    def __init__(self, n, rng):
        self.n, self.rng, self.items, self.last = int(n), rng, [], None

    def next(self):
        if not self.items:
            self.items = list(self.rng.permutation(self.n))
            if self.n > 1 and self.items[0] == self.last:
                self.items.append(self.items.pop(0))
        self.last = self.items.pop(0)
        return int(self.last)


class TextureStream:
    """An endless stereo bed made of random segments of the recordings, joined with equal-power crossfades.

    segment_s   [shortest, longest] segment, seconds (starting value 4-9 s: long enough to keep a gesture whole,
                short enough that a listener never learns the order)
    crossfade_s equal-power crossfade (sin/cos: constant power for uncorrelated material), seconds (starting value 1.5)
    slots       start positions per recording the bag chooses from (starting value 8)
    """

    def __init__(self, sources, sr=SR, rng=None, segment_s=(4.0, 9.0), crossfade_s=1.5, slots=8):
        self.src = [np.asarray(s, np.float32) for s in sources if len(s)]
        if not self.src:
            raise ValueError('a texture needs at least one non-empty recording')
        self.sr, self.rng = int(sr), rng if rng is not None else np.random.default_rng(0)
        lo, hi = (float(segment_s[0]), float(segment_s[1])) if isinstance(segment_s, (list, tuple)) else (float(segment_s),) * 2
        self.seg = (max(0.2, lo), max(0.2, lo, hi))
        self.xf = max(1, int(float(crossfade_s) * self.sr))
        self.slots = [(i, k) for i in range(len(self.src)) for k in range(max(1, int(slots)))]
        self.bag = Bag(len(self.slots), self.rng)
        self.buf = np.zeros((0, 2), np.float32)       # finished samples
        self.tail = None                               # the last crossfade's worth of the previous segment

    def _segment(self):
        i, k = self.slots[self.bag.next()]
        s = self.src[i]
        want = int(self.rng.uniform(*self.seg) * self.sr) + self.xf
        want = min(want, len(s))
        room = len(s) - want
        start = 0 if room <= 0 else int((k + self.rng.uniform(0.0, 1.0)) / (len(self.slots) // len(self.src)) * room)
        return s[min(start, max(0, room)):][:want]

    def _grow(self):
        seg = self._segment()
        if self.tail is None:
            body = seg
        else:
            xf = min(len(self.tail), len(seg) // 2)
            cut = len(self.tail) - xf
            self.buf = np.concatenate([self.buf, self.tail[:cut]])
            a = np.linspace(0.0, np.pi / 2, xf, dtype=np.float32)[:, None]
            body = np.concatenate([seg[:xf] * np.sin(a) + self.tail[cut:] * np.cos(a), seg[xf:]])
        keep = min(self.xf, len(body) // 2)
        self.tail = body[len(body) - keep:].copy()
        self.buf = np.concatenate([self.buf, body[:len(body) - keep]])

    def take(self, n):
        n = int(n)
        while len(self.buf) < n:
            self._grow()
        out, self.buf = self.buf[:n], self.buf[n:]
        return out


def shuffle_bed(sources, seconds, sr=SR, rng=None, **kw):
    """(n, 2) bed of `seconds` from the recordings (see TextureStream)."""
    return TextureStream(sources, sr, rng, **kw).take(int(round(float(seconds) * sr)))


def lerp(x, idx):
    """x read at fractional positions idx (linear interpolation, clamped at the ends); x is (n,) or (n, c)."""
    idx = np.clip(np.asarray(idx, np.float64), 0.0, len(x) - 1.000001)
    i = idx.astype(np.int64)
    f = idx - i
    if np.ndim(x) == 2:
        f = f[:, None]
    return x[i] * (1.0 - f) + x[i + 1] * f


def _pan(x, p):
    a = (float(np.clip(p, -1.0, 1.0)) + 1.0) * np.pi / 4.0
    return np.stack([x * math.cos(a), x * math.sin(a)], axis=1)


def scatter(sources, seconds, sr=SR, rng=None, rate_per_min=6.0, level_range_db=(-6.0, 0.0), varispeed_cents=(-100.0, 100.0),
            pan=(-0.9, 0.9), distance_m=(5.0, 40.0), min_gap_s=0.5, temp_c=None, rh=None):
    """(n, 2) one-shots at Poisson times: each event picks a recording from a shuffle bag, a level within `level_range_db`, a
    varispeed within `varispeed_cents` (pitch and length together, as a tape would), a side within `pan` and a distance
    within `distance_m` (level as 1/r from the nearest distance, the air of that distance by ISO 9613-1).
    Starting values: 6 per minute, +-1 semitone, 5-40 m."""
    import airabs
    rng = rng if rng is not None else np.random.default_rng(0)
    n = int(round(float(seconds) * sr))
    out = np.zeros((n, 2), np.float32)
    mono = [np.asarray(s, np.float32).mean(axis=1) if np.ndim(s) == 2 else np.asarray(s, np.float32) for s in sources]
    mono = [m for m in mono if len(m)]
    if not mono or rate_per_min <= 0:
        return out
    bag = Bag(len(mono), rng)
    t, d0 = 0.0, max(0.5, float(distance_m[0]))
    while True:
        t += max(float(min_gap_s), rng.exponential(60.0 / float(rate_per_min)))
        if t >= seconds:
            break
        x = mono[bag.next()]
        r = 2.0 ** (rng.uniform(*varispeed_cents) / 1200.0)
        if abs(r - 1.0) > 1e-4:
            m = max(2, int(len(x) / r))
            x = lerp(x, np.arange(m) * r).astype(np.float32)
        d = rng.uniform(d0, max(d0, float(distance_m[1])))
        x = x * (10.0 ** (rng.uniform(*level_range_db) / 20.0)) * (d0 / d)
        if d > 1.0:
            x = airabs.apply(x, d - 1.0, temp_c=temp_c, rh=rh, sr=sr)
        s = int(t * sr)
        seg = _pan(x, rng.uniform(*pan))[:n - s]
        out[s:s + len(seg)] += seg
    return out


# ------------------------------------------------------------------------------------------------ granular
def granulate(source, seconds, sr=SR, rng=None, grain_ms=(40.0, 120.0), density_hz=30.0, pitch_semitones=(0.0,),
              jitter_cents=8.0, scan=0.25, position_jitter_s=0.4, spread=0.8, reverse=0.0):
    """(n, 2) asynchronous granular cloud (Roads, Microsound; Truax): Hann-windowed grains at Poisson times.

    grain_ms         [short, long] grain length; 10-100 ms is the documented range, 40-120 ms keeps a smooth cloud
    density_hz       grains per second (starting value 30; hundreds give a dense noise-like cloud)
    pitch_semitones  the set each grain picks its transposition from (0, 7, 12 gives an open fifth-and-octave halo)
    jitter_cents     random detune of each grain
    scan             source seconds the read head moves per second (0 freezes one moment, 1 plays at speed)
    position_jitter_s, spread (0 mono .. 1 full width), reverse (share of grains played backwards)"""
    rng = rng if rng is not None else np.random.default_rng(0)
    src = np.asarray(source, np.float32)
    if src.ndim == 2:
        src = src.mean(axis=1)
    n = int(round(float(seconds) * sr))
    out = np.zeros((n + int(0.5 * sr), 2), np.float32)
    if len(src) < 64 or density_hz <= 0:
        return out[:n]
    lo, hi = (grain_ms if isinstance(grain_ms, (list, tuple)) else (grain_ms, grain_ms))
    pitches = list(pitch_semitones) or [0.0]
    t = 0.0
    while t < seconds:
        t += rng.exponential(1.0 / float(density_hz))
        g = max(16, int(rng.uniform(lo, hi) * 1e-3 * sr))
        r = 2.0 ** ((float(pitches[rng.integers(len(pitches))]) * 100.0 + rng.normal(0.0, jitter_cents)) / 1200.0)
        span = int(g * r) + 2
        pos = (t * float(scan) + rng.normal(0.0, float(position_jitter_s))) * sr
        p0 = int(pos % max(1, len(src) - span)) if len(src) > span else 0
        idx = p0 + np.arange(g) * r
        grain = lerp(src, idx).astype(np.float32) * np.hanning(g).astype(np.float32)
        if reverse and rng.random() < reverse:
            grain = grain[::-1]
        s = int(t * sr)
        if s >= n:
            break
        out[s:s + g] += _pan(grain, rng.uniform(-spread, spread))[:len(out) - s]
    y = out[:n]
    return y / max(1e-9, _rms(y)) * 0.1


def band_noise(seconds, sr=SR, rng=None, band_hz=(400.0, 6000.0)):
    """Band-limited white noise: the source a granular cloud of air uses when it has no recording."""
    rng = rng if rng is not None else np.random.default_rng(0)
    x = rng.standard_normal(int(round(float(seconds) * sr)))
    sos = signal.butter(2, [max(20.0, band_hz[0]), min(sr * 0.45, band_hz[1])], btype='band', fs=sr, output='sos')
    return signal.sosfilt(sos, x).astype(np.float32)


# ------------------------------------------------------------------------------------------------ drone
def drone(seconds, sr=SR, rng=None, root_hz=110.0, ratios=(1.0, 1.5, 2.0, 3.0), voices=3, detune_cents=7.0,
          harmonics=6, tilt_db_oct=-9.0, breathe_hz=(0.03, 0.12), breathe_depth=0.6, drift_cents=4.0, spread=0.7):
    """(n, 2) sustained partials that breathe: every ratio of root_hz is sung by `voices` detuned voices, each with its
    own slow level swell and pitch drift, spread across the field. Starting values throughout: the ratios are an open
    fifth stack, -9 dB/octave a soft pad-like slope, 0.03-0.12 Hz swells a breath you feel rather than hear."""
    rng = rng if rng is not None else np.random.default_rng(0)
    n = int(round(float(seconds) * sr))
    t = np.arange(n, dtype=np.float64) / sr
    out = np.zeros((n, 2), np.float64)
    nyq = 0.45 * sr
    vs = max(1, int(voices))
    for ratio in ratios:
        for v in range(vs):
            cents = (v - (vs - 1) / 2.0) * float(detune_cents) / max(1, vs - 1) * 2.0 if vs > 1 else 0.0
            f0 = float(root_hz) * float(ratio) * 2.0 ** (cents / 1200.0)
            dr = rng.uniform(*breathe_hz)
            drift = 2.0 ** (float(drift_cents) * np.sin(2 * np.pi * dr * 0.7 * t + rng.uniform(0, 2 * np.pi)) / 1200.0)
            phase = 2 * np.pi * np.cumsum(f0 * drift) / sr
            amp = 1.0 - float(breathe_depth) * 0.5 * (1.0 + np.sin(2 * np.pi * dr * t + rng.uniform(0, 2 * np.pi)))
            x = np.zeros(n)
            for h in range(1, int(harmonics) + 1):
                if f0 * h >= nyq:
                    break
                x += 10.0 ** (float(tilt_db_oct) * math.log2(h) / 20.0) * np.sin(h * phase + rng.uniform(0, 2 * np.pi))
            out += _pan(x * amp, rng.uniform(-spread, spread))
    return (out / max(1e-9, _rms(out)) * 0.1).astype(np.float32)


# ------------------------------------------------------------------------------------------------ space
def _is_prime(p):
    return p > 1 and all(p % q for q in range(2, int(p ** 0.5) + 1))


def _delays(size, sr):
    """Eight mutually prime delay lengths (distinct primes are pairwise coprime) spread over 29-71 ms times `size`
    (starting values in the range JOS and Jot use for a room-sized network), never shorter than 256 samples."""
    out = []
    for b in np.geomspace(0.029, 0.071, 8) * float(size) * sr:
        p = max(int(b), 256, out[-1] + 1 if out else 0)
        while not _is_prime(p):
            p += 1
        out.append(p)
    return out


def _hadamard8():
    h = np.array([[1.0]])
    for _ in range(3):
        h = np.block([[h, h], [h, -h]])
    return h / math.sqrt(8.0)


def fdn(x, sr=SR, rt60_s=3.0, hf_ratio=0.5, size=1.0, predelay_ms=20.0, diffusion=0.6):
    """Wet (n, 2) of an 8-line feedback delay network (Jot and Chaigne 1991; J. O. Smith, Physical Audio Signal
    Processing, "FDN Reverberation"): lossless Hadamard feedback, mutually prime delays, and per line the gain
    g = 10^(-3 M / (T60 fs)) with a one-pole low-pass whose pole p = ln(10)/4 log10(g) (1 - 1/a^2), a = T60(high)/T60(dc),
    so the decay at DC is rt60_s and at the top hf_ratio of it. Run in blocks no longer than the shortest delay, so the
    loop is exact. Two Schroeder allpasses diffuse the input first."""
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    n = len(x)
    pre = int(float(predelay_ms) * 1e-3 * sr)
    x = np.concatenate([np.zeros((pre, 2)), x])[:n]
    g_ap = float(np.clip(diffusion, 0.0, 0.85))
    if g_ap > 0:
        for m in (int(0.0047 * sr), int(0.0113 * sr)):       # 4.7 / 11.3 ms: short, incommensurate (starting values)
            b = np.zeros(m + 1)
            b[0], b[-1] = -g_ap, 1.0
            a = np.zeros(m + 1)
            a[0], a[-1] = 1.0, -g_ap
            x = signal.lfilter(b, a, x, axis=0)
    d = _delays(size, sr)
    N, B = 8, min(d)
    H = _hadamard8()
    t60 = max(0.05, float(rt60_s))
    alpha = float(np.clip(hf_ratio, 0.05, 1.0))
    g = np.array([10.0 ** (-3.0 * m / (t60 * sr)) for m in d])
    p = np.array([math.log(10.0) / 4.0 * math.log10(gi) * (1.0 - 1.0 / alpha ** 2) for gi in g])
    p = np.clip(p, 0.0, 0.999)
    b_in = np.array([[1, 1], [1, -1], [1, 1], [-1, 1], [1, -1], [-1, -1], [1, 1], [-1, 1]], np.float64) * 0.5
    c_out = np.array([[1, 1], [1, -1], [-1, 1], [1, 1], [-1, -1], [1, -1], [-1, 1], [1, 1]], np.float64) / math.sqrt(N)
    lines = [np.zeros(n + m + B) for m in d]
    zi = np.zeros(N)
    y = np.zeros((n, 2))
    for t0 in range(0, n, B):
        L = min(B, n - t0)
        o = np.empty((N, L))
        for i in range(N):
            seg = lines[i][t0:t0 + L]
            # H_i(z) = g (1 - p) / (1 - p z^-1)
            o[i], zf = signal.lfilter([g[i] * (1.0 - p[i])], [1.0, -p[i]], seg, zi=[zi[i]])
            zi[i] = zf[0]
        y[t0:t0 + L] = o.T @ c_out
        w = H @ o + b_in @ x[t0:t0 + L].T
        for i in range(N):
            lines[i][t0 + d[i]:t0 + d[i] + L] += w[i]
    return y


def pitch_shift(x, semitones, sr=SR, grain_s=0.09):
    """Overlap-add pitch shift (Hann grains at 4x overlap, each read at the new rate). Coarse, which is fine for a
    diffuse reverb tail, the only thing it is used on here."""
    x = np.asarray(x, np.float64)
    r = 2.0 ** (float(semitones) / 12.0)
    G = max(64, int(grain_s * sr))
    hop = G // 4
    w = np.hanning(G)
    n = len(x)
    out = np.zeros_like(x)
    norm = np.zeros(n)
    idx = np.arange(G) * r
    wx = w[:, None] if x.ndim == 2 else w
    for s in range(0, n, hop):
        src = s + idx
        ok = src < n - 1
        if not ok.any():
            break
        m = min(G, n - s)
        grain = lerp(x, src) * (ok[:, None] if x.ndim == 2 else ok)
        out[s:s + m] += (grain * wx)[:m]
        norm[s:s + m] += w[:m]
    return out / np.maximum(norm, 1e-3)[:, None] if x.ndim == 2 else out / np.maximum(norm, 1e-3)


@functools.lru_cache(maxsize=64)
def _wet_gain(sr, kw):
    """1 / the RMS energy of the network's response to a unit impulse: a steady noise comes out of the wash at about
    the level it went in, and the gain does not depend on the signal (so a sum of parts gets the wash of the sum)."""
    k = dict(kw)
    imp = np.zeros(int((min(float(k['rt60_s']), 20.0) * 1.2 + 0.3) * sr))
    imp[0] = 1.0
    ir = fdn(imp, sr, **k)
    return 1.0 / max(1e-9, math.sqrt(float(np.sum(ir ** 2)) / 2.0))


def space_problems(cfg, where='space'):
    if not isinstance(cfg, dict):
        return [f'{where}: an object like {{"rt60_s": 4, "mix": 0.4}}']
    out = [f'{where}: unknown key "{k}" (known: {", ".join(sorted(SPACE_KEYS))})' for k in cfg if k not in SPACE_KEYS]
    lim = dict(rt60_s=(0.1, 60.0), hf_ratio=(0.05, 1.0), mix=(0.0, 1.0), predelay_ms=(0.0, 500.0), size=(0.25, 4.0),
               shimmer_semitones=(-24.0, 24.0), shimmer_feedback=(0.0, 0.9), shimmer_passes=(0, 4), diffusion=(0.0, 0.85),
               low_cut_hz=(0.0, 2000.0))
    for k, (lo, hi) in lim.items():
        v = cfg.get(k)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi):
            out.append(f'{where}.{k}: a number from {lo} to {hi}')
    return out


def space(x, sr=SR, cfg=None, seed=0):
    """x with a feedback-delay-network space and an optional shimmer mixed in; same shape as x (mono stays mono).

    rt60_s 3, hf_ratio 0.5, predelay_ms 20, size 1, mix 0.3, diffusion 0.6 are starting values. shimmer_semitones (12 is
    the classic octave) with shimmer_feedback (0.5 and up is the classic bloom) and shimmer_passes (2) feed the pitched
    tail back through the network: each pass is the previous one shifted and reverberated again, scaled by the feedback,
    so the halo climbs and decays like a pitch shifter inside the loop. low_cut_hz keeps the wash off the bass."""
    c = dict(cfg or {})
    mono = np.ndim(x) == 1
    xs = np.stack([x, x], axis=1) if mono else np.asarray(x, np.float64)
    kw = dict(rt60_s=c.get('rt60_s', 3.0), hf_ratio=c.get('hf_ratio', 0.5), size=c.get('size', 1.0),
              predelay_ms=c.get('predelay_ms', 20.0), diffusion=c.get('diffusion', 0.6))
    wet = fdn(xs, sr, **kw)
    semi, fb = float(c.get('shimmer_semitones', 0.0) or 0.0), float(c.get('shimmer_feedback', 0.0) or 0.0)
    if semi and fb > 0:
        cur = wet
        for _ in range(int(c.get('shimmer_passes', 2))):
            cur = fb * fdn(pitch_shift(cur, semi, sr), sr, **dict(kw, predelay_ms=0.0))
            wet = wet + cur
    lc = max(20.0, float(c.get('low_cut_hz', 0.0) or 0.0))   # never a sub-audio wash: the loop's gain is highest at DC
    wet = signal.sosfilt(signal.butter(2, lc, btype='high', fs=sr, output='sos'), wet, axis=0)
    wet *= _wet_gain(sr, tuple(sorted(kw.items())))   # a fixed gain (unit-energy response): linear, so parts still sum
    m = float(np.clip(c.get('mix', 0.3), 0.0, 1.0))
    y = math.cos(m * np.pi / 2) * xs + math.sin(m * np.pi / 2) * wet
    return (y.mean(axis=1) if mono else y).astype(np.float32)
