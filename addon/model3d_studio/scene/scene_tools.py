"""The room: simple closed things in metres that stand on what is under them. The camera's tools (camera_tools) are asked for here too.

Everything is made from plain boxes and prisms, because the client's packer can rebuild those. Linked files, instances, physics and
scripted drivers cannot be rebuilt: outside() finds what came in through the Advanced view."""

from __future__ import annotations

import importlib
import math
import sys

import bpy
from mathutils import Matrix, Vector
import numpy as np

from .camera_tools import _all_axes as _all_axes, _camera_keys as _camera_keys, _hold_shape as _hold_shape
from .camera_tools import angles_of as angles_of, camera_frames as camera_frames, camera_span as camera_span
from .camera_tools import clear_camera_keys as clear_camera_keys, free_camera as free_camera, from_angles as from_angles
from .camera_tools import is_moving as is_moving, match as match, move_camera as move_camera, new_camera as new_camera
from .camera_tools import optical_center as optical_center, rays as rays, span_weights as span_weights
from .camera_tools import start_lines as start_lines, to_picture as to_picture
from .fcurves import curves
from .geometry import bottom as bottom, box_of, parts as parts

KIND, SIZE = 'm3ds_kind', 'm3ds_size'
MIN, GRID = 0.05, 0.05  # metres
SIZES = {
    'floor': (4, 4, 0.1),
    'ground': (30, 30, 0.1),
    'wall': (3, 0.1, 2.6),
    'box': (0.6, 0.6, 0.6),
    'stairs': (1, 1.5, 0.9),
    'ramp': (1.2, 2, 0.5),
    'table': (1.4, 0.8, 0.74),
    'chair': (0.45, 0.5, 0.9),
    'sofa': (1.9, 0.85, 0.8),
    'bed': (1.6, 2.05, 0.95),
    'counter': (2, 0.6, 0.9),
    'car': (1.8, 4.4, 1.45),
    'tree': (2.2, 2.2, 4),
}
NAMES = {
    'floor': '地面',
    'ground': '室外地面',
    'wall': '墙',
    'box': '方块',
    'stairs': '楼梯',
    'ramp': '坡道',
    'table': '桌子',
    'chair': '椅子',
    'sofa': '沙发',
    'bed': '床',
    'counter': '柜台',
    'car': '汽车',
    'tree': '树',
}
FLAT = ('floor', 'ground')  # these lie with their top at the height clicked


# ---------- Things ----------


class _Solid:
    def __init__(self):
        self.verts, self.faces = [], []

    def prism(self, outline, axis, a, b):
        """An outline (pairs of numbers) drawn out along an axis from a to b: always closed"""
        n, first = len(outline), len(self.verts)
        for at in (a, b):
            for p, q in outline:
                self.verts.append({'x': (at, p, q), 'y': (p, at, q), 'z': (p, q, at)}[axis])
        # seen from the far end the outline must run the same way round for every axis
        area = sum(p0 * q1 - p1 * q0 for (p0, q0), (p1, q1) in zip(outline, outline[1:] + outline[:1]))
        out = (area > 0) == (axis != 'y')
        turn = (lambda f: f) if out else (lambda f: f[::-1])
        self.faces.append(turn([first + i for i in range(n)][::-1]))
        self.faces.append(turn([first + n + i for i in range(n)]))
        for i in range(n):
            j = (i + 1) % n
            self.faces.append(turn([first + i, first + j, first + n + j, first + n + i]))

    def box(self, x0, x1, y0, y1, z0, z1):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 'z', z0, z1)

    def legs(self, x, y, wide, high):
        """Four of them, in the corners of a thing 2x by 2y"""
        for a in (-x, x - wide):
            for b in (-y, y - wide):
                self.box(a, a + wide, b, b + wide, 0, high)


