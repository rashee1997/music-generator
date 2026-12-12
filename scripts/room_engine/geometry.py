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

"""geometry.py - a room of any convex shape as planes, each face with its own material.

    shape            what it builds                                   size keys
    box (default)    the legacy shoebox                               width_m, depth_m, height_m
    dome             a cylinder drum under a hemispherical dome       radius_m, wall_h_m (drum), segments
    cylinder         a round tower or a tank                          radius_m, height_m, segments
    vault / tunnel   a long box under a half-cylinder barrel vault    width_m, depth_m, wall_h_m, segments
    wedge            a tent / attic: a box under a gable roof         width_m, depth_m, wall_h_m, ridge_h_m
    hexagonal / octagonal   a polygonal chapter house or baptistery   radius_m, height_m
    ellipsoid        a whispering gallery / an egg                    width_m, depth_m, height_m, segments
    polyhedron       any convex hull of `vertices` ([[x,y,z], ...])

The room sits with its floor at z = 0 and its plan centred on (width/2, depth/2) for a box-like shape, or on the
origin's quadrant for a round one, so a listener's {x, y, z} reads the same way as in the shoebox. Every face gets a
label from its normal: floor (points up, at z = 0), ceiling (any face whose inward normal points down), and walls
(left, right, front, back by the side it faces); a `materials` block may name any of those labels, `walls` for all
four sides, `default` for anything unnamed, or `faces: {index: material}` for one face.

Only convex rooms: a ray inside a convex room always meets exactly one wall ahead, so the tracer needs no
acceleration structure and no visibility test. A room with alcoves is two or more convex volumes coupled through an
opening (`room_engine.coupled`).
"""
import numpy as np
from scipy.spatial import ConvexHull

SHAPES = ('box', 'dome', 'cylinder', 'vault', 'tunnel', 'wedge', 'hexagonal', 'octagonal', 'ellipsoid', 'polyhedron')


def _ring(r, z, n, cx=0.0, cy=0.0, rx=None, ry=None):
    a = np.linspace(0.0, 2.0 * np.pi, int(n), endpoint=False)
    return np.stack([cx + (rx or r) * np.cos(a), cy + (ry or r) * np.sin(a), np.full(len(a), z)], axis=1)


