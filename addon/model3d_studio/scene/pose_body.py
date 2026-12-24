"""A pose by itself: the turns and places of a body apart from where it stands, put on again, and worked out bone by bone without
asking Blender in between."""

from __future__ import annotations

import math

from mathutils import Matrix, Quaternion, Vector

from .geometry import frame, inverse, two_bone
from .pose_keys import ENDS, PLACED, SHIFTED, TURNED, _all_at, _rest
from .rig_names import CHAINS, LIMBS, is_leg

UP, FRONT = Vector((0, 0, 1)), Vector((0, -1, 0))
MIRROR = Matrix.Diagonal((-1, 1, 1))


def about(pivot, axis, angle):
    """A turn by angle about the line through pivot along axis, as a matrix"""
    return Matrix.Translation(pivot) @ Quaternion(axis, angle).to_matrix().to_4x4() @ Matrix.Translation(-pivot)


def rest_point(rig, bone):
    """Where a bone begins when nothing is posed"""
    return _rest(rig, bone).translation


def limb_length(rig, upper, lower):
    """How long a limb is, from its joint on the body to the hand or foot. upper, lower: the names of its two parts"""
    u, lower_bone = LIMBS[upper], LIMBS[lower]
    return (rest_point(rig, lower_bone) - rest_point(rig, u)).length + rig.data.bones[lower_bone].length


def handle_value(rig, ik, master, at):
    """The location a hand or foot handle must hold to be at a point of the world, when the body control stands at master (its matrix)"""
    home = master @ _rest(rig, 'master').inverted() @ _rest(rig, ik)
    return inverse(home) @ (inverse(rig.matrix_world) @ at)


def _heading(turn):
    """The direction a turned body faces, as an angle about the vertical"""
    d = turn @ FRONT
    if Vector((d.x, d.y)).length < 0.3:  # lying: where the head points tells more
        d = -(turn @ UP) if d.z > 0 else turn @ UP
    return math.atan2(d.x, -d.y)


def capture(rig):
    """The pose of now, without the place and the direction it has in the room"""
    turn = {b: (rig.pose.bones[b].matrix @ _rest(rig, b).inverted()).to_quaternion() for b in TURNED if b != 'master'}
    angle = _heading(turn['pelvis'])
    back = Quaternion(UP, -angle)
    hips = rig.pose.bones['pelvis'].head
    at = Vector((hips.x, hips.y, 0))
    return {
        'turn': {b: back @ q for b, q in turn.items()},
        'place': {b: back @ (rig.pose.bones[b].head - at) for b in PLACED if b != 'master'},
        'angle': angle,
        'at': at,
    }


def mirrored(pose):
    def other(b):
        return b[:-1] + {'L': 'R', 'R': 'L'}[b[-1]] if b.endswith(('.L', '.R')) else b

    def flip(q):
        return (MIRROR @ q.to_matrix() @ MIRROR).to_quaternion()

    return {
        **pose,
        'turn': {other(b): flip(q) for b, q in pose['turn'].items()},
        'place': {other(b): Vector((-p.x, p.y, p.z)) for b, p in pose['place'].items()},
    }