def _stairs(s, w, d, h, x, y):
    n = max(2, round(h / 0.17))
    line = [(y, 0)]
    for i in range(n):
        line += [(-y + d * i / n, h * i / n), (-y + d * i / n, h * (i + 1) / n)]
    line.append((y, h))
    s.prism([p for i, p in enumerate(line) if p != line[i - 1]], 'x', -x, x)


def _ramp(s, w, d, h, x, y):
    s.prism([(-y, 0), (y, 0), (y, h)], 'x', -x, x)


def _table(s, w, d, h, x, y):
    top = min(0.05, h / 3)
    s.box(-x, x, -y, y, h - top, h)
    s.legs(x, y, min(0.06, w / 4, d / 4), h - top)


def _chair(s, w, d, h, x, y):
    seat = h * 0.5
    s.box(-x, x, -y, y, seat - 0.05, seat)
    s.box(-x, x, y - 0.05, y, seat, h)
    s.legs(x, y, min(0.05, w / 4), seat - 0.05)


def _sofa(s, w, d, h, x, y):
    seat, arm = h * 0.53, min(0.18, w / 5)
    s.box(-x + arm, x - arm, -y, y - 0.22, 0, seat)
    s.box(-x + arm, x - arm, y - 0.22, y, 0, h)
    for a in (-x, x - arm):
        s.box(a, a + arm, -y, y, 0, h * 0.75)


def _bed(s, w, d, h, x, y):
    s.box(-x, x, -y, y - 0.06, 0, h * 0.5)
    s.box(-x, x, y - 0.06, y, 0, h)
    s.box(-x * 0.75, x * 0.75, y - 0.45, y - 0.1, h * 0.5, h * 0.5 + 0.1)


def _counter(s, w, d, h, x, y):
    s.box(-x + 0.03, x - 0.03, -y + 0.05, y - 0.02, 0, h - 0.04)
    s.box(-x, x, -y, y, h - 0.04, h)


def _car(s, w, d, h, x, y):
    side = [(-1, 0.2), (1, 0.2), (1, 0.58), (0.62, 0.62), (0.3, 1), (-0.55, 1), (-0.88, 0.62), (-1, 0.6)]
    s.prism([(y * p, h * q) for p, q in side], 'x', -x, x)
    r = h * 0.22
    for at in (-y * 0.62, y * 0.62):
        wheel = [(at + p, r + q) for p, q in _ring(r, 12)]
        for a, b in ((-x - 0.001, -x + 0.2), (x - 0.2, x + 0.001)):
            s.prism(wheel, 'x', a, b)


def _tree(s, w, d, h, x, y):
    s.prism(_ring(min(w, d) * 0.07, 8), 'z', 0, h * 0.4)
    for r, low, high in ((0.5, h * 0.4, h * 0.75), (0.32, h * 0.75, h)):
        s.prism([(p * w, q * d) for p, q in _ring(r, 8)], 'z', low, high)


def _block(s, w, d, h, x, y):
    s.box(-x, x, -y, y, 0, h)


def _ring(r, n):
    """The n corners of a circle"""
    return [(r * math.cos(i * math.tau / n), r * math.sin(i * math.tau / n)) for i in range(n)]


_SHAPES = {
    'stairs': _stairs,
    'ramp': _ramp,
    'table': _table,
    'chair': _chair,
    'sofa': _sofa,
    'bed': _bed,
    'counter': _counter,
    'car': _car,
    'tree': _tree,
}


def _shape(kind, w, d, h):
    """The solid of a thing: its middle on 0, 0, standing on 0. The kinds without a shape of their own are one block"""
    s = _Solid()
    _SHAPES.get(kind, _block)(s, w, d, h, w / 2, d / 2)
    return s


