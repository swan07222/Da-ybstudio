"""work.py's room: its things, the clipping page, and things and people put in their place."""

from __future__ import annotations

import math
import re

import bpy
from mathutils import Vector

from .. import flow, look, model
from ..scene import contact_fixes as CF, fixes, frames as F, models, pose_tools as P, scene_tools as S
from ..scene.preview import directly
from ..texts import TEXTS, pick
from ..texts.things import WORDS
from .. import work


# ---------- Things ----------


def _marked():
    """What was chosen in the picture, whatever can be done with it"""
    return bpy.data.objects.get(model.now.thing) if model.now.thing else None


def chosen():
    """The thing being worked on"""
    o = _marked()
    return o if o and S.movable(o) else None


def picked():
    """What the X, Y and Z arrows move: on Camera the camera, else the thing chosen in the picture (also one that moves by itself)"""
    if bpy.context.window_manager.m3ds_tab == 'camera':
        camera = bpy.context.scene.camera
        # a locked camera is not moved by any button, the arrows included
        return camera if S.draggable(camera) and not bpy.context.window_manager.studio_lock else None
    o = _marked()
    return o if S.draggable(o) else None


def why_not(o):
    """Why an object of the picture is not chosen or removed: the key of the answer"""
    if o is None:
        return 'choose_thing_first'
    held = S.holders()
    return 'holds_someone' if o.name in held or o.parent and o.parent.name in held else 'locked'


def choose_thing(o):
    from .. import ui

    model.now.thing = o.name if o else ''
    ui.mark({o, *S.parts(o)} if o else set())


def has_sides(o):
    """May one side of it be pulled: it is a mesh of its own, not only an object that holds others together"""
    return o.type == 'MESH'


# what other programs put round the words of a name: obj_08_auto_armchair_0, table_leg_0_82, Cube.001
NUMBERS = re.compile(r'^obj(_\d+)*(_auto)?(_|$)|([_. -]+\d+)+$')


def thing_name(name):
    """What the screen calls the thing that an object of this name is, or is a part of"""
    return pick(thing_names(name))


def thing_names(name):
    """[zh, en] of a thing: its model, its kind, or the words of its name in the file. A word that is known is said in Chinese too"""
    o = bpy.data.objects.get(name)
    if o:
        o = S.thing_of(o)
        name = o.name
        named = o.get(models.MODEL) and models.name_of(flow.bundle, o)
        if named or o.get(S.KIND):
            return named or TEXTS[o[S.KIND]]
    words = NUMBERS.sub('', name).replace('_', ' ').strip()
    key = words.lower().replace(' ', '_')
    if key in S.SIZES:
        return TEXTS[key]
    known = models.by_id(flow.bundle, 'library/' + key) if flow.bundle else None
    word = words[:1].upper() + words[1:] or name
    return known['name'] if known else (WORDS.get(key, word), word)


def _named(change):
    """A change of things, told with the names the screen uses"""

    def run(p):
        facts = yield from change(p)
        facts['label'] = ', '.join(thing_name(o.name) for o in p.owners)
        for _, values in facts.get('notes', ()):
            if 'things' in values:
                values['name'] = ', '.join(dict.fromkeys(map(thing_name, values['things'])))
        return facts

    return run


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
    o = _marked()
    return o if S.draggable(o) and o.type != 'CAMERA' and o != bpy.context.scene.camera else None


def drop_thing():
    m = model.now
    # the Delete key: only on Room, and not while the next click puts something down
    if m.step != 3 or bpy.context.window_manager.m3ds_tab != 'room' or m.placing or not look.is_simple():
        return
    o = removable()
    if o is None:
        return work.tell(why_not(_marked()))
    remove_thing(o)
    choose_thing(None)
    work.step('Remove thing')
    work.tell('thing_gone')


def remove_thing(o):
    """Take a thing out of the file with all that hangs on it"""
    for child in reversed(o.children_recursive):
        S.remove(child)
    S.remove(o)
    bpy.context.view_layer.update()  # else a thing of a collection leaves a hole in its list of objects


def copy_thing():
    o = chosen()
    if o:
        new = _copy_of(o)
        S.slide(new, o.matrix_world.to_3x3().col[0].normalized() * (S.size_of(o)[0] + 0.1))
        bpy.context.view_layer.update()
        choose_thing(new)
        work.step('Copy thing')


