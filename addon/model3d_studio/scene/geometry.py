"""Shared measures of meshes in the world: their points, their lowest point, their boxes, and matrices that may not be invertible.

Every tool that asks "how low is this", "what box does it fill" or "where are its points" asks here, so that they all give the same answer.
Points come from Blender's evaluated meshes (modifiers, pose and shape keys applied), read in one go with foreach_get. A thing may be made
of parts, a chair of an empty object with a seat, a back and four legs on it: its box, foot and bottom are those of all its parts."""

from __future__ import annotations

import math

from mathutils import Matrix, Vector
import numpy as np


def inverse(m):
    """The inverse of a matrix; a flattened one (a scale of 0) gives the nearest that exists instead of an error"""
    return m.inverted_safe()


def local_points(mesh, kind=np.float64):
    """(N, 3) array of a mesh's points in its own space"""
    co = np.empty(len(mesh.vertices) * 3, kind)
    mesh.vertices.foreach_get('co', co)
    return co.reshape(-1, 3)


def _points_of(e, kind=np.float64):
    """The points of an evaluated object, in its own space"""
    mesh = e.to_mesh()
    try:
        return local_points(mesh, kind)
    finally:
        e.to_mesh_clear()


def transform(points, matrix):
    """(N, 3) points through a 4x4 matrix"""
    m = np.array(matrix)
    return points @ m[:3, :3].T + m[:3, 3]


def world_points(o, depsgraph):
    """(N, 3) points of an object's evaluated mesh, in the world"""
    e = o.evaluated_get(depsgraph)
    return transform(_points_of(e), e.matrix_world)


def _extent(points):
    """(lowest corner, highest corner) of some points"""
    return Vector(map(min, zip(*points))), Vector(map(max, zip(*points)))


def parts(o):
    """The meshes a thing is made of: its own, and those of all that hangs on it. What is hidden counts only when all of it is"""
    meshes = [x for x in (o, *o.children_recursive) if x.type == 'MESH']
    return [x for x in meshes if not x.hide_render and x.visible_get()] or meshes


def box_of(o, meshes=None):
    """(lowest corner, highest corner) of the box that holds a thing, in its own axes. meshes: parts(o), when the caller has them; [o]: of
    this object alone"""
    meshes = parts(o) if meshes is None else meshes
    if not meshes or meshes == [o]:
        return _extent([Vector(p) for p in o.bound_box])
    back = inverse(o.matrix_world)
    return _extent([back @ x.matrix_world @ Vector(p) for x in meshes for p in x.bound_box])


def world_box(o, meshes=None):
    """(lowest corner, highest corner) of the box in the world that holds the boxes of a thing's parts"""
    meshes = parts(o) if meshes is None else meshes
    return _extent([x.matrix_world @ Vector(p) for x in meshes or [o] for p in x.bound_box])


def footprint(o, u=0.5, v=0.5, meshes=None):
    """A point of the lowest side of a thing's box, in the world: u and v (0..1) of the way along that side. Which side is lowest is seen
    from how the thing lies now; its own axes may point anywhere"""
    lo, hi = box_of(o, meshes)
    m = o.matrix_world
    up = max(range(3), key=lambda i: abs(m.col[i].to_3d().normalized().z) if m.col[i].to_3d().length else 0)
    p, along = Vector(), [i for i in range(3) if i != up]
    p[up] = lo[up] if m.col[up].z >= 0 else hi[up]
    for i, share in zip(along, (u, v)):
        p[i] = lo[i] + (hi[i] - lo[i]) * share
    return m @ p


def _box_floor(e):
    """The lowest corner height of an evaluated object's box in the world: never above its lowest point"""
    m = e.matrix_world
    return min((m @ Vector(p)).z for p in e.bound_box)


def lowest_z(o, depsgraph):
    """Height of the lowest point of an object's evaluated mesh; inf when it has none"""
    e = o.evaluated_get(depsgraph)
    co = _points_of(e, np.float32)
    if not len(co):
        return math.inf
    row = np.array(e.matrix_world[2])
    return float((co @ row[:3] + row[3]).min())


def lowest_of(meshes, depsgraph):
    """The lowest height of some meshes, inf when none has a point. Meshes whose box lies above the best so far are not read"""
    order = sorted(((_box_floor(o.evaluated_get(depsgraph)), n, o) for n, o in enumerate(meshes)), key=lambda x: x[:2])
    best = math.inf
    for floor, _, o in order:
        if floor > best:
            break
        best = min(best, lowest_z(o, depsgraph))
    return best


def lowest_point(meshes, depsgraph):
    """The lowest point (a Vector) of some meshes, None when there is none. When several are as low, the first mesh's counts"""
    best = None
    for o in meshes:
        e = o.evaluated_get(depsgraph)
        if best is not None and _box_floor(e) >= best.z:
            continue  # its box lies above the best so far: no point of it can be lower
        co = _points_of(e, np.float32)
        if not len(co):
            continue
        p = transform(co, e.matrix_world)
        q = p[p[:, 2].argmin()]
        if best is None or q[2] < best.z:
            best = Vector(map(float, q))
    return best


def bottom(o, depsgraph=None, meshes=None):
    """Height of the lowest point of a thing. Its meshes are measured on their points, so a tilted thing stands on its lowest corner,
    not on the corner of its box; what has no mesh on its box"""
    meshes = parts(o) if meshes is None else meshes
    if meshes:
        import bpy

        z = lowest_of(meshes, depsgraph or bpy.context.evaluated_depsgraph_get())
        if not math.isinf(z):
            return z
    lo, hi = box_of(o, meshes)
    return min((o.matrix_world @ Vector((x, y, z))).z for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z))


def two_bone(a, b, reach):
    """A limb of two bones a and b long that reaches reach: (how far it really reaches, how far along that line the middle joint is,
    how far the middle joint is off that line). The reach is kept between folded and straight"""
    d = min(max(reach, abs(a - b) + 0.001), (a + b) * 0.999)
    x = (a * a - b * b + d * d) / (2 * d)
    return d, x, math.sqrt(max(0, a * a - x * x))


def frame(along, forward):
    """Rotation whose y runs along a direction and whose z points as near to forward as it can. A direction of no length, or a forward
    along it, still gives a rotation"""
    y = Vector(along)
    y = y.normalized() if y.length > 1e-9 else Vector((0, 1, 0))
    z = Vector(forward) - y * Vector(forward).dot(y)
    if z.length < 1e-6:
        z = y.orthogonal()
    z.normalize()
    return Matrix((y.cross(z), y, z)).transposed()
