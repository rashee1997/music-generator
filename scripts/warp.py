"""warp.py - warp markers on a recorded clip: pin moments of the file to beats, and let the audio stretch between them.

Like Cubase's free warp and Ableton's warp markers: a marker locks a point of the recording (a transient, a downbeat)
to a place in the music; between two markers the audio is time-stretched, keeping its pitch, so it lands on them.
A clip's note carries them in `kw.warp`:

    "kw": {"offset_s": 1.2,
           "warp": {"markers": [[0.48, 1.0], [0.97, 2.0], [1.52, 3.0]],   # [seconds into the clip's audio, beat of the clip]
                    "source_bpm": 96}}                                    # optional: the file's own tempo

- A marker is [file_s, beat]: `file_s` counts from where the clip starts reading the file (its `offset_s`), `beat`
  from the clip's own start (0 .. its length `d`). The start of the clip is always pinned: (0, 0).
- After the last marker the audio plays at its own speed, or, with `source_bpm`, follows the score's tempo map at
  that tempo. `source_bpm` with no markers is musical mode (Cubase): the whole clip follows the tempo map, ritardando
  and accelerando included, the way a drum loop follows a tempo track.
- Markers are in order: file_s and beat both rise.

The stretch is WSOLA (waveform-similarity overlap-add): grains of about 40 ms, each placed where it best continues the
last, so pitch and transients stay. The Rust kernel `musicgen_dsp_rs.wsola_map_f32` runs it when the module is built;
numpy runs the same algorithm otherwise. A clip may have warp or a varispeed layer, not both (varispeed changes pitch
with speed, warp keeps pitch; one clip reads its file one way).
"""
import numpy as np

MAX_MARKERS = 512


def problems(w, d=None, where='warp'):
    """What is wrong with a clip's `kw.warp` (empty = good). `d` is the clip's length in beats, when known."""
    if w is None:
        return []
    if not isinstance(w, dict):
        return [f'{where}: an object {{"markers": [[file_s, beat], ...], "source_bpm": optional}}']
    bad = [k for k in w if k not in ('markers', 'source_bpm')]
    if bad:
        return [f'{where}: unknown key(s) {", ".join(bad)}; known: markers, source_bpm']
    out = []
    if 'source_bpm' in w and w['source_bpm'] is not None:
        try:
            if not 20.0 <= float(w['source_bpm']) <= 400.0:
                out.append(f'{where}: source_bpm {w["source_bpm"]} is outside 20..400')
        except (TypeError, ValueError):
            out.append(f'{where}: source_bpm is a number')
    m = w.get('markers') or []
    if not isinstance(m, list) or len(m) > MAX_MARKERS:
        return out + [f'{where}: markers is a list of at most {MAX_MARKERS} [file_s, beat] pairs']
    if not m and not w.get('source_bpm'):
        out.append(f'{where}: give markers, source_bpm, or both')
    last_f, last_b = 0.0, 0.0
    for i, p in enumerate(m):
        try:
            f, b = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            out.append(f'{where}.markers[{i}]: [file_s, beat] numbers')
            continue
        if f <= last_f or b <= last_b:
            out.append(f'{where}.markers[{i}]: file_s and beat both rise (after {[last_f, last_b]})')
            continue
        if d is not None and b > float(d) + 1e-6:
            out.append(f'{where}.markers[{i}]: beat {b:g} is past the clip\'s end ({float(d):g})')
        last_f, last_b = f, b
    return out


def clean(w):
    """The block as the score keeps it. Assumes problems() == []."""
    out = {}
    if w.get('markers'):
        out['markers'] = [[round(float(f), 5), round(float(b), 5)] for f, b, *_ in w['markers']]
    if w.get('source_bpm'):
        out['source_bpm'] = round(float(w['source_bpm']), 4)
    return out