def wall_mesh(w, t, h, holes=()):
    """One closed wall with openings (left, right, bottom, top), measured from its middle and the floor"""
    s = _Solid()
    xs = sorted({-w / 2, w / 2, *(v for hole in holes for v in hole[:2])})
    zs = sorted({0, h, *(v for hole in holes for v in hole[2:])})

    def open_(i, k):
        return (
            i < 0
            or k < 0
            or i >= len(xs) - 1
            or k >= len(zs) - 1
            or any(a <= xs[i] and xs[i + 1] <= b and c <= zs[k] and zs[k + 1] <= e for a, b, c, e in holes)
        )

    at = {}

    def v(i, side, k):
        if (i, side, k) not in at:
            at[i, side, k] = len(s.verts)
            s.verts.append((xs[i], t / 2 if side else -t / 2, zs[k]))
        return at[i, side, k]

    for i in range(len(xs) - 1):
        for k in range(len(zs) - 1):
            if open_(i, k):
                continue
            s.faces.append([v(i, 0, k), v(i + 1, 0, k), v(i + 1, 0, k + 1), v(i, 0, k + 1)])
            s.faces.append([v(i, 1, k), v(i, 1, k + 1), v(i + 1, 1, k + 1), v(i + 1, 1, k)])
            if open_(i - 1, k):
                s.faces.append([v(i, 0, k), v(i, 0, k + 1), v(i, 1, k + 1), v(i, 1, k)])
            if open_(i + 1, k):
                s.faces.append([v(i + 1, 0, k), v(i + 1, 1, k), v(i + 1, 1, k + 1), v(i + 1, 0, k + 1)])
            if open_(i, k - 1):
                s.faces.append([v(i, 0, k), v(i, 1, k), v(i + 1, 1, k), v(i + 1, 0, k)])
            if open_(i, k + 1):
                s.faces.append([v(i, 0, k + 1), v(i + 1, 0, k + 1), v(i + 1, 1, k + 1), v(i, 1, k + 1)])
    return s


def _grey():
    m = bpy.data.materials.get('道具灰')
    if m is None:
        m = bpy.data.materials.new('道具灰')
        m.diffuse_color = (0.45, 0.47, 0.49, 1)
        node = m.node_tree and next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if node:
            node.inputs['Base Color'].default_value = (0.45, 0.47, 0.49, 1)
    return m


def _add(name, solid, at, turn=0):
    k = 1
    while f'{name}_{k}' in bpy.data.objects:
        k += 1
    mesh = bpy.data.meshes.new(f'{name}_{k}')
    mesh.from_pydata(solid.verts, [], solid.faces)
    mesh.materials.append(_grey())
    o = bpy.data.objects.new(f'{name}_{k}', mesh)
    o.location, o.rotation_euler = at, (0, 0, turn)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    return o


def make(kind, size=None, at=(0, 0, 0), turn=0):
    size = tuple(max(MIN, v) for v in size or SIZES[kind])
    o = _add(NAMES[kind], _shape(kind, *size), at, turn)
    o[KIND], o[SIZE] = kind, size
    return o


def remove(o):
    mesh = o.data
    bpy.data.objects.remove(o)
    if isinstance(mesh, bpy.types.Mesh) and not mesh.users:
        bpy.data.meshes.remove(mesh)


def people_names():
    """The objects of all people, which are never a floor or a thing"""
    from .. import model

    return {
        x.name
        for p in model.now.people
        for o in [bpy.data.objects.get(p.object)]
        if o
        for x in (o, *o.children_recursive)
    }


def _up(o):
    """An object, and what it hangs on up to the outermost"""
    while o is not None:
        yield o
        o = o.parent


def holders():
    """The names of the cameras, and of everything a person or a camera hangs on. None of it is a thing of the room: many files have all
    their objects under one, and that one takes the people and the camera along"""
    from .. import model

    people = [o for p in model.now.people if (o := bpy.data.objects.get(p.object))]
    cameras = [o for o in bpy.context.scene.objects if o.type == 'CAMERA']
    return {x.name for o in (*cameras, *(p.parent for p in people)) for x in _up(o)}


def thing_of(o, held=None):
    """The whole thing an object is a part of: the outermost it hangs on, but nothing that a person or a camera hangs on too"""
    held = holders() if held is None else held
    while o.parent is not None and o.parent.library is None and o.parent.name not in held:
        o = o.parent
    return o


