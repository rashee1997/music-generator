# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""reference_match.py - measure the gap to a commercial master, and propose (never apply) a correction.

A mix preset is a set of defaults; a reference track is a target. This module measures what differs between a mix and
a reference - tonal balance band by band, integrated loudness, loudness range, crest factor, stereo width and true
peak - and writes the differences plus a bounded proposal. It never edits the audio and never touches a mix preset:
the proposal is data a person or an agent may accept, which is the same rule as every other measurement here.

    python scripts/reference_match.py mix.wav --reference ref.wav
    python scripts/reference_match.py mix.wav --reference ref.wav --json report.json

Band energies are the share of total power in each band, so material at a different level compares fairly. The
proposal is a shelf/peak move per band, capped by `--max-db` (default 6 dB) and refused where the mix is already
within tolerance. This is the mechanism behind Match EQ / Tonal Balance Control-style referencing (iZotope,
Sonible); nothing here claims the result will sound like the reference - arrangement and performance are not EQ.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BANDS = ((20, 60), (60, 120), (120, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 16000))
TOLERANCE_DB = 1.5          # a band inside this is not worth moving
MAX_DB = 6.0                # no proposal wider than this, whatever the gap says
MIN_SECONDS = 3.0


def load(path):
    """(samples float64, sample_rate) with channels last."""
    import soundfile as sf
    x, sr = sf.read(path, always_2d=True, dtype='float64')
    return x, int(sr)


