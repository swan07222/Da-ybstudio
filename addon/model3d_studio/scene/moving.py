"""Moving a whole person, or one hand or foot, by metres in the world on some frames, the others left as they are."""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

from . import frames as F
from .fcurves import by_index, curves, drop_keys, map_key, own_action, set_way
from .geometry import inverse
from .pose_body import handle_value
from .pose_keys import is_standard, write
from .preview import runs, thin

EASE_STEP = 0.04  # metres per frame at most while a move comes and goes: far below the checker's jumps (0.3 m)


def with_edges(change, none):
    """The frames just outside each stretch of change ({frame: move}) are added to it, with no move"""
    scene = bpy.context.scene
    for a, b in runs(change):
        for f in (a - 1, b + 1):
            if scene.frame_start <= f <= scene.frame_end:
                change.setdefault(f, none)


def _rig_is_still(root, rig):
    """Only the bones move, by keys alone: then the place of the body control can be read from its curves, without going to each frame"""
    for o in (root, rig):
        ad = o.animation_data
        if o.constraints or ad and (len(ad.nla_tracks) or len(ad.drivers)) or o.parent and o.parent != root:
            return False
    return not curves(root) and not any(not c.data_path.startswith('pose.') for c in curves(rig))


def move_person(root, rig, change, off, any_location=False):
    """Move the whole person by change[frame] (world vectors, metres); frames not named stay as they are. The master bone of a standard
    rig carries the move, else the root object. Only as many keys are saved as draw the move no more than off (metres) away.
    any_location: a location curve of any kind (also delta_location) counts as one the owner already has"""
    scene = bpy.context.scene
    standard = is_standard(rig)
    owner = rig if standard else root
    own_action(owner)
    path = 'pose.bones["master"].location' if standard else 'location'
    channel = rig.pose.bones['master'] if standard else root
    still = standard and _rig_is_still(root, rig)

    def to_channel(delta):
        delta = Vector(delta)
        if standard:
            return inverse(rig.matrix_world.to_3x3() @ channel.bone.matrix_local.to_3x3()) @ delta
        if root.parent:
            return inverse((root.parent.matrix_world @ root.matrix_parent_inverse).to_3x3()) @ delta
        return delta

    mine = by_index(owner, path)
    same = next(iter(change.values()), None)
    if (
        (still or not standard and not root.parent)
        and all(scene.frame_start <= f <= scene.frame_end for f in change)
        and len(change) == scene.frame_end - scene.frame_start + 1
        and all((v - same).length < 1e-9 for v in change.values())
    ):
        # the same move on every frame: the curves go along as they are, however they were drawn
        by = to_channel(same)
        live = channel.location.copy()
        for i, c in mine.items():
            for k in c.keyframe_points:
                map_key(k, lambda v: v + by[i])
            c.update()
        channel.location = live + by  # an axis without keys is the same on every frame
        return
    with_edges(change, Vector())
    was, want = {}, {}
    for f in sorted(change):
        if still:
            was[f] = Vector([mine[i].evaluate(f) if i in mine else channel.location[i] for i in range(3)])
        else:
            scene.frame_set(f)
            # Frame changes do not reset unkeyed channels. Sample without ever
            # writing into the live pose until every target has been computed.
            was[f] = channel.location.copy()
        want[f] = was[f] + to_channel(change[f])
    ending = '"master"].location' if standard else 'location'
    first = not (any(c.data_path.endswith(ending) for c in curves(owner)) if any_location else mine)
    need = _enough(want, runs(change), off)
    if first and scene.frame_start not in need:
        need.add(scene.frame_start)
        want.setdefault(scene.frame_start, was[min(was)])
    # also the keys between two frames (of a file whose speed was changed): the way goes straight from one frame that is needed to the next
    stretches = runs(change)
    for c in mine.values():
        drop_keys(
            c, lambda x: any(a <= x <= b for a, b in stretches) and not (round(x) in need and abs(x - round(x)) < 0.01)
        )
        c.update()
    for f in sorted(need):
        if not still:
            scene.frame_set(f)
        channel.location = want[f]
        if standard:
            channel.keyframe_insert('location', frame=f, group='master')
        else:
            root.keyframe_insert('location', frame=f)
    _straight(owner, need, path)


def _enough(want, stretches, off):
    """The frames of each stretch that are enough to draw the places wanted ({frame: Vector}), no axis more than off away"""
    need = set()
    for a, b in stretches:
        if b > a:
            for i in range(3):
                need |= thin({f: want[f][i] for f in range(a, b + 1)}, off)
        need |= {a, b}
    return need


def _straight(owner, frames, path=''):
    set_way(owner, 'LINEAR', frames, lambda p: p.endswith(path))


def shift(root, rig, change):
    """Move the whole person by change[frame] (world vectors, metres); frames not named stay as they are"""
    move_person(root, rig, dict(change), 0.001)


def _coming(a, b, before, after, lo, hi):
    """{frame: weight 0..1}: 1 from a to b, coming smoothly over so many frames before and going over so many after; only from lo to hi"""
    out = {}
    for f in range(max(lo, a - before), min(hi, b + after) + 1):
        x = 1 - (a - f) / (before + 1) if f < a else 1 - (f - b) / (after + 1) if f > b else 1.0
        out[f] = x * x * (3 - 2 * x)
    return out


def _eased(stretches, size, ease, first, last, bounds=None):
    """{frame: weight 0..1}: 1 on the stretches, coming and going smoothly over ease frames around them"""
    w = {}
    for a, b in stretches:
        for f, x in _coming(a, b, ease, ease, *(bounds(a) if bounds else (first, last))).items():
            w[f] = max(w.get(f, 0.0), x)
    return w


def _offsets(moves):
    """{frame: offset} of a move that is another one on each stretch ({(first, last): Vector}): all of it on the stretch, coming and going
    smoothly around it, within its camera shot. Between two stretches close together it goes over from the one to the other: they never add
    up to more than the larger of them"""
    out, known, stretches = {}, F.cuts(), sorted(moves)
    for n, (a, b) in enumerate(stretches):
        by, (lo, hi) = moves[a, b], F.bounds(a, known)
        ease = _ease_for(by.length)
        before = min([ease] + [a - end - 1 for _, end in stretches[:n] if end >= lo])
        after = min([ease] + [start - b - 1 for start, _ in stretches[n + 1 :] if start <= hi])
        for f, w in _coming(a, b, before, after, lo, hi).items():
            out[f] = out.get(f, Vector()) + by * w
    return out


def _ease_for(metres):
    return max(4, math.ceil(metres * 1.6 / EASE_STEP))


def _together(frames, gap=3):
    """Runs of frames, with short gaps closed, each within one camera shot"""
    out, known = [], F.cuts()
    for f in sorted(frames):
        if out and f - out[-1][1] <= gap and F.bounds(f, known)[0] <= out[-1][1]:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def _bounds():
    return F.bounds if F.cuts() else None


def move_handle(rig, ik, change):
    """Move a hand or foot handle by change[frame] (world vectors); the frames just outside keep their place"""
    scene = bpy.context.scene
    with_edges(change, Vector())
    table = {}
    for f in sorted(change):
        scene.frame_set(f)
        at = rig.matrix_world @ rig.pose.bones[ik].matrix.translation + Vector(change[f])
        table[f] = {(ik, 'location'): handle_value(rig, ik, rig.pose.bones['master'].matrix, at)}
    write(rig, table, 'LINEAR')
