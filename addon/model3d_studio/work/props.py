"""Things of the room and what stands on or beside them: replaced, put against a neighbour, raised; and the list of models."""

from __future__ import annotations

from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from .. import flow, model, work
from ..packcheck import Stop
from ..scene import contact_fixes as CF, fixes, models, pose_tools as P, scene_tools as S
from ..scene.geometry import inverse
from ..scene.people import rig_of
from ..scene.standing import ON_TOP, dependents
from .limbs import support_gap


def replace_thing(o, key):
    """A ready-made model in the place and the size of a thing. What hangs on a mesh stays where it is; a thing of parts goes with all of them"""
    meshes = [o] if o.type == 'MESH' else S.parts(o)
    old_size = S.size_of(o, meshes)
    obj = models.make(flow.bundle, key, o.matrix_world.translation.copy(), o.matrix_world.to_euler().z)
    if obj is None:
        return work.tell('model_gone')
    size = S.size_of(obj)
    obj.scale.x = old_size[0] / max(size[0], 0.001)
    obj.scale.y = old_size[1] / max(size[1], 0.001)
    bpy.context.view_layer.update()
    lo, hi = S.box_of(o, meshes)
    mid = o.matrix_world @ ((lo + hi) * 0.5)
    obj.location.xy = mid.xy
    obj.location.z += S.bottom(o, meshes=meshes) - S.bottom(obj)
    bpy.context.view_layer.update()
    for child in list(o.children) if o.type == 'MESH' else ():
        place = child.matrix_world.copy()
        child.parent = obj
        child.matrix_parent_inverse = inverse(obj.matrix_world)
        child.matrix_world = place
    work.remove_thing(o)
    work.choose_thing(obj)
    model.now.page = ''
    work.step('Replace prop')


def align(o, target):
    meshes = S.parts(o)
    if target is None or target == o or target in meshes or not S.parts(target):
        raise Stop('选择相邻物体或墙壁。', 'Choose a different wall or neighbor.')
    S.turn_upright(o, target.matrix_world.to_euler().z - o.matrix_world.to_euler().z)
    bpy.context.view_layer.update()
    inv = inverse(target.matrix_world)
    corners = [inv @ x.matrix_world @ Vector(c) for x in meshes for c in x.bound_box]
    lo, hi = S.box_of(target)
    delta = min(
        (abs(d), i, d) for i in (0, 1) for d in (hi[i] - min(c[i] for c in corners), lo[i] - max(c[i] for c in corners))
    )
    o.matrix_world = Matrix.Translation(target.matrix_world.col[delta[1]].xyz * delta[2]) @ o.matrix_world
    work.step('Align to neighbor')


def move_support(o, carry, amount):
    s = bpy.context.scene
    props = [o, *(dependents(o) if carry else [])]
    if not S.is_still(*(x for t in props for x in (t, *S.parts(t)))):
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
        names = [work.thing_name(x.name) for x in props]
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
                names.append(model.now.names().get(root.name, root.name))
        for item in props:
            S.slide(item, Vector((0, 0, amount)))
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
