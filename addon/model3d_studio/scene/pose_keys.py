"""What a pose is saved as: the channels of the standard rig, their values now and on any frame, and saving, moving and removing poses.

Every change is saved as a whole pose of that person on the frame it was made on, so that a later change elsewhere cannot alter it."""

from __future__ import annotations

from bisect import bisect_right
from itertools import pairwise
import math
import operator

import bpy
from mathutils import Euler, Quaternion

from . import frames as F
from .fcurves import by_index, curves, drop_curves, drop_keys, key_frames, key_times, map_key, own_action, set_way
from .preview import thin
from .rig_names import BONES, CHAINS, LIMBS

ENDS = tuple(ik for *_, ik in CHAINS)
PLACED = ('master', 'pelvis', *ENDS)  # these have a place of their own
TURNED = ('master', 'pelvis', 'chest', 'head', *LIMBS.values())
CHANNELS = [(b, 'location') for b in PLACED] + [(b, 'rotation_quaternion') for b in TURNED]
REACH = {'one': 0, 'near': 6, 'far': 15, 'all': 1e9}  # frames before and after that follow a change, less and less


def is_standard(rig):
    return bool(rig) and rig.type == 'ARMATURE' and all(b in rig.pose.bones for b in BONES)


# ---------- Values and keys ----------

SHIFTED = (
    'head',
    'upper_arm.L',
    'upper_arm.R',
)  # a rebuilt person may move these on their parent too: a head about its middle, a shrug
BENDS = tuple(
    LIMBS[lower] for _, lower, _ in CHAINS
)  # the forearms and shins: their handle is the elbow or knee, where the two blocks of a limb meet


def channels(rig, mine=None):
    """What a pose of this person is made of. A head or a shoulder that also has a place of its own (older people) keeps it.
    mine: curves(rig), when the caller has them"""
    own = {c.data_path for c in (curves(rig) if mine is None else mine)}
    return CHANNELS + [(b, 'location') for b in SHIFTED if f'pose.bones["{b}"].location' in own]


def _rest(rig, bone):
    return rig.data.bones[bone].matrix_local


def values(rig):
    return {(b, p): getattr(rig.pose.bones[b], p).copy() for b, p in channels(rig)}


def put(rig, held):
    for (b, p), v in held.items():
        setattr(rig.pose.bones[b], p, v)


def _curve(rig):
    """{(bone, path): [curve of x, y, z or of w, x, y, z]}"""
    out, mine = {}, curves(rig)
    for c in mine:
        out.setdefault(c.data_path, {})[c.array_index] = c
    return {(b, p): out.get(f'pose.bones["{b}"].{p}') for b, p in channels(rig, mine)}


def _at(found, key, frame, now, exact=False):
    """The saved value of a channel on a frame; what it is now when nothing is saved. exact: as the curves have it, where a turn is shorter than 1
    between two keys"""
    mine = found.get(key)
    if not mine:
        return now[key].copy()
    v = now[key].copy()
    for i, c in mine.items():
        v[i] = c.evaluate(frame)
    if key[1] == 'rotation_quaternion' and not exact:
        v.normalize()
    return v


def pose_frames(rig):
    return key_frames(rig) if rig else []


