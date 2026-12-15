#!/usr/bin/env python3
"""sfz_layers.py - which velocity layers does a track actually use? (what makes a sampled part change timbre).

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
    """Index of the layer a velocity actually reaches, or -1.

    Layers are [lo, hi] inclusive and a patch may overlap them (a catch-all 0-127
    region beside the real layers, a release or a second microphone set). sfizz
    resolves that by preferring the region with the highest `lovel` that contains the
    note, so this does the same: the most specific layer wins, not the first in file
    order. Reading them first-in-order counted every loud note as the catch-all layer
    and hid the fact that a part never left one layer.
    """
    v = int(round(float(vel)))
    best, best_lo = -1, None
    for i, (lo, hi) in enumerate(layers):
        if lo <= v <= hi and (best_lo is None or lo > best_lo):
            best, best_lo = i, lo
    return best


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


def trim_velocities(velocities, layers, margin=2.0, hysteresis=2.5, reach=6.0):
    """Widen a part about its own mean only when its edge is near a layer seam.

    A section written at one level must stay at that level: stretching it onto the outer
    edges would rewrite the conductor's dynamic. What it must not do is sit exactly on a
    seam, where consecutive notes flip sample (the zipper a player never makes). So the
    part is widened about its own mean only when its nearest extreme is within `reach`
    (default 6 velocity steps) of a seam - just enough for its extremes to clear that
    seam by `margin` + `hysteresis`. A part comfortably inside one layer is left alone:
    widening it would change the dynamic for a colour nobody asked for, and the honest
    answer there is the layer report or `span`, not a hidden rewrite.

    Returns (values, k); k == 1 means nothing was stretched.
    """
    v = np.asarray(velocities, dtype=float)
    if len(v) < 2 or len(layers) < 2:
        return [float(x) for x in v], 1.0
    seams = layer_boundaries(layers)
    if not seams:
        return [float(x) for x in v], 1.0
    mean = float(v.mean())
    dev = float(np.abs(v - mean).max())
    if dev <= 1e-9:
        return [float(x) for x in v], 1.0
    vmin, vmax = float(v.min()), float(v.max())
    # how far the part's own range is from the closest seam: negative = it straddles one
    gap = min(min(abs(b - vmin), abs(b - vmax)) if not (vmin <= b <= vmax) else -1.0 for b in seams)
    if gap > float(reach):
        return [float(x) for x in v], 1.0
    near = min(seams, key=lambda b: abs(b - mean))
    need = abs(near - mean) + float(margin) + float(hysteresis)
    k = max(1.0, need / dev)
    lo_v = max(1.0, float(layers[0][0]) + float(margin))
    hi_v = min(127.0, float(layers[-1][1]) - float(margin))
    out = np.clip(mean + (v - mean) * k, lo_v, hi_v)
    return [float(x) for x in out], float(k)


def layer_boundaries(layers):
    """The velocities where two layers meet (the hi of each but the last), as floats."""
    return [float(hi) for _lo, hi in layers[:-1]]


def project_velocities(velocities, layers, margin=2.0, hysteresis=2.5, mode='trim'):
    """Stretch velocities across the patch's layers, then keep clear of the seams.

    Two things make a sampled section read as MIDI even after it is humanized: the
    written range can sit inside one layer, so no amount of velocity spread changes
    timbre, and a note landing one step either side of a seam switches sample layer,
    which is an audible zipper between adjacent notes - the opposite of a player
    changing bow speed. `spread_velocities` fixes the first, this fixes the second: a
    velocity within `hysteresis` of a seam is pushed to the side it already leans on,
    so the layer a note lands in does not flicker from note to note.

    `mode` says how far the range is stretched. "trim" (the default) keeps the part's
    dynamic centre and widens it only until its extremes just reach the nearest seam by
    `margin`, so a part written at one level stays at that level but stops zippering
    across a seam. "span" stretches the whole written range onto the outer edges of the
    patch, which is a deliberate rewrite of the part's dynamics and therefore never the
    default.

    Returns (values, k, pushed); k <= 1 means the part was not stretched.
    """
    if mode == 'span':
        vals, k = spread_velocities(velocities, layers, margin=margin)
    else:
        vals, k = trim_velocities(velocities, layers, margin=margin, hysteresis=hysteresis)
    seams = layer_boundaries(layers)
    if not seams:
        return vals, k, 0
    lo_v = max(1.0, float(layers[0][0]) + float(margin))
    hi_v = min(127.0, float(layers[-1][1]) - float(margin))
    out, pushed = [], 0
    # one extra velocity step: the value is rounded to an integer on its way to MIDI,
    # and a note that rounds back onto the seam has not been moved at all
    _off = float(hysteresis) + 1.0
    for v in vals:
        moved = v
        for b in seams:
            if abs(moved - b) < _off:
                moved = b - _off if moved <= b else b + _off
                pushed += 1
                break
        out.append(float(min(max(moved, lo_v), hi_v)))
    return out, k, pushed


def _patches_for_track(tr, project=None):
    """[(path, layers), ...] for the patches a track's notes actually reach, or [].

    A track may name one `patch`, or name a library *instrument* whose articulations
    are separate patches (`instrument` + `articulations` + `articulation_default`, the
    shape every VSCO 2 preset uses): then the note arts decide which patches play, and
    one track can carry more than one velocity-layer table.
    """
    import sfz_libs
    import sfz_render
    raw = str(tr.get('instrument', ''))
    blk = tr.get('sfz')
    if raw.startswith('sfz:'):
        blk = sfz_render.block_of(raw, tr, None)
    elif not blk:
        import presets
        cfg = presets.find_instrument(raw)
        if not cfg:
            try:
                cfg = presets.find_instrument(raw.lower().strip().replace(' ', '_').replace('-', '_'))
            except Exception:
                cfg = None
        blk = (cfg or {}).get('sfz')
    if not blk:
        return []
    blk = dict(blk)
    if blk.get('instrument') or blk.get('articulations'):
        try:
            full = sfz_render.expand_block(dict(blk))
            arts = full['articulations']
            default = full.get('articulation_default') or next(iter(arts))
        except Exception:
            return []
        used = sorted({sfz_render.patch_for_art(arts, n.get('art'), default) for n in tr.get('notes', [])}
                      or {sfz_render.patch_for_art(arts, None, default)})
        out = []
        for patch in used:
            try:
                path = sfz_libs.find_patch(full['library'], patch, project)
            except Exception:
                continue
            out.append(path)
        return out
    try:
        if blk.get('library') and blk.get('patch'):
            return [sfz_libs.find_patch(blk['library'], blk['patch'], project)]
    except Exception:
        return []
    return []


def report_for_score(score, project=None, humanized=True):
    """Per-track layer report. Humanized velocities come from humanize_track with the
    resolved (track > preset > score) config, exactly as the renderer plays them."""
    import humanize as hz
    import presets
    if project:
        presets.add_project(project)          # the project's own instrument presets name the patches
    cfg = score.get('humanize', 'natural')
    ts = score.get('ts', [4, 4])
    swing = score.get('swing', 0.5)
    import gate_clock
    tm = gate_clock.render_tempo_map(score)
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
        paths = _patches_for_track(tr, project)
        if not paths:
            row['sfz'] = None
            row['note'] = 'no SFZ patch resolved (GM/model track)'
            rows.append(row)
            continue
        layers, patches, rrs = set(), [], []
        for path in paths:
            try:
                lay, rr = parse_layers(path)
            except Exception:
                continue
            layers |= set(lay)
            patches.append(str(path))
            rrs.append(rr)
        if not layers:
            row['sfz'] = None
            row['note'] = 'the patch could not be parsed'
            rows.append(row)
            continue
        layers = sorted(layers)
        row['sfz'] = dict(patch=patches[0] if len(patches) == 1 else patches, layers=layers,
                          round_robin=rrs[0] if len(rrs) == 1 else rrs)
        row['written_coverage'] = coverage(written127, layers)
        if humanized:
            try:
                notes = [dict(n, p=int(n['p']) if isinstance(n.get('p'), (int, float)) else 60) for n in tr.get('notes', [])]
                tr_meter = tr.get('meter')
                _ts = (int(tr_meter[0]), int(tr_meter[1])) if tr_meter else tuple(ts)
                _plan = None
                if not tr_meter and score.get('meter_plan'):
                    import meter as meterlib
                    _plan = meterlib.plan_for(score)
                ev = hz.humanize_track(notes, tm, hcfg, role=tr.get('role') or 'chord',
                                       seed=score.get('seed', 1), ts=_ts, swing=swing,
                                       articulation=tr.get('articulation') or (inst_cfg or {}).get('articulation'),
                                       instrument=raw, part=name, meter_plan=_plan)
                hv = [float(e['v']) for e in ev]
                row['humanized_coverage'] = coverage(hv, layers)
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
            new127, k = spread_velocities(vels127, layers)
            for n, nv in zip(notes, new127):
                n['v'] = round(nv / 127.0 if unit == 1.0 else nv, 4)
            print(f"[fix] {tr.get('name')}: k={k:.2f}")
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
            print(f"  written   n={w['n']} mean={w['mean']} sd={w['sd']} counts={w['counts']} single={w['single_layer']} ent={w['entropy_bits']}b")
            if h:
                print(f"  humanized mean={h['mean']} sd={h['sd']} counts={h['counts']} single={h['single_layer']} ent={h['entropy_bits']}b")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
