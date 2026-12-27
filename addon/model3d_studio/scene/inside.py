"""How deep points are inside closed things, measured on Blender's evaluated meshes the way the client's checker measures it: points of
every body part (its corners, and more along its edges) inside a closed piece of a thing. Only closed pieces count, as for the checker."""

from __future__ import annotations

import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from .geometry import local_points, transform

TOL = 0.005  # deeper than this counts as inside
FAR = 2.0  # the furthest a thing or a person is moved out
EDGE_POINTS_UP_TO = 400  # meshes with fewer edges get points along their edges too (small, coarse body parts)
BLOCK = 2_000_000  # point and triangle pairs worked out at once (memory: about 50 bytes each)
VOXEL = 0.001  # metres: the clipping search keeps one point of each cube this size
_RAY = Vector((0.0123, 0.0217, 1)).normalized()  # never exactly along an edge of a box
WAYS_KEPT = 4  # directions a piece of a still thing remembers: about 100 bytes for each triangle and direction (_Lines)
LARGE, WAYS_KEPT_LARGE = 500_000, 2  # the same for a piece of more triangles than this


# ---------- Closed pieces and points ----------


def _cross(a, b):
    """np.cross of (N, 3) or (3,) arrays, without its checks: asked thousands of times in one search"""
    a0, a1, a2 = a[..., 0], a[..., 1], a[..., 2]
    b0, b1, b2 = b[..., 0], b[..., 1], b[..., 2]
    return np.stack((a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0), axis=-1)


class Piece:
    """A closed piece of a mesh, in the world: its triangles, its box, and (made when first asked) a BVHTree for the nearest surface.
    still: it is asked again on other frames, and remembers what it worked out for the directions asked last"""

    __slots__ = ('points', 'polygons', 'triangles', 'lo', 'hi', 'sides', 'still', '_tree', '_lines')

    def __init__(self, points, polygons, triangles, still=False):
        self.points, self.polygons, self.triangles, self.still = points, polygons, points[triangles], still
        self.lo, self.hi = points.min(axis=0), points.max(axis=0)
        v0 = self.triangles[:, 0]
        e1, e2 = self.triangles[:, 1] - v0, self.triangles[:, 2] - v0
        self.sides = v0, e1, e2, _cross(e1, e2)  # a corner, two sides and the normal of every triangle, for _Lines
        self._tree, self._lines = None, {}

    @property
    def tree(self):
        if self._tree is None:
            self._tree = BVHTree.FromPolygons(self.points.tolist(), self.polygons)
        return self._tree

    def nearest(self, p):
        return self.tree.find_nearest(Vector(p))[3]

    def lines(self, way):
        """This piece as lines along way meet it"""
        if not self.still:
            return _Lines(self, way)
        key = way.tobytes()
        found = self._lines.pop(key, None) or _Lines(self, way)
        while len(self._lines) >= (WAYS_KEPT_LARGE if len(self.triangles) > LARGE else WAYS_KEPT):
            self._lines.pop(next(iter(self._lines)))
        self._lines[key] = found  # the last one asked is the last to go
        return found


