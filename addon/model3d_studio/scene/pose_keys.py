"""What a pose is saved as: the channels of the standard rig, their values now and on any frame, and saving, moving and removing poses.

Every change is saved as a whole pose of that person on the frame it was made on, so that a later change elsewhere cannot alter it."""

from __future__ import annotations

import math
import operator

import bpy
from mathutils import Quaternion

from . import frames as F
from .fcurves import by_index, curves, drop_keys, key_frames, key_times, map_key, own_action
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


def _at(found, key, frame, now):
    """The saved value of a channel on a frame; what it is now when nothing is saved"""
    mine = found.get(key)
    if not mine:
        return now[key].copy()
    v = now[key].copy()
    for i, c in mine.items():
        v[i] = c.evaluate(frame)
    if key[1] == 'rotation_quaternion':
        v.normalize()
    return v


def pose_frames(rig):
    return key_frames(rig) if rig else []


def _style(rig):
    """How this person moves between poses: evenly (rebuilt people) or softly"""
    kinds = [k.interpolation for c in curves(rig)[:12] for k in c.keyframe_points]
    return max(set(kinds), key=kinds.count) if kinds else 'BEZIER'


def write(rig, table, style=None):
    """Save {frame: {channel: value}}; the rig's present values stay. An empty table saves nothing"""
    if not table:
        return
    own_action(rig)
    style = style or _style(rig)
    present = values(rig)
    on = {}  # {channel: the frames it is saved on}
    for frame in sorted(table):
        for key in table[frame]:
            on.setdefault(key, []).append(frame)
    held = poses_at(rig, {f for frames in on.values() for f in (frames[0], frames[-1])})
    last = {}
    for frame in sorted(table):
        for (bone, path), v in table[frame].items():
            pb = rig.pose.bones[bone]
            if path == 'rotation_quaternion' and pb.rotation_mode != 'QUATERNION':
                pb.rotation_mode = 'QUATERNION'
            if (
                path == 'rotation_quaternion'
                and last.get((bone, path), held[frame].get((bone, path), v) if frame in held else v).dot(v) < 0
            ):
                v = -v
            last[bone, path] = v
            setattr(pb, path, v)
            pb.keyframe_insert(path, frame=frame, group=bone)
    put(rig, present)
    # a turn can be written in two ways, v and -v; going from one to the other would spin the part around
    for (bone, path), v in last.items():
        final = on[bone, path][-1]
        if path == 'rotation_quaternion' and held[final].get((bone, path), v).dot(v) < 0:
            _other_way(by_index(rig, f'pose.bones["{bone}"].{path}').values(), final)
    # only the channels saved here: another limb with a key on one of these frames goes on moving as it did
    ways = {f'pose.bones["{bone}"].{path}': set(frames) for (bone, path), frames in on.items()}
    for c in curves(rig):
        if c.data_path in ways:
            for i, x in enumerate(key_times(c)):
                if round(x) in ways[c.data_path]:
                    c.keyframe_points[i].interpolation = style
            c.update()


def _other_way(turn, after):
    """The curves of a quaternion written as -v for v on every key after a frame: the same turn"""
    for c in turn:
        for k in c.keyframe_points:
            if k.co.x > after + 0.4:
                map_key(k, operator.neg)
        c.update()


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
    now = values(rig)
    poses = pose_frames(rig)
    if not poses:
        write(rig, {frame: now})  # the first pose holds for the whole shot
        return
    far = REACH[reach]
    found = _curve(rig)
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
    _fence(rig, first, last)
    held = _all_at(rig, frame)
    clear(rig, first, last)
    write(rig, {first: held, last: held})


def _fence(rig, first, last):
    """Save the poses just outside a range, so that a change inside does not reach further"""
    scene = bpy.context.scene
    outside = poses_at(rig, [f for f in (first - 1, last + 1) if scene.frame_start <= f <= scene.frame_end])
    if outside:  # a range over the whole shot has nothing outside it
        write(rig, outside)
