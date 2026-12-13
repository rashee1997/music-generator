# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""spatial_map.py - where a delivered sound field actually puts its sound, per band, as numbers and a picture.

A placement in the score is an intention; the AmbiX file is the fact. This reads an ambisonic WAV (AmbiX: ACN,
SN3D), and for each frequency band reports

  * a steered power map over the sphere (a beam pointed at every grid direction: `y^T Re(C) y`, with C the
    band's spatial covariance), averaged over the piece, and its strongest peaks;
  * the energy-weighted direction of arrival from the active intensity of the first-order part, and the
    diffuseness 1 - |I| / E (0 = one plane wave, 1 = fully diffuse).

`--expect az,el[,label]` (repeatable) compares an intended position with the nearest heard peak (to the grid step,
10 degrees by default; write a negative azimuth as `--expect=-30,0`). `--png` draws the band maps as az/el images
with +90 (the right) on the right, the way the mixer page shows them.

This is the analysis SPARTA's sound-field visualiser and DoA tools do; the code is ours (`spatial_core::analysis`
in Rust, with the same arithmetic in numpy below when the extension is not built).

    python scripts/spatial_map.py master_ambix.wav --json map.json --png map.png --expect 30,0,lead
"""
import argparse
import json
import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from spatial_hrtf import _rust_ops  # noqa: E402

BAND_EDGES_HZ = (100.0, 400.0, 1000.0, 2500.0, 6000.0, 16000.0)
GRID_STEP_DEG = 10.0
MAX_ORDER = 3                       # the map's resolution is enough at order 3, and it is (K / 16)^2 cheaper
PEAKS = 4


def grid(step=GRID_STEP_DEG):
    """(az (A,), el (E,)): an equirectangular grid in the engine's convention (azimuth clockwise, +90 = right)."""
    return np.arange(-180.0, 180.0 + 1e-9, step), np.arange(-90.0, 90.0 + 1e-9, step)


def from_ambix(field):
    """AmbiX (SN3D) to the engine's orthonormal harmonics: the inverse of `spatial_engine.hoa.ambix`."""
    order = int(round(np.sqrt(field.shape[1]))) - 1
    scale = np.concatenate([[np.sqrt(4.0 * np.pi / (2 * n + 1))] * (2 * n + 1) for n in range(order + 1)])
    return np.asarray(field, np.float32) / scale[None, :].astype(np.float32)


def _frames(n, win, hop):
    return 1 if n <= win else -(-(n - win) // hop) + 1


def _numpy_map(x, sr, rows, edges, win, hop):
    """The same analysis as `spatial_core::analysis::FieldAnalyser`, frame by frame in numpy."""
    n, k = x.shape
    bins = win // 2 + 1
    to_bin = lambda f: min(int(round(f / sr * win)), bins)
    bands = []
    for lo_f, hi_f in zip(edges[:-1], edges[1:]):
        lo = max(to_bin(lo_f), 1)
        hi = min(max(to_bin(hi_f), lo + 1), bins)
        bands.append((min(lo, hi - 1), hi))
    w = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(win) / win))[:, None]
    frames = _frames(n, win, hop)
    maps = np.zeros((frames, len(bands), len(rows)), np.float32)
    doa = np.zeros((frames, len(bands), 4), np.float32)
    for f in range(frames):
        seg = np.zeros((win, k))
        take = x[f * hop:f * hop + win]
        seg[:len(take)] = take
        spec = np.fft.rfft(seg * w, axis=0)                                       # (bins, K)
        for b, (lo, hi) in enumerate(bands):
            s = spec[lo:hi]
            cov = np.real(s.T @ np.conj(s))
            maps[f, b] = np.maximum(np.einsum('qk,kj,qj->q', rows, cov, rows), 0.0)
            cross = np.real(np.conj(s[:, :1]) * s[:, 1:4]).sum(axis=0) / np.sqrt(3.0)   # ACN 1, 2, 3 = y, z, x
            iy, iz, ix = (float(v) for v in cross)
            p = np.sum(np.abs(s[:, :4]) ** 2, axis=0)
            e = 0.5 * (p[0] + (p[1] + p[2] + p[3]) / 3.0)
            norm = np.sqrt(ix * ix + iy * iy + iz * iz)
            az, el = (np.arctan2(iy, ix), np.arcsin(np.clip(iz / norm, -1, 1))) if norm > 0 else (0.0, 0.0)
            doa[f, b] = (az, el, np.clip(1.0 - norm / e, 0.0, 1.0) if e > 0 else 1.0, e)
    return maps, doa