class _Lines:
    """A closed piece as lines along one way meet it: for every triangle that they can cross the numbers of Möller-Trumbore, and
    those triangles sorted into a grid across the lines, so that each point is only paired with the triangles of its own cell.
    Nothing of it depends on the points"""

    __slots__ = ('n', 'h', 'g', 'f', 'cn', 'ch', 'cg', 'side', 'up', 'lo', 'hi', 'cells', 'size', 'order', 'starts')

    def __init__(self, piece, way):
        v0, e1, e2, n = piece.sides
        h, tri = _cross(way, e2), piece.triangles
        a = np.einsum('ij,ij->i', e1, h)
        ok = np.abs(a) > 1e-12  # a triangle along the lines counts nowhere
        if not ok.all():
            v0, e1, n, h, a, tri = v0[ok], e1[ok], n[ok], h[ok], a[ok], tri[ok]
        self.n, self.h, self.g, self.f = n, h, _cross(e1, way), 1 / a
        self.cn, self.ch, self.cg = (np.einsum('ij,ij->i', v0, x) for x in (n, h, self.g))
        side = _cross(way, np.array((1, 0, 0) if abs(way[0]) < 0.9 else (0, 1, 0)))
        self.side = side / np.linalg.norm(side)
        self.up = _cross(way, self.side)
        self.cells = max(1, min(64, int(math.sqrt(len(tri) / 8))))
        if not len(tri):
            return
        flat = np.stack((tri @ self.side, tri @ self.up), axis=-1)
        low, high = flat.min(axis=1), flat.max(axis=1)
        self.lo, self.hi = low.min(axis=0), high.max(axis=0)
        self.size = np.maximum((self.hi - self.lo) / self.cells, 1e-9)
        if self.cells == 1:  # a box or another simple piece: every point with every triangle
            self.order, self.starts = np.arange(len(tri)), np.array((0, len(tri)))
        else:
            self.order, self.starts = self._grid(low, high)

    def _cell(self, q):
        return np.clip(np.floor((q - self.lo) / self.size).astype(np.int64), 0, self.cells - 1)

    def _grid(self, low, high):
        """Triangles (their boxes low..high) cell after cell, and where each cell begins in them"""
        a0, a1 = self._cell(low - 1e-7), self._cell(high + 1e-7)
        wide = a1 - a0 + 1
        count = wide[:, 0] * wide[:, 1]
        tri_of = np.repeat(np.arange(len(low)), count)
        k = np.arange(len(tri_of)) - np.repeat(np.cumsum(count) - count, count)
        cell = (a0[tri_of, 0] + k // wide[tri_of, 1]) * self.cells + a0[tri_of, 1] + k % wide[tri_of, 1]
        order = np.argsort(cell, kind='stable')
        return tri_of[order], np.searchsorted(cell[order], np.arange(self.cells * self.cells + 1))

    def meets(self, points):
        """(the points whose line can meet the piece, the cell of each)"""
        if not len(self.f):
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        flat = np.stack((points @ self.side, points @ self.up), axis=-1)
        mine = np.nonzero(np.all((flat >= self.lo - 1e-7) & (flat <= self.hi + 1e-7), axis=1))[0]
        at = self._cell(flat[mine])
        return mine, at[:, 0] * self.cells + at[:, 1]


_TOPOLOGY = {}  # the closed islands of a mesh, kept while its points, edges and faces stay the same: only their places change
_TOPOLOGY_KEEP = 64


def _islands(mesh, name):
    """[(points used, their polygons, their triangles)] of the closed islands of a mesh, each numbered within the island"""
    nv, ne, nl, npoly = len(mesh.vertices), len(mesh.edges), len(mesh.loops), len(mesh.polygons)
    loop_vertex = np.empty(nl, np.int64)
    mesh.loops.foreach_get('vertex_index', loop_vertex)
    key = (name, nv, ne, nl, npoly, int(loop_vertex.sum()), int((loop_vertex * np.arange(nl, dtype=np.int64)).sum()))
    if key in _TOPOLOGY:
        return _TOPOLOGY[key]
    loop_edge = np.empty(nl, np.int64)
    mesh.loops.foreach_get('edge_index', loop_edge)
    start, total = np.empty(npoly, np.int64), np.empty(npoly, np.int64)
    mesh.polygons.foreach_get('loop_start', start)
    mesh.polygons.foreach_get('loop_total', total)
    count = np.bincount(loop_edge, minlength=ne) if nl else np.zeros(ne, np.int64)
    parent = list(range(npoly))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    first = {}
    for i in range(npoly):
        for k in loop_edge[start[i] : start[i] + total[i]].tolist():
            if k in first:
                parent[find(i)] = find(first[k])
            else:
                first[k] = i
    islands = {}
    for i in range(npoly):
        islands.setdefault(find(i), []).append(i)
    nt = len(mesh.loop_triangles)
    tri = np.empty(nt * 3, np.int64)
    mesh.loop_triangles.foreach_get('vertices', tri)
    tri_poly = np.empty(nt, np.int64)
    mesh.loop_triangle_polygons.foreach_get('value', tri_poly)
    tri = tri.reshape(-1, 3)
    island_of = np.empty(npoly, np.int64)
    out = []
    for n, faces in enumerate(islands.values()):
        island_of[faces] = n
    for n, faces in enumerate(islands.values()):
        edges = np.concatenate([loop_edge[start[i] : start[i] + total[i]] for i in faces])
        if np.any(count[edges] != 2):
            continue  # open: no inside, as for the checker
        polys = [loop_vertex[start[i] : start[i] + total[i]] for i in faces]
        used = np.unique(np.concatenate(polys))
        at = np.full(nv, -1, np.int64)
        at[used] = np.arange(len(used))
        mine = tri[island_of[tri_poly] == n]
        out.append((used, [at[p].tolist() for p in polys], at[mine]))
    if len(_TOPOLOGY) >= _TOPOLOGY_KEEP:
        _TOPOLOGY.pop(next(iter(_TOPOLOGY)))
    _TOPOLOGY[key] = out
    return out


def _pieces(objects, depsgraph, still=False):
    """[Piece] of the closed pieces of some meshes as they are now, in the world. still: they do not move, and these will do for every frame"""
    out = []
    for o in objects:
        e = o.evaluated_get(depsgraph)
        mesh = e.to_mesh()
        try:
            islands = _islands(mesh, o.name)
            co = transform(local_points(mesh), e.matrix_world) if islands else None
        finally:
            e.to_mesh_clear()
        for used, polygons, triangles in islands:
            out.append(Piece(co[used], polygons, triangles, still))
    return out


def _crossings(points, piece, way):
    """(point index, distance along way) of every place where the line through each point along way crosses a triangle: the whole
    line, behind the point too. Möller-Trumbore for all points and triangles at once, without a loop over the cells of the grid"""
    if not len(points):
        return np.zeros(0, np.int64), np.zeros(0)
    lines = piece.lines(np.asarray(way, np.float64))
    mine, pc = lines.meets(points)
    if not len(mine):
        return np.zeros(0, np.int64), np.zeros(0)
    n, h, g, f, cn, ch, cg = lines.n, lines.h, lines.g, lines.f, lines.cn, lines.ch, lines.cg
    tri_sorted, starts = lines.order, lines.starts
    many = starts[pc + 1] - starts[pc]
    idx_out, t_out = [], []
    total = np.cumsum(many)
    begin = 0
    while begin < len(mine):
        # pairs in blocks of BLOCK at most
        end = int(np.searchsorted(total, (total[begin - 1] if begin else 0) + BLOCK, side='right'))
        end = max(end, begin + 1)
        m = many[begin:end]
        pair_point = np.repeat(mine[begin:end], m)
        offset = np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
        pair_tri = tri_sorted[np.repeat(starts[pc[begin:end]], m) + offset]
        p = points[pair_point]
        fk = f[pair_tri]
        u = (np.einsum('ij,ij->i', p, h[pair_tri]) - ch[pair_tri]) * fk
        v = (np.einsum('ij,ij->i', p, g[pair_tri]) - cg[pair_tri]) * fk
        hit = (u >= 0) & (v >= 0) & (u + v <= 1)
        if hit.any():
            pt, tt = pair_point[hit], pair_tri[hit]
            idx_out.append(pt)
            t_out.append((np.einsum('ij,ij->i', points[pt], n[tt]) - cn[tt]) * fk[hit])
        begin = end
    if not idx_out:
        return np.zeros(0, np.int64), np.zeros(0)
    return np.concatenate(idx_out), np.concatenate(t_out)


def _spans(points, piece, way):
    """(point index, from, to): the stretches of the line through each point along way that lie inside a closed piece, as distances
    along way from the point. A point is inside where 0 lies in one of its stretches"""
    way = np.asarray(way, np.float64)
    idx, t = _crossings(points, piece, way)
    for turn in (1e-4, -2e-4):
        # a line through an edge or a corner meets two triangles there: the count comes out odd, so the line is turned a hair
        odd = np.nonzero(np.bincount(idx, minlength=len(points)) % 2)[0] if len(idx) else []
        if not len(odd):
            break
        other = way + turn * _cross(way, np.array((0.267, 0.534, 0.802)))
        other /= np.linalg.norm(other)
        keep = ~np.isin(idx, odd)
        i2, t2 = _crossings(points[odd], piece, other)
        idx, t = np.concatenate((idx[keep], odd[i2])), np.concatenate((t[keep], t2 * float(other @ way)))
    if not len(idx):
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0)
    order = np.lexsort((t, idx))
    idx, t = idx[order], t[order]
    starts = np.r_[0, np.nonzero(np.diff(idx))[0] + 1]
    rank = np.arange(len(idx)) - np.repeat(starts, np.diff(np.r_[starts, len(idx)]))
    count = np.repeat(np.diff(np.r_[starts, len(idx)]), np.diff(np.r_[starts, len(idx)]))
    pair = (rank % 2 == 0) & (rank + 1 < count)  # a crossing still left over (still odd) pairs with nothing
    at = np.nonzero(pair)[0]
    return idx[at], t[at], t[at + 1]