def by_quaternions(rig):
    """The bones of a pose that turn by Euler angles or about an axis (a rig made by hand, or by another script) turn by quaternions from now
    on, as poses are saved here. The movement stays. True when there were any"""
    todo = [pb for b in TURNED if (pb := rig.pose.bones[b]).rotation_mode != 'QUATERNION']
    for pb in todo:
        own_action(rig)
        mode, name = pb.rotation_mode, f'pose.bones["{pb.name}"].'
        path = 'rotation_axis_angle' if mode == 'AXIS_ANGLE' else 'rotation_euler'
        still, found = tuple(getattr(pb, path)), by_index(rig, name + path)
        keys, turns = {round(x) for c in found.values() for x in key_times(c)}, {}
        for f in range(min(keys), max(keys) + 1) if keys else ():
            v = [found[i].evaluate(f) if i in found else x for i, x in enumerate(still)]
            turn = Quaternion(v[1:], v[0]) if mode == 'AXIS_ANGLE' else Euler(v, mode).to_quaternion()
            turns[f] = -turn if turns and turn.dot(turns[f - 1]) < 0 else turn
        now = pb.matrix_basis.to_quaternion()
        # those of quaternions too: left from a time when the bone turned by them
        drop_curves(rig, {name + path, name + 'rotation_quaternion'})
        pb.rotation_mode = 'QUATERNION'
        if keys:
            keys = keys.union(*(thin({f: q[i] for f, q in turns.items()}, 1e-4) for i in range(4)))
        for f in sorted(keys):
            _save(rig, (pb.name, 'rotation_quaternion'), f, turns[f])
        pb.rotation_quaternion = now
        set_way(rig, 'LINEAR', keys, (name + 'rotation_quaternion').__eq__)
    return bool(todo)


def _style(rig):
    """How this person moves between poses: evenly (rebuilt people) or softly"""
    kinds = [k.interpolation for c in curves(rig)[:12] for k in c.keyframe_points]
    return max(set(kinds), key=kinds.count) if kinds else 'BEZIER'


def _save(rig, key, frame, v):
    bone, path = key
    pb = rig.pose.bones[bone]
    setattr(pb, path, v)
    pb.keyframe_insert(path, frame=frame, group=bone)


def write(rig, table, style=None):
    """Save {frame: {channel: value}}; the rig's present values stay. An empty table saves nothing. style: how a movement that is new here goes
    on from pose to pose. None: these are poses among those that are there, and what they do not change goes on as it did"""
    if not table:
        return
    own_action(rig)
    by_quaternions(rig)
    present = values(rig)
    if style:
        _write_new(rig, table, style)
    else:
        _write_among(rig, table)
    put(rig, present)


def _write_new(rig, table, style):
    """A movement that is new here: every turn goes the short way from the one saved before it"""
    on = {}  # {channel: the frames it is saved on}
    for frame in sorted(table):
        for key in table[frame]:
            on.setdefault(key, []).append(frame)
    held = poses_at(rig, {f for frames in on.values() for f in (frames[0], frames[-1])})
    last = {}
    for frame in sorted(table):
        for key, v in table[frame].items():
            # a turn can be written in two ways, v and -v; going from one to the other would spin the part around
            before = last.get(key, held[frame].get(key, v) if frame in held else v)
            last[key] = -v if key[1] == 'rotation_quaternion' and before.dot(v) < 0 else v
            _save(rig, key, frame, last[key])
    for (bone, path), v in last.items():
        final = on[bone, path][-1]
        if path == 'rotation_quaternion' and held[final].get((bone, path), v).dot(v) < 0:
            _other_way(by_index(rig, f'pose.bones["{bone}"].{path}').values(), final)
    # only the channels saved here: another limb with a key on one of these frames goes on moving as it did
    ways = {f'pose.bones["{bone}"].{path}': set(frames) for (bone, path), frames in on.items()}
    for c in curves(rig):
        if c.data_path in ways:
            for k in (c.keyframe_points[i] for i, x in enumerate(key_times(c)) if round(x) in ways[c.data_path]):
                k.interpolation = style
                # beside a pose that is kept (keep_poses) Blender gives a new key the slope that was there
                if style == 'BEZIER':
                    k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
            c.update()


