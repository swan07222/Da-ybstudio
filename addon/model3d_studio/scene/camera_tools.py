"""The camera: its keys, a change made by hand on one frame or many, and the camera matched with lines."""

from __future__ import annotations

import math

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector
import numpy as np

from . import frames as F
from .fcurves import by_index, curves, drop_keys, key_frames, map_key, own_action
from .preview import as_before, drop_copy, held_copy


def new_camera(view=None):
    """A camera where the view is looking from"""
    data = bpy.data.cameras.new('相机')
    o = bpy.data.objects.new('相机', data)
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = (
        view if view is not None else Matrix.Translation((0, -5, 1.6)) @ Matrix.Rotation(math.radians(88), 4, 'X')
    )
    bpy.context.view_layer.update()
    return o


def is_moving(camera):
    return bool(curves(camera) or curves(camera.data))


def free_camera(camera):
    """Take the camera off a parent or constraint, its movement kept"""
    if not camera.parent and not camera.constraints:
        return
    scene = bpy.context.scene
    was = scene.frame_current
    here = min(max(was, scene.frame_start), scene.frame_end)  # the playhead may stand outside the shot
    where = {}
    for f in range(scene.frame_start, max(scene.frame_start, scene.frame_end) + 1):
        scene.frame_set(f)
        where[f] = camera.matrix_world.copy()
    here = here if here in where else scene.frame_start
    # everything is sampled before anything is taken away
    camera.parent = None
    while camera.constraints:
        camera.constraints.remove(camera.constraints[0])
    if camera.animation_data:
        camera.animation_data.action = None
    still = all(
        (m.translation - where[here].translation).length < 1e-4
        and m.to_quaternion().rotation_difference(where[here].to_quaternion()).angle < 1e-4
        for m in where.values()
    )
    camera.matrix_world = where[here]
    if not still:
        _camera_keys(camera, where, {})
    scene.frame_set(was)


def _turn_path(camera):
    return {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
        camera.rotation_mode, 'rotation_euler'
    )


def _turn_near(camera, m, near):
    """The rotation of a matrix the way this camera keeps it, written as near as can be to the numbers `near`: one direction can be
    written in several ways, and going from one to another between two keys would spin the camera"""
    mode = camera.rotation_mode
    if mode == 'QUATERNION':
        q = m.to_quaternion()
        return tuple(-q if q.dot(Quaternion(near)) < 0 else q)
    if mode == 'AXIS_ANGLE':
        axis, angle = m.to_quaternion().to_axis_angle()
        if axis.dot(Vector(near[1:])) < 0:
            axis, angle = -axis, -angle
        return (angle + round((near[0] - angle) / math.tau) * math.tau, *axis)
    return tuple(m.to_euler(mode, Euler(near, mode)))


def _now(owner, path, frame=None):
    """The numbers of a property, from its curves on a frame where it has them"""
    held = [float(x) for x in getattr(owner, path)]
    for i, c in by_index(owner, path).items() if frame is not None else ():
        held[i] = c.evaluate(frame)
    return held


def _way_at(owner, path, frame):
    """How a property moves from one key to the next at a frame"""
    before = [k for c in by_index(owner, path).values() for k in c.keyframe_points if k.co.x <= frame + 1e-3]
    return max(before, key=lambda k: k.co.x).interpolation if before else 'LINEAR'


def _key(owner, path, frame, value, way):
    """Save one key; a key that is there already keeps the way it moves on"""
    had = {
        (c.data_path, c.array_index)
        for c in curves(owner)
        for k in c.keyframe_points
        if c.data_path == path and abs(k.co.x - frame) < 1e-3
    }
    setattr(owner, path, value)
    owner.keyframe_insert(path, frame=frame)
    for c in curves(owner):
        if c.data_path == path and (path, c.array_index) not in had:
            for k in c.keyframe_points:
                if abs(k.co.x - frame) < 1e-3:
                    k.interpolation = way


def _camera_keys(camera, places, lenses):
    """Save the camera at {frame: world matrix} and {frame: focal length}. New keys move on as the piece of the curve they are put in
    (evenly where there is none); keys that are there keep the way they have"""
    own_action(camera)
    own_action(camera.data)
    if camera.rotation_mode in ('QUATERNION', 'AXIS_ANGLE') and not any(
        'rotation' in c.data_path for c in curves(camera)
    ):
        camera.rotation_mode = 'XYZ'
    turn, last = _turn_path(camera), None
    # asked before the first key is written
    ways = {(path, f): _way_at(camera, path, f) for path in ('location', turn) for f in places} | {
        ('lens', f): _way_at(camera.data, 'lens', f) for f in lenses
    }
    for f in sorted(places):
        m = places[f]
        _key(camera, 'location', f, m.translation, ways['location', f])
        last = _turn_near(camera, m, last or _now(camera, turn, f))
        _key(camera, turn, f, last, ways[turn, f])
    for f in sorted(lenses):
        _key(camera.data, 'lens', f, lenses[f], ways['lens', f])
    for o in (camera, camera.data):
        for c in curves(o):
            c.update()


