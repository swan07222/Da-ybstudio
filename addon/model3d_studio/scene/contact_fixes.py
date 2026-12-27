"""Fixes where a body meets a thing: a body inside a thing (clipping), a thing in the air, a person in the wrong place.

Each fix is a generator for fixes.Preview, like those in fixes.py. How deep a body is inside is measured by inside.py. Whether a fix was
enough is still for the checker to say."""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
import numpy as np

from . import pose_tools as P, scene_tools as S
from .fixes import Stuck
from .geometry import bottom, footprint, local_points, lowest_point, transform, world_box, world_points
from .inside import FAR as FAR, TOL as TOL, _inside as _inside, _need as _need, _pieces as _pieces
from .inside import body_points, depth as depth, shortest
from .moving import _bounds as _bounds, _ease_for as _ease_for, _eased as _eased
from .moving import _offsets, _together, move_handle, shift
from .people import rig_of as rig_of, root_of  # rig_of, root_of: also asked for here by other modules
from .preview import at_once, relay, runs as _runs  # noqa: F401  (asked for here by the props' tool)
from .rig_names import CHAINS

MARGIN = 0.03  # metres left free after a fix
LEFT_OVER = 0.02  # metres still inside after a person was moved out: more than this and the fix says it cannot
BIG = 2.5  # metres: a thing longer than this (a floor, a wall) is never moved with another
TOUCH = 0.01  # metres: boxes this close count as joined
GROUP_MOST = 30  # pieces at most in one group of things
SETTLE = 0.3  # metres: a moved thing settles on a surface this close above or below it
FOLLOW_FLOOR = (
    0.02,
    0.6,
)  # metres: at the new place a person goes up or down with the floor when it is this much higher or lower
FLOOR_ASKED = 9  # frames on which a moved person's floor is looked at, before and after
STANDS = 0.05  # metres: a person this close to the surface stands on it
SOLES = 0.1  # metres: what is this little above the lowest point of a body is what it stands on
WAYS = [Vector((math.cos(a), math.sin(a), 0)) for a in (i * math.tau / 16 for i in range(16))]
UP_WAYS = [Vector((0, 0, 1))] + [(w * 0.5 + Vector((0, 0, 0.87))).normalized() for w in WAYS[::2]]


# ---------- Who and what ----------


def thing_group(o, people=None):
    """The meshes of the thing and of what is joined to it (the legs of a table made of several pieces, a lamp on it): moved together.
    Floors, walls, people and moving things are never part of it. people: scene_tools.people_names(), when the caller has it"""
    made, boxes = S.things(people), {}
    o = S.thing_of(o)

    def box(x):
        if x.name not in boxes:
            boxes[x.name] = world_box(x, made.get(x))
        return boxes[x.name]

    def big(x):
        lo, hi = box(x)
        return max(hi - lo) > BIG

    candidates = [x for x, meshes in made.items() if not all(y.hide_render for y in meshes) and not big(x)]
    group, todo = [o], [o]
    while todo and len(group) < GROUP_MOST:
        a = todo.pop()
        alo, ahi = box(a)
        for x in candidates:
            if x in group:
                continue
            lo, hi = box(x)
            if all(min(ahi[i], hi[i]) - max(alo[i], lo[i]) > -TOUCH for i in range(3)):
                group.append(x)
                todo.append(x)
    return [y for x in group for y in made.get(x) or S.parts(x)]


# ---------- Measuring ----------


def _static(objects):
    return S.is_still(*objects)


def measure(movers, colliders, frames=None):
    """measure_steps in one go"""
    return at_once(measure_steps(movers, colliders, frames))


def _part(steps, first, last):
    """The steps of a generator as the piece first..last (0..1) of a longer work; gives back what it returns"""
    return relay(steps, lambda done, total: (round(1000 * (first + (last - first) * done / max(1, total))), 1000))


def measure_steps(movers, colliders, frames=None):
    """A generator of (done, total) that returns {frame: (depth in metres, mesh of the body that is deepest)} of the frames where some of the movers' meshes are inside the
    colliders. movers, colliders: lists of mesh objects. Stuck when the colliders have no inside: none of their pieces is closed"""
    scene = bpy.context.scene
    here = scene.frame_current
    frames = frames or range(scene.frame_start, scene.frame_end + 1)
    still, pieces, out = _static(colliders), None, {}
    try:
        for n, f in enumerate(frames):
            yield n, len(frames)
            scene.frame_set(f)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            if pieces is None or not still:
                pieces = _pieces(colliders, depsgraph, still)
            if not pieces:
                raise Stuck('no_closed')
            pts, names = body_points(movers, depsgraph, pieces)
            d, i = depth(pts, pieces)
            if d > TOL:
                out[f] = (d, names[i])
    finally:
        scene.frame_set(here)
    return out


