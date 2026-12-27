"""Safe fixes. Each one is a generator that changes the open scene and returns what it changed, in words of numbers: {'frames', ...}.
preview.Preview holds the state before, so that it can be shown, kept as one undo step, or thrown away. Only the stated frames and the
stated person, limb or camera change; nothing is ever deleted. Whether a fix was enough is for the client's checker to say, not for this file."""

from __future__ import annotations

import math
import operator
from statistics import median

import bpy
from mathutils import Quaternion, Vector
import numpy as np

from . import frames as F, pose_tools as P, scene_tools
from .fcurves import curves, drop_keys, map_key, set_way
from .geometry import inverse, lowest_point
from .moving import _straight as _straight, move_person as move_person, with_edges
from .preview import Preview as Preview, Stuck as Stuck, relay, runs as _runs, thin
from .preview import as_before as as_before, drop_copy as drop_copy, held_copy as held_copy
from .rig_names import CHAINS, HEAD, LIMBS

# metres. A stretch is put right when it gets further off than WORTH, from where it is further off than OFF_FLOOR; frames the tasker chose,
# down to CLOSE. (Not people_limits.NEAR, which is how close a rebuilt person must stay to the original)
CLOSE, OFF_FLOOR, WORTH = 0.004, 0.02, 0.03
CALM_STEP = (
    0.06  # metres a joint may always move in one frame: a jump is smoothed until no step is bigger than this ...
)
CALM_TIMES = 2.5  # ... or than this many times the usual step around it
FLOOR_REACH = 15  # metres: things further than this from where the person stands do not make the new floor wider
FLOOR_SAME = 0.05  # metres: things that stand this close to the floor's height stand on the same floor
FLOOR_CLOSE = 0.3  # metres: a surface this close under the feet is what the person stands on


# ---------- Feet ----------


# what is told when nobody could be put right: the first of these
WHY_LEFT = 'only_protected', 'nothing_under', 'only_jumps', 'nothing_off'


def floor_batch(actors):
    """feet_on_floor for several people at once. Who needs nothing, or cannot be put right, stays as they are: left_out says why"""

    def work(preview):
        changes, maximum, left, out = {}, 0, {}, {}
        for index, (root, rig) in enumerate(actors):
            try:
                facts = yield from relay(
                    feet_on_floor(root, rig)(preview),
                    lambda done, total: (index * total + done, len(actors) * total),
                )
            except Stuck as stuck:  # raised before anything of them moved
                out[rig.name], changes[rig.name] = str(stuck), set()
                continue
            changes[rig.name] = set(facts['frames'])
            maximum = max(maximum, facts['cm'])
            for key, values in facts.get('notes', ()):
                left[key] = left.get(key, 0) + values['n']
        if len(out) == len(actors):
            raise Stuck(min(out.values(), key=WHY_LEFT.index))
        return {
            'frames': sorted(set.union(*changes.values())),
            'per_actor': changes,
            'left_out': out,
            'cm': maximum,
            'notes': [(key, {'n': n}) for key, n in left.items()],
        }

    return work


JUMP = (0.1, 1.2)  # a jump: at least this many metres high, and at most this many seconds from floor to floor
JUMP_FIT = 0.2  # of its height: how far a jump may be from the curve of a thrown body


def _is_jump(off, first, last, fps):
    """A stretch in the air that begins and ends on the floor and rises and falls like a thrown body: a jump, not a fault"""
    ends = [off.get(first - 1), off.get(last + 1)]
    if any(g is None or abs(g) > OFF_FLOOR for g in ends) or last - first + 2 > JUMP[1] * fps:
        return False
    frames = np.arange(first - 1, last + 2, dtype=float)
    high = np.array([off[int(f)] for f in frames])
    if len(frames) < 5 or high.max() < JUMP[0] or high[1:-1].min() < 0:
        return False
    curve = np.polyfit(frames - frames[0], high, 2)
    return curve[0] < 0 and float(np.abs(np.polyval(curve, frames - frames[0]) - high).max()) < JUMP_FIT * high.max()