def clear_camera_keys(camera):
    """Take the saved places, turns and focal lengths of the camera away (its other keys stay)"""
    for o, paths in (
        (camera, ('location', 'rotation_euler', 'rotation_quaternion', 'rotation_axis_angle')),
        (camera.data, ('lens',)),
    ):
        for c in curves(o):
            if c.data_path in paths:
                drop_keys(c, lambda x: True)
                c.update()


def camera_frames(camera):
    return key_frames(camera, camera.data)


def angles_of(m):
    """(turn, tilt, lean) in radians of a camera's matrix: about the upright, up or down, and to the side"""
    m = m.to_3x3().normalized()
    look, right = -m.col[2], m.col[0]
    turn = math.atan2(-look.x, look.y)
    level = Vector((math.cos(turn), math.sin(turn), 0))
    return (
        turn,
        math.asin(max(-1, min(1, look.z))),
        math.atan2(right.dot(level.cross(look)), right.dot(level)),
    )


def from_angles(at, turn, tilt, lean):
    return (
        Matrix.Translation(at)
        @ Matrix.Rotation(turn, 4, 'Z')
        @ Matrix.Rotation(math.pi / 2 + tilt, 4, 'X')
        @ Matrix.Rotation(lean, 4, 'Z')
    )


NEAR = 12  # frames on each side that follow a change, less and less, with "This frame and nearby"
DENSE = 3  # frames: a camera with a key at least this often on average jumps when only one of them is moved


def camera_span(camera):
    """The span a correction of this camera begins with: with a key on (nearly) every frame, one frame alone would be a jump"""
    frames = camera_frames(camera) if camera and is_moving(camera) else []
    return 'near' if len(frames) > 4 and (frames[-1] - frames[0]) / (len(frames) - 1) <= DENSE else 'here'


def span_weights(frame, reach=NEAR):
    """{frame: 1..0} around a frame: how much each follows, 0 on the last ones. Never across a cut or out of the shot"""
    scene = bpy.context.scene
    lo, hi = F.bounds(frame)
    out = {
        f: (math.cos(math.pi * abs(f - frame) / (reach + 1)) + 1) / 2
        for f in range(max(lo, frame - reach), min(hi, frame + reach) + 1)
    }
    for f in (min(out, default=frame) - 1, max(out, default=frame) + 1):
        if scene.frame_start <= f <= scene.frame_end:
            out[f] = 0.0
    return {**out, frame: 1.0}


def _moved(before, now, each):
    """The change from one matrix to another, to be made on other frames: a function (matrix, how much 0..1) -> matrix.
    each: a camera corrected by hand turns where it stands, and its place moves by the same metres. Otherwise the whole path moves as
    one piece, as when the camera is matched with the room"""
    if each:
        step = now.translation - before.translation
        turns = [math.remainder(b - a, math.tau) for a, b in zip(angles_of(before), angles_of(now))]

        def change(m, w):
            turn, tilt, lean = (a + d * w for a, d in zip(angles_of(m), turns))
            return from_angles(m.translation + step * w, turn, max(-math.pi / 2, min(math.pi / 2, tilt)), lean)

        return change
    step = now @ before.inverted()

    def change(m, w):
        to = step @ m
        return (
            to
            if w == 1
            else Matrix.LocRotScale(
                m.translation.lerp(to.translation, w), m.to_quaternion().slerp(to.to_quaternion(), w), None
            )
        )

    return change


def _all_axes(owner, path):
    """A property with keys on some of its axes only gets them on all: a turned path changes every axis"""
    held = by_index(owner, path)
    if held and len(held) < len(getattr(owner, path)):
        for f in sorted({k.co.x for c in held.values() for k in c.keyframe_points}):
            _key(owner, path, f, _now(owner, path, f), _way_at(owner, path, f))