def describe(root, thing, part=None, frame=None, frames=None):
    """describe_steps in one go. frames: only these are looked at"""
    return at_once(describe_steps(root, thing, part, frame, frames))


def describe_steps(root, thing, part=None, frame=None, frames=None):
    """A generator of (done, total) that returns what the clipping page shows: {'mover', 'other', 'thing', 'colliders', 'frames', 'worst', 'cm', 'part', 'limb', 'still', 'open'}:
    the person root inside the thing (or inside the other person the thing belongs to). open: it could not be measured"""
    other = root_of(thing)
    if other == root:
        return None
    colliders = P.body_meshes(other) if other else thing_group(thing)
    found, unmeasured = {}, False
    try:
        found = yield from measure_steps(P.body_meshes(root), colliders, frames)
    except Stuck:
        unmeasured = True
    worst = max(found, key=lambda f: found[f][0]) if found else frame
    if part is None and found:
        part = found[worst][1].removeprefix(root.name + '_')
    return {
        'mover': root.name,
        'other': other.name if other else None,
        'thing': thing.name,
        'colliders': [o.name for o in colliders],
        'frames': sorted(found),
        'worst': worst,
        'cm': found[worst][0] * 100 if found else 0.0,
        'part': part,
        'limb': limb_of(part),
        'still': _static(colliders),
        'open': unmeasured,
    }


def limb_of(part):
    """The hand or foot handle that moves a part of an arm or leg, or None"""
    for upper, lower, ik in CHAINS:
        if part in (upper, lower):
            return ik
    return None


# ---------- Clipping: the thing moves ----------


def _tree(o, depsgraph):
    """A mesh in the world as a tree to look for crossings in, or None"""
    e = o.evaluated_get(depsgraph)
    me = e.to_mesh()
    try:
        if not me.polygons:
            return None
        spots = transform(local_points(me), e.matrix_world)
        return spots, [tuple(p.vertices) for p in me.polygons]
    finally:
        e.to_mesh_clear()


class _Room:
    """What a group of things would run into when it is moved: anything it does not touch where it is now"""

    STEP = 0.1  # metres between the places looked at on the way: thinner walls than a thing is long are not jumped over

    def __init__(self, group):
        scene = bpy.context.scene
        self.depsgraph = bpy.context.evaluated_depsgraph_get()
        mine = {o.name for o in group}
        self.group = [x for x in (_tree(o, self.depsgraph) for o in group) if x]
        spots = np.concatenate([p for p, _ in self.group])
        self.lo, self.hi = spots.min(axis=0), spots.max(axis=0)
        # raised a little: standing on a floor or against a wall is not running into it
        self.others, people = [], S.people_names()
        for o in scene.objects:
            if o.type != 'MESH' or o.name in mine or o.name in people or o.hide_render or not o.visible_get():
                continue
            box = world_box(o, [o])
            lo, hi = np.array(box[0]), np.array(box[1])
            if hi[2] > self.lo[2] + 2 * TOUCH and lo[2] < self.hi[2]:
                self.others.append((o, lo, hi))
        self.trees = {}
        self.touching = set(self._crossed(Vector()))

    def _crossed(self, by):
        by = np.array(by) + (0, 0, TOUCH)
        lo, hi = self.lo + by, self.hi + by
        near = [o for o, a, b in self.others if np.all(a < hi) and np.all(b > lo)]
        if not near:
            return []
        moved = [BVHTree.FromPolygons((p + by).tolist(), faces) for p, faces in self.group]
        out = []
        for o in near:
            if o.name not in self.trees:
                made = _tree(o, self.depsgraph)
                self.trees[o.name] = BVHTree.FromPolygons(made[0].tolist(), made[1]) if made else None
            tree = self.trees[o.name]
            if tree is not None and any(m.overlap(tree) for m in moved):
                out.append(o.name)
        return out

    def hit(self, by):
        """The names of what it runs into on the way"""
        steps = max(1, math.ceil(by.length / self.STEP))
        found = {name: None for k in range(1, steps + 1) for name in self._crossed(by * (k / steps))}
        return [name for name in found if name not in self.touching]


