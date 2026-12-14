#!/usr/bin/env python3
# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""headsets.py - which measured head is a headphone render made with, and what is wrong with it.

The headphone route is only as personal as its head data. The engine could already load a listener's own set
(`immersive.hrtf.dataset`, a `.sofa` or `.mat` in a project's `presets/hrtf/`), but nothing listed the sets on
the machine or described what each one does to a mix, so "use my own HRTFs" meant knowing the file name and
trusting it.

    python scripts/headsets.py list                          # the default, FABIAN and every project / skill set
    python scripts/headsets.py measure                       # the default set: SADIE II H11 when installed
    python scripts/headsets.py measure fabian                # centre balance, ITD/ILD, diffuse tilt
    python scripts/headsets.py measure my_ears --json        # the same as data

What `measure` reports, all read from the set itself and none of it a listening test:

  * `centre_balance_db` - left minus right level at 0 deg. A mix bus wants 0; the bundled dummy head is 1.6 dB,
    which is why `immersive.hrtf.symmetrise` exists.
  * `itd_60_us` / `ild_60_db` - the cues at 60 deg, the angle a front-left/right part usually sits at.
  * `diffuse_tilt_db` - the mean magnitude above 8 kHz against 200-1000 Hz. A set that rolls off up there makes
    every part duller than it was mixed; a set that lifts it makes every part brighter.
  * `azimuths` / `zeniths` - the grid, so a set that only covers the frontal hemisphere is not mistaken for a
    full one.
  * `symmetrised_centre_db` - the balance after the symmetrise switch, so the effect is visible before a render.

The set the render actually used is recorded in the delivery report
(`spatial_hrtf.binaural.dataset_name()`); this tool is how a person chooses between the sets first.
"""
import argparse
import glob
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

BUNDLED = ('fabian', 'bundled')          # always the FABIAN dummy head
DEFAULT = 'default'                      # what a preset that names no set gets: sadie_h11, else FABIAN


def _project_sets():
    """{name: path} of every `<project>/presets/hrtf/*.sofa|*.mat`, by the project roots presets knows."""
    import presets
    out = {}
    for root in presets.PROJECT_ROOTS:
        for path in sorted(glob.glob(os.path.join(os.path.dirname(root), 'presets', 'hrtf', '*.*'))):
            if os.path.splitext(path)[1].lower() in ('.sofa', '.mat'):
                out[os.path.splitext(os.path.basename(path))[0]] = path
    return out


def _skill_sets():
    """{name: path} of every `<skill>/libs/hrtf/*.sofa|*.mat`: the shared on-demand store hrtf_libs.py fills
    (gitignored, no dataset binary committed). A project set of the same name shadows the skill one."""
    out = {}
    skill_root = os.path.dirname(HERE)
    for path in sorted(glob.glob(os.path.join(skill_root, 'libs', 'hrtf', '*.*'))):
        if os.path.splitext(path)[1].lower() in ('.sofa', '.mat'):
            out[os.path.splitext(os.path.basename(path))[0]] = path
    return out


def sets():
    """{name: path or None} with the bundled set under its own names, the default (the primary SADIE II H11 set when it
    is installed, else the bundled one), each project's sets, then the skill store's."""
    from spatial_hrtf import head_sets
    out = {name: None for name in BUNDLED}
    out.update(_skill_sets())
    out.update(_project_sets())
    out[DEFAULT] = out.get(head_sets.PRIMARY)
    return out


def resolve(name):
    """A set's path: None for the bundled set, a path for a project file, KeyError for an unknown name."""
    known = sets()
    key = str(name).strip()
    if key in known:
        return known[key]
    if os.path.exists(key):
        return os.path.abspath(key)
    raise KeyError(f'no head set "{name}". Known: {", ".join(sorted(known))}; or give a .sofa/.mat path')


def _level_db(x):
    x = np.asarray(x, dtype=np.float64)
    return float(20.0 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-20))