def _write_among(rig, table):
    """Poses among those that are there. Each goes on to the next as the one before it does, and a value that is on the curves anyway is put
    there exactly, so that nothing changes between the poses but what the new ones say. A turn is written as the caller has it (v and -v are
    the same one): somebody may turn more than half a round from one pose to the next"""
    usual, found, now = _style(rig), _curve(rig), values(rig)
    there, old, ways = {}, {}, []
    for key in {key for pose in table.values() for key in pose}:
        on = {f for f in table if key in table[f]}
        for f in on if found.get(key) else ():
            v = _at(found, key, f, now, exact=True)
            if min(_apart(v, table[f][key]), _apart(_at(found, key, f, now), table[f][key])) < 1e-5:
                there[f, key] = v
        for c in (found.get(key) or {}).values():
            old[c.data_path, c.array_index] = {round(x) for x in key_times(c)}
            ways += [(c, way) for way in _may_bend(c, on, {f for f in on if (f, key) not in there})]
    for frame in sorted(table):
        for key, v in table[frame].items():
            _save(rig, key, frame, there.get((frame, key), v))
    named = {f'pose.bones["{bone}"].{path}' for pose in table.values() for bone, path in pose}
    for c in curves(rig):
        if c.data_path in named:
            _go_on(c, old.get((c.data_path, c.array_index), set()), usual)
    for c, way in ways:
        if any(abs(c.evaluate(f) - v) > 2e-4 for f, v in way.items()):
            for f in sorted(thin(way, 1e-4))[:-1]:
                c.keyframe_points.insert(f, way[f], options={'FAST'}).interpolation = 'LINEAR'
            c.update()