def feet_on_floor(root, rig, first=None, last=None, near=None, whole=False):
    """Put the person on the surface under them: in the frames first to last, which the tasker chose; or (first None, or whole, when
    first and last only say where to look) wherever they are off it. near: the frames of the open problem; then only the stretches that
    hold one of them. A protected pose stays, and the frames beside it come up to it; jumps the tasker did not ask about stay too"""
    chosen = first is not None and not whole

    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        a, b = (first, last) if first is not None else (scene.frame_start, scene.frame_end)
        skip, still = scene_tools.people_names(), {}
        off = {}
        around = range(max(scene.frame_start, a - 3), min(scene.frame_end, b + 3) + 1)
        for f in around:
            scene.frame_set(f)
            off[f] = P.gap(scene, root, skip, still)
            yield f - around[0], len(around)
        asked = set(near or ())
        keep = set(F.protected())
        bad = {
            f
            for f, g in off.items()
            if a <= f <= b and g is not None and abs(g) > (CLOSE if chosen or f in asked else OFF_FLOOR)
        }
        runs = [r for r in _runs(bad) if chosen or max(abs(off[f]) for f in range(r[0], r[1] + 1)) > WORTH]
        if asked:
            runs = [r for r in _runs(bad) if any(r[0] <= f <= r[1] for f in asked)]
        jumps = []
        if not chosen and not asked:
            fps = scene.render.fps / scene.render.fps_base
            jumps = [r for r in runs if _is_jump(off, r[0], r[1], fps)]
            runs = [r for r in runs if r not in jumps]
        held = {f for r in runs for f in range(r[0], r[1] + 1) if f in keep}
        if not runs or all(f in keep for r in runs for f in range(r[0], r[1] + 1)):
            scene.frame_set(here)
            raise Stuck(
                'nothing_under'
                if all(g is None for g in off.values())
                else 'only_protected'
                if held
                else 'only_jumps'
                if jumps
                else 'nothing_off'
            )
        change = {}
        for r in runs:
            for f in range(r[0], r[1] + 1):
                change[f] = -off[f]
            for edge, way in (
                (r[0], -1),
                (r[1], 1),
            ):  # a change that ends suddenly would be a jump: the next frames go part of their own way
                for k in (1, 2, 3):
                    f = edge + way * k
                    if (first is None or a <= f <= b) and off.get(f) is not None and f not in bad and f not in change:
                        change[f] = -off[f] * (1 - k / 4)
        afloat = _carried_on(change, off, a, b)
        change.update(afloat)
        for f in change:  # towards a pose that stays, less and less
            apart = min((abs(f - k) for k in keep), default=PROTECT_EASE)
            change[f] *= min(1, apart / PROTECT_EASE)
        change = {f: v for f, v in change.items() if f not in keep}
        _raise(root, rig, change)
        scene.frame_set(here)
        frames = sorted(set(change) - keep)  # _raise names the frames beside a stretch too
        notes = [('note_protected', {'n': len(held)})] if held else []
        notes += [('note_jumps', {'n': len(jumps)})] if jumps else []
        notes += [('note_no_floor', {'n': len(afloat)})] if afloat else []
        return {'frames': frames, 'cm': max(abs(v) for v in change.values()) * 100, 'notes': notes}

    return work


def _carried_on(change, off, first, last):
    """Where the floor ends, what changes beside it goes on over the frames with nothing under them, or the person would jump there: as far as
    the next floor, and over into what changes on that; or to the cut, or to last. Gives back those frames"""
    out, cuts = {}, F.cuts()
    for a, b in _runs(f for f, g in off.items() if g is None and first <= f <= last):
        while a <= b:  # a camera shot at a time
            lo, hi = F.bounds(a, cuts)
            end = min(b, hi)
            beside = [change.get(a - 1, 0.0)] if a > max(lo, first) else []
            beside += [change.get(end + 1, 0.0)] if end < min(hi, last) else []
            if any(beside):
                for f in range(a, end + 1):
                    out[f] = beside[0] + (beside[-1] - beside[0]) * P._soft((f - a + 1) / (end - a + 2))
            a = end + 1
    return out


