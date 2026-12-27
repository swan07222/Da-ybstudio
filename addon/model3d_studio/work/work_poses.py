"""work.py's poses and people: a pose saved, copied, put or held, people added and removed."""

from __future__ import annotations

import contextlib

import bpy
from mathutils import Matrix

from .. import flow, model
from ..scene import fixes, guard, people, pose_tools as P, scene_tools as S
from ..scene.contact_fixes import mover_of
from ..packcheck import Stop
from .. import work
from .limbs import apply_part, keep_pins


# ---------- Poses ----------


@work.needs_rig
def save_pose(root, rig):
    if work.outside():
        return
    P.commit(rig, work.frame(), P.values(rig))
    work.step('Save pose')
    work.tell('pose_saved', n=work.frame())


@work.needs_rig
def copy_pose(root, rig):
    model.now.copied = (P.capture(rig), work.frame())
    work.tell('pose_copied', n=work.frame())


def tell_held(limb):
    """Why a pose may not change: the pinned hand or foot that cannot reach its place any more, or a protected pose"""
    if limb:
        work.tell('pin_holds', limb=limb)
    else:
        work.tell('protected_motion')


def pinned(rig, bone):
    """Is this hand or foot held in its place; then it is told that it stays there"""
    if rig is None or bone not in model.now.pins.get(rig.name, {}):
        return False
    work.tell('pin_stays', limb=bone)
    return True


@work.needs_rig
def unpin(root, rig, limb):
    model.now.pins.get(rig.name, {}).pop(limb, None)


def _changed(rig, before, name, reach='one'):
    """Keep the pose as it is now, one step for Ctrl+Z. False, with the reason told, when it may not change: it is as before again"""
    if work.outside():
        P.put(rig, before)
        return False
    bpy.context.view_layer.update()
    held = keep_pins(rig, before)
    if held or guard.conflict(work.frame(), work.frame()):
        P.put(rig, before)
        tell_held(held)
        return False
    P.commit(rig, work.frame(), before, reach)
    work.step(name)
    return True


@work.needs_rig
def paste_pose(root, rig):
    if not model.now.copied:
        return work.tell('copy_first')
    before = P.values(rig)
    P.apply(rig, model.now.copied[0])
    _settle(root, rig)
    if _changed(rig, before, 'Paste pose'):
        work.tell('pose_pasted', n=work.frame())


def _part(asked):
    """The part of the body a press changes: all of it, but for a press beside the choice of a part (Advanced tools, Precise moves)"""
    return bpy.context.window_manager.studio_proportion if asked == 'part' else 'all'


@work.needs_rig
def mirror_pose(root, rig, asked=''):
    before = P.values(rig)
    P.apply(rig, P.mirrored(P.capture(rig)))
    apply_part(rig, before, _part(asked))
    if _changed(rig, before, 'Mirror pose'):
        work.tell('pose_mirrored', n=work.frame())


def _settle(root, rig):
    """Down, or up, to the surface under the person. True when there is one"""
    bpy.context.view_layer.update()
    off = P.gap(bpy.context.scene, root, S.people_names())
    if off is None or abs(off) > 0.6:
        return False
    P.lift(root, rig, -off)
    return True


@work.needs_rig
def ready_pose(root, rig, name):
    """name: of the pose, with ':part' after it from the page of the precise tools"""
    name, _, asked = name.partition(':')
    before = P.values(rig)
    P.ready(rig, name)
    mode = _part(asked)
    if mode == 'all':
        _settle(root, rig)
    else:
        apply_part(rig, before, mode)
    if _changed(rig, before, 'Ready pose'):
        work.tell('pose_put', n=work.frame())


def feet_here():
    root, rig = work.who()
    if root is None:
        return
    if rig is None:
        return work.tell('cannot_pose')
    before = P.values(rig)
    if not _settle(root, rig):
        return work.tell('nothing_under')
    if _changed(rig, before, 'Feet on floor'):
        work.tell('feet_put', n=work.frame())


def feet_range():
    root, rig = work.who()
    a, b = work.span()
    if root:
        work.preview('feet_on_floor', [mover_of(root, rig)], fixes.feet_on_floor(root, rig, a, b), asked=(a, b))


LOOKED = 24  # frames before and after a problem of the floor that are looked at for more of it


def off_floor(a, b):
    """The frames in a row, from a to b and round them, on which the person is off the floor (the check names only the worst ones of a
    problem). None when they stand on it on a or b"""
    root, _ = work.who()
    s, skip, still = bpy.context.scene, S.people_names(), {}
    here, first, last = work.frame(), max(s.frame_start, a - LOOKED), min(s.frame_end, b + LOOKED)

    def off(f):
        s.frame_set(f)
        return abs(P.gap(s, root, skip, still) or 0) > fixes.OFF_FLOOR

    try:
        if root is None or not (off(a) and off(b)):
            return None
        while a > first and off(a - 1):
            a -= 1
        while b < last and off(b + 1):
            b += 1
    finally:
        s.frame_set(here)
    return a, b


@work.needs_rig
def sit_here(root, rig):
    before = P.values(rig)
    if not P.sit(bpy.context.scene, root, rig, S.people_names()):
        return work.tell('no_seat')
    if _changed(rig, before, 'Sit'):
        work.tell('sits', n=work.frame())


@work.needs_rig
def pin(root, rig, limb):
    a, b = work.span()
    if b - a < 2:
        return work.tell('range_short')
    work.preview('pin_foot', [rig], fixes.keep_still(rig, limb, a, b), asked=(a, b))