def _whole_path(camera, change, frame, now, lens, zoom):
    """The same change on every key; between them the camera moves on as it did"""
    scene = bpy.context.scene
    turn = _turn_path(camera)
    for path in ('location', turn):
        _all_axes(camera, path)
    place, way = by_index(camera, 'location'), by_index(camera, turn)
    old, new = {}, {}
    for x in {k.co.x for c in (*place.values(), *way.values()) for k in c.keyframe_points}:
        scene.frame_set(math.floor(x), subframe=x - math.floor(x))
        old[x] = _now(camera, 'location', x), _now(camera, turn, x)
        m = change(camera.matrix_world.copy(), 1)
        new[x] = tuple(m.translation), _turn_near(camera, m, old[x][1])
    for n, held in enumerate((place, way)):
        for i, c in held.items():
            for k in c.keyframe_points:
                by = new[k.co.x][n][i] - old[k.co.x][n][i]
                map_key(k, lambda v: v + by)
            c.update()
    if not place:
        camera.location = now.translation
    if not way:
        setattr(camera, turn, _turn_near(camera, now, _now(camera, turn)))
    zooms = by_index(camera.data, 'lens')
    for c in zooms.values():
        for k in c.keyframe_points:
            map_key(k, lambda v: v * zoom)
        c.update()
    if not zooms:
        camera.data.lens = lens


def _hold_shape(owner, path, frame):
    """The keys on either side of a frame keep their handles, so that a key put between them does not bend what lies beyond"""
    for c in by_index(owner, path).values():
        keys = c.keyframe_points
        for k in (
            max((k for k in keys if k.co.x < frame - 1e-3), key=lambda k: k.co.x, default=None),
            min((k for k in keys if k.co.x > frame + 1e-3), key=lambda k: k.co.x, default=None),
        ):
            if k is not None:
                k.handle_left_type = k.handle_right_type = 'FREE'


def move_camera(camera, before, lens_before, frame, span='here', now=None, lens=None, each=False):
    """The camera was moved by hand, on a frame, from before to where it is now (or to `now` and `lens`, when the playhead has gone on
    since). A still camera just stays there. A moving one is corrected on this frame only ('here', or False), on this frame and less and
    less on those near it ('near'), or in the whole shot ('whole', or True). each: see _moved. The playhead stays"""
    span = {True: 'whole', False: 'here'}.get(span, span)
    now = (camera.matrix_world if now is None else now).copy()
    lens = camera.data.lens if lens is None else lens
    if not is_moving(camera):
        camera.matrix_world, camera.data.lens = now, lens
        return
    scene = bpy.context.scene
    here, sub = scene.frame_current, scene.frame_subframe
    own_action(camera)
    own_action(camera.data)
    if camera.rotation_mode in ('QUATERNION', 'AXIS_ANGLE') and not by_index(camera, _turn_path(camera)):
        camera.rotation_mode = 'XYZ'
    camera.matrix_world, camera.data.lens = (
        before,
        lens_before,
    )  # what has no keys is the same on every frame: as it was before
    change, zoom = _moved(before, now, each), lens / lens_before
    if span == 'whole':
        _whole_path(camera, change, frame, now, lens, zoom)
        scene.frame_set(here, subframe=sub)
        return
    if span == 'near':
        weights = span_weights(frame)
    else:
        keyed = camera_frames(camera)
        around = [
            max((f for f in keyed if f < frame), default=frame - 1),
            min((f for f in keyed if f > frame), default=frame + 1),
        ]
        weights = {f: 0.0 for f in around if scene.frame_start <= f <= scene.frame_end} | {frame: 1.0}
    _correct(camera, before, now, change, zoom, lens, frame, weights, span == 'near')
    scene.frame_set(here, subframe=sub)


