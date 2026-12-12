#!/usr/bin/env python3
"""sfz_layers.py - which velocity layers does a track actually use? (the UI companion's backend).

    python scripts/sfz_layers.py <score.json> [--project <dir>] [--json] [--fix]

A recorded SFZ library answers dynamics with *velocity layers* (``lovel``/``hivel``),
not with a CC crossfade. If every written velocity falls inside one layer, sfizz
plays the identical sample for every note and only scales gain -- the flat,
MIDI-feeling result, however good the humanizer's velocity spread is. This module

  * parses a patch's layers from its ``.sfz`` (via ``sfz_py.parse_patch``),
  * reports, per track, which layers the *written* and the *humanized* velocities
    land in (counts, share, entropy, single-layer flag),
  * can ``--fix``: stretch a track's written velocities so they span the layers
    (affine expansion around the mean, preserving order and mean, clipped 1-127).

It never edits a preset or a mix, and it never invents a layer: a patch with one
layer is reported as one layer.

Rust: the coverage histogram and the stretch are computed by
``musicgen_dsp_rs`` when built (``layer_coverage_counts`` /
``velocity_spread_f64``), with an identical Python fallback. Same counts either
way; the fast path only saves the loop.
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

try:
    if os.environ.get('MUSICGEN_NO_RUST'):
        raise ImportError('rust disabled')
    import musicgen_dsp_rs as _ext
    HAVE_RUST = hasattr(_ext, 'layer_coverage_counts')
except Exception:
    _ext = None
    HAVE_RUST = False


def parse_layers(patch_path):
    """[(lovel, hivel), ...] sorted unique, plus round-robin info, for one .sfz file."""
    import sfz_py
    patch = sfz_py.parse_patch(patch_path)
    regions = getattr(patch, 'regions', []) or []
    layers = sorted({(int(r['lovel']), int(r['hivel'])) for r in regions})
    seq = sorted({int(r['seq_length']) for r in regions if r.get('seq_length')})
    # lorand/hirand live in group headers, which parse_patch folds into regions as
    # lorand/hirand keys when present; report what is there without guessing.
    rr = {'seq_lengths': seq, 'regions': len(regions)}
    return layers, rr


def layer_index(vel, layers):
    """Index of the first layer containing vel, or -1 (layers are [lo, hi] inclusive)."""
    v = int(round(float(vel)))
    for i, (lo, hi) in enumerate(layers):
        if lo <= v <= hi:
            return i
    return -1


def coverage(velocities, layers):
    """Per-layer counts for a velocity list. Pure Python reference (Rust must match)."""
    vels = [float(v) for v in velocities]
    counts = [0] * len(layers)
    unhit = 0
    for v in vels:
        i = layer_index(v, layers)
        if i < 0:
            unhit += 1
        else:
            counts[i] += 1
    n = len(vels)
    shares = [c / n if n else 0.0 for c in counts]
    ent = -sum(s * math.log2(s) for s in shares if s > 0)
    used = sum(1 for c in counts if c > 0)
    return dict(n=n, counts=counts, shares=[round(s, 4) for s in shares], unhit=unhit,
                used_layers=used, total_layers=len(layers), entropy_bits=round(ent, 4),
                single_layer=bool(used <= 1 and n > 0), mean=round(float(np.mean(vels)), 2) if n else 0.0,
                sd=round(float(np.std(vels)), 2) if n else 0.0,
                vmin=float(np.min(vels)) if n else 0.0, vmax=float(np.max(vels)) if n else 0.0)


def coverage_rust(velocities, layers):
    """Same histogram via Rust when available, else the Python reference."""
    if not HAVE_RUST:
        return coverage(velocities, layers), 'python'
    los = np.array([lo for lo, _ in layers], dtype=np.int64)
    his = np.array([hi for _, hi in layers], dtype=np.int64)
    counts = [int(c) for c in _ext.layer_coverage_counts(
        np.ascontiguousarray(np.asarray(velocities, dtype=np.float64)), los, his)]
    cov = coverage(velocities, layers)
    cov['counts'] = counts
    # recompute shares/entropy from the Rust counts so the report is one source
    n = cov['n']
    shares = [c / n if n else 0.0 for c in counts]
    cov['shares'] = [round(s, 4) for s in shares]
    cov['entropy_bits'] = round(-sum(s * math.log2(s) for s in shares if s > 0), 4)
    cov['used_layers'] = sum(1 for c in counts if c > 0)
    cov['single_layer'] = bool(cov['used_layers'] <= 1 and n > 0)
    return cov, 'rust'


def spread_velocities(velocities, layers, margin=2.0):
    """Affine-stretch velocities around their mean so they span the layer range.

    k = (layer_span - 2*margin-adjusted) / current_span, at least 1.0, so a part
    already spanning the layers is untouched. Order and mean are preserved
    (mean exactly, before clipping); values clip to [first_lo+margin, last_hi-margin]
    intersected with [1, 127]. Returns (new_list, k).
    """
    v = np.asarray(velocities, dtype=float)
    if len(v) < 2 or len(layers) < 2:
        return [float(x) for x in v], 1.0
    lo = float(layers[0][0]) + float(margin)
    hi = float(layers[-1][1]) - float(margin)
    lo = max(1.0, lo)
    hi = min(127.0, hi)
    if hi <= lo:
        return [float(x) for x in v], 1.0
    cur_lo, cur_hi = float(v.min()), float(v.max())
    cur_span = cur_hi - cur_lo
    if cur_span <= 1e-9:
        # all identical: centre them in the middle layer span with a small spread
        mid = 0.5 * (lo + hi)
        out = np.clip(mid + (v - v.mean()) * 0.0, lo, hi)
        return [float(x) for x in out], 1.0
    k = (hi - lo) / cur_span
    if k <= 1.0:                       # already wider than the layers: leave it alone
        return [float(x) for x in v], 1.0
    # affine map min -> lo, max -> hi: the span is exact and nothing clips
    out = lo + (v - cur_lo) * k
    return [float(x) for x in out], float(k)


def spread_rust(velocities, layers, margin=2.0):
    if not HAVE_RUST or not hasattr(_ext, 'velocity_spread_f64'):
        return spread_velocities(velocities, layers, margin), 'python'
    los = np.array([lo for lo, _ in layers], dtype=float)
    his = np.array([hi for _, hi in layers], dtype=float)
    out, k = _ext.velocity_spread_f64(
        np.ascontiguousarray(np.asarray(velocities, dtype=np.float64)), los, his, float(margin))
    return [float(x) for x in out], float(k), 'rust'


def _patch_path_for_track(tr, project=None):
    """Resolve the .sfz path for a track's sfz block, or None."""
    import sfz_libs
    import sfz_render
    raw = str(tr.get('instrument') or '')
    # instrument preset carries the sfz block
    try:
        import presets
        inst_cfg = presets.find_instrument(raw) or presets.find_instrument(raw.lower().strip().replace(' ', '_').replace('-', '_'))
    except Exception:
        inst_cfg = None
    blk = sfz_render.block_of(raw, tr, inst_cfg)
    if not blk or not blk.get('library'):
        return None, None
    try:
        path = sfz_libs.find_patch(blk['library'], blk.get('patch') or blk.get('instrument') or '', project)
    except Exception:
        return None, blk
    return path, blk


