"""What carries a person: the surface under a point, how far the feet or the seat are above it, and putting the person on it."""

from __future__ import annotations

import bpy
from mathutils import Vector
import numpy as np

from .geometry import inverse, lowest_point, transform
from .pose_keys import _rest, is_standard

FLAT = 0.5  # a surface carries when the up part of its normal is more than this (60 degrees from level): the checker's SUPPORT_MIN_NZ
SEAT = 0.25  # metres: hips this close above a surface sit on it
SLAB = 0.5  # metres: something solid that ends this close above a point is a slab the point is in or under, not a room or a car around it
SUNK = 0.2  # metres: who is less than this deep in a floor belongs on top of it, also when another surface lies nearer, close under it
STANDS = 0.02  # metres: who is this close to a surface stands on it
# metres long and wide: something solid as large as this is a floor, a pavement or a step, not a thing that lies there
FLOOR = 0.8, 0.25


def body_meshes(root):
    return [o for o in root.children_recursive if o.type == 'MESH' and not o.hide_render]


_SEAT_PARTS = ('躯干', '骨盆')


def surface(scene, depsgraph, at, skip, above=0.5):
    """Height of the surface nearest to a point, looking straight down from a little above it. None when there is nothing"""
    return surface_hit(surface_bounds(scene.objects, depsgraph, skip), at, above)[0]


def _stands_still(o):
    return not (o.animation_data or o.parent or len(o.constraints) or len(o.modifiers) or o.data.shape_keys)


def surface_bounds(objects, depsgraph, skip=(), still=None):
    """Evaluate visible supports once per frame. Never retain evaluated objects across frame_set.
    still: a dict the caller keeps over many frames, in which the boxes of things that never move are remembered"""
    for o in objects:
        if o.type != 'MESH' or o.name in skip or o.hide_render or not o.visible_get():
            continue
        e = o.evaluated_get(depsgraph)
        box = still.get(o.name) if still is not None else None
        if box is None:
            corners = transform(np.array([tuple(c) for c in e.bound_box]), e.matrix_world)
            box = corners.min(axis=0) - 1e-4, corners.max(axis=0) + 1e-4
            if still is not None and _stands_still(o):
                still[o.name] = box
        lo, hi = box
        yield e, lo, hi


def _is_floor(lo, hi):
    wide = sorted(np.subtract(hi, lo)[:2])
    return wide[1] > FLOOR[0] and wide[0] > FLOOR[1]


def surface_hit(bounds, at, above=0.5):
    """(height, object) of the surface that carries a point, looked for from `above` it down: the nearest level one that is a top. The underside
    of a slab is level as well (the checker counts it), and for somebody deep in the slab it is the nearer one, but nobody stands on it: it
    counts when there is nothing else. A sheet turned inside out also faces down; it has no top above it, and counts as one"""
    tops, undersides, floors = [], [], []
    for e, lo, hi in bounds:
        if not (lo[0] <= at.x <= hi[0] and lo[1] <= at.y <= hi[1] and lo[2] <= at.z + above):
            continue  # the line straight down from the point misses its box: nothing to meet
        back = e.matrix_world.inverted_safe()
        start, way = back @ (at + Vector((0, 0, above))), back.to_3x3() @ Vector((0, 0, -1))
        top = None  # of the slab the line is in
        for _ in range(40):
            hit, p, normal, _ = e.ray_cast(start, way)
            if not hit:
                break
            z = (e.matrix_world @ p).z
            up = (back.transposed().to_3x3() @ normal).normalized().z
            out = up < 0 and top is not None and top - at.z < SLAB
            if abs(up) > FLAT:
                (undersides if out else tops).append((z, e))
            if out and _is_floor(lo, hi):
                floors.append((top, z, e))
            if z < at.z:
                break
            top = z if up > FLAT else None
            start = p + way * 0.0005
    z, support = min(tops or undersides, key=lambda s: abs(s[0] - at.z), default=(None, None))
    if z is not None and abs(z - at.z) > STANDS:
        # the point, or the surface found for it, may be inside a floor that lies on another one: then on top of that floor, and of the next
        for top, bottom, e in sorted(floors, key=lambda s: s[0]):
            if bottom - STANDS <= max(z, at.z) < top < max(z, at.z) + SUNK:
                z, support = top, e
    return z, support


def gap(scene, root, skip, still=None):
    """How far the person is above what carries them, on the frame of now: negative inside it, None over nothing. Sitting, the seat counts.
    still: see surface_bounds"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = body_meshes(root)
    low = lowest_point(meshes, depsgraph)
    if low is None:
        return None
    bounds = list(surface_bounds(scene.objects, depsgraph, skip, still))  # asked twice: for the feet and for the seat
    under = surface_hit(bounds, low)[0]
    best = low.z - under if under is not None else None
    seat = lowest_point([o for o in meshes if o.name.endswith(_SEAT_PARTS)], depsgraph)
    if seat is not None:
        on = surface_hit(bounds, seat, 0.2)[0]
        if on is not None and seat.z - on < SEAT and (best is None or abs(seat.z - on) < abs(best)):
            best = seat.z - on
    return best


def lift(root, rig, by):
    """Move the whole person up or down, on the frame of now"""
    if is_standard(rig):
        pb = rig.pose.bones['master']
        m = rig.matrix_world.to_3x3() @ _rest(rig, 'master').to_3x3()
        pb.location = pb.location + inverse(m) @ Vector((0, 0, by))
    else:
        m = root.matrix_world.copy()
        m.translation.z += by
        root.matrix_world = m


def sit(scene, root, rig, skip):
    """Let the hips down, or up, onto the surface under them; hands and feet stay"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    seat = lowest_point([o for o in body_meshes(root) if o.name.endswith(_SEAT_PARTS)], depsgraph)
    on = surface(scene, depsgraph, seat, skip, 0.3) if seat is not None else None
    if on is None:
        return False
    pb = rig.pose.bones['pelvis']
    m = pb.matrix.copy()
    m.translation += inverse(rig.matrix_world.to_3x3()) @ Vector((0, 0, on - seat.z))
    pb.matrix = m
    return True


def point(rig, bone):
    return rig.matrix_world @ rig.pose.bones[bone].head


def foot_meshes(meshes, side):
    name = '左' if side == 'L' else '右'
    return [o for o in meshes if o.name.endswith((name + '小腿', name + '脚'))]


def foot_low(rig, side, meshes, deps):
    low = lowest_point(meshes, deps) if meshes else None
    return low if low is not None else point(rig, 'foot_ik.' + side)