PROTECT_EASE = 5  # frames beside a protected pose over which a move of the person comes and goes


def _raise(root, rig, change):
    """Move the whole person up or down by change[frame] metres; frames not named stay as they are. The frames just outside each
    stretch are added to change (with 0)"""
    with_edges(change, 0.0)
    move_person(root, rig, {f: Vector((0, 0, v)) for f, v in change.items()}, 0.002, any_location=True)


REACHED = 0.01  # metres: a foot or hand further than this from its pin is out of the limb's reach


def keep_still(rig, ik, first, last):
    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        a, b = P.pin(rig, ik, first, last)
        end = LIMBS[next(lower for _, lower, k in CHAINS if k == ik)]
        short = []
        for f in range(first, last + 1):  # where the limb is too short for the pin, it comes off: said, not hidden
            scene.frame_set(f)
            if (rig.matrix_world.to_3x3() @ (rig.pose.bones[end].tail - rig.pose.bones[ik].head)).length > REACHED:
                short.append(f)
        scene.frame_set(here)
        yield 1, 1
        return {
            'frames': list(range(a, b + 1)),
            'limb': ik,
            'notes': [('note_reach', {'n': len(short), 'a': short[0]})] if short else [],
        }

    return work


# ---------- Jumps ----------

SIZES = (1, 2, 4, 6, 9, 13, 18)


def _limb(part):
    """The channels of the limb a part of the body belongs to; None for the whole person"""
    for upper, lower, ik in CHAINS:
        if part in (upper, lower):
            return {(LIMBS[upper], 'rotation_quaternion'), (LIMBS[lower], 'rotation_quaternion'), (ik, 'location')}
    return {('head', 'rotation_quaternion'), ('head', 'location')} if part == HEAD else None


def _head_by_itself(scene, rig, frame):
    """Does the head jump on the chest, or does the body under it?"""
    here, seen = scene.frame_current, []
    for f in (max(scene.frame_start, frame - 1), frame):
        scene.frame_set(f)
        back = inverse(rig.pose.bones['chest'].matrix)
        head = rig.pose.bones['head']
        seen.append((back @ head.head, back @ head.tail))
    scene.frame_set(here)
    scale = rig.matrix_world.to_scale()[0]
    return max((p - q).length for p, q in zip(*seen)) * scale > CALM_STEP / 2


def _room(frame):
    """(first, last) frame a jump may be smoothed between: not over a cut, and a protected pose at most as an end"""
    lo, hi = F.bounds(frame)
    held = F.protected()
    return max([lo] + [f for f in held if f < frame]), min([hi] + [f for f in held if f >= frame])


def _steps(scene, rig, a, b, part):
    """How far the joints move in each frame"""
    bones = [LIMBS[part]] if part in LIMBS else ['head'] if part == HEAD else ['pelvis']
    out, last = {}, None
    here = scene.frame_current
    for f in range(a, b + 1):
        scene.frame_set(f)
        hips = rig.pose.bones['pelvis'].head if part in LIMBS else Vector()
        now = [
            rig.matrix_world @ p - rig.matrix_world @ hips
            for b_ in bones
            for p in (rig.pose.bones[b_].head, rig.pose.bones[b_].tail)
        ]
        if last:
            out[f] = max((p - q).length for p, q in zip(now, last))
        last = now
    scene.frame_set(here)
    return out


