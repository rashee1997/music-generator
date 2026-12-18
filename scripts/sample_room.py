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

#!/usr/bin/env python3
"""sample_room.py - measure a patch's own room from its samples.

Returns {t60_s, drr_db, dryness} where dryness maps DRR to 0..1 linearly
from -5 dB (wet, 0) to +15 dB (dry, 1). Results are cached in
<library root>/.room_cache.json keyed by patch path + mtime.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np

CACHE_NAME = '.room_cache.json'


def _find_patch(library, patch, project=None):
    import sfz_libs
    return sfz_libs.find_patch(library, patch, project)


def _sample_paths(patch_path):
    """Extract sample file paths from an SFZ patch (best-effort)."""
    base = os.path.dirname(patch_path)
    text = open(patch_path, encoding='utf-8', errors='replace').read()
    # default_path
    dp = ''
    m = re.search(r'default_path\s*=\s*(\S+)', text)
    if m:
        dp = m.group(1).strip().strip('"')
    paths = []
    for m in re.finditer(r'sample\s*=\s*(.+)', text):
        s = m.group(1).strip().strip('"').strip()
        if not s or '*' in s:
            continue
        # resolve relative
        if os.path.isabs(s):
            cand = s
        else:
            cand = os.path.join(base, dp, s) if dp else os.path.join(base, s)
        cand = os.path.normpath(cand)
        if os.path.exists(cand):
            paths.append(cand)
    # de-dupe
    seen = set(); out = []
    for p in paths:
        if p not in seen:
            seen.add(p); out.append(p)
    return out[:6]


def _band_t60(seg, sr, lo, hi):
    """T60 for one octave band via Schroeder integration of bandpassed signal."""
    from scipy.signal import butter, sosfilt
    try:
        sos = butter(4, [lo, hi], btype='band', fs=sr, output='sos')
        y = sosfilt(sos, seg)
    except Exception:
        return None
    sq = y ** 2
    sch = np.cumsum(sq[::-1])[::-1]
    if sch[0] <= 0:
        return None
    sch_db = 10.0 * np.log10(sch / (sch[0] + 1e-12) + 1e-12)
    i5 = np.where(sch_db <= -5)[0]
    i25 = np.where(sch_db <= -25)[0]
    if i5.size == 0 or i25.size == 0:
        return None
    t5, t25 = i5[0] / sr, i25[0] / sr
    if t25 <= t5:
        return None
    slope = -20.0 / (t25 - t5)
    if slope >= 0:
        return None
    t60 = -60.0 / slope
    if t60 < 0.05 or t60 > 20.0:
        return None
    return float(t60)


def _octave_t60s(audio, sr):
    x = np.asarray(audio, dtype=np.float64).ravel()
    peak = np.max(np.abs(x)) + 1e-12
    idx = np.where(np.abs(x) > 0.1 * peak)[0]
    onset = int(idx[0]) if idx.size else 0
    seg = x[onset:]
    bands = [(125, 90, 180), (250, 180, 360), (500, 360, 720), (1000, 720, 1440),
             (2000, 1440, 2880), (4000, 2880, 5760), (8000, 5760, 11520)]
    out = {}
    for fc, lo, hi in bands:
        hi = min(hi, sr // 2 - 100)
        if lo >= hi:
            continue
        t = _band_t60(seg, sr, lo, hi)
        if t is not None:
            out[fc] = t
    return out


def _measure_one(audio, sr):
    """Return (t60_s, drr_db) for one sample, or (None, None) if unusable."""
    x = np.asarray(audio, dtype=np.float64).ravel()
    if x.size < sr // 4:
        return None, None
    # onset: first index where |x| exceeds 10% of peak
    peak = np.max(np.abs(x)) + 1e-12
    thr = 0.1 * peak
    idx = np.where(np.abs(x) > thr)[0]
    if idx.size == 0:
        return None, None
    onset = int(idx[0])
    seg = x[onset:]
    if seg.size < sr // 4:
        return None, None
    # DRR: energy first 2.5 ms vs rest
    n_direct = max(1, int(0.0025 * sr))
    e_dir = float(np.sum(seg[:n_direct] ** 2)) + 1e-12
    e_rest = float(np.sum(seg[n_direct:] ** 2)) + 1e-12
    drr_db = 10.0 * np.log10(e_dir / e_rest)
    # Schroeder tail: backward integration of squared samples
    sq = seg ** 2
    sch = np.cumsum(sq[::-1])[::-1]
    sch_db = 10.0 * np.log10(sch / (sch[0] + 1e-12) + 1e-12)
    # find -5 and -25 dB points
    i5 = np.where(sch_db <= -5)[0]
    i25 = np.where(sch_db <= -25)[0]
    if i5.size == 0 or i25.size == 0:
        return None, drr_db
    t5 = i5[0] / sr
    t25 = i25[0] / sr
    if t25 <= t5:
        return None, drr_db
    slope = (-20.0) / (t25 - t5)  # dB per second
    if slope >= 0:
        return None, drr_db
    t60 = -60.0 / slope
    if t60 < 0.05 or t60 > 20.0:
        return None, drr_db
    return float(t60), float(drr_db)


def measure(library, patch, project=None):
    """Return {'t60_s', 'drr_db', 'dryness'} or None."""
    try:
        import soundfile as sf
    except Exception:
        return None
    try:
        p = _find_patch(library, patch, project)
    except (Exception, SystemExit):
        return None
    paths = _sample_paths(str(p))
    if not paths:
        return None
    t60s = []; drrs = []; band_lists = []
    for sp in paths:
        try:
            audio, sr = sf.read(sp)
        except Exception:
            continue
        t60, drr = _measure_one(audio, sr)
        if drr is not None:
            drrs.append(drr)
        if t60 is not None:
            t60s.append(t60)
        b = _octave_t60s(audio, sr)
        if b:
            band_lists.append(b)
    if not drrs:
        return None
    drr = float(np.median(drrs))
    t60 = float(np.median(t60s)) if t60s else None
    dryness = (drr + 5.0) / 20.0
    dryness = float(min(max(dryness, 0.0), 1.0))
    # aggregate bands
    bands_out = {}
    if band_lists:
        all_keys = set()
        for b in band_lists:
            all_keys.update(b.keys())
        for k in all_keys:
            vals = [b[k] for b in band_lists if k in b]
            if vals:
                bands_out[k] = float(np.median(vals))
    return {'t60_s': t60, 'drr_db': drr, 'dryness': dryness, 't60_bands': bands_out}


def _cache_path(library, project=None):
    # locate library root
    try:
        import sfz_libs
        e = sfz_libs.get_entry(library, 'library')
    except (Exception, SystemExit):
        return None
    for pr in sfz_libs.search_roots(project):
        ed = sfz_libs.entry_dir(sfz_libs.libs_root(pr), library, e)
        if ed.exists():
            return os.path.join(str(ed), CACHE_NAME)
    return None


def _cache_key(patch, patch_path):
    try:
        mt = os.path.getmtime(patch_path)
    except OSError:
        mt = 0
    return f'{patch}::{patch_path}::{mt}'


def cached_measure(library, patch, project=None):
    """Measure with on-disk cache. Returns dryness float or None."""
    try:
        p = _find_patch(library, patch, project)
    except (Exception, SystemExit):
        return None
    cp = _cache_path(library, project)
    cache = {}
    if cp and os.path.exists(cp):
        try:
            cache = json.load(open(cp, encoding='utf-8'))
        except Exception:
            cache = {}
    key = _cache_key(patch, str(p))
    if key in cache:
        return cache[key].get('dryness')
    res = measure(library, patch, project)
    if res is None:
        return None
    if cp:
        cache[key] = res
        try:
            os.makedirs(os.path.dirname(cp), exist_ok=True)
            with open(cp, 'w', encoding='utf-8') as f:
                json.dump(cache, f, indent=2)
        except Exception:
            pass
    return res['dryness']


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('library')
    ap.add_argument('patch')
    ap.add_argument('--project', default=None)
    args = ap.parse_args()
    print(json.dumps(measure(args.library, args.patch, args.project), indent=2))


def library_bands(library, project=None, limit=6):
    """Median octave-band T60s across several patches of a library (the hall signature)."""
    try:
        import sfz_libs
        e = sfz_libs.get_entry(library, 'library')
    except (Exception, SystemExit):
        return {}
    root = None
    for pr in sfz_libs.search_roots(project):
        ed = sfz_libs.entry_dir(sfz_libs.libs_root(pr), library, e)
        if ed.exists():
            root = ed; break
    if not root:
        return {}
    patches = []
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn.lower().endswith('.sfz'):
                patches.append(os.path.relpath(os.path.join(dirpath, fn), root))
                if len(patches) >= limit:
                    break
        if len(patches) >= limit:
            break
    band_vals = {}
    for rel in patches:
        patch_name = rel.replace(os.sep, '/')
        res = measure(library, patch_name, project)
        if not res:
            continue
        for k, v in (res.get('t60_bands') or {}).items():
            band_vals.setdefault(k, []).append(v)
    out = {}
    for k, vals in band_vals.items():
        if vals:
            out[k] = float(np.median(vals))
    return out
