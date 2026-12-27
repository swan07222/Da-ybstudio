"""Posing people on the standard rig over several frames: turning the whole person, pinned feet, walking.

The rest of posing is asked for here too: saved poses (pose_keys), a pose by itself (pose_body), ready poses (pose_ready), dragging a handle
(pose_drag), the floor under a person (ground). Nothing here is drawn or asked; ui/ and picture/ do that."""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from . import frames as F
from .geometry import inverse, lowest_point, world_points
from .ground import FLAT as FLAT, body_meshes as body_meshes, gap as gap, lift as lift, sit as sit
from .ground import surface as surface, surface_bounds as surface_bounds, surface_hit as surface_hit
from .pose_body import (
    FRONT,
    UP,
    Body,
    about,
    apply as apply,
    capture as capture,
    handle_value,
    limb_length,
    mirrored as mirrored,
)
from .pose_body import rest_point, sticks as sticks, tilt
from .pose_drag import Drag as Drag
from .pose_keys import BENDS as BENDS, ENDS as ENDS, PLACED as PLACED, _all_at as _all_at, _at, _curve, _rest as _rest
from .pose_keys import channels as channels, clear as clear, commit as commit, hold as hold, is_standard as is_standard
from .pose_keys import keep_poses as keep_poses, pose_frames as pose_frames, poses_at as poses_at, put as put
from .pose_keys import remove_pose as remove_pose, shift_pose as shift_pose, short_way as short_way
from .pose_keys import values as values, write as write
from .pose_ready import READY as READY, ready as ready, ready_picture as ready_picture
from .fcurves import by_index, key_times, map_key, set_way
from .preview import Stuck
from .rig_names import BONES as BONES, CHAINS as CHAINS, LIMBS as LIMBS, limb_of_side

_points, _low = world_points, lowest_point  # the names the drawing and the tools ask for

LANDS = 0.4  # metres: after a walk, a step this close to the surface under it is put on it


def _turn(axis, angle):
    """A turn about an axis. (Quaternion(axis, angle) takes another sign at half a round: seen from the poses before it, a turn back)"""
    return Quaternion((math.cos(angle / 2), *(axis * math.sin(angle / 2))))


def turn_person(rig, angle, first=None, ease=6):
    """Turn the whole person about the upright line through their hips of now, by angle (radians, to the left seen from above). The whole
    shot (first None), or from first on to the end of the camera shot, coming smoothly over the ease frames before it. Only the body control
    (master) changes, so the pose itself stays as it is, and nothing else in the room (the camera) is touched. Returns the frames that changed"""
    scene = bpy.context.scene
    up = (inverse(rig.matrix_world.to_3x3()) @ UP).normalized()
    pivot = rig.pose.bones['pelvis'].head.copy()
    rest = _rest(rig, 'master')
    own = rest.to_quaternion()
    found, now = _curve(rig), values(rig)
    # the whole shot: turned where it is saved and nowhere else, so that the way from one pose to the next is the same way turned
    on = {
        path: {round(x) for c in (found['master', path] or {}).values() for x in key_times(c)}
        or {min(pose_frames(rig), default=scene.frame_current)}
        for path in ('location', 'rotation_quaternion')
    }
    last = scene.frame_end
    if first is not None:
        # every frame of the turn, from the last one that keeps the place it has: between two keys the place goes straight and the turn
        # goes round, so the hips would leave their spot
        low, last = F.bounds(first)
        frames = {*range(max(low, first - ease - 1), first + 1), *(f for f in pose_frames(rig) if first <= f <= last)}
        if last < scene.frame_end:  # after the cut they stand as they did
            frames |= {last, last + 1}
        on = dict.fromkeys(on, frames)
    table = {}
    for path, frames in on.items():
        for f in frames:
            w = 1.0 if first is None or f >= first else max(0.0, 1 - (first - f) / (ease + 1))
            w = _soft(w) if f <= last else 0.0
            v = _at(found, ('master', path), f, now, exact=True)
            table.setdefault(f, {})['master', path] = (
                rest.inverted() @ about(pivot, up, angle * w) @ rest @ v
                if path == 'location'
                else own.inverted() @ _turn(up, angle * w) @ own @ v
            )
    write(rig, table)
    if first is None:
        return list(range(scene.frame_start, scene.frame_end + 1))
    return list(range(max(low, first - ease), last + 1))