def is_still(*objects):
    """None of them moves in the shot, by itself or with something it hangs on"""
    return not any(
        curves(x) or x.constraints or any(m.type == 'ARMATURE' for m in x.modifiers)
        for x in {x for o in objects for x in _up(o)}
    )


def _loose(o, people, held):
    """Neither a part of a person or of another thing, nor what a person or a camera hangs on. It may hang on what holds the whole scene, when
    that stands still"""
    people = people_names() if people is None else people
    held = holders() if held is None else held
    free = o.parent is None or o.parent.name in held and is_still(o.parent)
    return free and o.library is None and o.name not in people and o.name not in held


def movable(o, people=None, held=None):
    """A thing of the room that may be moved, turned, copied and put down by hand: one mesh, or an object with meshes on it. people:
    people_names(), held: holders(), when the caller already has them (it is asked for many objects in a row, also while drawing)"""
    made = o.type == 'MESH' or o.type == 'EMPTY' and any(x.type == 'MESH' for x in o.children_recursive)
    return made and not curves(o) and _loose(o, people, held)


def things(people=None):
    """{thing: its meshes, as parts()} of all that movable() allows, found in one go"""
    people, held, found = people_names() if people is None else people, holders(), {}
    for o in bpy.context.scene.objects:
        if o.type == 'MESH' and o.name not in people:
            found.setdefault(thing_of(o, held), []).append(o)
    return {
        o: [x for x in meshes if not x.hide_render and x.visible_get()] or meshes
        for o, meshes in found.items()
        if not curves(o) and _loose(o, people, held)
    }


def draggable(o, people=None, held=None):
    """What the X, Y and Z arrows may move: anything of the room that is not part of a person, also the camera, a light, and things that
    move by themselves (then their whole path moves). Every wall, door and piece of furniture of the starter file is one. people, held: as
    for movable"""
    if o is None or o.type not in ('MESH', 'CAMERA', 'LIGHT', 'EMPTY', 'CURVE'):
        return False
    if not o.visible_get() or o.name.startswith('WGT'):  # a rig's hidden handle shapes are not things
        return False
    return o.parent is None and o.library is None if o.type == 'CAMERA' else _loose(o, people, held)


def own_way(o, way):
    """A way in the room as a change of an object's location: another one when it hangs on something turned or scaled"""
    if o.parent is None:
        return way.copy()
    if o.parent_type == 'OBJECT':
        space = o.parent.matrix_world @ o.matrix_parent_inverse
    else:
        space = o.matrix_world @ o.matrix_basis.inverted_safe()
    return space.to_3x3().inverted_safe() @ way


def slide(o, way):
    """Move an object by a way in the room"""
    o.location += own_way(o, way)


def size_of(o, meshes=None):
    lo, hi = box_of(o, meshes)
    return [(hi[i] - lo[i]) * o.matrix_world.col[i].to_3d().length for i in range(3)]


def stretch(o, axis, side, metres):
    """Give a thing of one mesh another size along one of its axes; the opposite face stays"""
    metres = max(MIN, metres)
    lo, hi = box_of(o, [o])
    long = o.matrix_world.col[axis].to_3d().length
    old = hi[axis] - lo[axis]
    if o.get(KIND):
        size = list(o[SIZE])
        size[axis] = metres / long
        mesh = o.data
        s = _shape(o[KIND], *size)
        new = bpy.data.meshes.new(mesh.name)
        new.from_pydata(s.verts, [], s.faces)
        for m in mesh.materials:
            new.materials.append(m)
        o.data, name = new, mesh.name
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
            new.name = name
        o[SIZE] = size
        if axis < 2:
            slide(o, o.matrix_world.to_3x3().col[axis] * (size[axis] - old) / 2 * side)
    elif old > 1e-6:
        if o.data.users > 1:
            o.data = o.data.copy()
        by, hold = metres / long / old, lo[axis] if side > 0 else hi[axis]
        co = np.empty(len(o.data.vertices) * 3, np.float32)
        o.data.vertices.foreach_get('co', co)
        co[axis::3] = hold + (co[axis::3] - hold) * by
        o.data.vertices.foreach_set('co', co)
        o.data.update()
    bpy.context.view_layer.update()


