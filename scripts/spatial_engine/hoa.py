# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""hoa.py - one ambisonic bus for the whole piece (mix preset `immersive.engine: "hoa_bus"`).

Every source, every reflection and every late tail is written into one higher-order ambisonic sound field
(real spherical harmonics, ACN order, the vendored spaudiopy normalisation), and that field is decoded once:

  binaural   through the measured-head MagLS filters (spatial_hrtf.binaural.magls)
  speakers   through an all-round decoder (AllRAD, Zotter & Frank 2012) built on the engine's own VBAP
  ambix      the field itself, ACN / SN3D

What that buys over placing each stem with its own filter:
  * a moving source is a gain curve on the harmonics, sample by sample: no filter is ever switched;
  * a moving source keeps its room: every image source is followed along the path, with its own delay
    (so each reflection has its own Doppler shift), level and direction;
  * the late field is rendered once for the piece, not once per stem;
  * the room can change between sections (`scenes` on the space preset).

The interface is the one mixer.mix_stems expects of a bus: add(name, signal, spec), add_reverb(signal), result().
Nothing here decides anything: places come from the presets, the room from the space preset.
"""
import collections
import json
import os
import tempfile
import threading
import zlib

import numpy as np

import compute
from phys_core import medium
from scipy import signal

from spatial_hrtf import _rust_ops

from . import objects as object_meta
from . import trajectory

ABS_FIR_TAPS = 129                      # room.absorption_fir's own length: a tap's absorption filter is never longer
IN_RAM_BYTES = 768 * 1024 * 1024       # a longer field is kept in a temporary file instead of in memory
BLOCK = 1 << 18
# Rows of the field written at a time. Measured on a 90 s source at order 5 (36 columns): 8192 rows 0.95 s per
# encoder pass, 65536 rows 0.49 s, 131072 rows 0.51 s, 262144 rows 0.93 s. The pass is memory-bound, and a block
# that small spent most of its time on the 36-column temporary; 65536 rows is about 9 MB of temporary.
ROWS = 1 << 16
# How much of one source's tap signals are held at once. Holding them turns one bus pass per tap into one pass per
# group (see encode_many); the cap keeps a long piece with many taps from trading a saved pass for an allocation.
SIGNAL_BUDGET = 256 * 1024 * 1024
HEADROOM_BYTES = 4 * 1024 ** 3          # memory left for the main field, the stems, the decoder and the system when the workers are counted
SPAN_LEAD_S = 0.25                     # the air filter is zero-phase: it rings this long before a source's first sample
SPAN_PAD_S = 1.0                       # silence after a source's last sample that its reflections and air filter can still fill
SILENCE = 1e-7                         # a sample below this is no signal
STEREO_DEG = 30.0                      # where an unplaced stereo stem's two channels sit in a field with no head


def _hrtf():
    from spatial_hrtf import binaural
    return binaural


def _alloc(n, k):
    """(n, k) float32 zeros; on disk when it would not fit comfortably in memory (5 minutes at order 5 is 1.9 GB)."""
    if n * k * 4 <= IN_RAM_BYTES:
        return np.zeros((n, k), np.float32), None
    fd, path = tempfile.mkstemp(suffix='.hoa')
    os.close(fd)
    try:
        arr = np.memmap(path, dtype=np.float32, mode='w+', shape=(n, k))
    except OSError:
        os.remove(path)                    # a full disk must not leave the half-made file behind
        raise
    if os.name != 'nt':                    # POSIX keeps an unlinked file alive while it is mapped: a killed render leaves nothing
        try:
            os.unlink(path)
            return arr, None
        except OSError:
            pass
    return arr, path


def read(x, pos):
    """x at fractional sample positions (clipped to the signal): 4-point Lagrange interpolation of the neighbouring
    samples (a local 4-tap FIR — streamable, and identical in shape to binaural_jit.lagrange4). Was a block-wise
    CubicSpline solve (Stage 1, MIX_CACHE_VERSION 3). Integer positions are exact, including both edges."""
    x = np.asarray(x, dtype=np.float64)
    got = _rust_ops.lagrange4_pos_f64(x, pos)
    if got is not None:
        return got
    n = len(x)
    pos = np.clip(np.asarray(pos, dtype=np.float64), 0.0, n - 1.0)
    if n < 4:
        return np.full(len(pos), x[0] if n else 0.0)
    i0 = np.clip(np.floor(pos).astype(np.int64), 1, n - 3)
    t = pos - i0
    v0, v1, v2, v3 = x[i0 - 1], x[i0], x[i0 + 1], x[i0 + 2]
    w0 = -t * (t - 1.0) * (t - 2.0) / 6.0
    w1 = (t + 1.0) * (t - 1.0) * (t - 2.0) / 2.0
    w2 = -(t + 1.0) * t * (t - 2.0) / 2.0
    w3 = (t + 1.0) * t * (t - 1.0) / 6.0
    return w0 * v0 + w1 * v1 + w2 * v2 + w3 * v3


def _add(bus, start, values):
    """Add rows [start, start + len(values)) to the field.

    The field is a `_FieldSink` (or a `_FieldView` row range of one), which decodes the rows straight away; a plain
    array is the test path, which keeps them. These two are the only ways `encode`/`encode_many` write.
    """
    add = getattr(bus, 'add', None)
    if add is not None:
        add(start, values)
    else:
        n = len(values)
        bus[start:start + n] += values


def _add_gained(bus, start, signals, gains):
    """Add `signals (n, T) @ gains (T, K)` without building the field rows, when the sink can.

    A sink that decodes linearly (binaural, speakers) can take fixed-direction signals straight to its outputs:
    the field it would have held is `signals @ gains`, and its decode is linear, so the gains fold into the
    decoder instead (`GainedBinauralStream`, or `gains @ D` for loudspeakers). Returns False when the caller must
    write the field rows itself (a plain array, AmbiX, or no Rust)."""
    add = getattr(bus, 'add_gained', None)
    return bool(add is not None and add(start, signals, gains))


def _rows(obj, a, b):
    """Rows [a, b) of a field sink (a live window that decodes) or of a plain array (the tests' path)."""
    window = getattr(obj, 'window', None)          # numpy has its own .view: the sink's factory is called window
    return window(a, b) if window is not None else obj[a:b]


def encode(bus, s, g):
    """Add signal s to the field with harmonic gains g: (K,) for a fixed direction, (m, K) on the control grid."""
    n = min(len(s), len(bus))
    s = np.asarray(s[:n], np.float32)
    g = np.asarray(g, np.float32)
    hop = trajectory.HOP
    # Row blocks, all harmonics at once: the field is stored row by row, and writing it a column at a time walked
    # the whole array once per harmonic (most of a render's time went there). Each block goes to the sink, which
    # decodes it before the next one is written, so a whole-piece field is never held.
    for a in range(0, n, ROWS):
        b = min(n, a + ROWS)
        if g.ndim == 1:
            if _add_gained(bus, a, s[a:b, None], g[None, :]):
                continue
            got = _rust_ops.encode_block(np.ascontiguousarray(s[a:b]), np.ascontiguousarray(g))
            _add(bus, a, got if got is not None else s[a:b, None] * g[None, :])
            continue
        got = _rust_ops.encode_moving_block(np.ascontiguousarray(s[a:b]), g, a, hop)
        if got is not None:
            _add(bus, a, got)
            continue
        at = np.arange(a, b) / hop                            # linear between control points
        i = np.minimum(at.astype(np.int64), len(g) - 2)
        fr = np.clip(at - i, 0.0, 1.0).astype(np.float32)[:, None]
        _add(bus, a, s[a:b, None] * (g[i] * (1.0 - fr) + g[i + 1] * fr))


_ABS_CACHE = collections.OrderedDict()   # (surface coefficients, transform size, rate) -> absorption spectrum
_ABS_CACHE_BYTES = 192 * 1024 * 1024     # the cache's whole size. A spectrum is (size / 2 + 1) complex128 values: 64 MB for a 3 minute
                                         # source, and the size is part of the key, so a count limit let 256 of them (16 GB) pile up
_ABS_LOCK = threading.Lock()


def window_span(w, sr):
    """(a, b): the samples of a room's input window that can carry sound, padded for what the room does after and before.

    A room scene feeds a source through a window that is zero outside its section. A still source's reflections are
    time-invariant, so the part of the source outside the window gives zeros in and zeros out: only the window, the
    lead of the zero-phase air filter and the tail of the longest reflection need rendering (the same constants a
    source's own span uses). Returns (0, 0) when the window is silent."""
    nz = np.flatnonzero(np.asarray(w) > 1e-9)
    if not nz.size:
        return 0, 0
    n = len(w)
    return int(max(0, nz[0] - SPAN_LEAD_S * sr)), int(min(n, nz[-1] + 1 + SPAN_PAD_S * sr))


def _group_size(count, n, budget=SIGNAL_BUDGET):
    """How many signals of `n` samples are held at once: at least one, at most `count`."""
    return max(1, min(int(count), int(budget) // max(int(n) * 4, 1)))


def _absorption_response(coeffs, size, sr):
    """The room's absorption FIR as a spectrum at `size` points, kept per (coefficients, size, rate).

    A room's taps share their coefficients: one image-source tap is two side walls, the next is a wall and the
    floor, and every source plays in the same room for the whole piece. Designing the filter and transforming it
    once per distinct surface combination is what makes a tap cost one multiply instead of a filter design.
    """
    key = (tuple(round(float(c), 9) for c in coeffs), int(size), int(sr))
    with _ABS_LOCK:
        got = _ABS_CACHE.get(key)
        if got is not None:
            _ABS_CACHE.move_to_end(key)
            return got
    from spatial_hrtf import room
    fir = np.asarray(room.absorption_fir(np.asarray(coeffs, float), sr=sr), np.float32)
    # The room's filter is linear phase, i.e. centred: as a causal response its spectrum carries e^(-j w 64), which
    # would put every tap 64 samples (1.45 ms) past the path length `room.taps` computed for it. Rolled to the front
    # the spectrum is exactly zero phase, and the tap's own sample offset (`tap_signals`) is then its whole delay.
    # The roll is of the *padded* response: that is what makes it a circular shift, i.e. exactly e^(+j w g) H.
    pad = np.zeros(int(size), np.float32)
    pad[:len(fir)] = fir
    got = np.fft.rfft(np.roll(pad, -room.group_delay(len(fir))))   # complex64: the taps are float32 in the end
    if got.nbytes <= _ABS_CACHE_BYTES:
        with _ABS_LOCK:
            _ABS_CACHE[key] = got
            while sum(v.nbytes for v in _ABS_CACHE.values()) > _ABS_CACHE_BYTES and len(_ABS_CACHE) > 1:
                _ABS_CACHE.popitem(last=False)             # the least recently used goes first
    return got


def tap_signals(raw, taps, sr, temp_c, rh, physics=True, budget=SIGNAL_BUDGET):
    """Yield (signals (n, T) float32, the T taps) for the reflection taps of a still source, in groups.

    A tap is a delay, a direction, a distance and a material. Rendered one at a time that is a 129-tap
    `lfilter` for the absorption, a 1025-tap FFT convolution for the air and its own 36-column pass over the
    field: about 365 000 forward transforms and 300 write passes in a 180 s piece, which was 715 s of a 907 s
    mix (`docs/mix_profile_palace.md` (not in the repo)).

    The source's spectrum is taken once. Each tap is then one multiply by its own response - the absorption
    filter (the room's own `absorption_fir`, exactly), the air absorption at that tap's path (ISO 9613-1
    applied as the gain it is, rather than through a 1025-tap approximation of it) and spherical spreading
    1/distance - and one inverse transform; the delay is the sample offset the tap's signal is written at.
    A phase ramp in the frequency domain is the same shift and costs a full complex exponential per tap,
    which was most of what was left. `size` is padded by the longest delay and the filter so nothing wraps.

    The taps come back grouped so that `encode_many` can add a group to the field in one pass: the field is
    memory-bound, so a pass per tap cost about ten times a pass per source. `budget` is how many bytes of tap
    signals a group may hold; a group is never empty, whatever the length.

    `physics` off is the room's `path_physics: false`: level and air are left out and only the delay and the
    material colour the tap, exactly as the per-tap loop did.
    """
    import airabs
    from scipy.fft import irfft as _irfft, next_fast_len

    n = len(raw)
    delays = [int(round(max(0.0, float(t.get('delay_ms', 0.0))) / 1000.0 * sr)) for t in taps]
    keep = [(t, d) for t, d in zip(taps, delays) if 0 <= d < n]
    if not keep:
        return
    size = int(next_fast_len(n + max(d for _, d in keep) + ABS_FIR_TAPS, real=True))
    spec = np.fft.rfft(np.asarray(raw, dtype=np.float32), size)                # complex64: half the memory and a faster transform than complex128
    keep.sort(key=lambda td: tuple(round(float(c), 9) for c in td[0]['coeffs']))   # taps of one surface combination are neighbours: its spectrum is built once, not per tap
    air = None                                     # air absorption in nepers per metre over the bins: the same for every tap, only the path differs
    last_key, last_resp = None, None
    group = _group_size(len(keep), n, budget)
    # One spectrum-sized scratch per source, reused by every tap: the per-tap `last_resp * 1/d` and
    # `spec * h` and their exponentials allocated three full spectra per tap, each freed a moment later
    # (about 32 MB each for a 3 minute source at order 5).
    prod = np.empty_like(spec)
    resp = np.empty_like(spec)
    gainspec = None
    for start in range(0, len(keep), group):
        chunk = keep[start:start + group]
        if _rust_ops.have('tap_convolve_chunk'):
            uniq_keys, key_to_idx = [], {}
            fir_idx = np.empty(len(chunk), dtype=np.uint32)
            inv_dist = np.empty(len(chunk), dtype=np.float32)
            air_dist = np.zeros(len(chunk), dtype=np.float32)
            delays_arr = np.empty(len(chunk), dtype=np.uint32)
            for j, (tap, d) in enumerate(chunk):
                key = tuple(round(float(c), 9) for c in tap['coeffs'])
                idx = key_to_idx.get(key)
                if idx is None:
                    idx = len(uniq_keys)
                    key_to_idx[key] = idx
                    uniq_keys.append(_absorption_response(tap['coeffs'], size, sr))
                fir_idx[j] = idx
                delays_arr[j] = d
                dist = float(tap.get('distance_m', 1.0))
                if not physics:
                    inv_dist[j] = 1.0
                else:
                    inv_dist[j] = 1.0 / max(dist, 1e-9)
                    if dist > 1.0:
                        if air is None:
                            air = (airabs.alpha_spectrum(size, sr, temp_c, rh) * (-np.log(10.0) / 20.0)).astype(np.float32)
                        air_dist[j] = dist - 1.0
            fir_specs = np.stack(uniq_keys, axis=0)
            got = _rust_ops.tap_convolve_chunk(spec, fir_specs, fir_idx, inv_dist, air, air_dist, delays_arr, size, n)
            if got is not None:
                yield got, [t for t, _ in chunk]
                continue
        out = np.zeros((n, len(chunk)), np.float32)
        for j, (tap, d) in enumerate(chunk):
            key = tuple(round(float(c), 9) for c in tap['coeffs'])
            if key != last_key:
                last_key, last_resp = key, _absorption_response(tap['coeffs'], size, sr)
            dist = float(tap.get('distance_m', 1.0))
            if not physics:
                use = last_resp                 # read-only: the response is shared by every tap of this surface
            else:
                np.multiply(last_resp, np.float32(1.0 / max(dist, 1e-9)), out=resp)
                use = resp
                if dist > 1.0:
                    if air is None:
                        air = (airabs.alpha_spectrum(size, sr, temp_c, rh) * (-np.log(10.0) / 20.0)).astype(np.float32)
                    if gainspec is None:
                        gainspec = np.empty_like(spec)
                    np.multiply(air, np.float32(dist - 1.0), out=gainspec)
                    np.exp(gainspec, out=gainspec)                 # 10 ** (-alpha * m / 20), a float32 exponential
                    np.multiply(resp, gainspec, out=resp)          # same order as `h *= exp(...)` was: (1/d) then air
            np.multiply(spec, use, out=prod)
            y = _irfft(prod, size, overwrite_x=True)[:n]
            if d:                                  # the tap's delay is where its signal starts, not a phase ramp
                out[d:n, j] = y[:n - d]
            else:
                out[:, j] = y
        yield out, [t for t, _ in chunk]


def encode_many(bus, signals, gains):
    """Add several signals to the field in one pass: `signals` (n, T) float32, `gains` (T, K).

    bus[t, :] += sum_j signals[t, j] * gains[j, :]

    Same arithmetic as calling `encode` once per signal with a fixed direction, written as one product per row
    block so the field is read and written once instead of once per tap. That is the difference between a
    reflection pass per tap and a reflection pass per source: the field is memory-bound (or, past
    IN_RAM_BYTES, a file), so the passes are what cost.
    """
    signals = np.asarray(signals, np.float32)
    gains = np.asarray(gains, np.float32)
    n = min(len(bus), signals.shape[0])
    for a in range(0, n, ROWS):
        b = min(n, a + ROWS)
        if _add_gained(bus, a, signals[a:b], gains):
            continue
        got = _rust_ops.encode_many_block(np.ascontiguousarray(signals[a:b]), np.ascontiguousarray(gains))
        _add(bus, a, got if got is not None else signals[a:b] @ gains)


def encode_moving_many(bus, signals, gains):
    """Add several moving signals to the field in one pass: `signals` (n, T), `gains` T arrays of (m, K) on the
    control grid. The same field as calling `encode` once per signal, written (and decoded) once per row block."""
    signals = np.asarray(signals, np.float32)
    gl = [np.asarray(g, np.float32) for g in gains]
    if not gl:
        return
    if len({g.shape for g in gl}) != 1 or gl[0].ndim != 2 or len(gl[0]) < 2 or not _rust_ops.have('encode_moving_many_block'):
        for j, g in enumerate(gl):
            encode(bus, signals[:, j], g)
        return
    g3 = np.ascontiguousarray(np.stack(gl, axis=0))
    n = min(len(bus), signals.shape[0])
    hop = trajectory.HOP
    for a in range(0, n, ROWS):
        b = min(n, a + ROWS)
        got = _rust_ops.encode_moving_many_block(signals[a:b], g3, a, hop)
        if got is None:                                       # the numpy form of the same lerp, summed per signal
            at = np.arange(a, b) / hop
            i = np.minimum(at.astype(np.int64), g3.shape[1] - 2)
            fr = np.clip(at - i, 0.0, 1.0).astype(np.float32)[:, None]
            got = sum(signals[a:b, j, None] * (g[i] * (1.0 - fr) + g[i + 1] * fr) for j, g in enumerate(gl))
        _add(bus, a, got)


DECODER_BANDS_HZ = 400.0   # where a two-band speaker decode hands the basic decoder over to max-rE (Gerzon: ~400-700 Hz)

_ALLRAD = {}
_ALLRAD2 = {}


def _sphere_points(points):
    """A Fibonacci sphere: near-uniform directions, any count, no external grid files."""
    i = np.arange(points) + 0.5
    el = np.degrees(np.arcsin(1.0 - 2.0 * i / points))
    az = (np.degrees(i * np.pi * (3.0 - np.sqrt(5.0))) + 180.0) % 360.0 - 180.0
    return az, el


def allrad_matrix(speakers, order, points=1200, max_re=True):
    """The decoder of _allrad, kept per layout: building it pans 1200 virtual loudspeakers, which took longer than
    decoding a short piece. `max_re=False` is the basic (unweighted) decoder the low band of `decoder_bands` uses."""
    key = (json.dumps(speakers, sort_keys=True, default=str), int(order), int(points), bool(max_re))
    if key not in _ALLRAD:
        _ALLRAD[key] = _allrad(speakers, order, points, max_re)
    return _ALLRAD[key]


def allrad2_matrix(speakers, order, points=1200, max_re=True):
    """AllRAD2 (Zotter & Frank, AES 2018), kept per layout.

    AllRAD's loudness error comes from the linear superposition of the sampled-Ambisonic panning function and
    VBAP: each is energy-preserving, but the sum of the two is not. AllRAD2 superimposes their *squares*, takes the
    square root, and decodes with the resulting panning function. The paper reports a loudness spread of 2.75 dB
    for AllRAD and 0.22 dB for AllRAD2 on the 4+5+0 layout (nine loudspeakers, order not stated in the abstract).
    """
    key = (json.dumps(speakers, sort_keys=True, default=str), int(order), int(points), bool(max_re))
    if key not in _ALLRAD2:
        _ALLRAD2[key] = _allrad2(speakers, order, points, max_re)
    return _ALLRAD2[key]


def _allrad2(speakers, order, points=1200, max_re=True):
    """(speakers, K) AllRAD2 decoder on a Fibonacci kernel, normalised to unit mean plane-wave power."""
    from spatial_hrtf import sph
    from . import pan
    az, el = _sphere_points(points)
    Y = _hrtf().gains(order, az, el)                                                # (J, K), the encoder's own convention: azimuth clockwise
    a = sph.unity_gain(sph.max_rE_weights(order)) if max_re else np.ones(order + 1)
    a = a / np.sqrt(np.sum((2.0 * np.arange(order + 1) + 1.0) / (4.0 * np.pi) * a ** 2))
    anm = sph.repeat_per_order(a)
    bld = Y @ (anm[:, None] * Y.T)                                                  # band-limited Dirac on the kernel
    names = [s['name'] for s in speakers]
    g = np.zeros((points, len(names)))
    for j in range(points):
        for name, v in pan.gains(az[j], el[j], speakers).items():
            g[j, names.index(name)] = v
    square = np.sqrt(4.0 * np.pi / points * (bld ** 2) @ (g ** 2))                     # AllRAD2 panning, (J, L)
    d = 4.0 * np.pi / points * square.T @ Y                                           # (L, K)
    power = np.mean(np.sum((Y @ d.T) ** 2, axis=1))
    return d / np.sqrt(power)


def probe_brir(imm, space, sr=44100, azimuth=0.0, distance=2.0, seconds=2.5, score=None):
    """The room as two ears hear it: an impulse at (azimuth, 0, distance) through the bus, decoded to headphones.
    This is what the ISO 3382-1 rows measure (a room measure is defined on an impulse response, not on music)."""
    bus = HoaBus(sr, int((imm or {}).get('order', 5)), 'binaural', imm, space, score)
    x = np.zeros((int(seconds * sr), 1), np.float32)
    x[0] = 1.0
    bus.add('probe', x, dict(role='melody', spatial=dict(azimuth=float(azimuth), elevation=0.0,
                                                         distance=float(distance))))
    return bus.result()


def _allrad(speakers, order, points=1200, max_re=True):
    """(speakers, K) decoder: the field is sampled by many virtual loudspeakers on a sphere and each one is panned
    onto the real layout with the engine's VBAP (All-Round Ambisonic Decoding). max-rE weights per order keep the
    side lobes down; the matrix is scaled so a plane wave keeps unit power on average."""
    from spatial_hrtf import sph
    from . import pan
    i = np.arange(points) + 0.5
    el = np.degrees(np.arcsin(1.0 - 2.0 * i / points))                 # a Fibonacci sphere: near-uniform, any size
    az = (np.degrees(i * np.pi * (3.0 - np.sqrt(5.0))) + 180.0) % 360.0 - 180.0
    names = [s['name'] for s in speakers]
    g = np.zeros((points, len(names)))
    for j in range(points):
        for name, v in pan.gains(az[j], el[j], speakers).items():
            g[j, names.index(name)] = v
    w = sph.max_rE_weights(order) if max_re else np.ones(order + 1)
    y = _hrtf().gains(order, az, el) * sph.repeat_per_order(w)[None, :]
    d = 4.0 * np.pi / points * g.T @ y
    power = np.mean(np.sum((d @ _hrtf().gains(order, az, el).T) ** 2, axis=0))
    return d / np.sqrt(power)


def ambix(field):
    """The engine's field (orthonormal real harmonics) as AmbiX: ACN order, SN3D, W = the plain pressure."""
    order = int(np.sqrt(field.shape[1]) - 1)
    scale = np.concatenate([[np.sqrt(4.0 * np.pi / (2 * n + 1))] * (2 * n + 1) for n in range(order + 1)])
    return np.asarray(field, np.float32) * scale[None, :].astype(np.float32)


def scene_fade_samples(sc, bar_s, sr):
    """Samples one scene's room takes to arrive. A scene must say how long it takes (`transition_s`, or
    `transition_bars` at the piece's tempo): with neither, the old code gave a one-sample fade, which is a step in the
    reflection feeds and the late send, heard as a click at the room change."""
    if 'transition_s' in sc:
        fade = float(sc['transition_s'])
    elif 'transition_bars' in sc:
        fade = float(sc['transition_bars']) * bar_s
    else:
        raise ValueError('a space scene needs "transition_s" or "transition_bars": a room that changes with no '
                         'transition is a one-sample switch (a click)')
    return max(1, int(fade * sr))


def scene_weights(rise):
    """Per-room input weights from the rising windows [1, r1, r2, ...] (room 0 is always on).

    Room i is heard while it has risen and the next one has not: r_i - r_{i+1}. That telescopes to exactly one when
    the rises are nested, and it stays at one when two transitions overlap, where the old r_i * (1 - r_{i+1}) summed
    to 1 + r2 * (1 - r1) (up to +1.9 dB). Rises that are not nested are clipped at zero and renormalised."""
    r = [np.asarray(x, float) for x in rise]
    w = [np.maximum(r[i] - r[i + 1], 0.0) for i in range(len(r) - 1)] + [r[-1]]
    total = np.sum(w, axis=0)
    return [x / np.maximum(total, 1e-12) for x in w]


class _FieldView:
    """Rows [a, b) of a `_FieldSink`: the handle a source writes into, so it never sees the whole field."""

    def __init__(self, sink, a, b):
        self.sink, self.a, self.b = sink, int(a), int(b)

    def __len__(self):
        return self.b - self.a

    def window(self, a, b):
        """A smaller window of the same sink: `_source` cuts a span out of the range it was given."""
        return _FieldView(self.sink, min(self.a + int(a), self.b), min(self.a + int(b), self.b))

    def add(self, start, values):
        start, n = int(start), min(len(values), len(self))
        if start < 0 or n <= 0:
            return
        self.sink.add(self.a + start, values[:n])

    def add_gained(self, start, signals, gains):
        start, n = int(start), min(len(signals), len(self) - int(start))
        if start < 0 or n <= 0:
            return True
        return self.sink.add_gained(self.a + start, signals[:n], gains)


class _FieldSink:
    """One piece's sound field, row block by row block, decoded as it goes.

    The field is never held whole. Every source writes its rows here (`encode`/`encode_many` land in `add`), and the
    block is decoded into the output before the next one is written, so the whole-piece `(n, K)` field and every
    worker's partial field are gone (order 5, 3 minutes: 1.15 GB each).

    It is also where the binaural decode stops being 72 passes over the whole piece: one transform of a block serves
    both ears and all harmonics, and the decoder is a 36 x 2 matrix product in the frequency domain (P5 of
    `docs/mix_memory_profile.md` (not in the repo)).

    A binaural block is a filter convolution, so it runs overlap-save: the last `len(filter) - 1` rows are carried
    into the next block. A block that does not continue the previous one resets that history to zero, which is
    exactly right, because it is a different contribution (another tap group, a late tail, another source) and every
    contribution starts from silence.

    `speakers` and `ambix` are linear per row too, so the same stream decodes them without a field: a matrix product
    per block, and for AmbiX the scaled rows themselves (that field *is* the deliverable).
    """

    def __init__(self, bus, n, out=None):
        self.bus, self.n, self.k, self.decode = bus, int(n), bus.k, bus.decode
        # Buses other than HoaBus (the AmbiX bus, test stubs) have one band, so they keep `out_channels()`.
        width = bus.sink_channels() if hasattr(bus, 'sink_channels') else bus.out_channels()
        self.out = np.zeros((self.n, width), np.float32) if out is None else out
        self._cursor = None
        self._stream = None
        self._gstream, self._gcursor, self._ggains = None, None, None
        if self.decode == 'binaural':
            h, self.M, self.L = bus.decoder_spectra()          # shared by every worker: (2, M, K) complex64
            self._h = h
            self._hist = np.zeros((self.L - 1, self.k), np.float32)
            # Stage 3: the same overlap-save decode with its state (carried rows, plans, scratch) inside
            # Rust. It is the same arithmetic block for block; the whole-array path below stays the fallback.
            self._stream = _rust_ops.binaural_stream(self.L, h)
            if (self._stream is not None and hasattr(bus, 'decoder_filters')
                    and not os.environ.get('MUSICGEN_NO_GAINED')):
                self._gstream = _rust_ops.gained_stream(bus.decoder_filters(), self.M)
        elif self.decode == 'speakers':
            d = bus.field_decoder() if hasattr(bus, 'field_decoder') else bus.speaker_matrix()
            self._d = d.astype(np.float32).T                   # (K, speakers), or (K, 2 x speakers) in two bands
        else:
            self._scale = ambix(np.ones((1, self.k), np.float32))[0]

    def __len__(self):
        return self.n

    def window(self, a, b):
        return _FieldView(self, a, b)

    def add(self, start, values):
        """Decode rows [start, start + len(values)) of this contribution into the output."""
        start = int(start)
        values = np.asarray(values, np.float32)
        n = min(len(values), self.n - start)
        if n <= 0:
            return
        if start != self._cursor and self.decode == 'binaural':
            self._hist[:] = 0.0                                # a new contribution: its filter starts from silence
            if self._stream is not None:
                self._stream.reset()
        self._cursor = start + n
        self._gcursor = None                                   # a gained contribution after this one starts from silence
        if self.decode == 'binaural':
            self._binaural(start, values[:n])
        elif self.decode == 'speakers':
            self.out[start:start + n] += values[:n] @ self._d
        else:
            self.out[start:start + n] += values[:n] * self._scale     # AmbiX: every contribution is added, then scaled

    def add_gained(self, start, signals, gains):
        """Fixed-direction signals `(n, T)` with harmonic gains `(T, K)` straight to the output; False = not here."""
        start = int(start)
        signals = np.asarray(signals, np.float32)
        gains = np.asarray(gains, np.float32)
        n = min(len(signals), self.n - start)
        if n <= 0:
            return True
        if os.environ.get('MUSICGEN_NO_GAINED'):
            return False                                       # the field route, for an A/B against this one
        if self.decode == 'speakers':
            self.out[start:start + n] += signals[:n] @ (gains @ self._d)
            self._cursor = None
            return True
        t = signals.shape[1]
        if self.decode != 'binaural' or self._gstream is None or t >= self.k or not self.out.flags.c_contiguous:
            return False
        if start != self._gcursor or self._ggains is None or not np.array_equal(gains, self._ggains):
            self._gstream.set_gains(np.ascontiguousarray(gains))     # a new contribution: its filters start from silence
            self._ggains = gains.copy()
        self._gcursor = start + n
        self._cursor = None                                    # and the field contribution after it starts from silence too
        step = int(self._gstream.max_block)
        for a in range(0, n, step):
            seg = np.ascontiguousarray(signals[a:min(n, a + step)])
            self._gstream.push_add(seg, self.out, start + a)
        return True

    def _binaural(self, start, v):
        if self._stream is not None and hasattr(self._stream, 'push_add') and self.out.flags.c_contiguous:
            step = int(self._stream.max_block)
            for a in range(0, len(v), step):
                seg = np.ascontiguousarray(v[a:a + step], dtype=np.float32)
                self._stream.push_add(seg, self.out, start + a)
            return
        if self._stream is not None:
            # The stream decodes any block up to its own buffer; a bigger contribution is fed in those
            # pieces. Many small pushes and one big push give the same samples (block-size invariance is
            # tested in tests/test_rust_streaming.py), so the caller's block size stops mattering here.
            step = int(self._stream.max_block)
            for a in range(0, len(v), step):
                seg = np.ascontiguousarray(v[a:a + step], dtype=np.float32)
                self.out[start + a:start + a + len(seg), :2] += self._stream.push(seg)
            return
        if not v.any() and not self._hist.any():
            return                                             # silence into a silent filter adds nothing
        L, M = self.L, self.M
        buf = np.empty((len(v) + L - 1, self.k), np.float32)   # ~9 MB: the carried rows, then this block
        buf[:L - 1] = self._hist
        buf[L - 1:] = v
        f = np.fft.rfft(buf, M, axis=0)                        # one transform per block, not per harmonic
        # The decoder filters are complex64, so the decode is computed there too (Complex32 in Rust):
        # the block spectrum is cast once, not per ear, and the error is ~1e-7 relative — far below the audio LSB.
        fc = np.ascontiguousarray(f.astype(np.complex64, copy=False))
        got = _rust_ops.binaural_block(fc, self._h) if _rust_ops.have('binaural_block') else None
        for e in (0, 1):
            spec = got[e] if got is not None else np.einsum('fk,fk->f', f, self._h[e])
            y = np.fft.irfft(spec, M)
            self.out[start:start + len(v), e] += y[L - 1:L - 1 + len(v)]
        self._hist[:] = buf[len(v):]                           # the rows the next block needs


def _merge(base, over):
    out = dict(base or {})
    for k, v in (over or {}).items():
        out[k] = _merge(out.get(k), v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class HoaBus:
    places_tracks = True               # mixer._place leaves every placed track for this bus

    def __init__(self, sr=44100, order=5, decode='binaural', imm=None, space=None, score=None, speakers=None,
                 room_only=False):
        if decode not in ('binaural', 'speakers', 'ambix'):
            raise ValueError(f'HoaBus cannot decode to "{decode}"')
        self.sr, self.order, self.decode = int(sr), int(order), decode
        self.k = (self.order + 1) ** 2
        self.imm, self.space, self.score = imm or {}, space or {}, score or {}
        self.medium = medium.from_score(self.score)            # the place's air (or sea, or CO2): c, absorption, Doppler scale
        self.speakers, self.room_only = speakers, room_only
        self.speaker_decoder = str((self.imm.get('decoder') or 'allrad2'))
        if self.speaker_decoder not in ('allrad', 'allrad2'):
            raise ValueError(f'immersive.decoder "{self.speaker_decoder}" is not one of allrad, allrad2')
        bands = self.imm.get('decoder_bands') or {}
        self.band_split_hz = (float(bands.get('crossover_hz', DECODER_BANDS_HZ))
                              if decode == 'speakers' and bands.get('enabled') else None)
        self.sources, self.reverb = [], None
        self.field_dynamics_trace = None

    def speaker_matrix(self, max_re=True):
        """The decode matrix this piece asked for: AllRAD2 by default, AllRAD when an older preset says so.
        `max_re=False` gives the same decoder without the max-rE order weights (the low band of a two-band decode)."""
        if self.speaker_decoder == 'allrad':
            return allrad_matrix(self.speakers, self.order, max_re=max_re)
        return allrad2_matrix(self.speakers, self.order, max_re=max_re)

    def field_decoder(self):
        """(rows, K) matrix the sink applies to each block: the speaker decoder, or, with `decoder_bands` on, the
        max-rE decoder stacked over the basic one, so both bands are decoded linearly in one pass and crossed over
        once in `result()` (the field is never kept, so the split has to happen after the decode)."""
        if self.band_split_hz is None:
            return self.speaker_matrix()
        return np.vstack([self.speaker_matrix(True), self.speaker_matrix(False)])

    def sink_channels(self):
        """Channels a sink decodes into: `out_channels()`, twice the speakers while the two bands are apart."""
        return self.out_channels() * (2 if self.band_split_hz is not None else 1)

    # ------------------------------------------------------------------ what the mixer hands in
    def add(self, name, y, spec):
        y = np.asarray(y, np.float32)
        if y.size:
            self.sources.append((name, y if y.ndim == 2 else y[:, None], dict(spec or {})))

    def add_reverb(self, ret):
        if ret is not None and len(ret):
            self.reverb = np.asarray(ret, np.float32)

    # ------------------------------------------------------------------ the room, per section
    def _states(self, n):
        """[(reflections block, input window or None)]: the space's own room, then one per scene. Windows are
        raised-cosine and always sum to one, so two identical rooms crossfade to exactly the same room."""
        import mix_context
        import spatial
        # a piece with no space of its own still gets the open-air reflections, as on the per-stem engine: a source
        # with no reflection at all sits inside the head
        base = (self.space.get('reflections') if mix_context.space_owned(self.space) else None)             or spatial.ACOUSTIC_SPACES['outdoor_open']
        scenes = self.space.get('scenes') or []
        if not scenes:
            return [(base, None)]
        tm = trajectory._tempo(self.score)
        bar_s = float(tm.sec(trajectory._beats_per_bar(self.score)))
        cfgs, starts, fades = [base], [0], [0]
        for sc in sorted(scenes, key=lambda s: trajectory.seconds(s.get('anchor') or {}, self.score, tm)):
            cfgs.append(_merge(cfgs[-1], sc.get('space_overrides')))
            starts.append(int(trajectory.seconds(sc.get('anchor') or {}, self.score, tm) * self.sr))
            fades.append(scene_fade_samples(sc, bar_s, self.sr))
        t = np.arange(n)
        rise = [np.ones(n)] + [np.sin(0.5 * np.pi * np.clip((t - a) / f, 0.0, 1.0)) ** 2
                               for a, f in zip(starts[1:], fades[1:])]
        out = []
        for cfg, w in zip(cfgs, scene_weights(rise)):
            if np.any(w > 0):
                out.append((cfg, None if np.all(w == 1.0) else w))
        return out

    # ------------------------------------------------------------------ one source
    # ------------------------------------------------------------------ where each source is heard, and on how many cores
    def _span(self, y, spec):
        """(a, b): the samples a source can be heard in. A source that stands still is rendered over this span only: the
        direct sound, every reflection and the late-field send are time-invariant, so the part before its first
        sample and after its last (plus `SPAN_PAD_S` for the longest reflection and the air filter) is silence in,
        silence out. A moving source keeps its whole length, because its path is a function of the time of day."""
        n = len(y)
        if (spec.get('spatial') or {}).get('trajectory'):
            return 0, n
        loud = np.abs(y).max(axis=1) if y.ndim == 2 else np.abs(y)
        nz = np.flatnonzero(loud > SILENCE)
        if not nz.size:
            return 0, 0
        return int(max(0, nz[0] - SPAN_LEAD_S * self.sr)), int(min(n, nz[-1] + 1 + SPAN_PAD_S * self.sr))

    def _run(self, bus, stereo, sends, name, y, spec, states, span):
        """One source into (bus, stereo, sends), over its span."""
        a, b = span
        if b <= a:
            return
        if a == 0 and b >= len(y):
            return self._source(bus, stereo, sends, name, y, spec, states)
        local = {}
        window = [(cfg, None if w is None else w[a:b]) for cfg, w in states]
        self._source(_rows(bus, a, b), _rows(stereo, a, b), local, name, y[a:b], spec, window)
        for key, (refl, send) in local.items():
            if key not in sends:
                sends[key] = [refl, np.zeros(len(bus), np.float32)]
            sends[key][1][a:b] += send

    def _workers(self, n):
        """How many sources are rendered at once: the mix preset's `render.mix_workers` ('auto' = one per core), cut so
        the partial fields (one per worker, each (n, K) float32) stay inside four times IN_RAM_BYTES."""
        import mixer
        import mix_schema
        w = mix_schema.section(mixer._mix(), 'render').get('mix_workers', 1)
        w = (os.cpu_count() or 1) if w == 'auto' else max(1, int(w))
        # When Rust rayon kernels are active, each kernel already parallelises across all CPU cores without the GIL;
        # capping Python workers at 2 avoids 8-16x per-worker RAM duplication and thread-pool oversubscription.
        if self.decode == 'binaural' and _rust_ops.have('binaural_stream') and _rust_ops.have('encode_moving_block'):
            w = min(w, 2)
        return int(max(1, min(w, self.workers_that_fit(n))))

    def workers_that_fit(self, n, free_bytes=None):
        """How many sources can be rendered at once in the memory this process may still take.

        A worker no longer holds a partial field: it decodes its own rows as it goes, so it carries the decoded
        output ((n, out_channels) float32), a stereo bypass ((n, 2) float32), a group of tap signals
        (`SIGNAL_BUDGET`) and the source's own working arrays (measured: about 30 float32 arrays of n). That is
        what turned a 9 GB palace mix into a few hundred MB per worker. The count is what fits in the free memory
        less `HEADROOM_BYTES`, and never fewer than one."""
        import resources
        free = float(resources.available_gb()) * 1e9 if free_bytes is None else float(free_bytes)
        per_worker = self.sink_channels() * n * 4 + n * 2 * 4 + SIGNAL_BUDGET + 30 * n * 4
        return int(max(1, (free - HEADROOM_BYTES) // max(per_worker, 1)))

    def out_channels(self):
        """How many channels `result()` has: two ears, one channel per loudspeaker, or the field itself."""
        if self.decode == 'binaural':
            return 2
        return len(self.speakers) if self.decode == 'speakers' else self.k

    def decoder_spectra(self):
        """((2, M, K) complex64 spectra of the ear filters, transform size, filter length), built once per bus."""
        if getattr(self, '_spec', None) is None:
            from scipy.fft import next_fast_len
            dec = np.asarray(_hrtf().magls(self.order), np.float32)        # (2, K, 256)
            size = int(next_fast_len(ROWS + dec.shape[-1] - 1))
            self._spec = (np.fft.rfft(dec, size, axis=-1).astype(np.complex64).transpose(0, 2, 1), size,
                          dec.shape[-1])
        return self._spec

    def decoder_filters(self):
        """(2, K, taps) float32 MagLS filters in time: what `decoder_spectra` transforms, for the gained route."""
        if getattr(self, '_dec_td', None) is None:
            self._dec_td = np.ascontiguousarray(np.asarray(_hrtf().magls(self.order), np.float32))
        return self._dec_td

    def _sink(self, n):
        return _FieldSink(self, n)

    def _place_all(self, bus, stereo, sends, states, n):
        spans = [self._span(y, spec) for _, y, spec in self.sources]
        workers = min(self._workers(n), len(self.sources))
        if self.decode == 'ambix':
            workers = 1                                    # the field is the deliverable: a worker copy is the thing we removed
        if workers <= 1:
            for (name, y, spec), span in zip(self.sources, spans):
                self._run(bus, stereo, sends, name, y, spec, states, span)
            return
        import mix_context
        from concurrent.futures import ThreadPoolExecutor
        ctx = mix_context.current()
        order = sorted(range(len(self.sources)), key=lambda i: -(spans[i][1] - spans[i][0]))
        chunks, load = [[] for _ in range(workers)], [0] * workers
        for i in order:                                    # the longest first, each onto the least loaded worker
            j = load.index(min(load))
            chunks[j].append(i)
            load[j] += spans[i][1] - spans[i][0] + 1

        def work(chunk):
            mix_context.make_current(ctx)                  # the context is per thread: this one reads the piece's own
            own = self._sink(n)                            # rows decoded as they are written: no partial field at all
            st = np.zeros((n, 2), np.float32)
            sd = {}
            for i in chunk:
                name, y, spec = self.sources[i]
                self._run(own, st, sd, name, y, spec, states, spans[i])
            return own.out, st, sd

        with ThreadPoolExecutor(max_workers=workers) as pool:
            parts = list(pool.map(work, [c for c in chunks if c]))
        for own, st, sd in parts:
            for a in range(0, n, BLOCK):
                bus.out[a:a + BLOCK] += own[a:a + BLOCK]   # a decoded output is (n, 2): a few tens of MB per worker
            stereo += st
            for key, (refl, send) in sd.items():
                if key not in sends:
                    sends[key] = [refl, np.zeros(len(bus), np.float32)]
                sends[key][1] += send
            del own                                        # dead once it is summed in, so the peak is one worker's output

    def _source(self, bus, stereo, sends, name, y, spec, states):
        import airabs
        import mixer
        H = _hrtf()
        sr, n = self.sr, len(y)
        sp = spec.get('spatial')
        placed = bool(sp) and sp.get('binaural') is not False
        if not placed:                                   # a track the piece keeps out of the 3-D field
            if self.room_only:
                return
            if self.decode == 'binaural':
                stereo[:n] += y if y.shape[1] == 2 else np.repeat(y, 2, axis=1)
            else:
                for ch, az in ((0, -STEREO_DEG), (y.shape[1] - 1, STEREO_DEG)):
                    encode(bus, y[:, ch] * (0.707 if y.shape[1] == 1 else 1.0), H.gains(self.order, az, 0.0)[0])
            return
        meta = object_meta.of(spec)
        meta = meta if object_meta.renders(meta) else {}
        az, el, dist = mixer.place_of(spec, self.imm)
        traj = sp.get('trajectory')
        p = trajectory.path(traj, az, el, dist, n, sr, self.score)
        if p is not None and trajectory.is_anchor(traj, spec.get('role')):
            p = trajectory.anchor(p, az, el, dist, float(self.imm.get('anchor_max_span_deg', 6.0)))
        track_space = mixer.resolve_space(sp['space']) if sp.get('space') else None
        near = ((track_space or self.space).get('distance') or {}).get('near_field')
        temp_c, rh = (None if sp.get('temp_c') is None else float(sp['temp_c'])), (None if sp.get('rh') is None else float(sp['rh']))
        dryness = float(np.clip(float(spec.get('input_dryness') or 0.0), 0.0, 1.0))
        wet = dryness > 0.0
        wet_scale = float(1.0 - dryness)
        # a recorded stereo stem keeps its pair even when L/R correlate (dual-mono section):
        # folding it to mono then imposing a synthetic ITD destroys the recorded image (VSCO audit F4).
        # dry stems keep the old correlation gate so legacy renders are bit-identical.
        hw = mixer.pair_half_width(y, sp, self.imm) if p is None and (self.imm or wet) else 0.0
        if wet and p is None and y.shape[1] == 2 and hw == 0.0:
            hw = float(sp.get('half_width_deg', 12.0))
        parts = ([(y[:, 0], az - hw, 0.707), (y[:, 1], az + hw, 0.707)] if hw > 0 and y.shape[1] == 2
                 else [(y.mean(axis=1), az, 1.0)])
        back = max(dist, 1.0)                            # the mixer already applied 1/r for the track's own distance
        baked_m = float(sp.get('baked_distance_m', 2.5)) if wet else 1.0
        dop = float((traj or {}).get('doppler_strength', 1.0)) if (traj or {}).get('doppler', True) else 0.0
        t = np.arange(n, dtype=float) if p is not None else None        # only a moving source reads at fractional positions
        for x, a0, weight in parts:
            x = np.asarray(x, np.float32) * np.float32(weight)          # float32 throughout: the field and every tap signal are float32 in the end
            raw = x * np.float32(back)
            if p is None:
                d_s = None
                air_m = max(0.0, dist - baked_m) if wet else max(0.0, dist - 1.0)
                direct = airabs.apply(x, air_m, temp_c, rh, sr=sr, fast=True) if air_m > 0.0 else x
                g = (object_meta.object_gains(H.gains, self.order, a0, el, meta) if meta else H.gains(self.order, a0, el))[0]
            else:
                d_s = trajectory.at_samples(p, 2, 0, n)
                lead = dop * (d_s - d_s.min()) / medium.speed_of_sound() * sr                     # the path the sound still has to travel
                direct = (read(raw, t - lead) if dop else raw) / np.maximum(d_s, 1.0)
                alpha = airabs.alpha_spectrum(H.DVF_BLOCK, sr, temp_c, rh)                        # cached: same grid every source
                direct = H.stft_gain(direct, lambda k: 10.0 ** (-alpha * max(d_s[k] - 1.0, 0.0) / 20.0))
                g = (object_meta.object_gains(H.gains, self.order, p[:, 0], p[:, 1], meta) if meta
                     else H.gains(self.order, p[:, 0], p[:, 1]))
            if not self.room_only:
                dif = float(meta.get('diffuse', 0.0))
                if dif > 0.0:                        # that share of the power around the listener, the rest direct
                    seed = zlib.crc32(f'{name}|{a0:g}'.encode())
                    feed = object_meta.diffuse_feed(direct * np.float32(np.sqrt(dif)), sr, seed=seed)
                    encode_many(bus, feed, np.stack([H.gains(self.order, da, de)[0]
                                                     for da, de in object_meta.DIFFUSE_DIRECTIONS]))
                    direct = direct * np.float32(np.sqrt(1.0 - dif))
                is_near = bool(near and near.get('enabled', True)
                               and (dist if p is None else float(p[:, 2].min())) < float(near.get('max_m', 1.0)))
                if is_near and self.decode == 'binaural':   # the two ears hear different distances: no field holds that
                    dec = H.magls(self.order)
                    if p is None:
                        ears = np.stack([compute.conv(direct, g @ dec[e])[:n] for e in (0, 1)], axis=1)
                        ears = H.apply_near_field(ears, a0, el, dist, near, sr)
                    else:
                        az_s, el_s = trajectory.at_samples(p, 0, 0, n), trajectory.at_samples(p, 1, 0, n)
                        ears = H._stft_place(direct, az_s, el_s, self.order, sr)
                        ears = H.apply_near_field(ears, az_s, el_s, d_s, near, sr)
                    stereo[:n] += ears
                else:
                    ears = None
                    if self.decode == 'binaural' and sp.get('render') == 'direct':
                        # a foreground object straight through the head set, not the order-N field
                        from spatial_hrtf import direct as direct_hrtf
                        ears = (direct_hrtf.render(direct, a0, el, sr) if p is None else
                                direct_hrtf.render(direct, trajectory.at_samples(p, 0, 0, n),
                                                   trajectory.at_samples(p, 1, 0, n), sr))
                    nfc_cfg = self.imm.get('nfc') or {}
                    if ears is not None:
                        stereo[:n] += ears[:n]
                    elif (nfc_cfg.get('enabled') and p is None and dist < float(nfc_cfg.get('max_m', 1.0))
                            and not self.room_only):
                        from . import nfc as nfc_mod
                        sigs = nfc_mod.apply(direct, self.order, dist, sr,
                                             float(nfc_cfg.get('ref_m', 1.0)),
                                             float(nfc_cfg.get('max_gain_db', 30.0)))
                        for m in range(self.order + 1):
                            encode(bus, sigs[:, m], g[m * m:(m + 1) * (m + 1)])
                    else:
                        encode(bus, self._height_cue(direct, el if p is None else float(np.mean(p[:, 1]))), g)
            refl_own = (track_space or {}).get('reflections') if track_space else None
            for refl, w in ([(refl_own, None)] if refl_own else states):
                if not isinstance(refl, dict):
                    continue
                feed = raw * np.float32(wet_scale) if w is None else np.multiply(raw, w[:n], dtype=np.float32) * np.float32(wet_scale)
                a, b = (0, n) if (w is None or p is not None) else window_span(w[:n], self.sr)
                if b > a:                                # outside its window a room's input is zero, so its reflections are too
                    self._reflections(_rows(bus, a, b), feed[a:b], refl, a0, el, dist, p, dop, temp_c, rh)
                key = id(refl)
                if key not in sends:
                    sends[key] = [refl, np.zeros(len(bus), np.float32)]
                sends[key][1][:n] += feed * (0.707 if len(parts) == 2 else 1.0)   # a pair sends its mono mean

    def _height_cue(self, direct, el):
        """The stereo_cues height band on a placed source when this bus decodes to a two-loudspeaker pair: the pair
        has no height channel, so elevation is otherwise lost (immersive.speaker_height_cue, on by default)."""
        if (self.decode != 'speakers' or self.room_only or not self.speakers or len(self.speakers) != 2
                or not self.imm.get('speaker_height_cue', True) or el <= 0.0):
            return direct
        import mix_schema
        from mix_engine import stereo_cues
        from mix_engine.core import _mix
        cues = mix_schema.section(_mix(), 'stereo_cues')
        return stereo_cues.height_cue(np.asarray(direct, np.float32)[:, None], el, self.sr, cues)[:, 0]

    def _reflections(self, bus, raw, refl, az, el, dist, p, dop, temp_c, rh):
        import airabs
        from spatial_hrtf import room
        H = _hrtf()
        sr, n = self.sr, len(raw)
        physics = bool(refl.get('path_physics', True))
        geom = refl.get('geometry')

        def air(s, metres):
            return airabs.apply(s, metres - 1.0, temp_c, rh, sr=sr, fast=True) if physics and metres > 1.0 else s

        if geom and p is None:
            # Still source in a shoebox: every tap is delay + material + air + distance. One transform of the
            # source serves all of them, and one pass over the field adds all their directions; see tap_signals.
            for signals, group in tap_signals(raw, room.taps(geom, az, el, dist, sr=sr), sr, temp_c, rh,
                                              physics=physics):
                gains = np.stack([H.gains(self.order, t['azimuth'], t['elevation'])[0] for t in group])
                encode_many(bus, signals, gains)
        elif geom:
            direct, images = room.image_tracks(geom, p[:, 0], p[:, 1], p[:, 2], sr=sr)
            t = np.arange(n, dtype=float)
            grid = np.arange(len(direct)) * trajectory.HOP
            c_m = medium.speed_of_sound()
            lead = dop * (direct - direct.min()) / c_m
            # The images are summed into the field a group at a time (`encode_moving_many`): one field block and
            # one decode per group instead of one per image. Each image is the same arithmetic as before.
            group = _group_size(len(images), n)
            for g0 in range(0, len(images), group):
                part = images[g0:g0 + group]
                sigs = np.empty((n, len(part)), np.float32)
                gains = []
                for j, im in enumerate(part):
                    delay = np.interp(t, grid, (lead + (im['path_m'] - direct) / c_m) * sr)
                    s = read(raw, t - delay)
                    path_t = np.interp(t, grid, im['path_m'])
                    if physics:
                        s = s / path_t
                    # centred: the wall's linear-phase filter must not add its 64 samples to the image's own path
                    s = room.apply_absorption(s, im['coeffs'], sr=sr)
                    # Shortcut: one air filter per image, for its mean path, while the direct sound gets the exact air
                    # of its own path. Air per sample (the `_air_moving` blend) was measured here at +10% on a five
                    # second move (2.79 s -> 3.06 s, two cores) and is not audited yet; a reflection's brightness is a
                    # second-order cue next to its delay, so it waits for a render that says it lags a long move.
                    sigs[:, j] = np.asarray(air(s, float(np.mean(im['path_m']))), np.float32)[:n]
                    gains.append(H.gains(self.order, im['azimuth'], im['elevation']))
                encode_moving_many(bus, sigs, gains)
        else:
            a_mean = az if p is None else float(np.mean(p[:, 0]))
            d_mean = dist if p is None else float(np.mean(p[:, 2]))
            for key, grow, cutoff, direction, level in H.fixed_plan(a_mean):
                gain = float(refl.get(key + '_gain', 0.0)) * level
                d = int(float(refl.get(key + '_delay_ms', 0.0)) / 1000.0 * sr * (1.0 + grow * d_mean))
                if gain <= 0.0 or not 0 < d < n:
                    continue
                s = np.zeros(n)
                s[d:] = raw[:n - d] * gain
                extra = medium.speed_of_sound() * d / sr
                if physics:
                    s = s / max(d_mean + extra, 1e-6)
                s = signal.sosfilt(signal.butter(2, min(sr * 0.45, float(refl.get(key + '_cutoff_hz', cutoff))),
                                                 'low', fs=sr, output='sos'), s)
                encode(bus, air(s, d_mean + extra), H.gains(self.order, direction[0], direction[1])[0])

    def _late(self, bus, refl, send):
        """The late field of one room, once for everything that plays in it. `level_db` is the tail's power against
        the dry power of a steady broadband source; a source with more low end rings longer, as it does in a room."""
        from spatial_hrtf import room
        cfg = room.late_cfg(refl)
        if not cfg or not cfg.get('enabled', False) or len(send) < 2048:
            return
        dirs = room.directions(dict(cfg, bias_azimuth_deg=float(cfg.get('bias_azimuth_deg', 0.0))))
        raw_lvl = cfg.get('level_db', -18.0)
        lvl_db = -18.0 if raw_lvl in (None, 'auto') else float(raw_lvl)
        level = 10.0 ** (lvl_db / 20.0) / np.sqrt(len(dirs))
        H = _hrtf()
        # One pass over the field per group of directions, not one per direction: the tail itself is six
        # convolutions, but the field is memory-bound and adding six columns at a time costs what one did.
        group = _group_size(len(dirs), len(send))
        for start in range(0, len(dirs), group):
            part = list(range(start, min(len(dirs), start + group)))
            if _rust_ops.have('late_encode_chunk'):
                irs = np.stack([room.late_ir(dict(cfg, seed=int(cfg.get('seed', 7)) + i), self.sr).astype(np.float32)
                                for i in part], axis=0)
                gains = np.stack([H.gains(self.order, dirs[i][0], dirs[i][1])[0] for i in part], axis=0).astype(np.float32)
                if getattr(bus, 'add_gained', None) is not None and self.decode != 'ambix':
                    tails = _rust_ops.late_tails_chunk(send, irs, level)     # the tails without their field
                    if tails is not None:
                        encode_many(bus, tails, gains)                       # -> straight to the ears / speakers
                        continue
                got = _rust_ops.late_encode_chunk(send, irs, gains, level)
                if got is not None:
                    _add(bus, 0, got)
                    continue
            tails = np.zeros((len(send), len(part)), np.float32)
            gains = np.zeros((len(part), self.k), np.float32)
            for j, i in enumerate(part):
                az, el = dirs[i]
                ir = room.late_ir(dict(cfg, seed=int(cfg.get('seed', 7)) + i), self.sr).astype(float)
                tails[:, j] = compute.oaconv(send, ir)[:len(send)] * (level / np.sqrt(np.sum(ir ** 2)))
                gains[j] = H.gains(self.order, az, el)[0]
            encode_many(bus, tails, gains)

    # ------------------------------------------------------------------ the field and its decoders
    def field(self):
        """The piece, decoded, with the score's medium as the active one (see `_field`)."""
        with medium.use(self.medium):
            return self._field()

    def _field(self):
        """The piece, decoded: ((n, out_channels) output, the (n, 2) bypass sum, None).

        No (n, K) field exists at any point. Every source writes row blocks into a `_FieldSink`, which decodes each
        block before the next one is written, and a worker decodes into its own output, so there is no partial field
        either. The third item is always None: there is no temp file to clean up any more.
        """
        n = max([len(y) for _, y, _ in self.sources] + [0])
        if self.reverb is not None and not self.room_only:
            n = max(n, len(self.reverb))
        bus = self._sink(n)
        stereo = np.zeros((n, 2), np.float32)          # float32: every field and every tap signal is float32 in the end
        sends, states = {}, self._states(n)
        self._place_all(bus, stereo, sends, states, n)
        for refl, send in sends.values():
            self._late(bus, refl, send)
        if self.reverb is not None and not self.room_only:
            ret = self.reverb if self.reverb.ndim == 2 else np.repeat(self.reverb[:, None], 2, axis=1)
            if self.decode == 'binaural':
                stereo[:len(ret)] += ret[:, :2]
            else:                                         # the shared reverb return, wide: it has no place of its own
                for ch, az in ((0, -2 * STEREO_DEG), (1, 2 * STEREO_DEG)):
                    encode(bus, ret[:, ch], _hrtf().gains(self.order, az, 0.0)[0])
        return bus.out, stereo, None

    def result(self):
        out, stereo, _ = self.field()
        if self.band_split_hz is not None:
            out = self._join_bands(out)
        if (self.imm.get('field_dynamics') or {}).get('enabled'):
            if self.decode == 'ambix':
                from . import field_dynamics
                out, self.field_dynamics_trace = field_dynamics.process(out, self.sr, self.imm['field_dynamics'])
            else:                                      # no field exists on this delivery: say so rather than pretend
                import warnings
                warnings.warn(f'immersive.field_dynamics acts on an AmbiX delivery only; this one decodes to '
                              f'{self.decode}, so it is ignored', RuntimeWarning, stacklevel=2)
        if self.decode == 'binaural':
            out += stereo                              # the tracks that bypass the field, and the shared reverb return
            # The bottom octave belongs to no direction: a head has no shadow at 60 Hz, so what the order-5
            # decoder does down there is only its own error. Share the band between the ears (immutable when it
            # already is, which is what the per-stem route measures: 0.97 coherence at 40 Hz).
            from . import bass_head
            out = bass_head.apply(out, self.sr, (self.imm or {}).get('bass_head'))
        return out.astype(np.float32, copy=False)

    def _join_bands(self, out):
        """(n, speakers): the max-rE half high-passed plus the basic half low-passed, 4th-order Linkwitz-Riley.
        The two halves of an LR4 pair sum to an all-pass, so a source the two decoders agree on keeps its level."""
        from scipy.signal import butter, sosfilt
        sp = self.out_channels()
        hz = min(self.band_split_hz, 0.45 * self.sr)
        lo, hi = butter(2, hz, 'low', fs=self.sr, output='sos'), butter(2, hz, 'high', fs=self.sr, output='sos')
        y = sosfilt(np.vstack([hi, hi]), out[:, :sp], axis=0) + sosfilt(np.vstack([lo, lo]), out[:, sp:], axis=0)
        return y.astype(np.float32)
