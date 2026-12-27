"""What the buttons of Work do: poses, people, things, camera, fixes with a preview, the quick check, looking at every pose, earlier versions.

Every finished change is one step for Ctrl+Z. A fix is first shown as a preview; nothing else can be changed until it is kept or not."""

from __future__ import annotations

import collections
import contextlib

import bpy

from .. import flow, look, model
from ..scene import pose_tools as P, scene_tools as S

# ---------- Help for all ----------


def window():
    return look.main_window()


def opened():
    """A shot was opened: nothing of the last one's camera move or line colours goes on"""
    _forget_camera()
    _bright_lines(False)
    with contextlib.suppress(AttributeError, TypeError):
        bpy.context.window_manager.m3ds_span = S.camera_span(bpy.context.scene.camera)


def step(name):
    """One step for Ctrl+Z"""
    with bpy.context.temp_override(window=window()):
        bpy.ops.ed.undo_push(message=name)
    model.now.neighbors = None
    model.now.motion_review = None
    flow.redraw()


def tell(key, **values):
    """A short answer in the panel, until the next press"""
    model.now.said = (key, values)


def who():
    """(root, rig) of the person being worked on; the rig is None when they cannot be posed"""
    from ..picture import person

    root, rig = person()
    return root, rig if P.is_standard(rig) else None


def frame():
    return bpy.context.scene.frame_current


def outside(o=None):
    """Is the playhead before or after the shot? What is kept there bends the first or last frames and nobody sees it: the reason is told,
    and True. o: the camera or thing to be changed; one that stands still is the same on every frame"""
    s, f = bpy.context.scene, frame()
    if s.frame_start <= f <= s.frame_end or o is not None and not (S.is_moving(o) or o.parent or o.constraints):
        return False
    tell('outside_shot', n=f, a=s.frame_start, b=s.frame_end)
    return True


def span():
    wm = bpy.context.window_manager
    s = bpy.context.scene
    a, b = sorted((wm.m3ds_from, wm.m3ds_to))
    return max(s.frame_start, a), min(s.frame_end, b)


def offer_range():
    """From and To as a page with them opens: the frames of the problem worked on, when it is one of the person's, else a dozen from the
    playhead on; for a walk the whole shot"""
    from ..picture import stretch

    m, wm, s = model.now, bpy.context.window_manager, bpy.context.scene
    if m.page == 'walk':
        wm.m3ds_from, wm.m3ds_to = s.frame_start, s.frame_end
    elif m.page in ('feet', 'pin', 'hold', 'smooth'):
        f, card = max(s.frame_start, min(s.frame_end, frame())), m.in_hand
        found = stretch(card) if card and card.who else None
        if found and m.page == 'feet' and (more := off_floor(*found)):
            found = more
        elif found and found[0] == found[1]:  # a jump: what is on both sides of it is needed too
            found = stretch(card, 12)
        wm.m3ds_from, wm.m3ds_to = found or (f, min(s.frame_end, f + 12))


def page(name):
    m = model.now
    m.page = '' if m.page == name else name
    m.said = None
    offer_range()
    if m.page == 'clip':
        clip_measure()
    if m.page == 'lines':
        start_lines()
    elif m.page != 'lines':
        m.lines = None


def slow(steps, then, stage='look'):
    """A walk over many frames as a task, with progress and Cancel. steps: a generator of (done, total); then gets what it returns.
    Cancelled, the playhead goes back; steps cleans up after itself"""
    here = frame()

    def made(_):
        while True:
            try:
                done, total = next(steps)
            except StopIteration as end:
                then(end.value)
                return
            flow.tell_progress(done, total, stage)
            yield

    def failed(stop):
        steps.close()
        goto(here)
        flow.say(stop)

    if bpy.app.background:  # without a window nothing has to stay alive meanwhile
        return collections.deque(made(None), maxlen=0) and None
    flow.begin(stage, lambda tell_, cancelled: None, made, failed)


def needs_rig(call):
    def wrapped(*args):
        root, rig = who()
        if rig is None:
            return tell('cannot_pose')
        return call(root, rig, *args)

    return wrapped


def unmet():
    """A button of the desk was pressed and what it works on is not there"""
    if who()[1] is None:
        tell('cannot_pose')


def sets(key):
    """What a button of the desk does that only chooses something: studio_<key> becomes its argument"""
    return lambda context, arg: setattr(context.window_manager, 'studio_' + key, arg)


# Parts kept in modules of their own; their names are also reached here (other modules and the tests use them)
from .work_poses import (  # noqa: E402, F401
    _changed,
    add_person,
    copy_pose,
    drop_pose,
    feet_here,
    feet_range,
    hold_pose,
    mirror_pose,
    off_floor,
    paste_pose,
    pin,
    pinned,
    ready_pose,
    remove_person,
    save_pose,
    shift,
    sit_here,
    smooth_jitter,
    smooth_range,
    sync_people,
    tell_held,
    unpin,
    walk_to,
)
from .work_room import (  # noqa: E402, F401
    _middle,
    choose_thing,
    chosen,
    clip_measure,
    clip_person,
    clip_thing,
    copy_thing,
    drop_thing,
    goto,
    has_sides,
    make_room,
    next_thing,
    nudge_person,
    picked,
    place_at,
    removable,
    remove_thing,
    thing_down,
    thing_name,
    thing_names,
    turn_person,
    turn_thing,
    why_not,
)
from .work_camera import (  # noqa: E402, F401
    _forget_camera,
    _person_ends,
    _through,
    add_camera,
    camera_back,
    camera_before,
    camera_hold,
    camera_rest,
    free_camera,
    save_camera,
    start_lines,
    use_camera,
    use_lines,
)
from .work_fixes import (  # noqa: E402, F401
    _drop_before,
    _to_work,
    batch_feet,
    fix,
    no_shift,
    preview,
    preview_drop,
    preview_frame,
    preview_frames,
    preview_keep,
    preview_swap,
    preview_wider,
    take,
)
from .work_checks import (  # noqa: E402, F401
    _bright_lines,
    _leave_compare,
    _same_or_next,
    compare,
    compare_back,
    ASKED,
    asked_frames,
    compare_fix,
    compare_go_on,
    compare_next,
    compare_stop,
    full_result,
    go_back,
    look_frames,
    look_outside,
    looking,
    looking_now,
    poses_compared,
    poses_to_compare,
    quick_check,
    thinned,
    warm,
)