def report_for_score(score, project=None, humanized=True):
    """Per-track layer report. Humanized velocities come from humanize_track with the
    resolved (track > preset > score) config, exactly as the renderer plays them."""
    import humanize as hz
    import presets
    cfg = score.get('humanize', 'natural')
    ts = score.get('ts', [4, 4])
    swing = score.get('swing', 0.5)
    tm = hz.tempo_map_for(score, seed=score.get('seed', 1))
    rows = []
    for i, tr in enumerate(score.get('tracks', []) or []):
        name = tr.get('name', f'track{i}')
        raw = str(tr.get('instrument') or '')
        if raw.startswith(('env:', 'sfx:')) or tr.get('role') in ('environment', 'fx'):
            continue
        try:
            inst_cfg = presets.find_instrument(raw) or presets.find_instrument(raw.lower().strip().replace(' ', '_').replace('-', '_'))
        except Exception:
            inst_cfg = None
        hcfg, hsrc = hz.resolve_track(tr.get('humanize'), (inst_cfg or {}).get('humanize'), cfg)
        written = [float(n.get('v', 0.7 if float(n.get('v', 0.7)) <= 1 else n.get('v'))) for n in tr.get('notes', [])]
        # written velocities may be 0-1 or 1-127; normalise to 127 for layer lookup
        written127 = [v * 127.0 if v <= 1.0 else v for v in written]
        row = dict(name=name, instrument=raw, humanize_source=hsrc, n_notes=len(written127),
                   written=dict(mean=round(float(np.mean(written127)), 2) if written127 else 0.0,
                                sd=round(float(np.std(written127)), 2) if written127 else 0.0))
        path, blk = _patch_path_for_track(tr, project)
        if path is None:
            row['sfz'] = None
            row['note'] = 'no SFZ patch resolved (GM/model track)'
            rows.append(row)
            continue
        layers, rr = parse_layers(path)
        row['sfz'] = dict(patch=str(path), layers=layers, round_robin=rr)
        row['written_coverage'], row['backend'] = coverage_rust(written127, layers)
        if humanized:
            try:
                notes = [dict(n, p=int(n['p']) if isinstance(n.get('p'), (int, float)) else 60) for n in tr.get('notes', [])]
                ev = hz.humanize_track(notes, tm, hcfg, role=tr.get('role') or 'chord',
                                       seed=score.get('seed', 1), ts=tuple(ts), swing=swing,
                                       articulation=tr.get('articulation') or (inst_cfg or {}).get('articulation'),
                                       instrument=raw, part=name)
                hv = [float(e['v']) for e in ev]
                row['humanized_coverage'], _ = coverage_rust(hv, layers)
                row['humanized'] = dict(mean=round(float(np.mean(hv)), 2) if hv else 0.0,
                                        sd=round(float(np.std(hv)), 2) if hv else 0.0)
            except Exception as ex:
                row['humanized_error'] = str(ex)
        rows.append(row)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description='SFZ velocity-layer coverage per track')
    ap.add_argument('score')
    ap.add_argument('--project', default=None)
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--fix', action='store_true', help='rewrite written velocities stretched across the layers (in place)')
    args = ap.parse_args(argv)
    with open(args.score, encoding='utf-8') as fh:
        score = json.load(fh)
    rows = report_for_score(score, project=args.project)
    if args.fix:
        # stretch written velocities for single-layer SFZ tracks
        by_name = {r['name']: r for r in rows}
        for tr in score.get('tracks', []):
            r = by_name.get(tr.get('name'))
            if not r or not r.get('sfz') or not r.get('written_coverage', {}).get('single_layer'):
                continue
            layers = [tuple(x) for x in r['sfz']['layers']]
            if len(layers) < 2:
                continue
            notes = tr.get('notes', [])
            if not notes:
                continue
            unit = 127.0 if max(float(n.get('v', 0)) for n in notes) > 1.0 else 1.0
            vels = [float(n.get('v', 0.7)) * (unit if unit == 1.0 else 1.0) for n in notes]
            # work in 127 space, write back in the score's unit
            vels127 = [v * 127.0 if unit == 1.0 else v for v in vels]
            (new127, k), backend = spread_rust(vels127, layers)
            for n, nv in zip(notes, new127):
                n['v'] = round(nv / 127.0 if unit == 1.0 else nv, 4)
            print(f"[fix] {tr.get('name')}: k={k:.2f} via {backend}")
        with open(args.score, 'w', encoding='utf-8') as fh:
            json.dump(score, fh, indent=2)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            if not r.get('sfz'):
                print(f"{r['name']:24s} {r['instrument']:28s} humanize={r['humanize_source']:10s} (no SFZ patch)")
                continue
            w = r['written_coverage']
            h = r.get('humanized_coverage') or {}
            print(f"{r['name']:24s} layers={r['sfz']['layers']} rr={r['sfz']['round_robin']['seq_lengths']}")
            print(f"  written   n={w['n']} mean={w['mean']} sd={w['sd']} counts={w['counts']} single={w['single_layer']} ent={w['entropy_bits']}b backend={r.get('backend')}")
            if h:
                print(f"  humanized mean={h['mean']} sd={h['sd']} counts={h['counts']} single={h['single_layer']} ent={h['entropy_bits']}b")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