def thing_out(thing, people_roots):
    """The smallest move along the floor of a thing that stands still (and what is joined to it), so that no body is inside it on any
    frame, plus a margin. It stays at its height, or settles on the surface under it"""

    def work(preview):
        scene = bpy.context.scene
        things = preview.owners
        group = [x for o in things for x in S.parts(o)]
        if not _static(group):
            raise Stuck('thing_moves')
        here = scene.frame_current
        # in the world, so that depths and margins are metres also on a scaled thing
        meshes = [o for r in people_roots for o in P.body_meshes(r)]
        frames = range(scene.frame_start, scene.frame_end + 1)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        pieces = _pieces(group, depsgraph, still=True)
        if not pieces:
            raise Stuck('no_closed')
        clouds, worst = [], (0.0, None)
        for n, f in enumerate(frames):
            scene.frame_set(f)
            pts, _ = body_points(meshes, bpy.context.evaluated_depsgraph_get())
            d, _ = depth(pts, pieces)
            if d > worst[0]:
                worst = (d, f)
            clouds.append(pts)
            yield n, len(frames) * 2
        scene.frame_set(here)
        if worst[0] <= TOL:
            raise Stuck('nothing_inside')
        cloud = np.concatenate(clouds)
        lo = np.min([p.lo for p in pieces], axis=0) - FAR * 1.5
        hi = np.max([p.hi for p in pieces], axis=0) + FAR * 1.5
        cloud = cloud[np.all((cloud >= lo) & (cloud <= hi), axis=1)]
        # moving the thing by t is moving the points by -t
        need = _need(cloud, pieces, [-w for w in WAYS])
        yield len(frames) * 2 - 1, len(frames) * 2
        if not need:
            raise Stuck('too_deep')
        # the shortest way that runs into nothing; when every way does, the shortest, and what it runs into is named
        n, hits = None, {}
        room = _Room(group)
        for way in sorted(need, key=need.get):
            hits[way] = room.hit(WAYS[way] * (need[way] + MARGIN))
            if not hits[way]:
                n = way
                break
        n = min(need, key=need.get) if n is None else n
        by = WAYS[n] * (need[n] + MARGIN)
        for o in things:
            S.slide(o, by)
        bpy.context.view_layer.update()
        _settle_things(things)
        return {
            'frames': list(frames),
            'cm': (need[n] + MARGIN) * 100,
            'issue': worst[1],
            'depth': worst[0] * 100,
            'label': ', '.join(o.name for o in things),
            'notes': [('note_hits', {'name': ', '.join(hits[n][:3]), 'things': hits[n][:3]})] if hits[n] else [],
        }

    return work