@work.needs_rig
def hold_pose(root, rig):
    a, b = work.span()
    if b <= a:
        return work.tell('range_short')
    if guard.conflict(a, b):
        return work.tell('protected_motion')
    # the pose of the playhead, as the page says, also from outside the range. Shown first, like every change of many frames
    work.preview('hold', [rig], fixes.hold(rig, work.frame(), a, b), asked=(a, b))


@work.needs_rig
def smooth_range(root, rig):
    a, b = work.span()
    if b - a < 2:
        return work.tell('range_short')
    work.preview('smooth', [rig], fixes.smooth_range(rig, a, b), asked=(a, b))


@work.needs_rig
def smooth_jitter(root, rig):
    a, b = work.span()
    if b - a < 2:
        return work.tell('range_short')
    if guard.conflict(a, b):
        return work.tell('protected_motion')
    work.preview('jitter', [rig], fixes.smooth_jitter(rig, a, b), asked=(a, b))


@work.needs_rig
def shift(root, rig, by):
    s = bpy.context.scene
    to = work.frame() + by
    if guard.conflict(min(work.frame(), to), max(work.frame(), to)):
        return work.tell('protected_motion')
    if not s.frame_start <= to <= s.frame_end or not P.shift_pose(rig, work.frame(), by):
        return work.tell('cannot_shift')
    s.frame_set(to)
    work.step('Move pose in time')


@work.needs_rig
def drop_pose(root, rig):
    if work.frame() not in P.pose_frames(rig):
        return work.tell('no_pose_here')
    if guard.conflict(work.frame(), work.frame()):
        return work.tell('protected_motion')
    if not P.remove_pose(rig, work.frame()):
        return work.tell('last_pose')
    bpy.context.scene.frame_set(work.frame())
    work.step('Remove pose')
    work.tell('pose_gone', n=work.frame())


def walk_to(place):
    root, rig = work.who()
    a, b = work.span()
    if rig is None:
        return work.tell('cannot_pose')
    if guard.conflict(a, b):
        return work.tell('protected_motion')
    # shown first; too close or too few frames: 'walk_short'
    work.preview('walk', [rig], fixes.walk(rig, a, b, place, S.people_names()), asked=(a, b))


# ---------- People ----------


def _keep_people():
    """The job remembers who is in the shot"""
    m = model.now
    if flow.job:
        old = {p['object']: p for p in flow.job.state.get('people') or []}
        flow.job.save_state(
            people=[old.get(p.object) or {'object': p.object, 'kind': p.kind, 'from': p.object} for p in m.people],
            links=m.names(),
        )


def sync_people():
    """After undo or redo: the list follows what is in the scene"""
    m = model.now
    for p in m.people:
        m.known[p.object] = p
    there = [p for name, p in m.known.items() if name in bpy.data.objects]
    if [p.object for p in there] != [p.object for p in m.people]:
        m.people = there
        m.asked = min(m.asked, max(0, len(there) - 1))
        m.reached = max(m.reached, 3)
        with contextlib.suppress(
            OSError, Stop
        ):  # from a handler of Blender's; it is written again with the next change
            _keep_people()


def add_person(place):
    """A new person of the practice shot's build, standing on a place"""
    scene, m = bpy.context.scene, model.now
    if not flow.can_change():
        return
    source = str(flow.bundle.app / 'sample/start.blend')
    libraries = {x.name for x in bpy.data.libraries}
    with bpy.data.libraries.load(source, link=False) as (there, here):
        here.objects = [n for n in there.objects if n.startswith('人物_A')]
    new = [o for o in here.objects if o]
    for x in [
        x for x in bpy.data.libraries if x.name not in libraries
    ]:  # all of it is a copy; a file that still names its source cannot be packed
        if not any(
            i.library == x for i in (*bpy.data.objects, *bpy.data.meshes, *bpy.data.armatures, *bpy.data.materials)
        ):
            bpy.data.libraries.remove(x)
    for o in new:
        scene.collection.objects.link(o)
    root = next(o for o in new if o.parent is None)
    rig = next(o for o in new if o.type == 'ARMATURE')
    old, name = root.name.split('.')[0], people.free_name(scene)
    old_action = rig.animation_data.action if rig.animation_data else None
    rig.animation_data_clear()
    if old_action and not old_action.users:
        bpy.data.actions.remove(old_action)
    # keep the names apart from those of other people
    for o in new:
        tail = o.name.split('.')[0][len(old) :]
        o.name = name + tail
        if o.data:
            o.data.name = name + tail
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix()
    root.location = place
    bpy.context.view_layer.update()
    m.people.append(model.Person(root.name, '', 'standard'))
    m.known[root.name] = m.people[-1]
    m.asked = len(m.people) - 1
    P.ready(rig, 'stand')
    _settle(root, rig)
    bpy.context.view_layer.update()
    P.write(rig, {scene.frame_start: P.values(rig)}, 'LINEAR')
    _keep_people()
    work.step('Add person')
    m.step, m.reached, m.page = 2, 2, ''
    m.people[-1].frame = work.frame()
    flow.ask(m.asked)
    work.tell('person_added')


def remove_person():
    m = model.now
    if not flow.can_change():
        return
    root, _ = work.who()
    if root is None or not 0 <= m.asked < len(m.people):
        return
    others = {p.object for p in m.people} - {root.name}
    if any(o.type == 'CAMERA' or o.name in others for o in root.children_recursive):
        return work.tell('person_holds')
    m.known[root.name] = m.people[m.asked]
    people.remove([*root.children_recursive, root])
    m.people.pop(m.asked)
    m.asked, m.page = 0, ''
    _keep_people()
    work.step('Remove person')
    work.tell('person_gone')