def file_seconds(w, beats_rel, sec_rel):
    """Seconds into the clip's audio for each beat of the clip (`beats_rel`, an array from 0), with `sec_rel(b)` the
    score's seconds from the clip's start to its beat b. Piecewise straight between markers (the warp)."""
    beats_rel = np.asarray(beats_rel, dtype=np.float64)
    mk = [[0.0, 0.0]] + [[float(f), float(b)] for f, b, *_ in (w.get('markers') or [])]
    fs = np.array([p[0] for p in mk])
    bs = np.array([p[1] for p in mk])
    out = np.interp(beats_rel, bs, fs)
    past = beats_rel > bs[-1]
    if np.any(past):
        bpm = w.get('source_bpm')
        if bpm:
            out[past] = fs[-1] + (beats_rel[past] - bs[-1]) * 60.0 / float(bpm)
        else:
            out[past] = fs[-1] + (np.asarray(sec_rel(beats_rel[past])) - float(sec_rel(bs[-1])))
    return out


def _window(sr):
    win = int(np.clip(round(0.04 * sr), 128, 2048)) & ~1
    return win, win // 4


def wsola_map(x, positions, n_out, sr):
    """(n_out, 2) float32: WSOLA of stereo `x` (frames, 2) where synthesis grain k (starting at k * hop) reads the file
    near frame `positions[k]`. Each grain is moved within half a hop to where it best continues the previous one."""
    x = np.ascontiguousarray(x, dtype=np.float32)
    positions = np.ascontiguousarray(positions, dtype=np.float64)
    try:
        import musicgen_dsp_rs as _rs
        if hasattr(_rs, 'wsola_map_f32'):
            return np.asarray(_rs.wsola_map_f32(x, positions, int(n_out), float(sr)), dtype=np.float32)
    except ImportError:
        pass
    win, hop = _window(sr)
    tol = max(8, hop // 2)
    ref_len = win // 2
    N = len(x)
    hann = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(win) / win)).astype(np.float32)
    out = np.zeros((n_out + win, 2), np.float32)
    norm = np.zeros(n_out + win, np.float32)
    mono = x.mean(axis=1) if N else np.zeros(0, np.float32)
    prev = None
    for k, p in enumerate(positions):
        o = k * hop
        if o >= n_out:
            break
        nominal = int(round(p))
        best = nominal
        if prev is not None and 0 <= prev and prev + ref_len <= N:
            lo, hi = max(0, nominal - tol), min(N - win, nominal + tol)
            if hi > lo:
                ref = mono[prev:prev + ref_len]
                seg = mono[lo:hi + ref_len]
                if len(seg) >= ref_len and float(np.dot(ref, ref)) > 1e-12:
                    best = lo + int(np.argmax(np.correlate(seg, ref, mode='valid')))
        a, b = max(0, best), min(N, best + win)
        if b > a:
            out[o + (a - best):o + (b - best)] += x[a:b] * hann[a - best:b - best, None]
        norm[o:o + win] += hann
        prev = best + hop
    norm = norm[:n_out]
    y = out[:n_out]
    ok = norm > 1e-4
    y[ok] /= norm[ok, None]
    y[~ok] = 0.0
    return y


def render(x, off_frames, n_frames, w, clip_t, tm, sr):
    """(n_frames, 2) float32: the clip's audio with its warp markers applied. `off_frames` is the clip's offset into the
    file, `clip_t` its start in beats, `tm` the score's tempo map (sec(beat), beat(seconds))."""
    if n_frames <= 0:
        return np.zeros((0, 2), np.float32)
    _, hop = _window(sr)
    t0 = float(tm.sec(clip_t))
    k = np.arange(0, n_frames + hop, hop, dtype=np.float64)           # each grain's start, in output frames
    beats_rel = np.asarray(tm.beat(t0 + k / sr), dtype=np.float64) - float(clip_t)
    beats_rel = np.maximum(beats_rel, 0.0)
    fsec = file_seconds(w, beats_rel, lambda b: np.asarray(tm.sec(float(clip_t) + np.asarray(b)), dtype=np.float64) - t0)
    return wsola_map(x, off_frames + fsec * sr, n_frames, sr)

