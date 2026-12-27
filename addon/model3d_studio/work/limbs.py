"""Fine moves and contact of one hand, foot or the hips: nudges, pins, supports, seats, and a limb that follows a thing."""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .. import look, model, work
from ..packcheck import Stop
from ..scene import fixes, frames as F, pose_tools as P, scene_tools as S
from ..scene.geometry import inverse
from ..texts import pick


def handle_name(key):
    names = {
        'hand_ik': ('手', 'hand'),
        'foot_ik': ('脚', 'foot'),
        'master': ('全身', 'Body'),
        'pelvis': ('胯', 'Hips'),
        'head': ('头', 'Head'),
        'chest': ('胸', 'Chest'),
        'forearm': ('肘', 'elbow'),
        'shin': ('膝', 'knee'),
    }
    part, _, side = key.partition('.')
    return (pick(('左', 'Left ')) if side == 'L' else pick(('右', 'Right ')) if side else '') + pick(
        names.get(part, (key, key))
    )


def check_span(a, b):
    if a > b or F.conflict(a, b):
        raise Stop('请避开切镜和受保护的姿势。', 'Choose frames within one cut, away from protected poses.')


def point(rig, bone):
    return rig.matrix_world @ rig.pose.bones[bone].head


def place(rig, bone, target):
    pb = rig.pose.bones[bone]
    matrix = pb.matrix.copy()
    matrix.translation = inverse(rig.matrix_world) @ target
    pb.matrix = matrix


def keep_pins(rig, before):
    """Every pinned hand and foot back at its place. One that cannot reach it: everything as before, and its name; else ''"""
    for key, pos in model.now.pins.get(rig.name, {}).items():
        bpy.context.view_layer.update()
        upper, lower, _ = next(t for t in P.CHAINS if t[-1] == key)
        u, lower_bone = (rig.pose.bones[P.LIMBS[k]] for k in (upper, lower))
        if (inverse(rig.matrix_world) @ pos - u.head).length > u.length + lower_bone.length + 0.003:
            P.put(rig, before)
            return key
        place(rig, key, pos)
    return ''


def apply_part(rig, before, mode):
    arms = ('upper_arm', 'forearm', 'hand_ik')
    legs = ('thigh', 'shin', 'foot_ik')
    for (bone, attr), value in before.items():
        keep = (
            mode == 'all'
            or (mode == 'upper' and bone.startswith((*arms, 'chest', 'head')))
            or (mode == 'lower' and bone.startswith((*legs, 'pelvis')))
            or (mode in ('L', 'R') and bone.endswith('.' + mode) and bone.startswith(arms))
            or (mode in ('legL', 'legR') and bone.endswith('.' + mode[-1]) and bone.startswith(legs))
        )
        if not keep:
            setattr(rig.pose.bones[bone], attr, value)
    bpy.context.view_layer.update()


def nudge(rig, bone, step, swivel=False):
    check_span(work.frame(), work.frame())
    wm = bpy.context.window_manager
    before = P.values(rig)
    if swivel and bone in P.ENDS:
        drag = object.__new__(P.Drag)
        drag.rig, drag.bone = rig, bone
        drag.start = {b: rig.pose.bones[b].matrix.copy() for b in P.BONES}
        drag._swivel(math.radians(wm.studio_angle * step))
    elif work.pinned(rig, bone):
        return
    elif bone in P.PLACED:
        axis = Vector((0, 0, 1))
        if wm.studio_axis == 'depth':
            axis = -look.areas()['view'].spaces.active.region_3d.view_matrix.inverted().col[2].xyz
        elif wm.studio_axis == 'side':
            axis = look.areas()['view'].spaces.active.region_3d.view_matrix.inverted().col[0].xyz
        place(rig, bone, point(rig, bone) + axis.normalized() * (wm.studio_cm / 100 * step))
    else:
        raise Stop('请选择手、脚、胯或全身。', 'Select a hand, foot, hips or body.')
    if keep_pins(rig, before):
        raise Stop('固定点超出手脚可达范围。', 'Pinned limb cannot reach. Reduce the move.')
    return work._changed(rig, before, 'Precision move')


def foot_meshes(meshes, side):
    name = '左' if side == 'L' else '右'
    return [o for o in meshes if o.name.endswith((name + '小腿', name + '脚'))]


def foot_low(rig, side, meshes, deps):
    low = P._low(meshes, deps) if meshes else None
    return low if low is not None else point(rig, 'foot_ik.' + side)


def all_but(thing):
    """The names of all objects but those a thing is made of"""
    return {o.name for o in bpy.context.scene.objects} - {o.name for o in (S.parts(thing) if thing else ())}


def support_gap(root, rig, side, support):
    scene = bpy.context.scene
    deps = bpy.context.evaluated_depsgraph_get()
    low = foot_low(rig, side, foot_meshes(P.body_meshes(root), side), deps)
    skip = all_but(scene.objects.get(support)) if support else S.people_names()
    z = P.surface(scene, deps, low, skip, 1.0)
    return low.z - z if z is not None else None


def measure(root, rig, wm):
    gaps = {side: support_gap(root, rig, side, getattr(wm, 'studio_support_' + side.lower())) for side in 'LR'}
    model.now.measure = gaps
    return gaps