def _apart(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def _may_bend(c, on, moved):
    """Where a curve is to stay as it is, between two poses that nobody moves, and new keys may bend it all the same: {frame: value} each. A key
    put on an even way does not change it, nor one on a soft way as Blender draws it now; one on a way that swings or bounces does, and
    so do the soft handles of old files. A soft way that leads to a pose that moves bends with it"""
    times = key_times(c)
    for a, b in pairwise(sorted({*map(round, times), *on})):
        i = bisect_right(times, a + 0.4) - 1
        if i < 0 or {a, b} & moved:
            continue
        how = c.keyframe_points[i].interpolation
        if how not in ('LINEAR', 'CONSTANT') and (how != 'BEZIER' or c.auto_smoothing == 'NONE' and not moved):
            yield {f: c.evaluate(f) for f in range(a, b + 1)}


def _go_on(c, old, usual):
    """The new keys of a curve go on to the next one as the key before them does, the first ones as the key after them. old: the frames of the keys
    that were there; usual: the way when there were none"""
    points, times = c.keyframe_points, [round(x) for x in key_times(c)]
    for i in (i for i, f in enumerate(times) if f not in old):
        like = i - 1 if i else next((j for j, f in enumerate(times) if f in old), None)
        if like is None:
            points[i].interpolation = usual
            continue
        for name in ('interpolation', 'easing', 'back', 'amplitude', 'period'):
            setattr(points[i], name, getattr(points[like], name))
    c.update()


def _other_way(turn, after):
    """The curves of a quaternion written as -v for v on every key after a frame: the same turn"""
    for c in turn:
        for k in c.keyframe_points:
            if k.co.x > after + 0.4:
                map_key(k, operator.neg)
        c.update()


def keep_poses(rig, frames, keys=None):
    """Save the poses of these frames as they are. A soft movement up to one and on from it then stays as it is drawn now, whatever changes on
    the other side of it. keys: only these channels"""
    keys = set(channels(rig) if keys is None else keys)
    write(rig, {f: {k: v for k, v in pose.items() if k in keys} for f, pose in poses_at(rig, frames).items()})
    for c in (c for key, mine in _curve(rig).items() if key in keys for c in (mine or {}).values()):
        points = c.keyframe_points
        for i, x in enumerate(key_times(c)):
            if round(x) in frames and 'BEZIER' in (points[max(0, i - 1)].interpolation, points[i].interpolation):
                points[i].handle_left_type = points[i].handle_right_type = 'FREE'


def short_way(rig, a, b, keys=None):
    """Every turn from the pose of frame a to the one of frame b goes the short way: v and -v are the same turn, and where the two are
    written differently, all that comes after a is written the other way. keys: only these channels"""
    found, now = _curve(rig), values(rig)
    for key in found if keys is None else keys:
        if key[1] == 'rotation_quaternion' and _at(found, key, a, now).dot(_at(found, key, b, now)) < 0:
            _other_way(found[key].values(), a)


def clear(rig, first, last):
    """Take the saved poses from first to last away"""
    for c in curves(rig):
        drop_keys(c, lambda x: first - 0.4 <= x <= last + 0.4)
        c.update()


def _turned(a, b, w):
    """w of the way from no turn to the turn that leads from a to b"""
    d = b @ a.inverted()
    if d.w < 0:
        d = -d
    return Quaternion().slerp(d, w)


def commit(rig, frame, before, reach='one', first=None, last=None):
    """Save what the person looks like now on this frame. Saved poses near it follow, less and less, as far as reach says.
    before: the values when the change began"""
    if by_quaternions(rig):  # before was read while they turned by angles
        before = {**before, **{k: v for k, v in _all_at(rig, frame).items() if k[1] == 'rotation_quaternion'}}
    now = values(rig)
    poses = pose_frames(rig)
    if not poses:
        write(rig, {frame: now})  # the first pose holds for the whole shot
        return
    far = REACH[reach]
    found = _curve(rig)
    for key, v in now.items():  # v and -v are the same turn: written the way the poses on either side are
        if key[1] == 'rotation_quaternion' and _at(found, key, frame, before).dot(v) < 0:
            now[key] = -v
    moved = [k for k in now if max(abs(x - y) for x, y in zip(now[k], before.get(k, now[k]))) > 1e-6]
    frames = sorted({*poses, *([first, last] if first is not None else [])} - {frame})
    table = {frame: now}
    cuts = F.cuts()
    blocked = {
        f for f in frames if F.conflict(min(f, frame), max(f, frame), known=cuts)
    }  # across a cut or a protected pose
    for key in moved:
        own = {round(x) for c in (found.get(key) or {}).values() for x in key_times(c)}
        for f in frames:
            d = abs(f - frame)
            w = 1 if far > 1e6 else (math.cos(math.pi * d / (far + 1)) + 1) / 2 if d <= far else 0
            if f in blocked:
                w = 0
            if not w and f in own:
                continue
            v = _at(found, key, f, before)
            if w:
                v = v + (now[key] - before[key]) * w if key[1] == 'location' else _turned(before[key], now[key], w) @ v
            table.setdefault(f, {})[key] = v
    write(rig, table)
    put(rig, now)


def remove_pose(rig, frame):
    """False when it is the only one"""
    if len(pose_frames(rig)) < 2:
        return False
    clear(rig, frame, frame)
    return True


def shift_pose(rig, frame, by):
    """Move the pose of this frame in time. False when another pose is in the way"""
    if frame + by in pose_frames(rig) or frame not in pose_frames(rig):
        return False
    held = _all_at(rig, frame)
    clear(rig, frame, frame)
    write(rig, {frame + by: held})
    return True


def poses_at(rig, frames):
    """{frame: {channel: value}}: the saved pose of each frame, read from the curves without going there"""
    found, now = _curve(rig), values(rig)
    return {f: {k: _at(found, k, f, now) for k in now} for f in frames}


def _all_at(rig, frame):
    return poses_at(rig, (frame,))[frame]


def hold(rig, frame, first, last):
    """The pose of this frame, unchanged from first to last. Just outside, everything stays as it was"""
    held = _all_at(rig, frame)  # before the fence: this frame can be outside the range
    _fence(rig, first, last)
    clear(rig, first, last)
    write(rig, {first: held, last: held}, _style(rig))


def _fence(rig, first, last):
    """Save the poses just outside a range, so that a change inside does not reach further"""
    scene = bpy.context.scene
    keep_poses(rig, [f for f in (first - 1, last + 1) if scene.frame_start <= f <= scene.frame_end])