def _copy_of(o):
    """A copy of a thing with all that hangs on it, in the same collections and as hidden as it. Parts that share a mesh share one copy of it,
    and what one part asks of another (a cut, a mirror) the copy asks of the copy"""
    made = {x: x.copy() for x in (o, *o.children_recursive)}
    data = {x.data: x.data.copy() for x in made if x.data is not None}
    for x, new in made.items():
        if x.data is not None:
            new.data = data[x.data]
        for home in [c for c in x.users_collection if c.library is None] or [bpy.context.scene.collection]:
            home.objects.link(new)
        if x.hide_get():
            new.hide_set(True)
        if x != o:
            new.parent = made[x.parent]  # the place on its parent is copied with it
        for asks in (*new.modifiers, *new.constraints):
            for p in asks.bl_rna.properties:
                if p.type == 'POINTER' and not p.is_readonly and getattr(asks, p.identifier) in made:
                    setattr(asks, p.identifier, made[getattr(asks, p.identifier)])
    return made[o]


# ---------- Clipping, things in the air, people in the wrong place ----------


def _card(*ids):
    """The problem worked on, when it is one of these"""
    card = model.now.in_hand
    return card if card and card.id in ids else None


CLIPPING = ('penetration', 'penetration_implausible')


def _thing(card):
    """The thing a problem is about: the checker names one of its meshes"""
    o = bpy.data.objects.get(card.object or '')
    return S.thing_of(o) if o else None


def _pair(card):
    """(person, thing) of a clipping problem"""
    return bpy.data.objects.get(card.who or ''), _thing(card)


def clip_measure(card=None):
    """What the clipping page shows: who is inside what, on which frames, how deep at worst. card: the problem whose button was pressed.
    Else on Room the person worked on and the thing chosen there; on People the clipping problem worked on comes first"""
    m = model.now
    (root, _), thing, part, at = work.who(), chosen(), None, None
    here = thing if bpy.context.window_manager.m3ds_tab == 'room' else None
    mine = card or _card(*CLIPPING)
    if mine and (card or here is None or _pair(mine) == (root, here)):
        (root, thing), part, at = _pair(mine), mine.part, mine.frame
    m.clip = None
    if not root or not thing or flow.working():
        return

    def measured(clip):
        if m.page != 'clip':
            return  # the tasker went on meanwhile
        m.clip = clip
        if clip and clip['frames']:
            goto(clip['worst'])

    if at is not None:
        m.clip = CF.describe(root, thing, part, at, frames=[at])  # this frame at once, the others in a moment
    work.slow(CF.describe_steps(root, thing, part, at), measured)


def _clip_card():
    """The problem of the clipping page, when it shows the one worked on: that one is looked for again after its fix"""
    card, info = _card(*CLIPPING), model.now.clip
    return card if card and _pair(card) == tuple(bpy.data.objects.get(info[k]) for k in ('mover', 'thing')) else None


def clip_thing():
    m = model.now
    info = getattr(m, 'clip', None)
    thing = bpy.data.objects.get(info['thing']) if info else None
    if thing is None:
        return work.tell('clip_none')
    if not S.movable(thing):
        return work.tell('thing_moves')
    group = list(dict.fromkeys(map(S.thing_of, CF.thing_group(thing))))
    roots = [r for p in m.people if (r := bpy.data.objects.get(p.object))]
    work.preview('clip_thing', group, _named(CF.thing_out(thing, roots)), _clip_card())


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
    work.preview('clip_person', [CF.mover_of(root, rig)], CF.person_out(root, rig, colliders, None, limb), _clip_card())


def thing_down(card=None):
    """Put a thing on the surface under it: that of the problem whose button was pressed, else the one chosen"""
    o = _thing(card) if card else chosen()
    if o is None:
        return work.tell('choose_thing_first')
    if not S.movable(o):
        return work.tell('thing_moves')
    card = card or _card('object_floating')
    work.preview('thing_down', [o], _named(CF.thing_down(o)), card if card and _thing(card) == o else None)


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
        return work.tell('thing_put' if has_sides(o) else 'thing_there')
    root, rig = work.who()
    if root is None:
        return
    at = CF.feet_at(CF.rig_of(root), root)
    if at is None:
        return work.tell('cannot_pose')
    start = _start()
    if start is False:
        return
    work.preview(
        'place_person',
        [CF.mover_of(root, rig)],
        CF.person_to(root, CF.rig_of(root), p - at, start),
        _card('alignment_iou'),
    )


def _start():
    """The frame a person is moved or turned from; None: in the whole shot. False when that frame is outside the shot (told)"""
    if bpy.context.window_manager.m3ds_place == 'whole':
        return None
    return False if work.outside() else work.frame()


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
    start = _start()
    if start is False:
        return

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
    start = _start()
    if start is False:
        return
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