def offset_work(rig, bone, a, b, kind, obj=None, target=None):
    """Bake per-frame targets relative to master, with unchanged keys either side."""

    def run(p):
        s = bpy.context.scene
        here, table, points = work.frame(), {}, []
        first, last = max(s.frame_start, a - 1), min(s.frame_end, b + 1)
        for f in range(first, last + 1):
            s.frame_set(f)
            at = point(rig, bone)
            if a <= f <= b:
                if kind == 'anchor':
                    at = obj.matrix_world @ target
                elif kind == 'foot':
                    gap = support_gap(work.who()[0], rig, bone[-1], target)
                    if gap is None:
                        raise fixes.Stuck('nothing_under')
                    at.z -= gap
                else:
                    at += rig.matrix_world.to_quaternion() @ target
                points.append((f, at))
            home = rig.pose.bones['master'].matrix @ inverse(P._rest(rig, 'master')) @ P._rest(rig, bone)
            table[f] = {(bone, 'location'): inverse(home) @ (inverse(rig.matrix_world) @ at)}
            yield f - first + 1, last - first + 1
        P.write(rig, table, 'LINEAR')
        s.frame_set(here)
        return {'frames': list(range(a, b + 1)), 'label': handle_name(bone)}

    return run


def _cycle(context, arg):
    from ..picture import HANDLES

    wm, (_, rig) = context.window_manager, work.who()
    available = [key for key in HANDLES if rig and key in rig.pose.bones]
    if available:
        i = available.index(wm.studio_handle) if wm.studio_handle in available else -1
        wm.studio_handle = available[(i + 1) % len(available)]


@work.needs_rig
def _nudge(root, rig, context, arg):
    nudge(rig, context.window_manager.studio_handle, int(arg))


@work.needs_rig
def _swivel(root, rig, context, arg):
    nudge(rig, context.window_manager.studio_handle, int(arg), True)


@work.needs_rig
def _pin(root, rig, context, arg):
    bone, pins = context.window_manager.studio_handle, model.now.pins.setdefault(rig.name, {})
    if bone in pins:
        del pins[bone]
    else:
        pins[bone] = point(rig, bone)


@work.needs_rig
def _measure(root, rig, context, arg):
    measure(root, rig, context.window_manager)


def _target(context):
    """The thing named in the field of the contact drawer"""
    return context.scene.objects.get(context.window_manager.studio_target)


@work.needs_rig
def _seat(root, rig, context, arg):
    s, wm, f, target = context.scene, context.window_manager, work.frame(), _target(context)
    if work.outside():
        return
    if target is None:
        raise Stop('请先选择座椅。', 'Select a seat first.')

    def seat(p):
        check_span(f, f)
        before = P.values(rig)
        if not P.sit(s, root, rig, all_but(target)):
            raise fixes.Stuck('no_seat')
        P.commit(rig, f, before)
        bpy.context.view_layer.update()
        gaps = measure(root, rig, wm)
        label = f'Z {point(rig, "pelvis").z:.2f} m · ' + ' / '.join(
            f'{x * 100:.1f} cm' if x is not None else '?' for x in gaps.values()
        )
        yield 1, 1
        return dict(frames=list(range(s.frame_start, s.frame_end + 1)), label=label)

    work.preview('contact', [rig], seat)


@work.needs_rig
def _anchor_point(root, rig, context, arg):
    """The contact point of a thing: the one typed (arg), or where the limb is now"""
    wm, target = context.window_manager, _target(context)
    if target:
        at = Vector(wm.studio_world) if arg else point(rig, wm.studio_handle)
        model.now.anchor = target.name, inverse(target.matrix_world) @ at


def _contact(kind, choose):
    """A button that moves a hand or foot on every frame of the range. choose(context, arg): (the bone, its goal), see offset_work"""

    @work.needs_rig
    def call(root, rig, context, arg):
        a, b = work.span()
        check_span(a, b)
        bone, goal = choose(context, arg)
        if bone not in P.ENDS:
            raise Stop('请选择手或脚。', 'Choose a hand or foot.')
        work.preview('contact', [rig], offset_work(rig, bone, a, b, kind, _target(context), goal))

    return call


def _on_support(context, side):
    return 'foot_ik.' + side, getattr(context.window_manager, 'studio_support_' + side.lower())


def _on_anchor(context, arg):
    target, (name, spot) = _target(context), model.now.anchor
    if not target or name != target.name:
        raise Stop('先选择物体并记录接触点。', 'Choose a prop and record a contact point first.')
    return context.window_manager.studio_handle, spot


def _up_or_down(context, arg):
    wm = context.window_manager
    by = Vector((0, 0, wm.studio_cm * int(arg) / 100))
    model.now.last_offset = by.copy()
    return wm.studio_handle, by


def _once_more(context, arg):
    return context.window_manager.studio_handle, model.now.last_offset.copy()


ACTIONS = {
    'cycle': _cycle,
    'handle': work.sets('handle'),
    'axis': work.sets('axis'),
    'part': work.sets('proportion'),
    'nudge': _nudge,
    'swivel': _swivel,
    'pin': _pin,
    'measure': _measure,
    'seat': _seat,
    'anchor_point': _anchor_point,
    'anchor': _contact('anchor', _on_anchor),
    'foot': _contact('foot', _on_support),
    'offset': _contact('offset', _up_or_down),
    'reuse': _contact('reuse', _once_more),
}