def _bands_db(x, sr, bands=BANDS):
    """Power share of each band in dB relative to the whole spectrum (Welch PSD, channel mean)."""
    from scipy import signal
    mono = np.mean(x, axis=1) if x.ndim > 1 else x
    nperseg = int(min(8192, max(256, 2 ** int(np.log2(max(256, sr // 2))))))
    f, p = signal.welch(mono, fs=sr, nperseg=nperseg, noverlap=nperseg // 2, scaling='density')
    total = float(np.sum(p)) or 1e-20
    out = {}
    for lo, hi in bands:
        mask = (f >= lo) & (f < hi)
        share = float(np.sum(p[mask])) / total
        out[f'{lo}-{hi}'] = round(10.0 * np.log10(max(share, 1e-12)), 3)
    return out


def _true_peak_db(x, sr):
    from scipy import signal
    peak = 0.0
    for ch in range(x.shape[1] if x.ndim > 1 else 1):
        y = x[:, ch] if x.ndim > 1 else x
        up = signal.resample_poly(y, 4, 1)
        peak = max(peak, float(np.max(np.abs(up))) if len(up) else 0.0)
    return round(20.0 * np.log10(max(peak, 1e-12)), 3)


def analyse(path_or_data, sr=None):
    """Every number the comparison needs for one file (or an (x, sr) pair)."""
    import loudness
    if isinstance(path_or_data, str):
        x, sr = load(path_or_data)
    else:
        x, sr = path_or_data if sr is None else (path_or_data, sr)
        x = np.asarray(x, dtype=np.float64)
        if x.ndim == 1:
            x = x[:, None]
    if len(x) < sr * MIN_SECONDS:
        raise ValueError(f'{len(x) / sr:.1f} s is shorter than the {MIN_SECONDS:g} s a comparison needs')
    blocks = loudness.Blocks(x, sr)
    lufs = float(blocks.integrated())
    lra = float(blocks.lra())
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x ** 2)))
    crest = round(20.0 * np.log10(max(peak, 1e-12) / max(rms, 1e-12)), 3)
    if x.shape[1] >= 2:
        mid = (x[:, 0] + x[:, 1]) / 2.0
        side = (x[:, 0] - x[:, 1]) / 2.0
        width = round(20.0 * np.log10(max(float(np.sqrt(np.mean(side ** 2))), 1e-12) /
                                      max(float(np.sqrt(np.mean(mid ** 2))), 1e-12)), 3)
    else:
        width = None
    return dict(lufs=round(lufs, 2), lra=round(lra, 2), crest=crest, width_db=width,
                true_peak_db=_true_peak_db(x, sr), bands=_bands_db(x, sr), duration_s=round(len(x) / sr, 3),
                sample_rate=sr, channels=int(x.shape[1]))


def compare(mix, reference):
    """Deltas in the direction that would move the mix toward the reference (mix minus reference)."""
    if not isinstance(mix, dict):
        mix = analyse(mix)
    if not isinstance(reference, dict):
        reference = analyse(reference)
    bands = {}
    for key in reference['bands']:
        if key in mix['bands']:
            bands[key] = round(mix['bands'][key] - reference['bands'][key], 3)
    return dict(lufs=round(reference['lufs'] - mix['lufs'], 2), lra=round(reference['lra'] - mix['lra'], 2),
                crest=round(reference['crest'] - mix['crest'], 2),
                width_db=(None if mix['width_db'] is None or reference['width_db'] is None
                          else round(reference['width_db'] - mix['width_db'], 2)),
                true_peak=round(reference['true_peak_db'] - mix['true_peak_db'], 2),
                bands=bands)


def propose(deltas, max_db=MAX_DB, tolerance=TOLERANCE_DB):
    """A bounded correction proposal. `applied` is always False: this is a decision, not an edit."""
    moves = []
    for band, delta in deltas.get('bands', {}).items():
        if abs(delta) < tolerance:
            continue
        gain = float(np.clip(delta, -max_db, max_db))
        lo, hi = band.split('-')
        centre = float(np.sqrt(float(lo) * float(hi)))
        moves.append(dict(band=band, centre_hz=round(centre, 1), gain_db=round(gain, 2),
                          kind='shelf' if float(lo) <= 60 or float(hi) >= 8000 else 'peak',
                          q=0.7, why=f'{delta:+.1f} dB against the reference'))
    out = dict(applied=False, moves=moves,
               loudness=dict(target_lufs=deltas.get('lufs'), source='reference'),
               flags=[])
    if deltas.get('lra') is not None and abs(deltas['lra']) > 3.0:
        out['flags'].append(f"loudness range differs by {deltas['lra']:+.1f} LU: this is arrangement and dynamics, "
                            "not an EQ move")
    if deltas.get('width_db') is not None and abs(deltas['width_db']) > 2.0:
        out['flags'].append(f"stereo width differs by {deltas['width_db']:+.1f} dB: check panning and reverb, "
                            "a widener is not a fix")
    return out


def report(mix_path, ref_path, max_db=MAX_DB):
    m = analyse(mix_path)
    r = analyse(ref_path)
    d = compare(m, r)
    return dict(mix=m, reference=r, deltas=d, proposal=propose(d, max_db=max_db))


def main(argv=None):
    ap = argparse.ArgumentParser(description='measure a mix against a reference track and propose (not apply) moves')
    ap.add_argument('mix')
    ap.add_argument('--reference', required=True)
    ap.add_argument('--max-db', type=float, default=MAX_DB)
    ap.add_argument('--json', default=None, help='write the full report here')
    a = ap.parse_args(argv)
    rep = report(a.mix, a.reference, a.max_db)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(rep, f, indent=2)
    d = rep['deltas']
    print(f"loudness {rep['mix']['lufs']:.1f} -> {rep['reference']['lufs']:.1f} LUFS ({d['lufs']:+.1f})")
    print(f"LRA {rep['mix']['lra']:.1f} LU, crest {rep['mix']['crest']:.1f} dB, true peak {rep['mix']['true_peak_db']:.1f} dBTP")
    for m in rep['proposal']['moves']:
        print(f"  {m['band']:>9} Hz  {m['gain_db']:+.1f} dB ({m['kind']})")
    for f in rep['proposal']['flags']:
        print('  !', f)
    print('proposal only: nothing was applied')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
