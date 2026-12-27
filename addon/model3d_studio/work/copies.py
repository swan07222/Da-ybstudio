"""Other copies of a shot: the original and copies sent for review, open to look at; earlier work put back; versions that replace it."""

from __future__ import annotations

import contextlib
import shutil

import bpy

from .. import flow, jobs, model, versions, work
from ..packcheck import Stop
from ..scene import people
from .record import outcome

LOOK = 'look'  # the folder in scratch of the copy open to look at (peek, the original): it stays until the next copy or going back


def look_copy(source, name):
    """A copy of a .blend to look at. Its folder stays while it is open: Blender reads beside the file it opened, and Ctrl+S
    writes there. The copy before it goes now"""
    folder = flow.bundle.scratch / LOOK
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / name
    shutil.copyfile(source, file)
    return file


def drop_look_copy():
    shutil.rmtree(flow.bundle.scratch / LOOK, ignore_errors=True)


def absolute_paths(folder):
    """Pictures, sounds and clips the opened copy names relative to its own place ('//textures/a.png'): from the original's folder"""
    for kind in ('images', 'movieclips', 'sounds', 'fonts', 'cache_files', 'volumes'):
        for item in getattr(bpy.data, kind, ()):
            path = getattr(item, 'filepath', '')
            if path.startswith('//') and item.library is None and not getattr(item, 'packed_file', None):
                with contextlib.suppress(Exception):
                    item.filepath = bpy.path.abspath(path, start=str(folder))


def peek(j):
    if not flow.before_switch():
        return
    original = j.blend if j.blend.is_file() else j.start
    file = look_copy(original, 'review.blend')
    flow._load(file)
    absolute_paths(original.parent)
    flow.let_go()
    m = model.now
    m.step, m.reached, m.peek, m.practice, m.people = 1, 1, j.package, False, []
    m.trouble = m.said = None
    from ..ui import through_camera

    through_camera(True)


# what the tasker sees and can do on the shot, kept while they look at the original; the rest is read again from the file
LOOKED_FROM = (
    'step',
    'reached',
    'issues',
    'quick',
    'quick_stamp',
    'full',
    'report',
    'result',
    'checked_stamp',
    'cards',
    'card',
    'by_hand',
    'restore_fix',
)


def return_to(back):
    """After looking at the original: the step, the problem, the frame and "Undo fix" as they were"""
    from ..ui import show_card

    if not back:
        return
    m = model.now
    for k in LOOKED_FROM:
        setattr(m, k, back[k])
    m.looked_from = None
    flow._update_stale()
    if m.showing_cards:
        show_card()
    bpy.context.scene.frame_set(back['frame'])


def view_original():
    j, m = flow.job, model.now
    if not flow.save():
        return
    frame = work.frame()
    m.looked_from = {'frame': frame, **{k: getattr(m, k) for k in LOOKED_FROM}}
    file = look_copy(j.work_dir / 'before-preparation.blend', 'view.blend')
    flow._load(file)
    absolute_paths(j.work_dir)
    m.inspecting = True
    bpy.context.scene.frame_set(frame)
    flow.show_video()
    flow._look_through()


def _return(context, arg):
    """Back from the original to the work"""
    m, j = model.now, flow.job
    back = m.looked_from
    flow._load(j.blend)
    m.inspecting = False
    drop_look_copy()
    flow._opened(j.state['people'])
    return_to(back)


def _put_back(source):
    """This file in place of the work file, which is kept as a version first"""
    j = flow.job
    versions.keep(j, always=True)
    part = j.blend.with_suffix('.restoring')
    shutil.copyfile(source, part)
    part.replace(j.blend)


def _retain(context, arg):
    """The shot as it came, before Studio prepared its people, is the work from now on"""
    if not flow.save():
        return
    m, j = model.now, flow.job
    _put_back(j.work_dir / 'before-preparation.blend')
    flow._load(j.blend)
    if j.video is not None:
        flow.fit(context.scene, flow.facts)
    found = people.find(people.scenedoc(flow.bundle), context.scene)
    people.quaternions(p.name for p in found)
    actors = [
        # chosen by the tasker: these are not rebuilt when the shot opens again
        dict(
            object=p.name,
            kind='standard' if p.kind == 'standard' else 'kept',
            **{'from': p.name},
            **({} if p.kind == 'standard' else {'retained': True}),
        )
        for p in found
    ]
    j.save_state(people=actors)
    flow._opened(actors)
    m.unsaved = True  # what a script changes (the size and speed set above) Blender does not count as a change
    flow.save()


def _undo_fix(context, arg):
    m = model.now
    path, stamp = m.restore_fix
    if flow.job.stamp() != stamp or flow.changed():
        raise Stop('工作已更改，请用“更早的保存”。', 'The work changed since. Use "Earlier saves".')
    _put_back(path)
    m.restore_fix = None
    if flow.reopen() is False:
        return
    outcome('undone')
    m.step = 3
    m.issues = False
    work.quick_check()


def _snapshot(context, arg):
    if not flow.job or not flow.can_change():
        return work.unmet()
    if flow.save(snapshot=False):
        versions.keep_soon(flow.job, always=True)
        model.now.trouble = None


# ---------- Shots that came again ----------


def _arrived(arg):
    """The read-only copy '<folder>/<shot>' in jobs/.incoming, in a list; empty when it is gone"""
    return [j for j in model.now.incoming if j.folder.parent.name + '/' + j.package == arg]


def _replace_shot(path):
    if path and flow.close_file():  # the open shot may be the one that is replaced
        root = flow.bundle.jobs

        def replace(tell, cancelled):
            jobs.apply_revision(root, path)
            return jobs.load_all(root)

        flow._begin('list', replace, flow._list)


def _revision(context, arg):
    found = _arrived(arg)
    _replace_shot(found[0].folder if found else None)


def _restore_revision(context, arg):
    _replace_shot(next((p for _, p in model.now.backups if p.parent.name == arg), None))


def _back(context, arg):
    flow.empty()
    drop_look_copy()


ACTIONS = {
    'original': lambda context, arg: view_original(),
    'return': _return,
    'retain': _retain,
    'undo_fix': _undo_fix,
    'snapshot': _snapshot,
    'incoming': lambda context, arg: peek(_arrived(arg)[0]),
    'back': _back,
    'revision': _revision,
    'restore_revision': _restore_revision,
    'backups': lambda context, arg: flow.open_file(flow.bundle.jobs / '.previous'),
}
