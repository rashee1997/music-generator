#!/usr/bin/env python3
"""stem_telemetry.py - light per-stem measurements for the browser mixer (ui/mixer).

The stems stage 4 writes (`<project>/stems/<track>.wav` with `stems.json`) are pre-mix: no gain staging, no EQ, no
dynamics, no fx, no placement and no room. A browser that plays them needs two numbers the mix computes internally and
never wrote down, and the "mess" lights need coarse envelopes it would be wasteful to compute in a page:

  * per stem, once:   active loudness (`chains.active_lufs`, the same measurement the gain stage reads), the gain the
                      stage would apply (`chains.gain_stage`), peak and crest;
  * per stem, framed: RMS level, energy in eight coarse bands and onset times, on one shared timeline.

Nothing here changes a render. It reads stems and writes `stems/telemetry.json`; the bands and the hop are reported in
the file so a reader never assumes them.

    python scripts/stem_telemetry.py projects/<name>            # writes projects/<name>/stems/telemetry.json
    python scripts/stem_telemetry.py projects/<name> --print    # and prints a summary
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# Eight coarse analysis bands. The edges follow the critical-band layout of mix_engine/masking.BANDS_HZ, merged so a
# page can draw them as one row each; the names are the plain words the UI shows.
BANDS = (
    ('rumble', 20.0, 80.0),
    ('body', 80.0, 250.0),
    ('mud', 250.0, 500.0),
    ('warmth', 500.0, 1000.0),
    ('voice', 1000.0, 2000.0),
    ('presence', 2000.0, 4000.0),
    ('bite', 4000.0, 8000.0),
    ('air', 8000.0, 16000.0),
)
HOP_S = 0.1
WIN = 4096
FLOOR_DB = -100.0
VERSION = 1


def _mono(x):
    x = np.asarray(x, dtype=np.float64)
    return x.mean(axis=1) if x.ndim == 2 else x


def _db(p):
    return np.maximum(10.0 * np.log10(np.maximum(p, 1e-12)), FLOOR_DB)


def frame_features(x, sr, hop_s=HOP_S):
    """(rms_db[frames], bands_db[frames][8], onsets_s[]) of one stem, frames starting at the stem's first sample."""
    y = _mono(x)
    hop = max(1, int(round(hop_s * sr)))
    n_frames = max(1, int(np.ceil(len(y) / hop)))
    pad = np.pad(y, (WIN // 2, WIN // 2 + hop * n_frames - len(y) + WIN))
    window = np.hanning(WIN)
    freqs = np.fft.rfftfreq(WIN, 1.0 / sr)
    masks = [(freqs >= lo) & (freqs < min(hi, sr / 2.0)) for _n, lo, hi in BANDS]
    norm = (np.sum(window) ** 2) / 2.0
    from spatial_hrtf import _rust_ops
    band_ranges = []
    for m in masks:
        idx = np.flatnonzero(m)
        band_ranges.append([int(idx[0]), int(idx[-1]) + 1] if len(idx) else [0, 0])
    rs = _rust_ops.telemetry_frames(y, pad, window, hop, WIN, n_frames, np.asarray(band_ranges, dtype=np.uintp), float(norm))
    if rs is not None:
        rms_arr, bands_arr, flux = rs
        rms = [float(v) for v in rms_arr]
        bands = [[round(float(v), 1) for v in row] for row in bands_arr]
    else:
        rms, bands, flux = [], [], []
        prev = None
        for i in range(n_frames):
            seg = pad[i * hop: i * hop + WIN]
            centre = y[i * hop: i * hop + hop]
            rms.append(float(_db(np.mean(centre ** 2)) if len(centre) else FLOOR_DB))
            mag = np.abs(np.fft.rfft(seg * window))
            pw = mag ** 2 / norm
            bands.append([round(float(_db(np.sum(pw[m]))), 1) for m in masks])
            if prev is not None:
                flux.append(float(np.sum(np.maximum(mag - prev, 0.0))))
            else:
                flux.append(0.0)
            prev = mag
        flux = np.asarray(flux)
    onsets = []
    if len(flux) > 2 and np.max(flux) > 0:
        # adaptive threshold: a local median plus a share of the spread, the usual spectral-flux picker
        k = 7
        med = np.array([np.median(flux[max(0, i - k): i + k + 1]) for i in range(len(flux))])
        thr = med + 0.5 * np.std(flux) + 1e-9
        for i in range(1, len(flux) - 1):
            if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and rms[i] > -60.0:
                onsets.append(round(i * hop_s, 3))
    return [round(v, 1) for v in rms], bands, onsets


def stage_numbers(name, x, sr, spec):
    """(in_lufs, stage_gain_db) the mix's gain stage would read and apply to this stem, or (None, None)."""
    try:
        from mix_engine import chains
        import mix_schema
        import mix_context
        cur = mix_context.current()
        mx = (cur.mix if cur is not None else {}) or {}
        gs = mix_schema.section(mx, 'gain_staging')
        x2 = np.asarray(x, dtype=np.float32)
        if x2.ndim == 1:
            x2 = np.stack([x2, x2], axis=1)
        wet = chains.wet_dryness(spec or {})
        wet_cfg = mix_schema.section(mx, 'recorded_wet') if wet > 0.0 else {}
        if wet > 0.0:                      # the same order as chains.process_chain: gate the baked tail, then measure
            x2 = chains.wet_tail_gate(x2, sr, wet_cfg.get('tail_gate'))
        lufs = chains.active_lufs(x2, sr, block=float(gs.get('block_s', 0.4)), active_db=float(gs.get('active_db', -55.0)))
        gain = chains.gain_stage(x2, lufs, (spec or {}).get('role', 'chord'), spec or {}, gs, sr)
        if wet > 0.0 and gain > 0.0:
            gain = min(gain, float(wet_cfg.get('max_boost_db', 6.0)))
        return round(float(lufs), 2), round(float(gain), 2)
    except Exception:
        return None, None


def _specs(project_dir):
    """The resolved per-track mix specs (placement.default_spec), via the DAW session reader. {} without the engine."""
    try:
        import daw_session
        score, _path = daw_session.newest_score(project_dir)
        specs, _w = daw_session.read_mix(project_dir, score)
        return specs
    except Exception:
        return {}


def build(project_dir, hop_s=HOP_S):
    import soundfile as sf
    stems_dir = os.path.join(project_dir, 'stems')
    if not os.path.isdir(stems_dir):
        raise FileNotFoundError(f'{stems_dir}: no stems (render the project first; stage 4 writes them)')
    manifest = {}
    mp = os.path.join(stems_dir, 'stems.json')
    if os.path.exists(mp):
        with open(mp, encoding='utf-8') as fh:
            manifest = json.load(fh)
    specs = _specs(project_dir)
    out = dict(version=VERSION, hop_s=hop_s, bands=[dict(name=n, lo_hz=lo, hi_hz=hi) for n, lo, hi in BANDS],
               floor_db=FLOOR_DB, stems={}, components={})
    for fn in sorted(os.listdir(stems_dir)):
        if not fn.lower().endswith('.wav'):
            continue
        name = os.path.splitext(fn)[0]
        x, sr = sf.read(os.path.join(stems_dir, fn), dtype='float32', always_2d=True)
        start = float((manifest.get(name) or {}).get('start_s', 0.0))
        rms, bands, onsets = frame_features(x, sr, hop_s)
        peak = float(np.max(np.abs(x))) if x.size else 0.0
        mean_sq = float(np.mean(x.astype(np.float64) ** 2)) if x.size else 0.0
        lufs, gain = stage_numbers(name, x, sr, specs.get(name))
        out['stems'][name] = dict(
            start_s=round(start, 4), length_s=round(len(x) / sr, 4), sr=int(sr), channels=int(x.shape[1]),
            start_frame=int(round(start / hop_s)), rms_db=rms, bands_db=bands,
            onsets_s=[round(start + t, 3) for t in onsets],
            peak_db=round(float(_db(peak ** 2)), 2), crest_db=round(float(_db(peak ** 2) - _db(mean_sq)), 2),
            in_lufs=lufs, stage_gain_db=gain)

    comp_dir = os.path.join(stems_dir, 'components')
    if os.path.isdir(comp_dir):
        comp_manifest = {}
        # env_parts.write_components puts the manifest beside the folder (stems/components.json);
        # the in-folder path is the legacy fallback
        for cp in (os.path.join(stems_dir, 'components.json'), os.path.join(comp_dir, 'components.json')):
            if os.path.exists(cp):
                with open(cp, encoding='utf-8') as fh:
                    comp_manifest = json.load(fh)
                break
        for fn in sorted(os.listdir(comp_dir)):
            if not fn.lower().endswith('.wav'):
                continue
            cname = os.path.splitext(fn)[0]
            cm = comp_manifest.get(cname) or {}
            x, sr = sf.read(os.path.join(comp_dir, fn), dtype='float32', always_2d=True)
            start = float(cm.get('start_s', 0.0))
            rms, bands, onsets = frame_features(x, sr, hop_s)
            peak = float(np.max(np.abs(x))) if x.size else 0.0
            mean_sq = float(np.mean(x.astype(np.float64) ** 2)) if x.size else 0.0
            out['components'][cname] = dict(
                track=cm.get('track'), part=cm.get('part') or cname, kind=cm.get('kind') or 'component',
                spatial=cm.get('spatial'), placed=cm.get('placed'),
                start_s=round(start, 4), length_s=round(len(x) / sr, 4), sr=int(sr), channels=int(x.shape[1]),
                start_frame=int(round(start / hop_s)), rms_db=rms, bands_db=bands,
                onsets_s=[round(start + t, 3) for t in onsets],
                peak_db=round(float(_db(peak ** 2)), 2), crest_db=round(float(_db(peak ** 2) - _db(mean_sq)), 2))

    all_spans = [s['start_s'] + s['length_s'] for s in out['stems'].values()]
    all_spans += [c['start_s'] + c['length_s'] for c in out['components'].values()]
    out['timeline_s'] = max(all_spans or [0.0])
    path = os.path.join(stems_dir, 'telemetry.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, separators=(',', ':'))
    return out, path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('project', help='project folder holding stems/')
    ap.add_argument('--hop', type=float, default=HOP_S, help=f'frame hop in seconds (default {HOP_S})')
    ap.add_argument('--print', action='store_true', help='print a summary per stem')
    a = ap.parse_args(argv)
    out, path = build(a.project, a.hop)
    print(f'[telemetry] {len(out["stems"])} stem(s) -> {path}')
    if a.print:
        for n, s in out['stems'].items():
            print(f'  {n:28s} start {s["start_s"]:7.2f}s len {s["length_s"]:7.2f}s peak {s["peak_db"]:6.1f} dB '
                  f'crest {s["crest_db"]:5.1f} dB lufs {s["in_lufs"]} stage {s["stage_gain_db"]} dB '
                  f'onsets {len(s["onsets_s"])}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
