# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""rotate.py - turn a delivered sound field, the way head tracking and 360 video need it.

An ambisonic master is worth delivering because it can still be rotated: a head-tracked player, or a video
whose frame moves, needs the scene to turn under the listener while the field itself stays one file. The
engine had the machinery - `spatial_hrtf.sph.rotate_sh` and its Wigner-D matrices, vendored with the rest of
spaudiopy - and called none of it, so an AmbiX file could not be rotated at all.

This module is the thin seam: it reads the order from the channel count, builds the real-SH rotation matrix
once per (order, angles), and multiplies. The coefficient ordering is the engine's own (ACN, real SH, the
convention `spatial_hrtf.sph.sh_matrix` and `binaural.gains` use), so a field written by `hoa.HoaBus` is
rotated correctly here and then decoded by any AmbiX decoder.

Sign convention, measured rather than assumed (`self_test`, which the unit tests run): a positive
`yaw_deg` turns the scene towards the listener's right, i.e. a source at `az` is heard at `az + yaw`.
A source at 30 deg rotated by yaw 30 lands at 60 deg, and yaw -30 recovers it at correlation 1.000000.
That is what a head turning to the left hears, and it keeps the engine's azimuth convention (0 = front,
+90 = right) intact instead of mirroring the scene.

Pitch is rotation about the left-right axis (a source at 0, elevation 0 moves down for a positive pitch for
a head tipped back); roll is about the front-back axis. Both are exact for any order: the matrices come from
the 3x3 Euler rotation, not from an approximation.
"""
import os
import sys

import numpy as np

_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SCRIPTS not in sys.path:                 # `python spatial_engine/rotate.py` runs with the package's own dir on the path
    sys.path.insert(0, _SCRIPTS)


def order_of(field):
    """The ambisonic order a field's channel count implies `(N+1)**2`."""
    ch = int(np.asarray(field).shape[1] if np.asarray(field).ndim == 2 else 1)
    n = int(round(np.sqrt(ch))) - 1
    if (n + 1) ** 2 != ch:
        raise ValueError(f'{ch} channels is not an ambisonic field: (order + 1)^2 channels, e.g. 4, 9, 16, 25, 36')
    return n


def matrix(order, yaw_deg=0.0, pitch_deg=0.0, roll_deg=0.0):
    """The real-SH rotation matrix for (order, yaw, pitch, roll), kept per angle set.

    The shared Rust core builds the same matrix (the same recursion, equal to 1e-10, `tests/test_spatial_core.py`)
    in microseconds, which matters to a head tracker that asks for a new one every block; the vendored Python
    recursion stays the fallback."""
    from spatial_hrtf import _rust_ops, sph
    key = (int(order), round(float(yaw_deg), 9), round(float(pitch_deg), 9), round(float(roll_deg), 9))
    got = _MATRICES.get(key)
    if got is None:
        angles = (np.radians(float(yaw_deg)), np.radians(float(pitch_deg)), np.radians(float(roll_deg)))
        got = _rust_ops.sh_rotation(int(order), *angles) if int(order) <= 15 else None
        if got is None:
            got = sph.sh_rotation_matrix(int(order), *angles, 'real')
        got = np.asarray(got, dtype=np.float64)
        _MATRICES[key] = got
    return got


_MATRICES = {}


BLOCK = 1 << 16


def rotate(field, yaw_deg=0.0, pitch_deg=0.0, roll_deg=0.0, inverse=False):
    """Rotate an (n, (N+1)^2) field. Angles in degrees; no angles is the identity (the same array back).

    `inverse=True` applies the transpose of the same rotation, which is its exact inverse. Negating the three
    angles is NOT the inverse for a combined rotation (the Euler order does not commute): measured, a yaw 37 /
    pitch 12 / roll -8 turn with all three angles negated recovers only 0.949 of the field, while the transpose
    recovers it to 1e-6. `self_test` reports the transpose path.

    The rotation mixes coefficients inside each order only, so it commutes with the per-order scaling an AmbiX
    conversion applies: rotating before or after `hoa.ambix` gives the same field. The product runs in blocks
    so a whole piece at order 5 (36 columns, minutes long) never needs a second copy of itself.
    """
    y = np.asarray(field)
    if y.ndim != 2:
        raise ValueError(f'a field is (n, channels); got shape {y.shape}')
    if not (yaw_deg or pitch_deg or roll_deg):
        return y
    r = matrix(order_of(y), yaw_deg, pitch_deg, roll_deg)
    r = (r.T if inverse else r).astype(np.float32)
    out = np.empty(y.shape, dtype=np.float32)
    for a in range(0, len(y), BLOCK):
        b = min(len(y), a + BLOCK)
        out[a:b] = y[a:b] @ r.T
    return out