def _correct(camera, before, now, change, zoom, lens, frame, weights, near):
    """Key the change on some frames ({frame: how much of it}). near: the frames around it follow less and less; else it is made on the
    frame alone, and the others in weights only hold what has no keys yet"""
    scene, turn = bpy.context.scene, _turn_path(camera)
    moved = {
        'location': (now.translation - before.translation).length > 1e-6,
        turn: now.to_quaternion().rotation_difference(before.to_quaternion()).angle > 1e-6,
        'lens': abs(zoom - 1) > 1e-6,
    }
    todo = [
        (o, path)
        for o, path in ((camera, 'location'), (camera, turn), (camera.data, 'lens'))
        if by_index(o, path) or moved[path]
    ]
    seen = {}
    for f in sorted(weights):
        scene.frame_set(f)
        seen[f] = camera.matrix_world.copy(), camera.data.lens

    def wanted(path, f, last):
        m, zoomed = seen[f]
        w = weights[f]
        if path == 'lens':
            return lens if f == frame else zoomed * zoom**w
        to = now if f == frame else change(m, w) if w else m
        return to.translation if path == 'location' else _turn_near(camera, to, last or _now(camera, turn, f))

    was = [held_copy(o) for o in (camera, camera.data)]
    try:
        for o, path in todo:
            new = not by_index(o, path)
            # a key on the frame alone where the property has keys; where it has none, the frames around it are told to stay
            frames = sorted(weights) if near or new else [frame]
            ways = {f: 'LINEAR' if new else _way_at(o, path, f) for f in frames}
            if not near:
                _hold_shape(o, path, frame)
            last = None
            for f in frames:
                value = wanted(path, f, last)
                last = value if path == turn else None
                _key(o, path, f, value, 'LINEAR' if near and f != frames[-1] else ways[f])
            for c in by_index(o, path).values():
                c.update()
        if near:
            inside = {f for f, w in weights.items() if w}
            for o, held in zip((camera, camera.data), was):
                as_before(o, held, inside)
    finally:
        for held in was:
            drop_copy(held)


def _fit(data, aspect):
    """The side of the picture the sensor is fitted to"""
    return data.sensor_fit if data.sensor_fit != 'AUTO' else 'HORIZONTAL' if aspect <= 1 else 'VERTICAL'


def rays(scene, camera):
    """(focal length in picture widths, height of the picture in widths)"""
    r = scene.render
    aspect = r.resolution_y * r.pixel_aspect_y / (r.resolution_x * r.pixel_aspect_x)
    d = camera.data
    f = (
        d.lens / d.sensor_width
        if _fit(d, aspect) == 'HORIZONTAL'
        else d.lens / (d.sensor_height if d.sensor_fit == 'VERTICAL' else d.sensor_width) * aspect
    )
    return f, aspect


def optical_center(camera, aspect):
    """Principal point in normalized picture coordinates, including Blender lens shift."""
    data = camera.data
    factor = aspect if _fit(data, aspect) == 'VERTICAL' else 1
    return 0.5 - data.shift_x * factor, 0.5 - data.shift_y * factor / aspect


def to_picture(scene, camera, p):
    """Place in the picture, 0 to 1 from the lower left corner, or None behind the camera"""
    f, aspect = rays(scene, camera)
    q = camera.matrix_world.normalized().inverted() @ p
    if q.z > -0.05:
        return None
    cx, cy = optical_center(camera, aspect)
    if camera.data.type == 'ORTHO':
        from bpy_extras.object_utils import world_to_camera_view

        return world_to_camera_view(scene, camera, p).xy
    return Vector((cx + f * q.x / -q.z, cy + f * q.y / -q.z / aspect))


def start_lines(scene, camera, around, floor):
    """First places of the lines: two along the room and two across it, on the floor, as the camera of now sees them"""
    turn = round(camera.matrix_world.to_euler('XYZ').z / (math.pi / 2)) * math.pi / 2
    side, deep = Matrix.Rotation(turn, 3, 'Z') @ Vector((1, 0, 0)), Matrix.Rotation(turn, 3, 'Z') @ Vector((0, 1, 0))
    c = Vector((around.x, around.y, floor))
    want = [
        (c - side * 0.8 - deep * 0.6, c - side * 0.8 + deep * 1.5),
        (c + side * 0.8 - deep * 0.6, c + side * 0.8 + deep * 1.5),
        (c - side * 0.9 - deep * 0.5, c + side * 0.9 - deep * 0.5),
        (c - side * 1.2 + deep * 1.4, c + side * 1.2 + deep * 1.4),
    ]
    rest = [
        ((0.3, 0.15), (0.42, 0.45)),
        ((0.7, 0.15), (0.58, 0.45)),
        ((0.2, 0.2), (0.8, 0.2)),
        ((0.3, 0.42), (0.7, 0.42)),
    ]
    out = []
    for pair, spare in zip(want, rest):
        seen = [to_picture(scene, camera, p) for p in pair]
        ok = all(p and -0.05 < p.x < 1.05 and -0.05 < p.y < 1.05 for p in seen) and (seen[0] - seen[1]).length > 0.05
        out.append([Vector((min(0.97, max(0.03, p[0])), min(0.97, max(0.03, p[1])))) for p in (seen if ok else spare)])
    return out


DOTS_OFF = 0.02  # picture widths: the feet and the head must come this close to their dots
LENS = (8, 300)  # mm: the focal lengths a match may give (as for the landmarks)


def _unit(v):
    return v / np.linalg.norm(v)