def pin(rig, ik, first, last, ease=4):
    """Keep a foot or hand on one spot from first to last; a foot moves up and down as before. Around it the limb comes and goes in a few frames.
    Returns the frames that change"""
    scene = bpy.context.scene
    # the coming and going stays in the camera shot and clear of protected poses: it is there for comfort, and must not refuse the pin
    a, b = max(F.bounds(first)[0], first - ease), min(F.bounds(last)[1], last + ease)
    a = max([a, *(f + 1 for f in F.protected() if f < first)])
    b = min([b, *(f - 1 for f in F.protected() if f > last)])
    place, master = {}, {}
    for f in range(a, b + 1):
        scene.frame_set(f)
        place[f] = rig.matrix_world @ rig.pose.bones[ik].matrix.translation
        master[f] = rig.pose.bones['master'].matrix.copy()
    middle = [place[f] for f in range(first, last + 1)]
    spot = Vector([sorted(p[i] for p in middle)[len(middle) // 2] for i in (0, 1, 2)])
    table = {}
    for f in range(a, b + 1):
        w = 1 if first <= f <= last else (f - a) / max(1, first - a) if f < first else (b - f) / max(1, b - last)
        w = _soft(w)
        p = Vector(
            (
                place[f].x + (spot.x - place[f].x) * w,
                place[f].y + (spot.y - place[f].y) * w,
                place[f].z if ik.startswith('foot') else place[f].z + (spot.z - place[f].z) * w,
            )
        )
        table[f] = {(ik, 'location'): handle_value(rig, ik, master[f], p)}
    write(rig, table, 'LINEAR')
    return a, b


WALK_START = 8  # frames at most in which a person leaves the pose they stood in
WALK_ARMS = 12  # and in which their arms and head do
WALK_OVER = (12, 24)  # frames in which they go over into what comes after the walk: at least, at most


def _soft(w):
    return w * w * (3 - 2 * w)


def between(rig, a, b, w):
    """The pose w of the way from pose a to pose b (values of all channels). The hips go straight from the one place to the other: the
    body control may be metres away from them and turned another way in the two poses, and would swing the person round in an arc"""
    out = {}
    for key in a:
        p, q = a[key], b[key]
        out[key] = p.lerp(q, w) if key[1] == 'location' else p.slerp(q if p.dot(q) >= 0 else -q, w)
    rest = _rest(rig, 'master')
    home = rest.inverted() @ _rest(rig, 'pelvis')

    def hips(v):
        """Seen from the rest place of the body control, before its own location"""
        return v['master', 'rotation_quaternion'] @ (home @ v['pelvis', 'location'])

    at = (a['master', 'location'] + hips(a)).lerp(b['master', 'location'] + hips(b), w)
    out['master', 'location'] = at - hips(out)
    return out


def _carried(rig, first, last):
    """The whole rig is moved by something else between these frames (its root has keys, or it follows a thing): steps worked out in the
    rig's own space would slide, and end somewhere else"""
    scene, places = bpy.context.scene, []
    for f in {first, (first + last) // 2, *range(first, last + 1, 4), last}:
        scene.frame_set(f)
        places.append(rig.matrix_world.copy())
    return any(abs(a - b) > 1e-3 for m in places for r, q in zip(m, places[0]) for a, b in zip(r, q))


def walk(rig, first, last, to, skip=()):
    """Walk from where the person is on first to a point on the floor on last: whole steps, the standing foot does not slide. What comes
    later goes on from the new place, up to the next cut: in another camera shot they stay as they are"""
    scene = bpy.context.scene
    if _carried(rig, first, last):
        raise Stuck('walk_carried')
    scene.frame_set(first)
    start = capture(rig)['at']
    floor = rig.pose.bones['master'].matrix.translation.z
    goal = inverse(rig.matrix_world) @ to
    goal.z = 0
    way = goal - start
    if way.length < 0.2 or last - first < 4:
        return False
    scene.frame_set(last)
    move = goal - capture(rig)['at']
    later = [f for f in pose_frames(rig) if f > last]
    standing, end = _all_at(rig, first), F.bounds(last)[1]
    cut = end < scene.frame_end
    # what was there after the walk, to go over into it on every frame of a stretch (never across a cut)
    over = min(max(WALK_OVER[0], min(later) - last), WALK_OVER[1], end - last) if later else 0
    after = poses_at(rig, range(last + 1, last + over + 1))
    # saved as they are: the poses just outside of what changes, and the first and the last one that goes along with the person
    outside = {f for f in (first - 1, end + 1) if scene.frame_start <= f <= scene.frame_end}
    keep_poses(rig, outside | ({last + over} if over else set()) | ({end} if over and cut else set()))
    by = _rest(rig, 'master').to_3x3().inverted() @ Vector((move.x, move.y, 0))
    for held in after.values():
        held['master', 'location'] = held['master', 'location'] + by
    for i, c in by_index(rig, 'pose.bones["master"].location').items():
        for k in c.keyframe_points:
            if k.co.x > last + 0.4 and not (cut and k.co.x > end + 0.4):
                map_key(k, lambda v: v + by[i])
        c.update()
    steps = _Steps(rig, first, last, start, way, floor)
    table = steps.poses()
    clear(rig, first, last)
    write(rig, table, 'LINEAR')
    _land(rig, table, skip)
    _join(rig, first, last, steps.count, standing, after)
    if cut and not later:  # they stay where they arrived, until the cut
        write(rig, {end: _all_at(rig, last)}, 'LINEAR')
    scene.frame_set(first)
    return True


class _Steps:
    """The poses of a walk on a level floor, from start (in the rig's space) along way"""

    def __init__(self, rig, first, last, start, way, floor):
        self.rig, self.first, self.last, self.start, self.floor = rig, first, last, start, floor
        self.legs, self.arms = CHAINS[1::2], CHAINS[0::2]
        thigh, shin = limb_of_side('L', 'thigh'), limb_of_side('L', 'shin')
        self.leg = limb_length(rig, thigh, shin)
        hips = rest_point(rig, 'pelvis')
        # the hips with straight legs
        self.tall = rest_point(rig, 'foot_ik.L').z + self.leg + hips.z - rest_point(rig, LIMBS[thigh]).z
        self.count = max(1, min(max(1, round(way.length / (self.leg * 0.65))), (last - first) // 2 - 1))
        self.each = way / self.count
        self.turn = Quaternion(UP, math.atan2(way.x, -way.y))
        self.home = {}  # where each foot stands, seen from the point under the hips
        for *_, ik in self.legs:
            foot = rest_point(rig, ik)
            self.home[ik] = self.turn @ Vector((foot.x - hips.x, foot.y - hips.y, foot.z))
        self.table = {}

    def poses(self):
        """{frame: pose}: a pose where each foot comes down, and one halfway through its step"""
        start, each, first, count = self.start, self.each, self.first, self.count
        feet, spots = {ik: start + self.home[ik] for ik in self.home}, [0, 0]
        self._stand(first, start, feet, 0, self._sink(0))
        for n in range(count + 1):  # the last one brings the feet together
            ik = self.legs[n % 2][2]
            f0, f1 = (first + round((self.last - first) * k / (count + 1)) for k in (n, n + 1))
            old = sum(spots) / 2
            spots[n % 2] = min(n + 1, count)
            new = sum(spots) / 2
            target = start + each * spots[n % 2] + self.home[ik]
            if f1 - f0 > 1:
                half = {**feet, ik: (feet[ik] + target) / 2 + Vector((0, 0, self.leg * 0.12))}
                self._stand((f0 + f1) // 2, start + each * (old + new) / 2, half, 0, self._sink(each.length * 0.4))
            feet[ik] = target
            swing = 0 if n == count else 1 if n % 2 else -1
            self._stand(f1, start + each * new, feet, swing, self._sink(each.length * abs(spots[0] - spots[1])))
        return self.table

    def _sink(self, apart):
        """How far the hips go down between two feet"""
        return self.leg * 0.015 + self.leg - math.sqrt(max(0, self.leg * self.leg - apart * apart / 4))

    def _stand(self, frame, at, feet, swing, low):
        """One pose: the hips over at, the feet where they are told, the arms swinging against the legs"""
        rig, turn, floor = self.rig, self.turn, self.floor
        rest, master = _rest(rig, 'master'), rig.pose.bones['master']
        m = Matrix.LocRotScale(at + turn @ rest.translation + Vector((0, 0, floor)), turn @ rest.to_quaternion(), None)
        basis = rest.inverted() @ m
        master.location, master.rotation_quaternion = basis.translation, basis.to_quaternion()
        body = Body(rig)
        body.m['master'] = m
        body.set('pelvis', turn @ tilt(2), at + Vector((0, 0, floor + self.tall - low)))
        body.set('chest', turn @ tilt(4))
        body.set('head', turn)
        for upper, lower, ik in self.legs:
            body.limb(upper, lower, ik, feet[ik] + Vector((0, 0, floor)), turn @ FRONT)
        for upper, lower, ik in self.arms:
            sign = 1 if ik.endswith('L') else -1
            joint, arm = body.home(LIMBS[upper]).translation, limb_length(rig, upper, lower)
            hand = joint + turn @ Vector((sign * 0.06, sign * swing * 0.35, -0.9)) * arm
            body.limb(upper, lower, ik, hand, turn @ FRONT)
        self.table[frame] = values(rig)


def _land(rig, frames, skip):
    """Put the poses of a walk on the real surface, whatever the feet look like"""
    scene, still = bpy.context.scene, {}
    for f in sorted(frames):
        scene.frame_set(f)
        off = gap(scene, rig.parent, skip, still)
        if off is not None and abs(off) < LANDS:
            lift(rig.parent, rig, -off)
            rig.pose.bones['master'].keyframe_insert('location', frame=f, group='master')
    set_way(rig, 'LINEAR', frames, 'pose.bones["master"].location'.__eq__)


def _join(rig, first, last, steps, standing, after):
    """Out of the pose they stood in, and over into what comes after the walk (after: {frame: pose}; the last of them is saved already). The body
    and the legs go over in about the first half step (it may be a turn right round), the arms and the head with more time, as a hand may be
    far off"""
    legs = max(1, min(6, (last - first) // 4), min(WALK_START, (last - first) // (2 * (steps + 1))))
    arms = max(legs, min(WALK_ARMS, (last - first) // 2))
    blend = {first: standing}
    for f, walking in poses_at(rig, range(first + 1, first + arms + 1)).items():
        quick = between(rig, standing, walking, _soft(min(1, (f - first) / legs)))
        slow = between(rig, standing, walking, _soft((f - first) / arms))
        blend[f] = {
            k: (slow if k[0].startswith(('upper_arm', 'forearm', 'hand_ik', 'head')) else quick)[k] for k in quick
        }
    arrived, final = _all_at(rig, last), last + len(after)
    for f, pose in after.items():
        if f < final:
            blend[f] = between(rig, arrived, pose, _soft((f - last) / len(after)))
    short_way(rig, last, final)
    write(rig, blend, 'LINEAR')