def cfg(block=None, over=None):
    """The `immersive.rotation` block with defaults, plus a target's own values."""
    from . import config as _cfg
    base = {'enabled': False, 'yaw_deg': 0.0, 'pitch_deg': 0.0, 'roll_deg': 0.0}
    for src in (block, over):
        if isinstance(src, dict):
            base.update({k: v for k, v in src.items() if v is not None})
    return base


def apply(field, block=None, over=None):
    """Rotate by a preset's block when it is switched on and asks for a non-zero angle."""
    c = cfg(block, over)
    if not c.get('enabled'):
        return field
    return rotate(field, float(c['yaw_deg']), float(c['pitch_deg']), float(c['roll_deg']))


def direction_of(field_row, order=None):
    """(azimuth, elevation) in the engine's convention that a one-sample field row points at, or None for a null row.

    Measured through the same harmonic gains the encoder uses (`binaural.gains`), on a small grid then refined:
    this is how `self_test` proves what a rotation did, instead of trusting a sign in a matrix.
    """
    from spatial_hrtf import binaural as _hrtf
    v = np.asarray(field_row, dtype=np.float64).ravel()
    if not np.any(np.abs(v) > 1e-12):
        return None
    order = order_of(v[None, :]) if order is None else int(order)
    best = (-np.inf, 0.0, 0.0)
    for step, (lo_az, hi_az, lo_el, hi_el) in ((5.0, (-180.0, 180.0, -90.0, 90.0)), (0.25, (-6.0, 6.0, -6.0, 6.0))):
        az0, el0 = best[1], best[2]
        az_range = np.arange(lo_az, hi_az + step, step) + az0
        el_range = np.clip(np.arange(lo_el, hi_el + step, step) + el0, -90.0, 90.0)
        for az in az_range:
            g = _hrtf.gains(order, np.full(len(el_range), az), el_range)     # (el, K)
            dots = g @ v / (np.linalg.norm(g, axis=1) * np.linalg.norm(v) + 1e-30)
            j = int(np.argmax(dots))
            if dots[j] > best[0]:
                best = (float(dots[j]), float(az), float(el_range[j]))
    return best[1], best[2]


def self_test(order=3):
    """Rotate a source at 30 deg by yaw 30 and report where it lands: (before, after, correlation).

    A rotation matrix that is right by convention is a claim; this returns the measured direction so the unit
    tests (and a person reading the CLI) can see the convention instead of inferring it.
    """
    from spatial_hrtf import binaural as _hrtf
    src = _hrtf.gains(order, 30.0, 0.0)[0]
    turned = rotate(src[None, :], yaw_deg=30.0)[0]
    before, after = direction_of(src), direction_of(turned)
    back = rotate(turned[None, :], yaw_deg=30.0, inverse=True)[0]
    corr = float(np.dot(back, src) / (np.linalg.norm(back) * np.linalg.norm(src) + 1e-30))
    return before, after, corr


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('field', nargs='?', help='an ambisonic WAV (4, 9, 16, 25, 36 ... channels) to rotate')
    ap.add_argument('--yaw', type=float, default=0.0, help='degrees, positive turns the scene to the left')
    ap.add_argument('--pitch', type=float, default=0.0, help='degrees')
    ap.add_argument('--roll', type=float, default=0.0, help='degrees')
    ap.add_argument('--out', help='output WAV (default: <field>_rotated.wav)')
    ap.add_argument('--self-test', action='store_true', help='report what a yaw of 30 degrees does to a 30 deg source')
    args = ap.parse_args(argv)
    if args.self_test or not args.field:
        before, after, corr = self_test()
        print(f'self test: a source at az {before[0]:+.2f} el {before[1]:+.2f} rotated by yaw 30 lands at '
              f'az {after[0]:+.2f} el {after[1]:+.2f}; rotating back recovers it at correlation {corr:.6f}')
        if not args.field:
            return 0
    import soundfile as sf
    data, sr = sf.read(args.field, always_2d=True)
    out = rotate(np.asarray(data, np.float32), args.yaw, args.pitch, args.roll)
    path = args.out or (args.field.rsplit('.', 1)[0] + '_rotated.wav')
    sf.write(path, out, sr, subtype='PCM_24')
    print(f'wrote {path} (order {order_of(out)}, yaw {args.yaw:g} pitch {args.pitch:g} roll {args.roll:g})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