def _settle_things(group):
    """After a move along the floor: the group stands on the surface under it again"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    low = min(group, key=lambda o: bottom(o, depsgraph))
    z = bottom(low, depsgraph)
    under = surface_under(low, {x.name for o in group for x in S.parts(o)} | S.people_names(), depsgraph)
    if under is not None and abs(z - under) < SETTLE:
        for o in group:
            S.slide(o, Vector((0, 0, under - z)))
        bpy.context.view_layer.update()


# ---------- Clipping: the person moves ----------


def person_out(root, rig, colliders, frames=None, limb=None):
    """Move the person (or only the hand or foot handle limb) out of the colliders on the frames where they are inside, with the same
    offset over each stretch and smooth easing before and after, so that nothing jumps"""

    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        if not P.is_standard(rig) and limb:
            raise Stuck('cannot_pose')
        movers = P.body_meshes(root)
        if limb:
            upper, lower, _ = next(c for c in CHAINS if c[2] == limb)
            movers = [o for o in movers if o.name.endswith(('_' + upper, '_' + lower))] or movers
        ways, still = UP_WAYS + WAYS if limb else WAYS, _static(colliders)
        first = yield from _part(measure_steps(movers, colliders, frames), 0, 0.4)
        if not first:
            raise Stuck('nothing_inside')
        worst = max(first, key=lambda f: first[f][0])
        moved = {}  # frame -> how far, over all rounds
        for round_ in range(4):
            at = 0.4 + 0.1 * round_
            found = first
            if round_:
                found = yield from _part(
                    measure_steps(movers, colliders, sorted(set(moved) | set(first))), at, at + 0.05
                )
            if not found:
                break
            moves, pieces = {}, None
            for a, b in _together(found):
                bad = [f for f in range(a, b + 1) if f in found]
                spots = []
                for f in sorted(bad, key=lambda f: -found[f][0]):  # the deepest first, see inside.shortest
                    scene.frame_set(f)
                    depsgraph = bpy.context.evaluated_depsgraph_get()
                    if pieces is None or not still:
                        pieces = _pieces(colliders, depsgraph, still)
                    pts, _ = body_points(movers, depsgraph, pieces, FAR)
                    keep = np.zeros(len(pts), bool)
                    for piece in pieces:
                        keep |= np.all((pts >= piece.lo - FAR) & (pts <= piece.hi + FAR), axis=1)
                    spots.append((pts[keep], pieces))
                # along the floor when it is as short
                way = shortest(spots, ways, [0.02 if w.z else 0 for w in ways])
                if way is None:
                    raise Stuck('too_deep')
                moves[a, b] = ways[way[0]] * (way[1] + MARGIN)
                yield round(1000 * (at + 0.07)), 1000
            change = _offsets(moves)
            for f, by in change.items():
                moved[f] = moved.get(f, Vector()) + by
            if limb:
                move_handle(rig, limb, change)
            else:
                shift(root, rig, change)
            bpy.context.view_layer.update()
        scene.frame_set(here)
        left = yield from _part(measure_steps(movers, colliders, sorted(moved)), 0.8, 1)
        if left and max(v[0] for v in left.values()) > LEFT_OVER:
            raise Stuck('too_deep')
        return {
            'frames': sorted(moved),
            'cm': max(by.length for by in moved.values()) * 100,
            'issue': worst,
            'depth': first[worst][0] * 100,
            'limb': limb,
        }

    return work


# ---------- Floating things ----------


def surface_under(o, skip, depsgraph):
    """The height of the highest surface a thing stands on or nearly does, under its footprint; None when there is nothing. Looked for
    from a little inside the thing, so that one sunk into the floor finds the floor's top and not what is below it"""
    z = bottom(o, depsgraph)
    high = world_box(o)
    above = min(SETTLE, max(0.05, (high[1].z - high[0].z) * 0.9))
    bounds = list(P.surface_bounds(bpy.context.scene.objects, depsgraph, skip))
    found = []
    for u in (0.1, 0.5, 0.9):
        for v in (0.1, 0.5, 0.9):
            p = footprint(o, u, v)
            at = Vector((p.x, p.y, z))
            hit = P.surface_hit(bounds, at, above)[0]
            if hit is not None:
                found.append(hit)
    return max(found, default=None)


def thing_down(thing):
    """Put a thing down on the surface under it, or on the lowest floor when there is nothing under it"""

    def work(preview):
        if not S.is_still(*S.parts(thing)):
            raise Stuck('thing_moves')
        scene = bpy.context.scene
        depsgraph = bpy.context.evaluated_depsgraph_get()
        from ..work.editing import dependents  # it imports this module's neighbours

        people = S.people_names()
        # what lies on the thing is not under it
        skip = people | {x.name for o in (thing, *dependents(thing, people)) for x in S.parts(o)}
        under = surface_under(thing, skip, depsgraph)
        if under is None:
            others = [
                bottom(o, depsgraph, [o])
                for o in scene.objects
                if o.type == 'MESH' and o.name not in skip and not o.hide_render
            ]
            under = min(others) if others else None
        yield 1, 1
        if under is None:
            raise Stuck('nothing_under')
        by = bottom(thing, depsgraph) - under
        if abs(by) < 0.005:
            raise Stuck('nothing_off')
        S.slide(thing, Vector((0, 0, -by)))
        bpy.context.view_layer.update()
        return {'frames': list(range(scene.frame_start, scene.frame_end + 1)), 'cm': by * 100, 'label': thing.name}

    return work


# ---------- A person in the wrong place ----------


def mover_of(root, rig):
    """What a whole person is moved by, and so what a preview must be able to put back: the standard rig, else the root object"""
    return rig if rig and P.is_standard(rig) else root