def _band(x, sr, lo, hi):
    from scipy.signal import butter, sosfiltfilt
    sos = butter(2, [max(lo, 1.0), min(hi, 0.45 * sr)], btype='band', fs=sr, output='sos')
    return sosfiltfilt(sos, np.asarray(x, dtype=np.float64))


def _itd_us(left, right, sr, lo=200.0, hi=1500.0):
    """Cross-correlation lag of the two ears inside the duplex band, in microseconds (positive: right leads)."""
    l, r = _band(left, sr, lo, hi), _band(right, sr, lo, hi)
    m = int(0.001 * sr)
    n = len(l)
    best, lag = -np.inf, 0
    for k in range(-m, m + 1):
        v = float(np.sum(l[max(0, k):n + min(0, k)] * r[max(0, -k):n - max(0, k)]))
        if v > best:
            best, lag = v, k
    return float(-lag * 1e6 / sr)


def _at(hrirs, azimuth_deg, elevation_deg=0.0, tol=6.0):
    """Index of the measured direction nearest (azimuth, elevation); raises when the set has nothing within `tol`."""
    azi = np.degrees(np.asarray(hrirs.azi, float))
    zen = np.degrees(np.asarray(hrirs.zen, float))
    da = np.abs(((azi - float(azimuth_deg) + 180.0) % 360.0) - 180.0)
    de = np.abs(zen - (90.0 - float(elevation_deg)))
    d = np.hypot(da, de)
    i = int(np.argmin(d))
    if d[i] > tol:
        raise KeyError(f'the set has no measurement within {tol:g} deg of az {azimuth_deg:g} el {elevation_deg:g}')
    return i