def _vanishing(lines, flat):
    """Where each of the two pairs of lines meets in the picture, as a homogeneous point. flat: a picture point from the picture's middle"""

    def cross(a, b):
        return np.cross(np.r_[flat(a), 1], np.r_[flat(b), 1])

    return [np.cross(_unit(cross(*one)), _unit(cross(*two))) for one, two in (lines[:2], lines[2:])]


def _directions(vanish, f):
    """(focal length, the directions the two pairs of lines run in, as the camera sees them), or the key of a text that says what is
    wrong. f: the focal length of now, kept when one pair is seen straight on"""
    far = [
        abs(v[2]) < 1e-9 or np.linalg.norm(v[:2] / v[2]) > 25 for v in vanish
    ]  # parallel in the picture: seen straight on
    if all(far):
        return 'lines_flat'
    if not any(far):
        a, b = (v[:2] / v[2] for v in vanish)
        square = -float(a @ b)
        if square <= 0.04 or square > 400:
            return 'lines_wrong'
        f = math.sqrt(square)
    ways = [None if parallel else _unit(np.array([*(v[:2] / v[2]), -f])) for v, parallel in zip(vanish, far)]
    if any(far):
        known = 0 if ways[1] is None else 1
        d = ways[known]
        if abs(d[2]) < 1e-3:
            return 'lines_wrong'
        # no tilt to the side: the camera's own right is level
        ways[1 - known] = np.cross(_unit(np.array([0, -d[2], d[1]])), d)
    return f, ways


def _nearest_turn(deep, side, old):
    """The camera's turn that lets one direction run along the room and the other across it, nearest to the turn of now"""
    up = np.cross(side, deep)
    if up[1] < 0:
        up = -up
    up = _unit(up)
    deep = _unit(deep - up * (deep @ up))
    best = None
    for y in (deep, -deep, np.cross(up, deep), -np.cross(up, deep)):
        # the world's axes as the camera sees them
        to_world = np.array([np.cross(y, up), y, up])
        near = np.trace(to_world @ old.T)
        if best is None or near > best[0]:
            best = (near, to_world)
    return best[1]


def _place(turn, f, dots):
    """Where a camera turned this way stands when each world point lies on the ray of its dot. dots: [(place on the flat picture, world
    point)]. None when there is no such place"""
    rows, want = [], []
    for q, p in dots:
        d = _unit(turn @ np.array([q[0], q[1], -f]))
        away = np.eye(3) - np.outer(d, d)
        rows.append(away)
        want.append(away @ p)
    place, _, rank, _ = np.linalg.lstsq(np.vstack(rows), np.concatenate(want), rcond=None)
    seen = [turn.T @ (p - place) for _, p in dots]
    if rank < 3 or not all(q[2] < -0.3 for q in seen):
        return None
    if any(np.linalg.norm(q[:2] * f / -q[2] - spot) > DOTS_OFF for q, (spot, _) in zip(seen, dots)):
        return None  # seen from the place found, the two are not where the dots are
    return place


def match(scene, camera, lines, feet, head, feet_at, head_at):
    """Place the camera so that the lines run along and across the room and a person's feet and head are where the dots are.
    lines: two pairs of two picture points. Returns True, or the key of a text that says what is wrong"""
    if any(math.dist(a, b) < 0.025 for a, b in lines) or math.dist(feet, head) < 0.025:
        return 'lines_short'
    f, aspect = rays(scene, camera)
    cx, cy = optical_center(camera, aspect)

    def flat(p):
        return np.array([p[0] - cx, (p[1] - cy) * aspect])

    found = _directions(_vanishing(lines, flat), f)
    if isinstance(found, str):
        return found
    f, (deep, side) = found
    turn = _nearest_turn(deep, side, np.array(camera.matrix_world.to_3x3().normalized()))
    if np.linalg.det(turn) < 0:
        return 'lines_wrong'
    place = _place(turn, f, [(flat(feet), np.array(feet_at)), (flat(head), np.array(head_at))])
    if place is None:
        return 'dots_wrong'
    d = camera.data
    lens = (
        f * d.sensor_width
        if _fit(d, aspect) == 'HORIZONTAL'
        else f / aspect * (d.sensor_height if d.sensor_fit == 'VERTICAL' else d.sensor_width)
    )
    if not LENS[0] <= lens <= LENS[1]:
        return 'lines_wrong'
    d.type, d.lens = 'PERSP', lens
    camera.matrix_world = Matrix.LocRotScale(Vector(place), Matrix(turn.tolist()).to_quaternion(), None)
    bpy.context.view_layer.update()
    return True