def _inside(points, piece, way=None):
    """Which points (N, 3) lie inside a closed piece"""
    i, a, b = _spans(points, piece, _RAY if way is None else way)
    out = np.zeros(len(points), bool)
    out[i[(a <= 0) & (b >= 0)]] = True
    return out


def depth(points, pieces):
    """(how far the deepest point is inside, its index) of points (N, 3) in some closed pieces; 0 when none is inside"""
    worst, at = 0.0, None
    for piece in pieces:
        near = np.where(np.all((points >= piece.lo - 1e-6) & (points <= piece.hi + 1e-6), axis=1))[0]
        if not len(near):
            continue
        i, a, b = _spans(points[near], piece, _RAY)
        hit = (a <= 0) & (b >= 0)
        # the nearest surface is never further than where the line leaves the piece: points that cannot beat the deepest are not asked
        reach = dict(zip(i[hit].tolist(), np.minimum(-a[hit], b[hit]).tolist()))
        for k in sorted(reach):
            if reach[k] <= worst:
                continue
            d = piece.nearest(points[near[k]])
            if d > worst:
                worst, at = d, int(near[k])
    return worst, at


def _near(e, pieces, reach):
    """Can a point of an evaluated mesh lie within reach of the box of some piece?"""
    box = transform(np.array([tuple(c) for c in e.bound_box]), e.matrix_world)
    lo, hi = box.min(axis=0) - reach - 1e-4, box.max(axis=0) + reach + 1e-4
    return any(np.all(lo <= p.hi) and np.all(hi >= p.lo) for p in pieces)