def feet_at(rig, root=None):
    """The point on the floor between the feet, on the frame of now. Somebody without the standard rig (root: the person) may be metres away
    from where their rig stands: there it is the middle of what the body stands on"""
    if P.is_standard(rig):
        a, b = (rig.matrix_world @ rig.pose.bones[k].matrix.translation for k in ('foot_ik.L', 'foot_ik.R'))
        return (a + b) / 2
    meshes, depsgraph = P.body_meshes(root) if root else [], bpy.context.evaluated_depsgraph_get()
    # the body, and not a stick or a bag that hangs on it
    meshes = [o for o in meshes if any(m.type == 'ARMATURE' for m in o.modifiers)] or meshes
    points = [p for o in meshes if len(p := world_points(o, depsgraph))]
    if not points:
        return None
    points = np.concatenate(points)
    low = points[:, 2].min()
    under = points[points[:, 2] < low + SOLES]
    x, y, _ = (under.min(axis=0) + under.max(axis=0)) / 2
    return Vector((x, y, low))


def _over_floor(root, rig, skip, still):
    """How far the person is above what carries them, as pose_tools.gap; but between the feet inside something solid (a platform they were
    moved into), how far below its top: the floor under it is nearer and would do for the feet"""
    scene, depsgraph = bpy.context.scene, bpy.context.evaluated_depsgraph_get()
    low, at = lowest_point(P.body_meshes(root), depsgraph), feet_at(rig, root)
    if low is not None and at is not None:
        start = Vector((at.x, at.y, low.z + 0.03))
        for e, lo, hi in P.surface_bounds(scene.objects, depsgraph, skip, still):
            if not (np.all(np.array(start) > lo) and np.all(np.array(start) < hi)):
                continue
            back = e.matrix_world.inverted_safe()
            hit, p, normal, _ = e.ray_cast(back @ start, back.to_3x3() @ Vector((0, 0, 1)))
            if hit and (back.transposed().to_3x3() @ normal).normalized().z > P.FLAT:  # from inside, out of its top
                return low.z - (e.matrix_world @ p).z
    return P.gap(scene, root, skip, still)


def person_to(root, rig, by, start=None):
    """Move the person along the floor by a vector: the whole shot (start None), or from the frame start on, coming smoothly over the
    frames before it. When the new place is higher or lower, the person goes with it"""

    def work(preview):
        scene = bpy.context.scene
        here = scene.frame_current
        flat = Vector((by.x, by.y, 0))
        if flat.length < 0.005:
            raise Stuck('nothing_off')
        last = scene.frame_end
        if start is None:
            weights = {f: 1.0 for f in range(scene.frame_start, last + 1)}
        else:
            bounds = _bounds()
            lo, hi = bounds(start) if bounds else (scene.frame_start, last)
            weights = _eased([(start, hi)], 0, _ease_for(flat.length), lo, hi)
        # the floor before and after: only what it is higher or lower by is followed, so that a jump stays as high as it was
        full = [f for f, w in weights.items() if w == 1]
        asked = {full[round(i * (len(full) - 1) / (FLOOR_ASKED - 1))] for i in range(FLOOR_ASKED)} | (
            {here} & set(full)
        )
        skip, still = S.people_names(), {}

        def gaps():
            out = {}
            for f in sorted(asked):
                scene.frame_set(f)
                out[f] = _over_floor(root, rig, skip, still)
            return out

        before = gaps()
        shift(root, rig, {f: flat * w for f, w in weights.items()})
        yield 1, 2
        after = gaps()
        both = [f for f in asked if before[f] is not None and after[f] is not None]
        standing = [f for f in both if abs(before[f]) < STANDS]
        step = [after[f] - before[f] for f in standing or both]
        off = float(np.median(step)) if step else 0.0
        if FOLLOW_FLOOR[0] < abs(off) < FOLLOW_FLOOR[1]:
            shift(root, rig, {f: Vector((0, 0, -off * w)) for f, w in weights.items()})
        scene.frame_set(here)
        yield 2, 2
        return {'frames': sorted(weights), 'cm': flat.length * 100, 'issue': start}

    return work


def thing_to(thing, at):
    """Put a thing that stands still with the middle of its foot on a point of a surface"""
    foot = footprint(thing)
    by = Vector((at.x - foot.x, at.y - foot.y, at.z - bottom(thing)))
    thing.matrix_world = Matrix.Translation(by) @ thing.matrix_world
    bpy.context.view_layer.update()
