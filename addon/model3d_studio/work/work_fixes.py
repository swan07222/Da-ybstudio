"""work.py's fixes with a preview: made, shown, then kept or thrown away; and what the button of a problem card does."""

from __future__ import annotations

import contextlib

import bpy

from .. import flow, model
from ..scene import fixes, guard, people, pose_tools as P
from ..scene.contact_fixes import mover_of
from ..packcheck import Cancelled, Stop
from .. import work
from .record import accepted


# ---------- Fixes with a preview ----------


def batch_feet():
    """One guarded preview, one backup and one Undo for several independent people."""
    from ..scene.review_tools import floor_actors

    m = model.now
    if not flow.job or not flow.can_change() or flow.changed() or not m.showing_cards:
        return
    if guard.cuts():
        return work.tell('protected_motion')
    actors = []
    for name in floor_actors(m):
        root = bpy.data.objects.get(name)
        rig = people.rig_of(root)
        if (
            not root
            or not P.is_standard(rig)
            or (rig.animation_data and rig.animation_data.action and rig.animation_data.action.users > 1)
        ):
            return work.tell('protected_motion')
        actors.append((root, rig))
    if len(actors) < 2:
        return
    card = next(c for c in m.cards if c.fix == 'feet_on_floor' and c.who == actors[0][0].name)
    preview('batch_feet', [rig for _, rig in actors], fixes.floor_batch(actors), card)


