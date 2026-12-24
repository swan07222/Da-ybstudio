"""work.py's room: its things, the clipping page, and things and people put in their place."""

from __future__ import annotations

import math

import bpy
from mathutils import Vector

from .. import flow, look, model
from ..scene import contact_fixes as CF, fixes, frames as F, pose_tools as P, scene_tools as S
from ..scene.preview import directly
from .. import work


# ---------- Things ----------


def chosen():
    """The thing being worked on"""
    m = model.now
    o = bpy.data.objects.get(m.thing) if m.thing else None
    return o if o and S.movable(o) else None


def picked():
    """What the X, Y and Z arrows move: on Camera the camera, else the thing chosen in the picture (also one that moves by itself)"""
    if bpy.context.window_manager.m3ds_tab == 'camera':
        camera = bpy.context.scene.camera
        # a locked camera is not moved by any button, the arrows included
        return camera if S.draggable(camera) and not bpy.context.window_manager.studio_lock else None
    m = model.now
    o = bpy.data.objects.get(m.thing) if m.thing else None
    return o if S.draggable(o) else None


def choose_thing(o):
    from .. import ui

    model.now.thing = o.name if o else ''
    ui.mark({o} if o else set())


def _middle():
    """(where the people are, height of the floor there)"""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    spots = []
    for p in model.now.people:
        root = bpy.data.objects.get(p.object)
        low = P._low(P.body_meshes(root), depsgraph) if root else None
        if low is not None:
            under = P.surface(scene, depsgraph, low, S.people_names())
            spots.append(Vector((low.x, low.y, low.z if under is None else under)))
    if not spots:
        return Vector(), 0.0
    return sum(spots, Vector()) / len(spots), min(p.z for p in spots)