def analyse(field, sr, order=MAX_ORDER, edges=BAND_EDGES_HZ, win=2048, hop=2048, step=GRID_STEP_DEG):
    """The analysis of an engine-normalised field (n, K): a dict of numpy arrays and band summaries."""
    from spatial_hrtf import binaural
    k_all = field.shape[1]
    have = int(round(np.sqrt(k_all))) - 1
    use = int(min(order, have))
    x = np.ascontiguousarray(field[:, :(use + 1) ** 2], np.float32)
    az, el = grid(step)
    ga, ge = np.meshgrid(az, el)                                               # (E, A)
    rows = binaural.gains(use, ga.ravel(), ge.ravel()).astype(np.float64)       # (E * A, K)
    edges = [float(e) for e in edges if e < sr / 2.0] or [100.0, sr / 2.0 - 1.0]
    got = _rust_ops.field_power_map(x, sr, rows, edges, win, hop)
    maps, doa = got if got is not None else _numpy_map(x.astype(np.float64), sr, rows, edges, win, hop)
    energy = doa[:, :, 3].astype(np.float64)                                    # (F, B)
    weight = energy / np.maximum(energy.sum(axis=0, keepdims=True), 1e-30)
    mean_map = np.einsum('fbq,fb->bq', maps.astype(np.float64), weight)          # energy-weighted over the piece
    bands = []
    for b in range(len(edges) - 1):
        # mean intensity direction: average the unit vectors, weighted by energy and directness
        a, e_, psi = doa[:, b, 0], doa[:, b, 1], doa[:, b, 2]
        wv = weight[:, b] * (1.0 - psi)
        v = np.stack([np.cos(e_) * np.cos(a), np.cos(e_) * np.sin(a), np.sin(e_)], axis=1) * wv[:, None]
        m = v.sum(axis=0)
        img = mean_map[b].reshape(len(el), len(az))
        peaks = _peaks(img, az, el)
        bands.append({
            'band_hz': [edges[b], edges[b + 1]],
            'direction': {'azimuth': round(float(-np.degrees(np.arctan2(m[1], m[0]))), 1),   # crate y = left
                          'elevation': round(float(np.degrees(np.arcsin(np.clip(m[2] / max(np.linalg.norm(m), 1e-30), -1, 1)))), 1)},
            'diffuseness': round(float(np.sum(weight[:, b] * psi)), 3),
            'energy_db': round(float(10.0 * np.log10(max(energy[:, b].sum(), 1e-30))), 1),
            'peaks': peaks,
        })
    return {'order': use, 'azimuths': az, 'elevations': el, 'maps': mean_map.reshape(len(edges) - 1, len(el), len(az)),
            'frames': int(maps.shape[0]), 'hop_s': hop / float(sr), 'bands': bands, 'rust': got is not None}


def _peaks(img, az, el, count=PEAKS):
    """The strongest local maxima of one band image (azimuth wraps), in dB below the band's own maximum."""
    top = float(img.max()) if img.size else 0.0
    if top <= 0.0:
        return []
    pad = np.pad(img, ((1, 1), (0, 0)), mode='edge')
    pad = np.concatenate([pad[:, -2:-1], pad, pad[:, 1:2]], axis=1)
    centre = pad[1:-1, 1:-1]
    local = np.ones_like(img, bool)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di or dj:
                local &= centre >= pad[1 + di:pad.shape[0] - 1 + di, 1 + dj:pad.shape[1] - 1 + dj]
    local[:, -1] = False                                                       # +180 repeats -180
    idx = np.argsort(-np.where(local, img, -np.inf), axis=None)[:count]
    out = []
    for i in idx:
        r, c = np.unravel_index(i, img.shape)
        if not local[r, c]:
            break
        out.append({'azimuth': float(az[c]), 'elevation': float(el[r]),
                    'level_db': round(float(10.0 * np.log10(max(img[r, c], 1e-30) / top)), 1)})
    return out


def _angle(a1, e1, a2, e2):
    u = lambda a, e: np.array([np.cos(np.radians(e)) * np.cos(np.radians(a)), np.cos(np.radians(e)) * np.sin(np.radians(a)),
                               np.sin(np.radians(e))])
    return float(np.degrees(np.arccos(np.clip(u(a1, e1) @ u(a2, e2), -1.0, 1.0))))


