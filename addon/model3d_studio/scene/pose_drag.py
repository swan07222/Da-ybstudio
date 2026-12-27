"""A handle of a person held by the mouse."""

from __future__ import annotations

import math

from bpy_extras.view3d_utils import region_2d_to_location_3d, region_2d_to_origin_3d, region_2d_to_vector_3d
from mathutils import Matrix, Quaternion, Vector
from mathutils.geometry import intersect_line_plane

from .pose_body import UP, Body, about
from .pose_keys import BENDS, ENDS, PLACED, _rest, put, values
from .rig_names import BONES, CHAINS, LIMBS

DRAG_FAR = 15  # metres: the body is not dragged further than this from where it was in one move
BENT = 0.04  # metres: an elbow or knee this far off the straight line or nearer counts as a straight limb
FOLLOW = (
    0.05  # metres: an elbow or knee dragged further from where it can be with the hand or foot kept takes them along
)


class Drag:
    """A handle held by the mouse. mode: move, height, depth, turn. off: the way from its circle to its own spot, when that is outside the
    view; the drag is as if it were held there"""

    def __init__(self, rig, bone, mode, region, view, xy, off=None):
        self.rig, self.bone, self.mode, self.region, self.view = rig, bone, mode, region, view
        self.xy = Vector(xy) + (Vector((0, 0)) if off is None else off)
        self.before = values(rig)
        pb = rig.pose.bones[bone]
        self.start = {b: rig.pose.bones[b].matrix.copy() for b in BONES}
        hips = rig.pose.bones['pelvis'].head
        # the chest leans (or turns) the whole upper body about the hips: the torso is one box, and turning only its top half tore it
        self.turned = 'pelvis' if bone == 'chest' else bone
        self.pivot = rig.matrix_world @ (hips if bone == 'chest' else pb.head)
        self.point = self.pivot if bone in PLACED or bone in BENDS else rig.matrix_world @ ((pb.head + pb.tail) / 2)
        if bone == 'master':  # its handle is under the hips (the bone itself may lie anywhere on the floor)
            self.point = rig.matrix_world @ Vector((hips.x, hips.y, pb.head.z))
        self.mouse, self.steady = Vector(xy), self.xy.copy()
        self.held = self._under(self.xy)

    def _under(self, xy):
        """The place under the mouse, on the plane the handle moves on"""
        if self.bone == 'master' and self.mode == 'move':
            eye, way = (
                region_2d_to_origin_3d(self.region, self.view, xy),
                region_2d_to_vector_3d(self.region, self.view, xy),
            )
            p = intersect_line_plane(eye, eye + way, self.point, UP)
            if p is not None and (p - eye).dot(way) > 0 and (p - self.point).length < DRAG_FAR:
                return p
            return getattr(self, 'last', self.point)
        return region_2d_to_location_3d(self.region, self.view, xy, self.point)

    def _depth(self, xy):
        """Up on the screen is away from the eye, down is nearer"""
        eye = self.view.view_matrix.inverted()
        distance = (xy.y - self.xy.y) * max(0.01, (self.point - eye.translation).length) / max(1, self.region.height)
        return -eye.col[2].xyz.normalized() * distance

    def move(self, xy, fine=False):
        rig, pb = self.rig, self.rig.pose.bones[self.bone]
        # with Shift the handle goes on from where it is, five times slower: pressing it in the middle of a drag makes no jump
        self.steady += (Vector(xy) - self.mouse) * (0.2 if fine else 1)
        self.mouse = Vector(xy)
        xy = self.steady
        put(rig, self.before)
        to_rig = rig.matrix_world.inverted()
        if self.mode == 'turn':
            angle = (xy.x - self.xy.x) * 0.012
            if self.bone in ENDS or self.bone in BENDS:
                return self._swivel(angle)
            if self.bone == 'master':
                # the whole person turns where they stand: about the upright line through the hips, not about the far end of the master bone
                up = (to_rig.to_3x3() @ UP).normalized()
                pb.matrix = about(self.start['pelvis'].translation, up, angle) @ self.start['master']
                return
            axis = (
                Vector((0, 0, 1)) if self.bone == 'pelvis' else (self.start[self.turned].to_3x3().col[1]).normalized()
            )
            turn = Quaternion(axis, angle)
        elif self.bone in BENDS:
            by = self._depth(xy) if self.mode == 'depth' else self._under(xy) - self.held
            return self._bend(to_rig @ (self.point + by))
        elif self.bone in PLACED:
            self.last = now = self._under(xy)
            by = now - self.held
            if self.mode == 'height':
                by = Vector((0, 0, by.z))
            if self.mode == 'depth':
                by = self._depth(xy)
            m = self.start[self.bone].copy()
            m.translation += to_rig.to_3x3() @ by
            pb.matrix = m
            return
        else:
            by = self._depth(xy) if self.mode == 'depth' else self._under(xy) - self.held
            a, b = self.point - self.pivot, by + self.point - self.pivot
            turn = a.rotation_difference(b) if b.length > 0.02 else Quaternion()
            turn = (to_rig.to_quaternion() @ turn) @ to_rig.to_quaternion().inverted()
        pb = rig.pose.bones[self.turned]
        m = self.start[self.turned]
        loc = pb.location.copy()
        pb.matrix = Matrix.LocRotScale(m.translation, turn @ m.to_quaternion(), None)
        if self.turned != 'pelvis':
            pb.location = loc

    def _swivel(self, angle):
        """Turn an elbow or a knee about the line from the shoulder or hip to the hand or foot"""
        upper, lower, _ = next(c for c in CHAINS if self.bone in (c[2], LIMBS[c[1]]))
        u, lower_bone = LIMBS[upper], LIMBS[lower]
        a, tip = (
            self.start[u].translation,
            self.start[lower_bone] @ Vector((0, self.rig.data.bones[lower_bone].length, 0)),
        )
        if (tip - a).length < 1e-4:
            return
        turn = Quaternion((tip - a).normalized(), angle)
        body = Body(self.rig)
        body.m.update(self.start)
        for b in (u, lower_bone):
            body.set(b, turn @ (self.start[b] @ _rest(self.rig, b).inverted()).to_quaternion())

    def _bend(self, want):
        """The elbow or knee towards a point (in the rig's space); the shoulder or hip stays. With the hand or foot kept (a plain drag), the
        limb turns about the line from the shoulder or hip to the hand or foot, as far as its two fixed lengths let the joint come
        nearest the point. When that leaves the joint more than FOLLOW from the point (a straight limb, or a place the joint cannot reach
        with the hand or foot where it is), and with Alt+drag (mode height), the upper block points at the point and the lower block and
        the hand or foot come along; once so, it stays so for the rest of the drag, so the limb does not jump back and forth"""
        upper, lower, ik = next(c for c in CHAINS if self.bone == LIMBS[c[1]])
        u, lower_bone = LIMBS[upper], LIMBS[lower]
        a, joint = self.start[u].translation, self.start[lower_bone].translation
        tip = self.start[lower_bone] @ Vector((0, self.rig.data.bones[lower_bone].length, 0))
        axis = (tip - a).normalized() if (tip - a).length > 1e-4 else Vector()
        was = (joint - a) - axis * (joint - a).dot(axis)
        if self.mode != 'height' and not getattr(self, 'free', False) and was.length > BENT:
            now = (want - a) - axis * (want - a).dot(axis)
            angle = math.atan2(was.cross(now).dot(axis), was.dot(now)) if now.length > 1e-4 else 0.0
            if (a + Quaternion(axis, angle) @ (joint - a) - want).length <= FOLLOW:
                return self._swivel(angle)
        self.free = True
        if (want - a).length < 1e-4 or (joint - a).length < 1e-4:
            return
        whole = about(a, *((joint - a).rotation_difference(want - a).to_axis_angle()))
        body = Body(self.rig)
        body.m.update(self.start)
        for b in (u, lower_bone):
            body.set(b, ((whole @ self.start[b]).to_quaternion() @ _rest(self.rig, b).to_quaternion().inverted()))
        body.set(ik, None, whole @ self.start[ik].translation)

    def cancel(self):
        put(self.rig, self.before)