def _walked():
    """Generator: the lowest points of everybody on a dozen frames: the room has to hold them all"""
    scene, here, points = bpy.context.scene, work.frame(), []
    frames = range(scene.frame_start, scene.frame_end + 1, max(1, (scene.frame_end - scene.frame_start) // 12))
    try:
        for i, f in enumerate(frames, 1):
            scene.frame_set(f)
            depsgraph = bpy.context.evaluated_depsgraph_get()
            for p in model.now.people:
                root = bpy.data.objects.get(p.object)
                low = P._low(P.body_meshes(root), depsgraph) if root else None
                points += [low] if low is not None else []
            yield i, len(frames)
    finally:
        scene.frame_set(here)
    return points


def make_room():
    if flow.can_change():
        work.slow(_walked(), _room)


def _room(points):
    wm, scene = bpy.context.window_manager, bpy.context.scene
    _, floor = _middle()
    made = S.make_room(
        scene, wm.m3ds_room[0], wm.m3ds_room[1], wm.m3ds_room[2], wm.m3ds_door, wm.m3ds_window, points, floor
    )
    work.step('Make a room')
    choose_thing(made[0])
    model.now.page = ''
    work.tell('room_made')


def next_thing():
    choose_thing(None)


def turn_thing(by):
    o = chosen()
    if o:
        S.turn_upright(o, math.radians(by))
        bpy.context.view_layer.update()
        work.step('Turn')


def removable():
    """The thing chosen, if it may be taken out: anything of the room but the camera, also a model of many parts or one that moves"""
    m = model.now
    o = bpy.data.objects.get(m.thing) if m.thing else None
    return o if S.draggable(o) and o.type != 'CAMERA' and o != bpy.context.scene.camera else None


def drop_thing():
    if (
        model.now.step != 3 or bpy.context.window_manager.m3ds_tab != 'room' or not look.is_simple()
    ):  # the Delete key: only on Room
        return
    o = removable()
    if o:
        for child in reversed(o.children_recursive):
            S.remove(child)
        S.remove(o)
        choose_thing(None)
        work.step('Remove thing')
        work.tell('thing_gone')


def copy_thing():
    o = chosen()
    if o:
        new = _copy_of(o)
        new.location += o.matrix_world.to_3x3().col[0].normalized() * (S.size_of(o)[0] + 0.1)
        bpy.context.view_layer.update()
        choose_thing(new)
        work.step('Copy thing')


def _copy_of(o, parent=None):
    """A copy of a thing with all that hangs on it"""
    new = o.copy()
    if o.data is not None:
        new.data = o.data.copy()
    bpy.context.scene.collection.objects.link(new)
    if parent is not None:
        new.parent = parent  # the place on its parent is copied with it
    for child in o.children:
        _copy_of(child, new)
    return new


# ---------- Clipping, things in the air, people in the wrong place ----------


def _card(*ids):
    m = model.now
    card = m.cards[m.card] if m.cards and 0 <= m.card < len(m.cards) else None
    return card if card and card.id in ids else None


CLIPPING = ('penetration', 'penetration_implausible')


def clip_measure():
    """What the clipping page shows: who is inside what, on which frames, how deep at worst. From the open problem card, or else
    from the person being worked on and the chosen thing"""
    m = model.now
    card = _card(*CLIPPING)
    if card:
        root, thing, part = bpy.data.objects.get(card.who or ''), bpy.data.objects.get(card.object or ''), card.part
    else:
        root, _ = work.who()
        thing, part = chosen(), None
    m.clip = None
    if not root or not thing or flow.working():
        return
    at = card.frame if card else None

    def measured(clip):
        if m.page != 'clip':
            return  # the tasker went on meanwhile
        m.clip = clip
        if clip and clip['frames']:
            goto(clip['worst'])

    if at is not None:
        m.clip = CF.describe(root, thing, part, at, frames=[at])  # this frame at once, the others in a moment
    work.slow(CF.describe_steps(root, thing, part, at), measured)


def clip_thing():
    m = model.now
    info = getattr(m, 'clip', None)
    thing = bpy.data.objects.get(info['thing']) if info else None
    if thing is None:
        return work.tell('clip_none')
    if not S.movable(thing):
        return work.tell('thing_moves')
    group = CF.thing_group(thing)
    roots = [r for p in m.people if (r := bpy.data.objects.get(p.object))]
    work.preview('clip_thing', group, CF.thing_out(thing, roots), _card(*CLIPPING))


def clip_person(which):
    """which: mover (the person named by the problem), limb (only their hand or foot), other (the other person)"""
    m = model.now
    info = getattr(m, 'clip', None)
    if not info:
        return work.tell('clip_none')
    name = info['other'] if which == 'other' else info['mover']
    root = bpy.data.objects.get(name or '')
    rig = CF.rig_of(root)
    if root is None:
        return work.tell('clip_none')
    if which == 'other':
        colliders = P.body_meshes(bpy.data.objects[info['mover']])
    else:
        colliders = [o for n in info['colliders'] if (o := bpy.data.objects.get(n))]
    limb = info['limb'] if which == 'limb' else None
    work.preview(
        'clip_person', [CF.mover_of(root, rig)], CF.person_out(root, rig, colliders, None, limb), _card(*CLIPPING)
    )


def thing_down():
    """Put the thing of the open card, or the chosen thing, on the surface under it"""
    card = _card('object_floating')
    o = bpy.data.objects.get(card.object) if card and card.object else chosen()
    if o is None:
        return work.tell('choose_thing_first')
    if not S.movable(o):
        return work.tell('thing_moves')
    work.preview('thing_down', [o], CF.thing_down(o), card)


def goto(f):
    bpy.context.scene.frame_set(f)


def place_at(kind, p):
    """A click on the video picture: the person's feet, or the chosen thing, go to that point of the floor"""
    if kind == 'thing':
        o = chosen()
        if o is None:
            return work.tell('choose_thing_first')
        CF.thing_to(o, p)
        work.step('Place thing at the video')
        return work.tell('thing_put')
    root, rig = work.who()
    if root is None:
        return
    at = CF.feet_at(CF.rig_of(root))
    if at is None:
        return work.tell('cannot_pose')
    start = None if bpy.context.window_manager.m3ds_place == 'whole' else work.frame()
    work.preview(
        'place_person',
        [CF.mover_of(root, rig)],
        CF.person_to(root, CF.rig_of(root), p - at, start),
        _card('alignment_iou'),
    )


NUDGE = 0.1  # metres a press of an arrow moves the person
TURN = 15  # degrees a press of Turn left or Turn right turns the person


def turn_person(way):
    """left, right: the whole person turns where they stand, about the upright line through the hips (one step for Ctrl+Z). The whole
    shot or from this frame on, as for the arrows; only the person changes, never the camera"""
    root, rig = work.who()
    if root is None or m_busy():
        return
    if not P.is_standard(rig):
        return work.tell('cannot_turn')
    start = None if bpy.context.window_manager.m3ds_place == 'whole' else work.frame()

    def change(preview):
        frames = P.turn_person(rig, math.radians(TURN if way == 'left' else -TURN), start)
        yield 1, 1
        return {'frames': frames}

    try:
        directly([rig], change, F.protected())
    except fixes.Stuck as stuck:
        return work.tell(str(stuck))
    work.step('Turn person')
    work.tell('person_turned')


def nudge_person(way):
    """left, right, near, far as seen from the camera: the person moves along the floor at once (one step for Ctrl+Z)"""
    root, _ = work.who()
    if root is None or m_busy():
        return
    rig = CF.rig_of(root)
    c = bpy.context.scene.camera
    side = c.matrix_world.to_3x3().col[0].to_3d() if c else Vector((1, 0, 0))
    ahead = -c.matrix_world.to_3x3().col[2].to_3d() if c else Vector((0, 1, 0))
    side.z = ahead.z = 0
    by = {'left': -side, 'right': side, 'near': -ahead, 'far': ahead}[way].normalized() * NUDGE
    start = None if bpy.context.window_manager.m3ds_place == 'whole' else work.frame()
    try:
        notes = directly([CF.mover_of(root, rig)], CF.person_to(root, rig, by, start), F.protected()).get('notes')
    except fixes.Stuck as stuck:
        return work.tell(str(stuck))
    work.step('Move person on the floor')
    if notes:  # what it left alone, or runs into now
        return work.tell(notes[0][0], **notes[0][1])
    work.tell('person_moved')


def m_busy():
    return model.now.preview is not None or model.now.progress is not None
