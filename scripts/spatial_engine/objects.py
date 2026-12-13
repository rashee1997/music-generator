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

"""objects.py - the optional ``spatial.object`` block: how big, how diffuse and how important a placed sound is.

A track (or its instrument preset) may add, beside its azimuth and elevation:

    "spatial": {"azimuth": 30, "elevation": 10,
                "object": {"importance": 8, "width_deg": 20, "height_deg": 10, "depth": 0.0,
                           "diffuse": 0.0, "divergence": 0.0, "divergence_range_deg": 30}}

Every key is optional and is written to the ADM file only when the block declares it, so a project without the
block makes the same file byte for byte. The keys map one to one onto ITU-R BS.2076-3 audioBlockFormat
parameters for an Objects channel:

| key | ADM element | range | meaning |
|---|---|---|---|
| ``importance`` | ``importance`` (block) and the audioObject ``importance`` attribute | 0..10 integer | which objects a renderer keeps apart when it has to merge some; 10 is most important |
| ``width_deg`` | ``width`` | 0..360 degrees | horizontal extent of the sound |
| ``height_deg`` | ``height`` | 0..360 degrees | vertical extent |
| ``depth`` | ``depth`` | 0..1 | extent along the distance axis (normalised) |
| ``diffuse`` | ``diffuse`` | 0..1 | 0 a point source, 1 fully diffuse (no direction) |
| ``divergence`` | ``objectDivergence`` value | 0..1 | 0 one source; 1 split into two virtual sources at +-``divergence_range_deg`` |
| ``divergence_range_deg`` | ``objectDivergence`` ``azimuthRange`` | 0..180 degrees | the split angle (written only with ``divergence``) |

The ambisonic renderer (spatial_engine/hoa.py) acts on three of them, with the helpers below:

- ``width_deg`` / ``height_deg``: the harmonic gains are the mean over a grid of directions covering the extent,
  scaled back to the power of a point source, so a wide sound is as loud as a narrow one.
- ``divergence``: the three virtual sources of ITU-R BS.2127 (centre and +-``divergence_range_deg``), the same
  power as a point.
- ``diffuse``: that share of the power goes to eight decorrelated copies around the listener (the ERB all-pass
  cascade the environment beds use), the rest stays on the direct path.

``importance`` and ``depth`` are written to the ADM file only; an ambisonic field has no depth axis to spread on.
"""
import numpy as np

KEYS = {
    # key: (low, high, integer?)
    'importance': (0, 10, True),
    'width_deg': (0.0, 360.0, False),
    'height_deg': (0.0, 360.0, False),
    'depth': (0.0, 1.0, False),
    'diffuse': (0.0, 1.0, False),
    'divergence': (0.0, 1.0, False),
    'divergence_range_deg': (0.0, 180.0, False),
}