def measure(name=DEFAULT, with_decoder=False):
    """The numbers `list` and `measure` print for one set. `with_decoder` also builds the order-5 decoder."""
    from spatial_hrtf import binaural, io
    path = resolve(name)
    if path is None and not binaural.available():
        raise RuntimeError('the bundled head data is missing: run `python -m spatial_hrtf.data` from scripts/')
    hrirs = io.load_sofa_hrirs(path) if path and path.lower().endswith('.sofa') else io.load_hrirs(binaural.SR, path)
    sr = int(hrirs.fs)
    azi = np.degrees(np.asarray(hrirs.azi, float))
    zen = np.degrees(np.asarray(hrirs.zen, float))
    out = dict(name=name, path=path or '(bundled)', rate_hz=sr, directions=int(len(azi)),
               azimuth_range_deg=[float(azi.min()), float(azi.max())],
               zenith_range_deg=[float(zen.min()), float(zen.max())],
               has_rear=bool(np.any(np.abs(azi) > 150.0)))
    try:
        i0 = _at(hrirs, 0.0)
        out['centre_balance_db'] = round(_level_db(hrirs.left[i0]) - _level_db(hrirs.right[i0]), 2)
    except KeyError:
        out['centre_balance_db'] = None
    for tag, az in (('60', 60.0), ('90', 90.0)):
        try:
            i = _at(hrirs, az)
            out[f'itd_{tag}_us'] = round(_itd_us(hrirs.left[i], hrirs.right[i], sr), 1)
            out[f'ild_{tag}_db'] = round(_level_db(hrirs.left[i]) - _level_db(hrirs.right[i]), 2)
        except KeyError:
            out[f'itd_{tag}_us'] = out[f'ild_{tag}_db'] = None
    # spectral tilt of the set's own diffuse field: what turning the HRTF on does to the timbre of everything
    hi = np.mean(np.abs(np.fft.rfft(np.asarray(hrirs.left, float), 1024, axis=1)) ** 2, axis=0)
    freqs = np.fft.rfftfreq(1024, 1.0 / sr)
    lo_band = (freqs >= 200.0) & (freqs <= 1000.0)
    hi_band = freqs >= 8000.0
    if hi_band.any() and lo_band.any():
        out['diffuse_tilt_db'] = round(float(10.0 * np.log10((np.mean(hi[hi_band]) + 1e-20)
                                                             / (np.mean(hi[lo_band]) + 1e-20))), 2)
    try:                                   # what the symmetrise switch does to the centre, without a render
        sym = binaural.symmetrise(hrirs)
        i0 = _at(sym, 0.0)
        out['symmetrised_centre_db'] = round(_level_db(sym.left[i0]) - _level_db(sym.right[i0]), 2)
    except Exception as exc:
        out['symmetrised_centre_db'] = None
        out['symmetrise_error'] = str(exc)
    if with_decoder:
        prev = dict(binaural._dataset)
        try:
            binaural.set_dataset(path, name)          # the decoder of this set, not of whichever set was last chosen
            dec = binaural.magls(5)
            out['decoder_order5'] = list(np.shape(dec))
        except Exception as exc:
            out['decoder_order5'] = f'not built ({exc})'
        finally:
            binaural._dataset.update(prev)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd')
    sub.add_parser('list', help='every head set on this machine')
    m = sub.add_parser('measure', help='describe one set')
    m.add_argument('name', nargs='?', default=DEFAULT)
    m.add_argument('--json', action='store_true', help='print the measurements as JSON')
    m.add_argument('--decoder', action='store_true', help='also build (or load) the order-5 decoder and report it')
    args = ap.parse_args(argv)
    if args.cmd in (None, 'list'):
        from spatial_hrtf import head_sets
        known = sets()
        for name in sorted(known):
            path = known[name] or '(bundled FABIAN, scripts/spatial_hrtf/data/HRIRs)'
            print(f'{name:24s} {path}')
        if known.get(head_sets.PRIMARY):
            print(f'\nthe default is {head_sets.PRIMARY} (SADIE II {head_sets.PRIMARY_SUBJECT}), the primary set.')
        else:
            print(f'\nthe primary set {head_sets.PRIMARY} (SADIE II {head_sets.PRIMARY_SUBJECT}) is not installed, so the '
                  f'default is FABIAN; fetch it with `{head_sets.FETCH_PRIMARY}`.')
        print('pick another with "immersive.hrtf.dataset": "<name>" in the piece\'s mix preset '
              '(a bare name resolves to <project>/presets/hrtf/<name>.sofa|.mat, then <skill>/libs/hrtf/; '
              'fetch a measured-human set with `python scripts/hrtf_libs.py get <subject>`).')
        return 0
    try:
        info = measure(args.name, with_decoder=args.decoder)
    except (KeyError, RuntimeError, OSError, ValueError) as exc:
        print(f'headsets: {exc}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(info, indent=2))
        return 0
    print(f'{info["name"]}  ({info["path"]})')
    print(f'  {info["directions"]} directions, {info["rate_hz"]} Hz, azimuth '
          f'{info["azimuth_range_deg"][0]:.0f}..{info["azimuth_range_deg"][1]:.0f} deg, '
          f'rear coverage: {"yes" if info["has_rear"] else "NO"}')
    if info.get('centre_balance_db') is not None:
        print(f'  centre balance (L-R)      {info["centre_balance_db"]:+.2f} dB'
              + ('  <- a centred source sits off-axis' if abs(info['centre_balance_db']) > 0.3 else ''))
    if info.get('symmetrised_centre_db') is not None:
        print(f'  after symmetrise          {info["symmetrised_centre_db"]:+.2f} dB')
    if info.get('itd_60_us') is not None:
        print(f'  at 60 deg                 ITD {info["itd_60_us"]:+.0f} us, ILD {info["ild_60_db"]:+.1f} dB')
    if info.get('diffuse_tilt_db') is not None:
        print(f'  diffuse tilt (8 kHz vs 200-1000 Hz) {info["diffuse_tilt_db"]:+.1f} dB')
    if info.get('decoder_order5'):
        print(f'  order-5 decoder           {info["decoder_order5"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