class Body:
    """Works the rig's bones out from the hips to the limbs, without asking Blender in between"""

    def __init__(self, rig):
        self.rig, self.m = rig, {'master': rig.pose.bones['master'].matrix.copy()}

    def home(self, bone):
        """Where a bone is when only its parent moved"""
        parent = self.rig.data.bones[bone].parent.name
        return self.m[parent] @ _rest(self.rig, parent).inverted() @ _rest(self.rig, bone)

    def set(self, bone, turn=None, at=None):
        home = self.home(bone)
        pb = self.rig.pose.bones[bone]
        rot = turn @ _rest(self.rig, bone).to_quaternion() if turn is not None else home.to_quaternion()
        place = at if at is not None else home @ (pb.location if bone in SHIFTED else Vector())
        self.m[bone] = Matrix.LocRotScale(place, rot, None)
        basis = home.inverted() @ self.m[bone]
        if bone in PLACED:
            pb.location = basis.translation
        if bone in TURNED:
            pb.rotation_quaternion = basis.to_quaternion()

    def limb(self, upper, lower, end, at, forward):
        """Bend a limb so that its end is at a point; forward: the front of the limb, so the side it does not fold to"""
        u, lower_bone = LIMBS[upper], LIMBS[lower]
        start = self.home(u) @ (self.rig.pose.bones[u].location if u in SHIFTED else Vector())  # a shrugged shoulder
        a = (rest_point(self.rig, lower_bone) - rest_point(self.rig, u)).length
        b = self.rig.data.bones[lower_bone].length
        way = at - start
        d, x, h = two_bone(a, b, way.length)
        way = way.normalized() if way.length > 1e-6 else -UP
        side = forward - way * forward.dot(way)
        side = side.normalized() if side.length > 1e-4 else way.orthogonal().normalized()
        knee = start + way * x + side * (h * (1 if is_leg(upper) else -1))
        tip = start + way * d
        for bone, p, q in ((u, start, knee), (lower_bone, knee, tip)):
            rest = _rest(self.rig, bone).to_3x3().col[1]
            self.set(bone, (frame(q - p, side) @ frame(rest, FRONT).transposed()).to_quaternion())
        self.set(end, None, at)


def apply(rig, pose, angle=None, at=None):
    """Put a captured pose on, at the place and in the direction the person has now unless told otherwise"""
    if angle is None:
        now = capture(rig)
        angle, at = now['angle'], now['at']
    turn = Quaternion(UP, angle)
    body = Body(rig)
    body.set('pelvis', turn @ pose['turn']['pelvis'], at + turn @ pose['place']['pelvis'])
    for b in ('chest', 'head', *LIMBS.values()):
        body.set(b, turn @ pose['turn'][b])
    for b in ENDS:
        body.set(b, None, at + turn @ pose['place'][b])


def tilt(deg, axis='X'):
    return Quaternion({'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}[axis], math.radians(deg))


# ---------- The poses before and after, as thin figures ----------


def sticks(rig, frame):
    """Lines of the body on another frame, worked out from the saved values, without moving the scene: [(world point, world point)]"""
    v = _all_at(rig, frame)
    m = {}

    def bone(name):
        parent = rig.data.bones[name].parent
        home = m[parent.name] @ _rest(rig, parent.name).inverted() @ _rest(rig, name) if parent else _rest(rig, name)
        m[name] = home @ Matrix.LocRotScale(
            v.get((name, 'location'), Vector()), v.get((name, 'rotation_quaternion'), Quaternion()), None
        )
        return m[name]

    for name in ('master', 'pelvis', 'chest', 'head', *ENDS):
        bone(name)

    def tip(name):
        return m[name] @ Vector((0, rig.data.bones[name].length, 0))

    lines = [
        (m['pelvis'].translation, tip('pelvis')),
        (m['chest'].translation, tip('chest')),
        (m['head'].translation, tip('head')),
    ]
    for upper, lower, ik in CHAINS:
        u, lower_bone = LIMBS[upper], LIMBS[lower]
        a, led = bone(u).translation, bone(lower_bone).translation
        end = m[ik].translation
        long = [(led - a).length, rig.data.bones[lower_bone].length]
        way = end - a
        d, x, h = two_bone(long[0], long[1], way.length)
        way = way.normalized() if way.length > 1e-6 else -UP
        side = (led - a) - way * (led - a).dot(way)
        side = side.normalized() if side.length > 1e-5 else Vector()
        knee = a + way * x + side * h
        lines += [(a, knee), (knee, a + way * d)]
    lines += [(lines[3][0], lines[7][0]), (lines[5][0], lines[9][0])] if len(lines) >= 11 else []
    return [(rig.matrix_world @ p, rig.matrix_world @ q) for p, q in lines]