def problems(block, where='spatial.object'):
    """Every problem with one ``spatial.object`` block (empty list = valid, or no block)."""
    if block is None:
        return []
    if not isinstance(block, dict):
        return [f'{where}: expected an object with keys {", ".join(KEYS)}']
    out = []
    for key, v in block.items():
        if key not in KEYS:
            out.append(f'{where}.{key}: unknown key (nothing reads it); known: {", ".join(KEYS)}')
            continue
        lo, hi, integer = KEYS[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (integer and float(v) != int(v)):
            out.append(f'{where}.{key}: expected {"a whole number" if integer else "a number"}, got {v!r}')
        elif not lo <= float(v) <= hi:
            out.append(f'{where}.{key}: {v} is outside {lo:g}..{hi:g}')
    if 'divergence_range_deg' in block and 'divergence' not in block:
        out.append(f'{where}.divergence_range_deg: has no effect without divergence')
    return out


def of(spec):
    """The declared object keys of a track spec ({} when none), or ValueError naming the first problem.
    Only declared keys are returned: a key the block leaves out is not written anywhere."""
    sp = (spec or {}).get('spatial') or {}
    block = sp.get('object')
    bad = problems(block)
    if bad:
        raise ValueError(f'track "{(spec or {}).get("name", "?")}": {bad[0]}')
    return {k: (int(v) if KEYS[k][2] else float(v)) for k, v in (block or {}).items()}


SPREAD_STEP_DEG = 10.0                 # grid spacing over an extent: finer than order 5's resolution (about 30 deg)
DIFFUSE_DIRECTIONS = ((45.0, 0.0), (135.0, 0.0), (-135.0, 0.0), (-45.0, 0.0),
                      (0.0, 35.0), (90.0, 35.0), (180.0, 35.0), (-90.0, 35.0))
DIFFUSE_RADIUS = 0.95                  # between the environment's event (0.86) and bed (0.985) radii: the eight
                                       # copies correlate about 0.39 on average (0.58 at 0.86), with a short ring


def renders(meta):
    """True when the block asks the ambisonic renderer for anything (a size, a split or a diffuse share)."""
    return any(float(meta.get(k, 0.0)) > 0.0 for k in ('width_deg', 'height_deg', 'divergence', 'diffuse'))


def _offsets(span, wrap=False):
    """Evenly spaced offsets over `span` degrees; a full azimuth circle leaves out the end that repeats the start."""
    if span <= 0.0:
        return np.zeros(1)
    if wrap and span >= 360.0:
        return np.arange(int(round(360.0 / SPREAD_STEP_DEG))) * SPREAD_STEP_DEG - 180.0
    return np.linspace(-span / 2.0, span / 2.0, int(np.ceil(span / SPREAD_STEP_DEG)) + 1)


def _power_matched(acc, point):
    """Scale each row of `acc` to the vector length of the point gains it replaces."""
    want = np.linalg.norm(point, axis=-1, keepdims=True)
    got = np.maximum(np.linalg.norm(acc, axis=-1, keepdims=True), 1e-12)
    return acc * (want / got)


def object_gains(gains, order, az, el, meta):
    """Harmonic gains of a placed sound with its declared extent and divergence: the same shape as
    `gains(order, az, el)` ((Q, K), Q control points), and the point gains themselves when the block declares
    neither. `gains` is the renderer's own harmonic function, so both paths share one convention."""
    point = gains(order, az, el)
    width, height = float(meta.get('width_deg', 0.0)), float(meta.get('height_deg', 0.0))
    div = float(meta.get('divergence', 0.0))
    if width <= 0.0 and height <= 0.0 and div <= 0.0:
        return point
    az, el = np.atleast_1d(np.asarray(az, float)), np.atleast_1d(np.asarray(el, float))

    def spread(a):
        if width <= 0.0 and height <= 0.0:
            return gains(order, a, el)
        acc = np.zeros_like(point)
        cells = [(da, de) for de in _offsets(min(height, 180.0)) for da in _offsets(width, wrap=True)]
        for da, de in cells:
            acc = acc + gains(order, a + da, np.clip(el + de, -90.0, 90.0))
        return acc / len(cells)

    if div > 0.0:                                # BS.2127 objectDivergence: centre (1-d)/(1+d), each side d/(1+d)
        rng = float(meta.get('divergence_range_deg', 45.0))
        acc = (spread(az) * (1.0 - div) + (spread(az - rng) + spread(az + rng)) * div) / (1.0 + div)
    else:
        acc = spread(az)
    return _power_matched(acc, point)


def diffuse_feed(x, sr, seed=0):
    """(n, 8) float32: eight decorrelated copies of `x` for DIFFUSE_DIRECTIONS, each at 1/8 of its power, so the
    eight together carry the power of `x`."""
    from environment import decorrelate          # the ERB all-pass cascade of the environment beds
    x = np.asarray(x, np.float64)
    pairs = [decorrelate(x, sr=sr, seed=seed * 4 + j, r_hi=DIFFUSE_RADIUS) for j in range(4)]
    return (np.concatenate(pairs, axis=1) / np.sqrt(len(DIFFUSE_DIRECTIONS))).astype(np.float32)
