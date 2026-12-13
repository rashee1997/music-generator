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

This module decides nothing about rendering: it reads and checks the block. The renderers that act on extent
and diffuseness come later (see the immersive plan, step 3).
"""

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