def preview(key, owners, change, card=None, size=0, asked=None, was=None):
    """Make a change and show it; the tasker decides. asked: the frames typed for it, which stay in From and To; else they show what
    changed. was: From, To and the playhead before the first try, when this one follows another"""
    m = model.now
    if not flow.can_change():
        return
    m.said = None
    work.camera_rest(True)
    before = (
        _before_fix() if card else None
    )  # the work as it is now, before anything of the fix: "Undo fix" goes back to it
    if card and flow.job and before is None:
        return flow.say(Stop('无法备份，请检查空间。', 'Cannot back up this fix. Check disk space.'))
    p = fixes.Preview(key, [o for o in owners if o], change, size)
    p.card, p.before, p.asked = card, before, asked
    wm = bpy.context.window_manager
    p.was = was or (wm.m3ds_from, wm.m3ds_to, work.frame())

    def made(_):
        from .. import storage

        if flow.job:
            storage.protect(p.lock, flow.job.blend)
        for done, total in guard.run(p):
            flow.tell_progress(done, total)
            yield
        m.preview = p
        near = (
            p.facts.get('shown') or p.facts.get('frames') or []
        )  # 'shown': what the tasker looks at, when more frames than that change
        if near:
            wm.m3ds_from, wm.m3ds_to = asked or (min(near), max(near))
        if (
            near
            and p.key not in ('framing', 'timing')
            and len(near) < bpy.context.scene.frame_end - bpy.context.scene.frame_start
        ):
            bpy.context.scene.frame_set(card.frame if card and card.frame in near else near[len(near) // 2])

    def failed(stop):
        _drop_before(p)
        p.finish(False)
        m.preview = None
        _as_before(p)
        if isinstance(stop, fixes.Stuck):
            work.tell(str(stop))
        elif not isinstance(stop, Cancelled):
            flow.say(stop)

    flow.begin('fix', lambda tell_, cancelled: None, made, failed)


def preview_frames(p):
    frames = sorted(p.facts.get('shown') or p.facts.get('frames') or [])
    if not frames:
        return {}
    targets = {'first': frames[0]}
    if p.card and p.card.frame is not None:
        targets['issue'] = p.card.frame
    elif p.facts.get('issue') is not None:
        targets['issue'] = p.facts['issue']
    targets['last'] = frames[-1]
    return targets


def preview_frame(which):
    p = model.now.preview
    if p and which in (targets := preview_frames(p)):
        bpy.context.scene.frame_set(targets[which])


def preview_swap():
    if model.now.preview:
        model.now.preview.swap()


def _before_fix():
    """A copy of the work as it is in Blender now (also what is not saved yet), beside the work file; None when it could not be made"""
    if not flow.job:
        return None
    part = flow.job.work_dir / 'before-fix.part.blend'
    with contextlib.suppress(OSError):
        part.unlink()
    return part if flow.save_copy(part) and part.is_file() else None


def _drop_before(p):
    if getattr(p, 'before', None):
        with contextlib.suppress(OSError):
            p.before.unlink()


def _as_before(p):
    """The change is not kept: From, To and the playhead are where they were before it was tried"""
    wm = bpy.context.window_manager
    wm.m3ds_from, wm.m3ds_to, frame = p.was
    work.goto(frame)


def preview_keep():
    m = model.now
    p = m.preview
    if not p:
        return
    if p.card and flow.job:
        try:
            if not getattr(p, 'before', None):
                raise OSError('the copy before the fix was not made')
            path = flow.job.work_dir / 'before-fix.blend'
            p.before.replace(path)
            m.restore_fix = (path, None)
        except OSError as exc:
            return flow.say(Stop('无法备份，请检查空间。', 'Cannot back up this fix. Check disk space.', str(exc)))
    m.preview = None
    m.play_range = None
    p.finish(True)
    work.step('Fix')
    m.page, m.lines = '', None
    if p.card:
        accepted(p)
        work.quick_check(p.card)
    else:
        work.tell('fix_kept')


def preview_drop():
    m = model.now
    p, m.preview = m.preview, None
    if p:
        m.play_range = None
        _drop_before(p)
        p.finish(False)
        _as_before(p)
        if getattr(p, 'saved', False):
            work.step('Fix dropped')
        work.tell('fix_dropped')


def preview_wider():
    """Try again with more frames on both sides"""
    p = model.now.preview
    if p:
        size = next((n for n in fixes.SIZES if n > p.size), p.size + 6)
        model.now.preview = None
        _drop_before(p)
        p.finish(False)
        preview(p.key, p.owners, p.work, p.card, size, p.asked, p.was)


# fixes that work from the frames of the report, so that it has to be of the work as it is now
FROM_REPORT = (
    'feet_on_floor',
    'feet_everywhere',
    'add_floor',
    'smooth',
    'pin_foot',
    'smooth_camera',
    'camera_shift',
    'object_down',
)


def no_shift(camera):
    """The lens shift of the camera set to 0 on every frame"""

    def run(_):
        for c in people.curves(camera.data):
            if c.data_path in ('shift_x', 'shift_y'):
                for k in c.keyframe_points:
                    for part in ('co', 'handle_left', 'handle_right'):
                        setattr(k, part, (getattr(k, part)[0], 0))
                c.update()
        camera.data.shift_x = camera.data.shift_y = 0
        yield 1, 1
        s = bpy.context.scene
        return {'frames': list(range(s.frame_start, s.frame_end + 1))}

    return run


def _place(card, root, rig):
    _to_work('people', 'place', card)
    work.looking('over')


def _feet(card, root, rig, near=None):
    if not root:
        return False
    cut = bool(guard.cuts())
    bounds = guard.bounds(card.frame or work.frame()) if cut else (None, None)
    preview('feet_on_floor', [mover_of(root, rig)], fixes.feet_on_floor(root, rig, *bounds, near=near, whole=cut), card)


def _floor(card, root, rig):
    if not root:
        return False
    preview('add_floor', [], fixes.add_floor(root), card)


def _smooth(card, root, rig):
    if not rig or card.frame is None:
        return False
    preview('smooth', [rig], fixes.smooth(rig, card.frame, card.part), card)


def _pin_foot(card, root, rig):
    if not rig or not card.frames:
        return False
    foot = 'foot_ik.R' if (card.part or '').startswith('右') else 'foot_ik.L'
    preview('pin_foot', [rig], fixes.keep_still(rig, foot, card.frames[0], card.frames[-1]), card)


def _camera_shift(card, root, rig):
    c = bpy.context.scene.camera
    if bpy.context.window_manager.studio_lock:
        return work.tell('camera_locked')
    if not c:
        return False
    preview('camera_shift', [c, c.data], no_shift(c), card)


def _smooth_camera(card, root, rig):
    c = bpy.context.scene.camera
    if bpy.context.window_manager.studio_lock:
        return work.tell('camera_locked')
    if not c:
        return False
    if card.frame is None:
        return _to_work('camera', '', card)
    if c.parent or c.constraints:
        return work.tell('camera_locked')
    preview('smooth_camera', [c, c.data], fixes.smooth_camera(c, card.frame), card)


# button of a card (cards.json) -> what it does, from the card, the person and their rig; False when it cannot be done here
FIXES = {
    'clip': lambda card, root, rig: _to_work('people', 'clip', card),
    'place': _place,
    'object_down': lambda card, root, rig: work.thing_down(card),
    'feet_on_floor': lambda card, root, rig: _feet(card, root, rig, near=card.frames or None),
    'feet_everywhere': _feet,
    'add_floor': _floor,
    'smooth': _smooth,
    'pin_foot': _pin_foot,
    'camera_shift': _camera_shift,
    'smooth_camera': _smooth_camera,
    'choose_camera': lambda card, root, rig: _to_work('camera', 'cameras', card),
    'compare': lambda card, root, rig: work.compare(False),
}


def fix(kind):
    """The button of a card. compare: also a button of the page Place, with or without a problem"""
    card = model.now.in_hand
    if card is None and kind != 'compare':
        return
    root, rig = work.who()
    if kind in FROM_REPORT and flow.changed():  # its frames are of the work before: looked at again first, then fixed
        return work.quick_check(then_fix=kind)
    if kind not in FIXES or FIXES[kind](card, root, rig) is False:
        work.tell('cannot_pose')


def _to_work(tab, tool, card=None):
    """The tools of Fix on screen instead of the list, for this problem"""
    m = model.now
    m.step, m.page, m.issues, m.by_hand = 3, tool, False, card
    bpy.context.window_manager.m3ds_tab = tab
    if tool == 'clip':
        work.clip_measure(card)


def take(i):
    """With the tools on screen another problem (its place among the cards) is the one worked on: its person, and its worst frame"""
    m = model.now
    m.card, m.by_hand, m.said = i, m.cards[i], None
    at = next((n for n, p in enumerate(m.people) if p.object == m.by_hand.who), m.asked)
    if at != m.asked:
        flow.ask(at)
    if m.by_hand.frame is not None:
        work.goto(m.by_hand.frame)
    if m.page == 'clip':  # it shows what was measured for the one before
        m.page, m.clip = '', None
    work.offer_range()
    flow.redraw()