def body_points(meshes, depsgraph, pieces=None, reach=0.0):
    """Points of body parts as they are now, in the world: their corners and points along every edge (of small meshes).
    (points, [mesh name of each point]). pieces: when given, meshes that lie further than reach from the boxes of all of them are left out"""
    out, names = [], []
    for o in meshes:
        e = o.evaluated_get(depsgraph)
        if pieces is not None and not _near(e, pieces, reach):
            continue
        mesh = e.to_mesh()
        try:
            co = local_points(mesh)
            edges = np.empty(len(mesh.edges) * 2, np.int64)
            mesh.edges.foreach_get('vertices', edges)
            edges = edges.reshape(-1, 2)
        finally:
            e.to_mesh_clear()
        if not len(co):
            continue
        parts = [co]
        if len(edges) and len(edges) < EDGE_POINTS_UP_TO:
            a, b = co[edges[:, 0]], co[edges[:, 1]]
            for w in (1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6):
                parts.append(a + (b - a) * w)
        pts = transform(np.concatenate(parts), e.matrix_world)
        out.append(pts)
        names += [o.name] * len(pts)
    return (np.concatenate(out) if out else np.zeros((0, 3))), names


def _fewer(points, size=VOXEL):
    """One point of each small cube of space (size metres): every point left out is within a hair of one kept"""
    if len(points) < 2:
        return points
    keys = np.floor(points / size).astype(np.int64)
    _, first = np.unique(keys, axis=0, return_index=True)
    return points[np.sort(first)]