def compare(result, expects):
    """[{label, placed, heard, error_deg}]: each intended position against the nearest peak of any band."""
    peaks = [(p, b['band_hz']) for b in result['bands'] for p in b['peaks'] if p['level_db'] > -12.0]
    out = []
    for az, el, label in expects:
        best = min(peaks, key=lambda pb: _angle(az, el, pb[0]['azimuth'], pb[0]['elevation']), default=None)
        row = {'label': label, 'placed': {'azimuth': az, 'elevation': el}, 'heard': None, 'error_deg': None}
        if best is not None:
            row['heard'] = dict(best[0], band_hz=best[1])
            row['error_deg'] = round(_angle(az, el, best[0]['azimuth'], best[0]['elevation']), 1)
        out.append(row)
    return out


def to_json(result, expects=()):
    doc = {k: result[k] for k in ('order', 'frames', 'hop_s', 'bands', 'rust')}
    doc['grid'] = {'azimuths': result['azimuths'].tolist(), 'elevations': result['elevations'].tolist()}
    doc['maps_db'] = [np.round(10.0 * np.log10(np.maximum(m / max(m.max(), 1e-30), 1e-6)), 1).tolist()
                      for m in result['maps']]
    if expects:
        doc['placed_vs_heard'] = compare(result, expects)
    return doc


def draw(result, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    maps = result['maps']
    fig, axes = plt.subplots(len(maps), 1, figsize=(7, 2.2 * len(maps)), squeeze=False)
    for ax, m, b in zip(axes[:, 0], maps, result['bands']):
        db = 10.0 * np.log10(np.maximum(m / max(m.max(), 1e-30), 1e-3))
        ax.imshow(db, origin='lower', aspect='auto', vmin=-30, vmax=0, cmap='magma',
                  extent=[result['azimuths'][0], result['azimuths'][-1], result['elevations'][0], result['elevations'][-1]])
        lo, hi = b['band_hz']
        ax.set_title(f'{lo:g}-{hi:g} Hz   diffuseness {b["diffuseness"]:.2f}', fontsize=9)
        ax.set_ylabel('elevation')
    axes[-1, 0].set_xlabel('azimuth (+90 = right)')
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _expect(text):
    parts = text.split(',')
    if len(parts) < 2:
        raise argparse.ArgumentTypeError('expected az,el[,label]')
    return float(parts[0]), float(parts[1]), (','.join(parts[2:]) or f'{parts[0]},{parts[1]}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('field', help='an AmbiX WAV (ACN, SN3D): 4, 9, 16, 25 or 36 channels')
    ap.add_argument('--json', help='write the analysis here (default: print the band summary)')
    ap.add_argument('--png', help='draw the band maps here')
    ap.add_argument('--order', type=int, default=MAX_ORDER, help=f'analysis order (default {MAX_ORDER})')
    ap.add_argument('--step', type=float, default=GRID_STEP_DEG, help='grid step in degrees')
    ap.add_argument('--win', type=int, default=2048, help='analysis window, a power of two')
    ap.add_argument('--hop', type=int, default=2048, help='frame hop in samples')
    ap.add_argument('--expect', type=_expect, action='append', default=[], help='az,el[,label] placed position')
    args = ap.parse_args(argv)
    import soundfile as sf
    data, sr = sf.read(args.field, always_2d=True, dtype='float32')
    if int(round(np.sqrt(data.shape[1]))) ** 2 != data.shape[1] or data.shape[1] < 4:
        ap.error(f'{data.shape[1]} channels is not an ambisonic field of order 1 or more')
    result = analyse(from_ambix(data), sr, args.order, win=args.win, hop=args.hop, step=args.step)
    doc = to_json(result, args.expect)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=1)
    if args.png:
        draw(result, args.png)
    for b in doc['bands']:
        lo, hi = b['band_hz']
        top = b['peaks'][0] if b['peaks'] else None
        peak = f'peak az {top["azimuth"]:+.0f} el {top["elevation"]:+.0f}' if top else 'no peak'
        print(f'{lo:6g}-{hi:<6g} Hz  direction az {b["direction"]["azimuth"]:+6.1f} el {b["direction"]["elevation"]:+5.1f}'
              f'  diffuseness {b["diffuseness"]:.2f}  {peak}')
    for row in doc.get('placed_vs_heard', []):
        heard = row['heard']
        print(f'{row["label"]}: placed az {row["placed"]["azimuth"]:+.0f} el {row["placed"]["elevation"]:+.0f}, '
              + (f'heard az {heard["azimuth"]:+.0f} el {heard["elevation"]:+.0f} ({row["error_deg"]:.0f} deg off)'
                 if heard else 'not heard'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
