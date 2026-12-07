# SPDX-License-Identifier: AGPL-3.0-or-later
"""spectral_model.py - an instrument rebuilt from recordings: partials + noise, analysed once, resynthesised on the CPU.

This is spectral modelling synthesis (Serra & Smith 1990, "Spectral Modeling Synthesis: a sound analysis/synthesis
system based on a deterministic plus stochastic decomposition", Computer Music Journal 14(4)): a recorded note is split
into the track of each partial (frequency and amplitude, frame by frame) and a residual noise envelope per band. No
neural model is involved; the analysis is an STFT, the synthesis is a bank of sines plus shaped noise.

What it gives that a source-filter model does not:
  * the real spectrum of the instrument, frame by frame (attack transients, the way the upper partials bloom), because
    it is measured, not declared;
  * dynamics from *recordings* at several velocities, interpolated in dB, so a crescendo changes the spectrum the way
    the instrument does (VSCO and the Iowa MIS hold pp / mf / ff notes);
  * the body under transposition and vibrato: each output partial reads the analysed spectral envelope at its own
    frequency (the envelope is a function of Hz, not of harmonic number), so a body resonance stays where the body is,
    and a vibrato moves the partials through it (spectral vibrato) instead of only bending the pitch;
  * held notes of any length: the sustain part of the analysis is read back and forth, the attack is played once.

What it does not do: it has no legato transition (a note starts from its attack), and the noise is re-synthesised from
band envelopes (its fine structure is new noise, not the recorded breath). A preset says which recordings it was
analysed from, with their licence, in `sources`.

    python scripts/spectral_model.py analyse note.wav --midi 60 --vel 40 -o presets/instruments/spectral/x_C4_p.json

Preset (engine "spectral/1"):
    {"name": "...", "engine": "spectral/1", "range": [55, 88], "sustain": true, "sources": ["..."],
     "analyses": [{"file": "spectral/x_C4_p.json", "midi": 60, "vel": 40}, {"file": "...", "midi": 60, "vel": 100}],
     "vibrato": {"hz": 5.5, "cents": 18, "delay_s": 0.25, "ease_s": 0.3, "rate_jitter": 0.1, "depth_jitter": 0.25},
     "release_s": 0.3, "noise_gain_db": 0.0, "gain_db": 0.0}
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ENGINE = 'spectral/1'
TOP_KEYS = {'kind', 'name', 'engine', 'summary', 'range', 'sustain', 'sources', 'analyses', 'vibrato', 'release_s',
            'noise_gain_db', 'gain_db', 'notes', 'family', 'character', 'humanize', 'performance', 'articulation', 'spatial'}
ANALYSIS_KEYS = {'file', 'midi', 'vel', 'f0', 'sr', 'hop', 'n_fft', 'ratios', 'amp_db', 'noise_db', 'band_edges',
                 'level_db', 'source'}


def _cfg(block):
    """references/data/presets/spectral/spectral.json (a project may override it)."""
    import engine_data
    return engine_data.block('spectral', block)


def _nfft(f0, sr):
    a = _cfg('analysis')
    n = 2 ** int(math.ceil(math.log2(float(a['fft_periods']) * sr / max(f0, 20.0))))
    return int(min(max(n, int(a['fft_min'])), int(a['fft_max'])))


def _frames(x, n_fft, hop):
    pad = np.pad(x, (n_fft // 2, n_fft // 2 + hop))
    view = np.lib.stride_tricks.sliding_window_view(pad, n_fft)[::hop]
    return view


def analyse(x, sr, f0, n_partials=None, hop=None):
    """The partial tracks and noise envelope of one recorded note (mono or stereo, float), at its known pitch `f0`."""
    a_cfg = _cfg('analysis')
    n_partials = int(n_partials or a_cfg['n_partials'])
    hop = int(hop or a_cfg['hop'])
    n_bands = int(a_cfg['n_bands'])
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=1)
    n_fft = _nfft(f0, sr)
    win = np.hanning(n_fft)
    norm = 2.0 / win.sum()
    fr = _frames(x, n_fft, hop)
    mag = np.abs(np.fft.rfft(fr * win, axis=1)) * norm
    bin_hz = sr / n_fft
    P = int(min(n_partials, (sr / 2 - 500) // f0))
    F = len(mag)
    amp = np.full((F, P), 1e-9)
    freq = np.zeros((F, P))
    rows = np.arange(F)
    for h in range(1, P + 1):
        c = h * f0
        half = max(2.0 * bin_hz, min(float(a_cfg['search_share']) * c, float(a_cfg['search_max_f0']) * f0))
        lo, hi = int(max(1, (c - half) / bin_hz)), int(min(mag.shape[1] - 2, (c + half) / bin_hz))
        if hi <= lo:
            continue
        seg = mag[:, lo:hi + 1]
        k = np.argmax(seg, axis=1) + lo
        k = np.clip(k, 1, mag.shape[1] - 2)
        a, b, cc = (20 * np.log10(mag[rows, k - 1] + 1e-12), 20 * np.log10(mag[rows, k] + 1e-12),
                    20 * np.log10(mag[rows, k + 1] + 1e-12))
        den = a - 2 * b + cc
        with np.errstate(divide='ignore', invalid='ignore'):
            d = np.where(np.abs(den) > 1e-9, 0.5 * (a - cc) / den, 0.0)
        d = np.clip(d, -0.5, 0.5)
        freq[:, h - 1] = (k + d) * bin_hz
        # Hann window: the interpolated peak in dB, corrected by the parabola's own height
        amp[:, h - 1] = 10 ** ((b - 0.25 * (a - cc) * d) / 20.0)
    amp_db = 20 * np.log10(amp)
    loud = amp_db[:, 0] > amp_db[:, 0].max() - 30
    f1 = float(np.median(freq[loud, 0])) if loud.any() else float(f0)
    ratios = []
    for h in range(1, P + 1):
        m = amp_db[:, h - 1] > amp_db.max() - 50
        r = float(np.median(freq[m, h - 1] / (h * f1))) if m.sum() > 3 else 1.0
        ratios.append(r if 0.9 < r < 1.15 else 1.0)
    # the noise between the partials, per log band, as the same normalised amplitude the partials use
    edges = np.geomspace(float(a_cfg['band_lo_hz']), min(float(a_cfg['band_hi_hz']), sr / 2 - 100.0), n_bands + 1)
    fb = np.arange(mag.shape[1]) * bin_hz
    keep = np.ones(mag.shape[1], dtype=bool)
    for h in range(1, P + 1):
        keep &= np.abs(fb - h * f1 * ratios[h - 1]) > float(a_cfg['noise_gap_f0']) * f1
    noise = np.full((F, n_bands), -160.0)
    for b in range(n_bands):
        sel = keep & (fb >= edges[b]) & (fb < edges[b + 1])
        if sel.any():
            noise[:, b] = 10 * np.log10(np.mean(mag[:, sel] ** 2, axis=1) + 1e-16)
    level = 10 * np.log10(np.sum(amp ** 2, axis=1) + 1e-16)
    return {'f0': f1, 'sr': int(sr), 'hop': int(hop), 'n_fft': int(n_fft), 'ratios': ratios,
            'amp_db': amp_db, 'noise_db': noise, 'band_edges': edges.tolist(), 'level_db': level}


def save(an, path):
    out = {k: (np.round(np.asarray(v), 2).tolist() if isinstance(v, np.ndarray) else v) for k, v in an.items()}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, separators=(',', ':'))


def load(path):
    with open(path, encoding='utf-8') as fh:
        an = json.load(fh)
    for k in ('amp_db', 'noise_db', 'level_db'):
        an[k] = np.asarray(an[k], dtype=float)
    return an


def resolve(path):
    if os.path.isabs(path) and os.path.exists(path):
        return path
    import presets
    for r in list(reversed(presets.PROJECT_ROOTS)) + [os.path.join(HERE, '..', 'references', 'data', 'presets')]:
        for cand in (os.path.join(r, 'instruments', path), os.path.join(r, path)):
            if os.path.exists(cand):
                return os.path.normpath(cand)
    raise FileNotFoundError(f'spectral analysis "{path}" not found under presets/instruments/ of the project or the skill')


_LOADED = {}


def _analysis(entry):
    if 'amp_db' in entry:
        an = dict(entry)
        for k in ('amp_db', 'noise_db', 'level_db'):
            an[k] = np.asarray(an[k], dtype=float)
        return an
    path = resolve(str(entry['file']))
    if path not in _LOADED:
        _LOADED[path] = load(path)
    an = dict(_LOADED[path])
    an.update({k: entry[k] for k in ('midi', 'vel') if k in entry})
    return an


def problems(p):
    """Every reason a spectral preset cannot be rendered."""
    out = []
    for k in p:
        if k not in TOP_KEYS:
            out.append(f'unknown key "{k}" (a {ENGINE} preset takes {sorted(TOP_KEYS)})')
    for k in ('name', 'range', 'analyses', 'sources'):
        if not p.get(k):
            out.append(f'missing "{k}"')
    an = p.get('analyses') or []
    if not isinstance(an, list):
        return out + ['"analyses" must be a list']
    for i, a in enumerate(an):
        if not isinstance(a, dict):
            out.append(f'analyses[{i}] must be an object')
            continue
        for k in a:
            if k not in ANALYSIS_KEYS:
                out.append(f'analyses[{i}]: unknown key "{k}"')
        if 'file' not in a and 'amp_db' not in a:
            out.append(f'analyses[{i}] needs "file" (an analysis JSON) or the analysis itself')
        for k in ('midi', 'vel'):
            if not isinstance(a.get(k), (int, float)):
                out.append(f'analyses[{i}].{k} must be a number')
    vib = p.get('vibrato')
    if vib is not None:
        from instrument_engine import schema
        for k in vib:
            if k not in schema.VIBRATO_KEYS:
                out.append(f'vibrato: unknown key "{k}"')
    if 'release_s' in p and not (0.0 <= float(p['release_s']) <= 10.0):
        out.append('release_s must be from 0 to 10 s')
    return out


def _choose(p, midi, vel):
    """[(analysis, weight)]: the analysed pitch nearest the note, and the two dynamics around the velocity."""
    ans = [_analysis(a) for a in p['analyses']]
    near = min(abs(a['midi'] - midi) for a in ans)
    group = sorted([a for a in ans if abs(a['midi'] - midi) == near], key=lambda a: a['vel'])
    if vel <= group[0]['vel']:
        return [(group[0], 1.0)]
    if vel >= group[-1]['vel']:
        return [(group[-1], 1.0)]
    for a, b in zip(group, group[1:]):
        if a['vel'] <= vel <= b['vel']:
            w = (vel - a['vel']) / max(b['vel'] - a['vel'], 1e-9)
            return [(a, 1.0 - w), (b, w)]
    return [(group[-1], 1.0)]


def _frame_map(an, tc, sustain):
    """Analysis frame (float) for each control time: the attack once, then the sustain read back and forth."""
    hop_s = an['hop'] / an['sr']
    lvl = an['level_db']
    F = len(lvl)
    k = tc / hop_s
    if not sustain:
        return np.clip(k, 0, F - 1)
    peak = float(lvl.max())
    a = int(np.argmax(lvl >= peak - 3.0)) + int(round(0.1 / hop_s))
    above = np.where(lvl >= peak - 10.0)[0]
    s = int(above[-1]) if len(above) else F - 1
    a = min(a, max(s - 2, 0))
    if s - a < 4:
        return np.clip(k, 0, F - 1)
    span = s - a
    out = k.copy()
    late = k > a
    ph = (k[late] - a) % (2 * span)
    out[late] = a + np.where(ph <= span, ph, 2 * span - ph)
    return out


def _at_frames(arr, fidx):
    i0 = np.floor(fidx).astype(int)
    i1 = np.minimum(i0 + 1, len(arr) - 1)
    w = (fidx - i0)[:, None]
    return arr[i0] * (1 - w) + arr[i1] * w


def render_note(p, midi, dur, vel, sr=44100, seed=0, pan=0.0):
    """One note as stereo float32: the analysed partials at this pitch and velocity, the noise, the vibrato, the release."""
    from instrument_engine import excite
    syn = _cfg('synthesis')
    control_s = float(syn['control_s'])
    sustain = bool(p.get('sustain', True))
    release = float(p.get('release_s', syn['release_s']))
    chosen = _choose(p, float(midi), float(vel))
    f0 = 440.0 * 2 ** ((float(midi) - 69.0) / 12.0)
    if sustain:
        total = float(dur) + release
    else:
        total = max(float(dur), max(len(a['level_db']) * a['hop'] / a['sr'] for a, _ in chosen))
    n = max(1, int(round(total * sr)))
    tc = np.arange(0.0, total + control_s, control_s)
    vib = p.get('vibrato')
    rng_v = lambda: np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, 41]))
    if vib:
        pts = excite.vibrato_curve(vib, total + control_s, sr, rng=rng_v())
        pm = np.interp(tc, [q[0] for q in pts], [q[1] for q in pts], right=pts[-1][1])
    else:
        pm = np.ones(len(tc))
    main = max(chosen, key=lambda aw: aw[1])[0]
    ratios = list(main['ratios'])
    K = int(min(int(syn['max_partials']), (sr / 2 - 500) // f0))
    rk = np.array([ratios[k] if k < len(ratios) else ratios[-1] for k in range(K)])
    fk = f0 * np.arange(1, K + 1) * rk                                      # (K,) at the written pitch
    amp_db = np.zeros((len(tc), K))
    noise_db = np.zeros((len(tc), np.asarray(main['noise_db']).shape[1]))
    for an, w in chosen:
        fidx = _frame_map(an, tc, sustain)
        A = _at_frames(an['amp_db'], fidx)                                   # (T, P) analysed partial levels
        Pn = A.shape[1]
        Fa = an['f0'] * np.arange(1, Pn + 1) * np.asarray(an['ratios'][:Pn])
        logFa = np.log2(Fa)
        slope = float(syn['slope_above_db_per_oct'])                         # above the analysed top partial
        for t in range(len(tc)):
            f = np.log2(fk * pm[t])
            v = np.interp(f, logFa, A[t])
            over = f > logFa[-1]
            v[over] = A[t, -1] + slope * (f[over] - logFa[-1])
            amp_db[t] += w * v
        noise_db += w * _at_frames(an['noise_db'], fidx)
    gain_db = float(p.get('gain_db', 0.0))
    amp = 10 ** ((amp_db + gain_db) / 20.0)
    ts = np.arange(n) / sr
    pm_s = np.interp(ts, tc, pm)
    rng = np.random.default_rng(np.random.SeedSequence([int(seed) & 0xFFFFFFFF, 43]))
    y = np.zeros(n)
    nyq = sr / 2 - 300
    for k in range(K):
        fs = fk[k] * pm_s
        ph = np.cumsum(2 * np.pi * fs / sr) + rng.uniform(0, 2 * np.pi)
        a = np.interp(ts, tc, amp[:, k])
        a[fs > nyq] = 0.0
        y += a * np.sin(ph)
    y += _noise(noise_db, tc, chosen, n, sr, rng, float(p.get('noise_gain_db', 0.0)), syn)
    if vib and vib.get('am_db'):
        y *= excite.vibrato_gain(vib, total, sr, rng=rng_v(), n=n)
    if sustain:
        d = int(round(float(dur) * sr))
        if d < n:
            t = np.arange(n - d) / sr
            y[d:] *= 10 ** (-3.0 * t / max(release, 1e-3))
    nf = min(n, int(0.005 * sr))
    y[-nf:] *= np.linspace(1.0, 0.0, nf)
    g = np.array([math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)]) * math.sqrt(2.0)
    return (y[:, None] * g[None, :]).astype(np.float32)


def _noise(noise_db, tc, chosen, n, sr, rng, gain_db, syn):
    """White noise shaped by the analysed band envelopes, at the level the analysis measured between the partials."""
    from scipy.signal import stft, istft
    an = chosen[0][0]
    edges = np.asarray(an['band_edges'])
    centres = np.sqrt(edges[:-1] * edges[1:])
    win_a = np.hanning(an['n_fft'])
    # the analysis read a bin of white noise of std s as about 2 s sqrt(sum w^2) / sum w; invert that
    to_std = win_a.sum() / (2.0 * np.sqrt(np.sum(win_a ** 2)))
    nperseg, hop = int(syn['noise_fft']), int(syn['noise_hop'])
    z = rng.standard_normal(n + nperseg)
    f, t, Z = stft(z, fs=sr, nperseg=nperseg, noverlap=nperseg - hop, boundary=None, padded=True)
    lvl = np.zeros((len(t), len(f)))
    nd = np.array([np.interp(t, tc, noise_db[:, b]) for b in range(noise_db.shape[1])]).T      # (frames, bands)
    logc = np.log2(centres)
    lf = np.log2(np.maximum(f, 1.0))
    for i in range(len(t)):
        lvl[i] = np.interp(lf, logc, nd[i], left=-160.0, right=-160.0)
    std = 10 ** ((lvl + gain_db) / 20.0) * to_std
    _, y = istft(Z * std.T, fs=sr, nperseg=nperseg, noverlap=nperseg - hop, boundary=False)
    return y[:n] if len(y) >= n else np.pad(y, (0, n - len(y)))


def main(argv=None):
    ap = argparse.ArgumentParser(description='spectral modelling: analyse a recorded note')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('analyse')
    a.add_argument('wav')
    a.add_argument('--midi', type=float, required=True)
    a.add_argument('--vel', type=float, required=True)
    a.add_argument('--partials', type=int, default=None)
    a.add_argument('--source', default='')
    a.add_argument('-o', '--out', required=True)
    args = ap.parse_args(argv)
    import soundfile as sf
    x, sr = sf.read(args.wav, dtype='float64', always_2d=True)
    an = analyse(x, sr, 440.0 * 2 ** ((args.midi - 69) / 12.0), args.partials)
    an.update(midi=args.midi, vel=args.vel, source=args.source or os.path.basename(args.wav))
    save(an, args.out)
    print(f'{args.out}: f0 {an["f0"]:.2f} Hz, {len(an["ratios"])} partials, {len(an["level_db"])} frames')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