def _crosses_box(points, way, length, lo, hi):
    """Which points meet the box lo..hi when they move along way by 0..length"""
    tmin, tmax = np.zeros(len(points)), np.full(len(points), float(length))
    for i in range(3):
        if abs(way[i]) < 1e-12:
            out = (points[:, i] < lo[i]) | (points[:, i] > hi[i])
            tmax[out] = -1
        else:
            t1, t2 = (lo[i] - points[:, i]) / way[i], (hi[i] - points[:, i]) / way[i]
            tmin = np.maximum(tmin, np.minimum(t1, t2))
            tmax = np.minimum(tmax, np.maximum(t1, t2))
    return tmin <= tmax


def _need(points, pieces, ways, far=FAR):
    """{way index: smallest distance} the points must move along each way to be out of the pieces (with nothing deeper than TOL)"""
    points = _fewer(points)
    found = {n: _out_along(points, pieces, way, far) for n, way in enumerate(ways)}
    return {n: s for n, s in found.items() if s is not None}


def shortest(spots, ways, dearer):
    """(way index, distance) of the shortest move that brings the points of every spot ([(points, pieces)]) out; None when no way does.
    dearer: what each way counts longer than it is. A way is given up as soon as one spot needs more than the best way so far, so the
    spots that need most should come first"""
    spots = [(_fewer(points), pieces) for points, pieces in spots]
    best = None
    for n, way in enumerate(ways):
        most = 0.0
        for points, pieces in spots:
            s = _out_along(points, pieces, way, FAR)
            if s is None:
                break
            most = max(most, s)
            if best and most + dearer[n] >= best[0]:
                break
        else:
            best = most + dearer[n], n, most
    return best and best[1:]


def _out_along(points, pieces, way, far):
    """The smallest distance along one way that brings the points out of the pieces, None when it is more than far. Searched in steps of
    5 cm, then halved five times. Each point's way through each piece is worked out once (_spans); a step then only asks which points
    are inside, and only those that can be deeper than TOL are measured"""
    step = np.array(tuple(way), np.float64)
    ready = []
    for piece in pieces:
        lo, hi = piece.lo + TOL, piece.hi - TOL
        if np.any(lo > hi):
            continue  # thinner than twice TOL: nothing can be deeper than TOL in it
        near = np.nonzero(_crosses_box(points, step, far + 0.1, lo, hi))[0]
        if not len(near):
            continue
        i, a, b = _spans(points[near], piece, step)
        deep = b - a > 2 * TOL
        if deep.any():
            ready.append((piece, points[near], i[deep], a[deep], b[deep], lo, hi))

    def inside(s):
        for piece, pts, i, a, b, lo, hi in ready:
            reach = np.minimum(s - a, b - s)
            can = reach > TOL
            if not can.any():
                continue
            q = pts[i[can]] + step * s
            box = np.all((q >= lo) & (q <= hi), axis=1)
            q = q[box]
            for k in np.argsort(-reach[can][box], kind='stable'):
                if piece.nearest(q[k]) > TOL:
                    return True
        return False

    s = 0.0
    while s <= far:
        s += 0.05
        if not inside(s):
            break
    else:
        return None
    lo, hi = max(0.0, s - 0.05), s
    for _ in range(5):
        mid = (lo + hi) / 2
        if inside(mid):
            lo = mid
        else:
            hi = mid
    return hi
