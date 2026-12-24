"""Things of the room and what stands on or beside them: replaced, put against a neighbour, raised; and the list of models."""

from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from .. import flow, model, work
from ..packcheck import Stop
from ..scene import contact_fixes as CF, fixes, models, pose_tools as P, scene_tools as S
from ..scene.geometry import footprint, inverse, world_box
from ..scene.people import rig_of
from .limbs import support_gap


def replace_thing(o, key):
    old_size = S.size_of(o)
    obj = models.make(flow.bundle, key, o.matrix_world.translation.copy(), o.matrix_world.to_euler().z)
    if obj is None:
        return work.tell('model_gone')
    size = S.size_of(obj)
    obj.scale.x = old_size[0] / max(size[0], 0.001)
    obj.scale.y = old_size[1] / max(size[1], 0.001)
    bpy.context.view_layer.update()
    lo, hi = S.box_of(o)
    mid = o.matrix_world @ ((lo + hi) * 0.5)
    obj.location.xy = mid.xy
    obj.location.z += S.bottom(o) - S.bottom(obj)
    bpy.context.view_layer.update()
    for child in list(o.children):  # what hangs on it stays where it is
        place = child.matrix_world.copy()
        child.parent = obj
        child.matrix_parent_inverse = inverse(obj.matrix_world)
        child.matrix_world = place
    S.remove(o)
    work.choose_thing(obj)
    model.now.page = ''
    work.step('Replace prop')


def align(o, target):
    if target is None or target == o or target.type != 'MESH':
        raise Stop('选择相邻物体或墙壁。', 'Choose a different wall or neighbor.')
    S.turn_upright(o, target.matrix_world.to_euler().z - o.matrix_world.to_euler().z)
    bpy.context.view_layer.update()
    inv = inverse(target.matrix_world)
    corners = [inv @ o.matrix_world @ Vector(c) for c in o.bound_box]
    lo, hi = S.box_of(target)
    delta = min(
        (abs(d), i, d) for i in (0, 1) for d in (hi[i] - min(c[i] for c in corners), lo[i] - max(c[i] for c in corners))
    )
    o.matrix_world = Matrix.Translation(target.matrix_world.col[delta[1]].xyz * delta[2]) @ o.matrix_world
    work.step('Align to neighbor')


ON_TOP = 0.035  # metres: a thing whose foot is this close to the top of another stands on it (and a foot on a support)
ON_TOP_EDGE = 0.01  # metres: and may stand out this far over its edge


def dependents(o, people=None):
    """The things standing on o. people: scene_tools.people_names(), when the caller has it"""
    inv = inverse(o.matrix_world)
    lo, hi = S.box_of(o)
    top = world_box(o)[1].z
    size = [max(o.matrix_world.col[i].to_3d().length, 1e-6) for i in range(3)]
    up = max(
        range(3), key=lambda i: abs(o.matrix_world.col[i].z) / size[i]
    )  # the axis that points up now, however it lies
    sides = [i for i in range(3) if i != up]
    edge = [ON_TOP_EDGE / s for s in size]
    people = S.people_names() if people is None else people
    out = []
    for other in bpy.context.scene.objects:
        if other == o or not S.movable(other, people):
            continue
        foot = footprint(other)
        p = inv @ Vector((foot.x, foot.y, top))
        if abs(S.bottom(other) - top) < ON_TOP and all(lo[i] - edge[i] <= p[i] <= hi[i] + edge[i] for i in sides):
            out.append(other)
    return out


def move_support(o, carry, amount):
    s = bpy.context.scene
    props = [o, *(dependents(o) if carry else [])]
    if any(t.parent or t.animation_data or t.constraints for t in props):
        raise Stop('请选择静止的独立物体。', 'Choose a static surface with independent static props.')
    frames = list(range(s.frame_start, s.frame_end + 1))
    actors = []
    if carry:
        for person in model.now.people:
            root = s.objects.get(person.object)
            rig = rig_of(root)
            if rig and P.is_standard(rig):
                actors.append((root, rig))

    def change(p):
        contact_frames = {rig: {} for _, rig in actors}
        for i, f in enumerate(frames):
            s.frame_set(f)
            for root, rig in actors:
                for side in 'LR':
                    gap = support_gap(root, rig, side, o.name)
                    if gap is not None and abs(gap) <= ON_TOP:
                        contact_frames[rig][f] = amount
                        break
            yield i + 1, len(frames)
        names = [x.name for x in props]
        for root, rig in actors:
            if contact_frames[rig]:
                # the person rises with the support where they stand on it, and comes and goes smoothly around those frames: a rise in
                # one frame would be a jump for the checker
                eased = CF._eased(
                    CF._runs(contact_frames[rig]),
                    0,
                    CF._ease_for(abs(amount)),
                    s.frame_start,
                    s.frame_end,
                    CF._bounds(),
                )
                fixes._raise(root, rig, {f: amount * w for f, w in eased.items()})
                names.append(root.name)
        for item in props:
            item.location.z += amount
        return dict(frames=frames, label=', '.join(names))

    work.preview('support', props + [rig for _, rig in actors], change)


def _with_thing(call):
    """A button for the thing being worked on"""

    def wrapped(context, arg):
        o = work.chosen()
        return call(o, context, arg) if o else work.unmet()

    return wrapped


@_with_thing
def _replace(o, context, arg):
    replace_thing(o, arg)


@_with_thing
def _align(o, context, arg):
    align(o, context.scene.objects.get(context.window_manager.studio_target))


@_with_thing
def _carry(o, context, arg):
    move_support(o, arg == 'all', context.window_manager.studio_cm / 100)


# ---------- The list of models ----------


def _favorite(context, arg):
    m = model.now
    m.favorites = [x for x in m.favorites if x != arg] if arg in m.favorites else [*m.favorites, arg]
    flow.keep(favorites=m.favorites)


def _approve_model(context, arg):
    m = model.now
    name = Path(m.staged[1].get('from', '')).stem
    models.accept(flow.bundle, m.staged)
    m.staged = None
    work.tell('model_added', name=name)


def _discard_model(context, arg):
    m = model.now
    m.staged[0].cleanup()
    m.staged = None


ACTIONS = {
    'replace': _replace,
    'align': _align,
    'carry': _carry,
    'catalog': work.sets('sort'),
    'unit': work.sets('unit'),
    'favorite': _favorite,
    'approve_model': _approve_model,
    'discard_model': _discard_model,
}