def turn_upright(o, angle):
    """Turn a thing about the world's upright line through the middle of its box, whatever way its rotation is kept (Euler, quaternion,
    axis). Its own zero point can lie metres away from it"""
    m = o.matrix_world.copy()
    lo, hi = box_of(o)
    at = Matrix.Translation(m @ ((lo + hi) / 2))
    turned = at @ Matrix.Rotation(angle, 4, 'Z') @ at.inverted() @ m
    if o.rotation_mode == 'XYZ' and o.parent is None:
        o.rotation_euler.z += angle
        o.location.xy += (turned.translation - m.translation).xy
    else:
        o.matrix_world = turned


def under_ray(scene, depsgraph, eye, way, skip):
    """(place, object) of the first level surface a ray meets, people and skip left out"""
    start = eye.copy()
    for _ in range(80):
        hit, p, normal, _, o, _ = scene.ray_cast(depsgraph, start, way)
        if not hit:
            return None, None
        if o.name not in skip and o.visible_get():
            return (p, o) if normal.z > 0.7 else (None, o)
        start = p + way * 0.0005
    return None, None


# ---------- A whole room ----------


def make_room(scene, width, depth, height, door, window, points, floor=0.0):
    """Floor and walls around the people's way (points), turned towards the camera. A wall the camera looks through is left out.
    Returns the new objects"""
    camera = scene.camera
    turn = camera.matrix_world.to_euler('XYZ').z if camera else 0
    to_room = Matrix.Rotation(-turn, 3, 'Z')
    flat = [to_room @ p for p in points] or [Vector()]
    middle = Vector(
        (
            (min(p.x for p in flat) + max(p.x for p in flat)) / 2,
            (min(p.y for p in flat) + max(p.y for p in flat)) / 2,
            0,
        )
    )
    back = to_room.inverted()

    def place(x, y, z=0):
        return back @ (middle + Vector((x, y, 0))) + Vector((0, 0, floor + z))

    made = [make('floor', (width, depth, 0.1), place(0, 0, -0.1), turn)]
    eye = to_room @ camera.matrix_world.translation - middle if camera else Vector((0, -1e3, 0))
    holes = []
    if door:
        holes.append((-width / 2 + 0.4, -width / 2 + 1.3, 0, min(2.05, height - 0.2)))
    if window and width > 3:
        holes.append((width / 2 - 1.7, width / 2 - 0.5, min(0.9, height / 3), min(2.0, height - 0.2)))
    t = 0.1
    sides = [
        (0, depth / 2 + t / 2, width + 2 * t, 0, holes, eye.y < depth / 2),
        (-width / 2 - t / 2, 0, depth, math.pi / 2, (), eye.x > -width / 2),
        (width / 2 + t / 2, 0, depth, -math.pi / 2, (), eye.x < width / 2),
    ]
    for x, y, long, more, gaps, wanted in sides:
        if wanted:
            o = _add(
                NAMES['wall'],
                wall_mesh(long, t, height, gaps) if gaps else _shape('wall', long, t, height),
                place(x, y),
                turn + more,
            )
            if not gaps:
                o[KIND], o[SIZE] = 'wall', (long, t, height)
            made.append(o)
    return made


# ---------- What the packer cannot rebuild ----------


def outside(bundle):
    """The exporter's own list of what it cannot carry; an empty list is good"""
    folder = str(bundle.skills / 'white-model-reference-pack/scripts')
    if folder not in sys.path:
        sys.path.append(folder)
    return list(importlib.import_module('codec_bundle').runtime_codec().audit())