def vertices(geom):
    """The convex hull's points for a geometry block."""
    shape = str(geom.get('shape', 'box')).lower()
    seg = int(geom.get('segments', 16))
    if shape == 'box':
        w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 10.0), ('depth_m', 12.0), ('height_m', 5.0)))
        return np.array([[x, y, z] for x in (0, w) for y in (0, d) for z in (0, h)], float)
    if shape in ('cylinder', 'hexagonal', 'octagonal'):
        n = {'hexagonal': 6, 'octagonal': 8}.get(shape, seg)
        r, h = float(geom.get('radius_m', 6.0)), float(geom.get('height_m', 8.0))
        return np.vstack([_ring(r, 0.0, n, r, r), _ring(r, h, n, r, r)])
    if shape == 'dome':
        r, wh = float(geom.get('radius_m', 10.0)), float(geom.get('wall_h_m', 6.0))
        pts = [_ring(r, 0.0, seg, r, r), _ring(r, wh, seg, r, r)]
        for el in np.linspace(0.0, np.pi / 2.0, max(3, seg // 4) + 1)[1:-1]:
            pts.append(_ring(r * np.cos(el), wh + r * np.sin(el), seg, r, r))
        pts.append(np.array([[r, r, wh + r]]))
        return np.vstack(pts)
    if shape in ('vault', 'tunnel'):
        w, d = float(geom.get('width_m', 8.0)), float(geom.get('depth_m', 30.0))
        wh = float(geom.get('wall_h_m', 4.0))
        a = np.linspace(0.0, np.pi, max(4, seg // 2) + 1)
        arch = np.stack([w / 2.0 - w / 2.0 * np.cos(a), wh + w / 2.0 * np.sin(a)], axis=1)
        pts = [[x, y, z] for y in (0.0, d) for x, z in arch]
        pts += [[x, y, 0.0] for x in (0.0, w) for y in (0.0, d)]
        return np.array(pts, float)
    if shape == 'wedge':
        w, d = float(geom.get('width_m', 6.0)), float(geom.get('depth_m', 8.0))
        wh, rh = float(geom.get('wall_h_m', 2.0)), float(geom.get('ridge_h_m', 4.0))
        pts = [[x, y, z] for x in (0, w) for y in (0, d) for z in (0, wh)]
        pts += [[w / 2.0, y, rh] for y in (0, d)]
        return np.array(pts, float)
    if shape == 'ellipsoid':
        w, d, h = (float(geom.get(k, v)) for k, v in (('width_m', 20.0), ('depth_m', 30.0), ('height_m', 12.0)))
        pts = [np.array([[w / 2.0, d / 2.0, 0.0]]), np.array([[w / 2.0, d / 2.0, h]])]
        for el in np.linspace(-np.pi / 2.0, np.pi / 2.0, max(5, seg // 2) + 1)[1:-1]:
            ring = _ring(1.0, 0.0, seg, 0.0, 0.0, w / 2.0 * np.cos(el), d / 2.0 * np.cos(el))
            ring[:, 0] += w / 2.0
            ring[:, 1] += d / 2.0
            ring[:, 2] = h / 2.0 + h / 2.0 * np.sin(el)
            pts.append(ring)
        return np.vstack(pts)
    if shape == 'polyhedron':
        v = np.asarray(geom.get('vertices') or [], float)
        if v.ndim != 2 or v.shape[1] != 3 or len(v) < 4:
            raise ValueError('geometry.shape "polyhedron" needs vertices: [[x, y, z], ...] (at least 4, not coplanar)')
        return v
    raise ValueError(f'geometry.shape "{shape}" is not one of {SHAPES}')


def _merge_planes(eq, tol=1e-6):
    """ConvexHull gives one equation per triangle: merge the coplanar ones into faces."""
    faces, keys = [], []
    for i, e in enumerate(eq):
        for k, f in enumerate(keys):
            if np.allclose(e, f, atol=tol):
                faces[k].append(i)
                break
        else:
            keys.append(e)
            faces.append([i])
    return np.array(keys), faces


class Room:
    """A convex room: planes (inward unit normal n and d, inside where n.p + d >= 0), face areas, labels, V and S."""

    def __init__(self, geom):
        self.geom = dict(geom or {})
        pts = vertices(self.geom)
        hull = ConvexHull(pts)
        eq, groups = _merge_planes(hull.equations)
        # scipy: n.x + d <= 0 inside, outward normal; the tracer wants inward
        self.planes = np.ascontiguousarray(-eq, float)
        tri_area = []
        for simplex in hull.simplices:
            a, b, c = pts[simplex]
            tri_area.append(0.5 * np.linalg.norm(np.cross(b - a, c - a)))
        tri_area = np.asarray(tri_area)
        self.areas = np.array([tri_area[g].sum() for g in groups])
        self._pts, self._simplices, self._groups = pts, hull.simplices, groups
        self.volume = float(hull.volume)
        self.surface = float(self.areas.sum())
        self.lo, self.hi = pts.min(axis=0), pts.max(axis=0)
        self.labels = [self._label(p) for p in self.planes]

    def _label(self, p):
        n = p[:3]
        if n[2] > 0.7 and abs(p[3]) < 1e-6 + 1e-9 * abs(self.hi[2]):
            return 'floor'
        if n[2] < -0.2:
            return 'ceiling'
        if n[2] > 0.7:
            return 'floor'
        ax = int(np.argmax(np.abs(n[:2])))
        if ax == 0:
            return 'left' if n[0] > 0 else 'right'           # an inward normal pointing +x is the wall at low x
        return 'front' if n[1] < 0 else 'back'               # inward normal -y: the wall at high y, ahead of a listener facing +y

    def face_polygons(self):
        """Every face as its outline (vertices in order around the face), for drawing."""
        out = []
        for gi, g in enumerate(self._groups):
            idx = sorted({int(v) for t in g for v in self._simplices[t]})
            p = self._pts[idx]
            n = self.planes[gi, :3]
            c = p.mean(axis=0)
            a = np.cross(n, [1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
            a /= np.linalg.norm(a)
            b = np.cross(n, a)
            ang = np.arctan2((p - c) @ b, (p - c) @ a)
            out.append(p[np.argsort(ang)])
        return out

    def inside(self, p, margin=0.0):
        p = np.asarray(p, float)
        return bool(np.all(self.planes[:, :3] @ p + self.planes[:, 3] >= margin))

    def clamp(self, p, margin=0.05):
        """Pull a point inside the room (a source placed past a wall would mirror from outside it)."""
        p = np.asarray(p, float).copy()
        for _ in range(8):
            s = self.planes[:, :3] @ p + self.planes[:, 3] - margin
            bad = s < 0
            if not bad.any():
                break
            for i in np.where(bad)[0]:
                p = p - s[i] * self.planes[i, :3]
        return p

    def centre(self):
        return (self.lo + self.hi) / 2.0

    def listener(self):
        lis = self.geom.get('listener') or {}
        c = self.centre()
        span = self.hi - self.lo
        p = np.array([float(lis.get('x', c[0])), float(lis.get('y', self.lo[1] + 0.3 * span[1])),
                      float(lis.get('z', 1.5))])
        return self.clamp(p, 0.1)

    def mean_free_path(self):
        return 4.0 * self.volume / max(self.surface, 1e-9)

    def absorber_blend(self, bands, alpha_of, scat_of):
        """[(face, share, alpha [B], scattering [B])]: `geometry.absorbers` laid on a face (the floor by default,
        `"on": "<label>"` otherwise) as an area share of it. An audience is most of a hall's floor; spread over that
        floor it absorbs what its area says and the walls keep their own numbers."""
        out = []
        for a in self.geom.get('absorbers') or []:
            if not isinstance(a, dict):
                raise ValueError('geometry.absorbers must be a list of {surface, area_m2}')
            on = str(a.get('on', 'floor'))
            faces = [i for i, lab in enumerate(self.labels) if lab == on] or [int(np.argmax(self.areas))]
            total = float(self.areas[faces].sum())
            share = min(1.0, max(0.0, float(a.get('area_m2', 0.0))) / max(total, 1e-9))
            for i in faces:
                out.append((i, share, alpha_of(a.get('surface')), scat_of(a.get('surface'))))
        return out

    def face_materials(self):
        """The material spec of every face: faces{index} > label > walls (for the four sides) > default."""
        mats = self.geom.get('materials') or {}
        faces = {int(k): v for k, v in (mats.get('faces') or {}).items()}
        out = []
        for i, lab in enumerate(self.labels):
            if i in faces:
                out.append(faces[i])
            elif lab in mats:
                out.append(mats[lab])
            elif lab in ('left', 'right', 'front', 'back') and 'walls' in mats:
                out.append(mats['walls'])
            else:
                out.append(mats.get('default', {'floor': 'wood'}.get(lab, 'plaster')))
        return out