def smooth(rig, frame, part=None):
    """Even out a jump between the frames just before and after it. preview.size: how many frames on each side; 0 finds it out"""

    def work(preview):
        scene = bpy.context.scene

        def inside(f):
            return min(max(f, scene.frame_start), scene.frame_end)

        room = _room(frame)
        alone = part != HEAD or _head_by_itself(scene, rig, frame)
        keys = (_limb(part) if alone else None) or set(P.channels(rig))
        sizes = [preview.size] if preview.size else SIZES
        usual = _steps(scene, rig, inside(frame - 22), inside(frame + 22), part)
        far = [v for f, v in usual.items() if abs(f - frame) > 1]
        calm = max(CALM_TIMES * median(far or [0]), CALM_STEP)
        for n in sizes:
            a, b = max(room[0], frame - n), min(room[1], frame + n)
            if b - a < 2:
                if n != sizes[-1]:
                    continue
                raise Stuck('no_room')
            held = _keys_of(_curves_of(rig, keys))
            _between(rig, keys, a, b)
            scene.frame_set(scene.frame_current)
            yield sizes.index(n) + 1, len(sizes)
            preview.size = n
            if n == sizes[-1] or (a, b) == room or max(v for f, v in _steps(scene, rig, a, b, part).items()) <= calm:
                break
            _keys_back(_curves_of(rig, keys), held)
        return {'frames': list(range(a + 1, b))}

    return work


def _curves_of(rig, keys):
    """The curves of some channels of a pose"""
    paths = {f'pose.bones["{bone}"].{p}' for bone, p in keys}
    return [c for c in curves(rig) if c.data_path in paths]


KIND = ('interpolation', 'easing', 'back', 'amplitude', 'period', 'handle_left_type', 'handle_right_type')


def _keys_of(found):
    """The keys of some curves of one owner, to put them back"""
    return {
        (c.data_path, c.array_index): [
            (k.co.copy(), k.handle_left.copy(), k.handle_right.copy(), [getattr(k, name) for name in KIND])
            for k in c.keyframe_points
        ]
        for c in found
    }


def _keys_back(found, held):
    for c in found:
        old = held.get((c.data_path, c.array_index))
        if old is None:
            continue
        c.keyframe_points.clear()
        c.keyframe_points.add(len(old))
        for k, (co, left, right, kind) in zip(c.keyframe_points, old):
            k.co = co
            for name, value in zip(KIND, kind):
                setattr(k, name, value)
            k.handle_left, k.handle_right = left, right
        c.update()


def _between(rig, keys, a, b):
    """These channels go evenly from the pose of frame a to the one of frame b, with nothing saved between; before and after it all stays"""
    P.keep_poses(rig, (a, b), keys)
    mine = _curves_of(rig, keys)
    for c in mine:
        drop_keys(c, lambda x: a + 0.4 < x < b - 0.4)
    set_way(rig, 'LINEAR', (a,), {c.data_path for c in mine}.__contains__)
    P.short_way(rig, a, b, keys)


def smooth_range(rig, first, last):
    """Between two frames the tasker chose, the person goes evenly from one pose to the other"""

    def work(preview):
        if last - first < 2:
            raise Stuck('range_short')
        _between(rig, set(P.channels(rig)), first, last)
        yield 1, 1
        return {'frames': list(range(first + 1, last))}

    return work


def _average(was, key, frame, near, ease):
    """One channel of a frame, ease of the way to the average of the frames near it ([(frame, weight)])"""
    here = was[frame][key]
    if key[1] == 'location':
        mean = sum((was[g][key] * w for g, w in near), Vector()) / sum(w for _, w in near)
        return here + (mean - here) * ease
    mean = Quaternion((0, 0, 0, 0))
    for g, w in near:  # v and -v are the same turn: line them up with this frame first
        q = was[g][key]
        mean += (q if q.dot(here) >= 0 else -q) * w
    mean.normalize()
    return here.slerp(mean, ease)


JITTER = 2  # frames on each side that are averaged first; "Smoother still" takes the next of SIZES


def smooth_jitter(rig, first, last):
    """Small shaking of a person flattened between two frames: every pose becomes the average of its neighbours, and the poses at first and last
    stay as they are, as do those beside a cut: what is before it is no neighbour of what comes after. Big movements stay (they are slower than
    the shaking) but get a little softer. preview.size: frames on each side"""

    def work(preview):
        scene = bpy.context.scene
        if last - first < 2:
            raise Stuck('range_short')
        n = preview.size = preview.size or JITTER
        keys, cuts = P.channels(rig), F.cuts()
        wanted = range(max(F.bounds(first, cuts)[0], first - n), min(F.bounds(last, cuts)[1], last + n) + 1)
        was = {}
        for i in range(0, len(wanted), 8):
            was |= P.poses_at(rig, wanted[i : i + 8])
            yield i, len(wanted) * 2
        table, worst, turned = {}, 0.0, 0.0
        for f in range(first + 1, last):
            lo, hi = F.bounds(f, cuts)
            a, b = max(first, lo), min(last, hi)
            side = min(n, f - lo, hi - f)  # as many frames before as after: a walk goes on evenly
            ease = min(1.0, (f - a) / n, (b - f) / n)  # no jump where the change begins and ends
            near = [(g, n + 1 - abs(g - f)) for g in range(f - side, f + side + 1)]
            table[f] = {key: _average(was, key, f, near, ease) for key in keys}
            for key, now in table[f].items():
                if key[1] == 'location':
                    worst = max(worst, (now - was[f][key]).length)
                else:
                    turned = max(turned, was[f][key].rotation_difference(now).angle)
            if f % 8 == 0:
                yield len(wanted) + (f - first) * len(wanted) // max(1, last - first), len(wanted) * 2
        if worst < 0.0005 and turned < 0.002:
            raise Stuck('nothing_off')
        points = {f: {} for f in range(first, last + 1)}
        need = {first, last}
        for key in keys:
            for i in range(len(was[first][key])):
                line = {f: (table[f] if f in table else was[f])[key][i] for f in points}
                need |= thin(line, 1e-4)
        _between(rig, set(keys), first, last)
        inside = sorted(need - {first, last})
        if inside:
            P.write(rig, {f: table[f] for f in inside}, 'LINEAR')
        scene.frame_set(scene.frame_current)
        yield 1, 1
        return {'frames': list(range(first + 1, last)), 'cm': worst * 100}

    return work


def hold(rig, frame, first, last):
    """The pose of a frame, unchanged from first to last"""

    def work(preview):
        here = bpy.context.scene.frame_current
        P.hold(rig, frame, first, last)
        bpy.context.scene.frame_set(here)
        yield 1, 1
        return {'frames': list(range(first, last + 1))}

    return work


def walk(rig, first, last, place, skip):
    """The person walks from where they are on first to a place on the floor on last. The poses after last go on from there up to the next
    cut, so every frame to the end of the camera shot can change; 'shown' is the walk itself"""

    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        if not P.walk(rig, first, last, place, skip):
            raise Stuck('walk_short')
        scene.frame_set(here)
        yield 1, 1
        return {'frames': list(range(first, F.bounds(last)[1] + 1)), 'shown': list(range(first, last + 1))}

    return work


# ---------- Camera ----------


# what a camera may change in one frame, a little inside what the checker lets pass: metres, degrees, and parts of its zoom. (Of a camera that
# always moves fast the checker lets more pass, but not of its zoom)
CAMERA_STEP = 0.48, 9.5
ZOOM_STEP = 0.095


def _camera_steps(scene, camera, a, b):
    """[(metres, degrees, part of the zoom)] that the camera changes from frame to frame, a to b"""
    out, last, here, lens = [], None, scene.frame_current, camera.data
    for f in range(a, b + 1):
        scene.frame_set(f)
        place, turn, _ = camera.matrix_world.decompose()
        zoom = lens.ortho_scale if lens.type == 'ORTHO' else lens.lens
        if last:
            angle = turn.rotation_difference(last[1]).angle
            out.append(((place - last[0]).length, math.degrees(min(angle, math.tau - angle)), abs(zoom / last[2] - 1)))
        last = place, turn, zoom
    scene.frame_set(here)
    return out


def smooth_camera(camera, frame):
    """Even out a jump of the camera's place, direction or zoom. preview.size: how many frames on each side; 0 takes as many as it needs to
    change no faster than the checker lets pass"""

    def work(preview):
        scene = bpy.context.scene
        found = [c for o in (camera, camera.data) for c in curves(o)]
        if not found:
            raise Stuck('camera_still')
        room, (first, last) = _room(frame), F.bounds(frame)
        sizes = [preview.size] if preview.size else [n for n in SIZES if n >= 4]
        # how fast it moves without the jump
        lo, hi = max(first, frame - 22), min(last, frame + 22)
        usual = _camera_steps(scene, camera, lo, frame - 1) + _camera_steps(scene, camera, frame, hi) or [(0, 0, 0)]
        calm = [max(most, CALM_TIMES * median(step[i] for step in usual)) for i, most in enumerate(CAMERA_STEP)]
        for n in sizes:
            a, b = max(room[0], frame - n), min(room[1], frame + n - 1)
            if b - a < 2:
                raise Stuck('no_room')
            held = _keys_of(found)
            _camera_between(found, a, b)
            scene.frame_set(scene.frame_current)
            yield sizes.index(n) + 1, len(sizes)
            preview.size = n
            if n == sizes[-1] or (a, b) == room:
                break
            most = map(max, zip(*_camera_steps(scene, camera, a, b)))
            if all(step <= limit for step, limit in zip(most, (*calm, ZOOM_STEP))):
                break
            _keys_back(found, held)
        return {'frames': list(range(a + 1, b))}

    return work


def _camera_between(found, a, b):
    """The curves of a camera go straight from frame a to frame b"""
    turns = [c for c in found if c.data_path == 'rotation_quaternion']
    if (
        sum(c.evaluate(a) * c.evaluate(b) for c in turns) < 0
    ):  # the same turn is written as v or -v: not from one to the other
        for c in turns:
            c.keyframe_points.insert(b, c.evaluate(b), options={'FAST'})
            for k in c.keyframe_points:
                if k.co.x > b - 0.4:
                    map_key(k, operator.neg)
            c.update()
    for c in found:
        va, vb = c.evaluate(a), c.evaluate(b)
        if 'rotation_euler' in c.data_path and abs(vb - va) > math.pi:  # the same direction, counted a turn further
            turn = round((vb - va) / math.tau) * math.tau
            for k in c.keyframe_points:
                if k.co.x > b - 0.4:
                    map_key(k, lambda v: v - turn)
            vb -= turn
        drop_keys(c, lambda x: a - 0.4 < x < b + 0.4)
        for f, v in ((a, va), (b, vb)):
            c.keyframe_points.insert(f, v, options={'FAST'}).interpolation = 'LINEAR'
        c.update()


# ---------- Floor ----------


def add_floor(root):
    """A floor under everywhere this person goes, at the height they stand on"""

    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        skip, still = scene_tools.people_names(), {}
        spots, heights = [], []
        frames = range(scene.frame_start, scene.frame_end + 1)
        for f in frames:
            scene.frame_set(f)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            low = lowest_point(P.body_meshes(root), depsgraph)
            if low is None:
                raise Stuck('nothing_under')
            under = P.surface_hit(P.surface_bounds(scene.objects, depsgraph, skip, still), low, FLOOR_CLOSE)[0]
            spots.append(low)
            if under is not None and abs(under - low.z) < FLOOR_CLOSE:
                heights.append(under)
            yield f - frames[0], len(frames)
        scene.frame_set(here)
        z = median(heights) - 0.002 if heights else min(p.z for p in spots)
        xs, ys = [p.x for p in spots], [p.y for p in spots]
        for o in scene.objects:  # things that stand at this height stand on the same floor
            if (
                o.type == 'MESH'
                and o.name not in skip
                and o.visible_get()
                and abs(scene_tools.bottom(o, meshes=[o]) - z) < FLOOR_SAME
            ):
                lo, hi = scene_tools.box_of(o, [o])
                for x in (lo.x, hi.x):
                    for y in (lo.y, hi.y):
                        p = o.matrix_world @ Vector((x, y, lo.z))
                        if math.dist(p.xy, spots[0].xy) < FLOOR_REACH:
                            xs.append(p.x)
                            ys.append(p.y)
        size = (max(xs) - min(xs) + 3, max(ys) - min(ys) + 3, 0.1)
        preview.made.append(
            scene_tools.make('floor', size, ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, z - 0.1))
        )
        return {'frames': list(frames), 'wide': size[0], 'deep': size[1]}

    return work
