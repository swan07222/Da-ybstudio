"""flow.py's saving: the original behind the camera, the work file written, Blender's save, undo and load handlers, and the
full check with what it found."""

from __future__ import annotations

import contextlib
import os
import time
import traceback

import bpy
from bpy.app.handlers import persistent

from .. import cards, checks, jobs, look, model, storage, texts, upload, versions
from ..scene import people
from ..packcheck import Stop
from .. import flow


# ---------- The original behind the camera ----------


def video_cameras():
    """The cameras the original stands behind: that of the picture and, with camera cuts, those the markers name"""
    s = bpy.context.scene
    named = (s.camera, *(marker.camera for marker in s.timeline_markers))
    return list(dict.fromkeys(c.data for c in named if c and c.type == 'CAMERA'))


def show_video():
    """Put the original behind the camera. It is taken out again whenever the file is saved"""
    from .. import ui

    without = [
        c
        for c in video_cameras()
        if not any(b.image and b.image.name.startswith(flow.VIDEO) for b in c.background_images)
    ]
    if not (flow.job and flow.job.video and without):
        return
    image = next(
        (i for i in bpy.data.images if i.name == flow.VIDEO and _same_file(i.filepath, flow.job.video)), None
    )  # kept over a save
    if image is None:
        image = bpy.data.images.load(str(flow.job.video))
        image.name = flow.VIDEO
    for camera in without:
        back = camera.background_images.new()
        back.image, back.display_depth, back.frame_method = image, 'FRONT', 'FIT'
        user = back.image_user
        user.frame_duration, user.frame_start = flow.facts['frames'], bpy.context.scene.frame_start
        user.use_auto_refresh = True
    ui.set_video(bpy.context.window_manager, bpy.context)
    look.link_video()


def _same_file(path, other):
    with contextlib.suppress(OSError, ValueError, TypeError):
        return os.path.normcase(os.path.abspath(bpy.path.abspath(path))) == os.path.normcase(os.path.abspath(other))
    return False


def hide_video(keep=False):
    """Take the original out from behind the camera. keep: the loaded video stays in memory, unused, so that it need not be read
    again after a save; an unused picture is not written into the file. When something still uses it, it goes all the same"""
    look.hold_video()
    for camera in bpy.data.cameras:
        for back in [b for b in camera.background_images if b.image and b.image.name.startswith(flow.VIDEO)]:
            camera.background_images.remove(back)
    if keep:
        look.unlink_video()
    for image in [i for i in bpy.data.images if i.name.startswith(flow.VIDEO)]:
        if not keep or image.users or image.use_fake_user:
            bpy.data.images.remove(image)


# ---------- Saving ----------


def save(*, snapshot=True):
    """Write the work file. Blender writes beside it first, so a crash in between loses nothing"""
    if not flow.job or model.now.peek or model.now.inspecting or model.now.preview or not flow.keep_names():
        return False
    from .. import work

    with contextlib.suppress(
        AttributeError, ReferenceError, RuntimeError
    ):  # Blender may be closing: the save matters more
        work.camera_rest(True)  # a change by hand still waiting to become a step
    flow._saved_at = time.monotonic()
    if not (bpy.data.is_dirty or model.now.unsaved) and _is_work_file():
        model.now.saved = time.strftime(
            '%H:%M'
        )  # nothing changed: the file holds it all already. Writing it again would end a passed check
        return True
    try:
        if 'FINISHED' not in bpy.ops.wm.save_mainfile(filepath=str(flow.job.blend)):
            raise RuntimeError('Save cancelled')
    except RuntimeError as exc:
        show_video()
        model.now.unsaved = True
        flow.say(
            Stop(
                '没有保存成功。请检查磁盘空间，再按 Ctrl+S。',
                'The work could not be saved. Check the free disk space, then press Ctrl+S.',
                str(exc),
            ),
            'save',
        )
        return False
    try:
        _update_stale()
        if snapshot:
            versions.keep_soon(flow.job)  # the copy is made beside the window; a full disk only loses the copy
    except OSError as exc:  # the work is in the file; only what is kept about it was not written
        flow.say(
            Stop(
                '作品已保存，但检查记录没有更新。请检查磁盘空间。',
                'The work is saved, but its records could not be updated. Check the free disk space.',
                str(exc),
            )
        )
    return True


def retry_save():
    """Try again, in the box that says the work could not be saved"""
    if flow.can_change():
        model.now.unsaved = True  # written also when Blender counts nothing as changed
        save()


def plain_view():
    """The original at the strength it had, when the wipe or "only the video" changed it"""
    m = model.now
    strength = m.last_view if m.last_view is not None else m.old_opacity if m.wipe else None
    if strength is not None:
        bpy.context.window_manager.m3ds_video = strength
    m.wipe, m.last_view, m.old_opacity = False, None, None


def leave_view():
    """Before another scene comes: the normal view, whatever this shot was looked at with"""
    m = model.now
    if m.looking != 'over':
        from .. import work

        with contextlib.suppress(Exception):
            work.looking('over')
        m.looking = 'over'
    plain_view()


def let_go():
    """The shot is not open any more: its lease goes, and nothing of it stays on screen while another scene opens"""
    flow._lease.release()
    flow.job = None
    leave_view()
    model.now.reset_shot()


def empty():
    """No shot is open: an empty scene, the first screen"""
    m = model.now
    let_go()
    flow.facts = {}
    m.step, m.reached, m.practice, m.peek, m.saved, m.unsaved = 1, 1, False, '', '', False
    flow._load(None)
    flow.refresh()


def close_file():
    """File > Close: the work is saved first; when that fails the shot stays open. True when nothing is open any more"""
    if not flow.before_switch():
        return False
    wm = bpy.context.window_manager
    if wm.m3ds_side:
        wm.m3ds_side = False
    model.now.trouble = None
    try:
        empty()
    except Stop as stop:
        flow.say(stop)
    return True


def _is_work_file():
    """Blender has the shot's work file open, and it is there"""
    try:
        return bool(bpy.data.filepath) and os.path.samefile(bpy.data.filepath, flow.job.blend)
    except OSError:
        return False


_copying = [False]  # save_copy() runs: the handlers leave the work file's records alone


def save_copy(path):
    """The work as it is in Blender now, into another file (without the original behind the camera). The work file, its records and
    the saved time are left as they are. False when it could not be written"""
    _copying[0] = True
    hide_video(keep=True)
    try:
        return 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False)
    except RuntimeError:
        return False
    finally:
        _copying[0] = False
        show_video()


@persistent
def _before_save(*_):
    if _copying[0]:
        return
    versions.wait()  # a version still being copied holds the file open, and Windows would refuse to replace it
    hide_video(keep=True)


@persistent
def _after_save(*_):
    if _copying[0]:
        return
    if flow.job and (model.now.preview or model.now.inspecting):
        if model.now.preview:
            model.now.preview.saved = (
                True  # the file now holds what may still be thrown away (preview_drop makes an Undo step)
            )
        show_video()
        return
    if flow.job:
        model.now.motion_review = None
        flow._saved_at, model.now.saved = time.monotonic(), time.strftime('%H:%M')
        if _is_work_file():
            model.now.unsaved = False
            if (model.now.trouble or {}).get('retry') == 'save':
                model.now.trouble = None
        # Never transfer approval to a rewritten scene. A partial digest cannot
        # represent interpolation, drivers, constraints or all modifier inputs.
        if _is_work_file() and not model.now.practice:
            try:
                last = flow.job.state.get('last') or {}
                if last.get('stamp') == flow.job.stamp():
                    # A same-size save on a coarse timestamp filesystem.
                    flow.job.save_state(last={**last, 'stamp': None}, uploaded=None)
            except (OSError, Stop) as exc:
                flow.say(Stop('请重新检查。', 'Could not update the check record. Check again.', str(exc)))
        _update_stale()
        if not model.now.practice:
            try:
                storage.reconcile(flow.bundle, flow.job)
            except OSError as exc:
                flow.say(Stop('请关闭旧 ZIP 并重试。', 'Close the older ZIP and retry saving.', str(exc)))
        show_video()


@persistent
def _before_frame(*_):
    from .. import work

    work.camera_hold()


_playhead = [None]  # where it was when an undo or redo began


@persistent
def _before_undo(*_):
    from .. import work

    work.camera_rest(True)  # a camera number changed just now becomes its own step first: it is the one to undo
    _playhead[0] = bpy.context.scene.frame_current
    look.hold_video()


@persistent
def _after_undo(*_):
    from .. import work

    work._forget_camera()  # nothing from before the undo may be written into the camera of after it
    m = model.now
    m.motion_review = None
    m.said = None  # it told of the change that is gone now
    if m.wipe:
        bpy.context.window_manager.m3ds_video = m.old_opacity
    m.wipe, m.wipe_image = False, None  # its picture may be gone from the file with the undo
    p = model.now.preview
    if p is not None:  # undone or redone past a shown fix (Ctrl+Z and Ctrl+Shift+Z drop it first): finished as not kept
        try:  # while what it holds is still there; its files are let go of either way
            p.finish(False)
        except Exception:  # noqa: BLE001 - after an undo its objects may be gone
            with contextlib.suppress(Exception):
                p.unlock()
        model.now.play_range = None
    model.now.preview = None
    work.sync_people()
    show_video()
    look.link_video()
    # the step brings the playhead of the edit before it along. Only the edit goes or comes back: what is looked at stays (in Advanced
    # a step can be a move of the playhead alone)
    if look.is_simple() and _playhead[0] not in (None, bpy.context.scene.frame_current):
        bpy.context.scene.frame_set(_playhead[0])
    _playhead[0] = None


@persistent
def _after_load(*_):
    """Someone opened another file in Advanced: the tool must not save that over the shot"""
    if not flow._opening and flow.job:
        m = model.now
        if m.preview is not None:
            with contextlib.suppress(Exception):
                m.preview.unlock()
        if flow._task:
            flow._task.stop.set()  # the lease goes when it has ended (_tick)
        else:
            flow._lease.release()
        flow.job = None
        with contextlib.suppress(Exception):
            leave_view()
        m.reset_shot()  # no cards or people of the shot that is not open any more
        m.step, m.reached, m.practice = 1, 1, False
        with contextlib.suppress(Exception):
            flow.refresh()


# ---------- 4 Check ----------


def check():
    """Look at the poses that were not compared with the video yet, then the full check"""
    from .. import work

    model.now.trouble = model.now.said = None
    if not flow.can_change() or not flow.job or not work.look_outside():
        return
    if flow.job.video is None:
        return flow.say(Stop(*checks.NO_VIDEO))
    if model.now.same_names() or not model.now.all_named():
        model.now.step = 2
        return
    if model.now.guessed:  # names nobody chose: seen once, and "Start work" says they are right
        model.now.step = 2
        return work.tell('names_guessed', b=texts.t('start_work'))
    work.compare(True)


def full_check():
    """The full check of the saved work"""
    m = model.now
    if not flow.can_change() or not flow.job:
        return
    flow.confirm_names()
    if not save():
        return
    j, links = flow.job, m.names()
    finished = j.folder.parent / 'finished' if m.practice else None
    m.step, m.reached, m.open = 4, 4, ''
    flow.tell_now()

    def todo(tell, cancelled):
        try:
            versions.keep(j, always=True)
        except OSError as exc:
            versions.failures.put((j.blend.name, str(exc)))
        return checks.full_check(
            flow.bundle, j, leased=True, links=links, progress=tell, cancelled=cancelled, finished=finished
        )

    flow._begin('check', todo, _checked)


def make_compare_video():
    """The original over the white model, as a video file to watch or send"""
    m = model.now
    if not flow.can_change() or not flow.job:
        return
    if not save():
        return
    j = flow.job
    folder = (j.folder.parent / 'finished' if m.practice else flow.bundle.finished) / 'compare'
    m.compare_video, m.trouble = '', None

    def todo(tell, cancelled):
        return checks.compare_video(flow.bundle, j, folder, progress=tell, cancelled=cancelled)

    flow._begin('compare_video', todo, _compare_made)


def _compare_made(path):
    m = model.now
    m.compare_video, m.progress = str(path), None
    _update_stale()  # saving may have changed the work since its check
    flow.open_file(path)
    flow.redraw()


def _checked(result):
    from .. import ui

    m = model.now
    last_result()
    m.cancelled = result['outcome'] == checks.CANCELLED
    flow.refresh()
    model.now.progress = None
    if m.practice and result['outcome'] == checks.PASSED:
        ui.coach_done()
    ui.show_card()
    if result.get('kept') and result.get('zh'):  # it could not run; the pass before it still counts
        flow.say(Stop(result['zh'], result['en'], result.get('details', '')))


def last_result():
    """The newest finished check of the open shot, and whether the work has changed since"""
    from .. import work

    m = model.now
    last = flow.job.state.get('last') or {}
    folder = flow.job.work_dir / 'checks' / str(last.get('check', '-'))
    m.result = jobs.read_json(folder / 'result.json')
    m.report = jobs.read_json(folder / 'checker-raw.qc.json')
    m.checked_stamp = last.get('stamp')
    m.failed = flow.job.state.get('failed')
    m.cards = cards.cards(m.report, m.names(), called=work.thing_names) if m.report else []
    m.card, m.cancelled, m.quick, m.full, m.said = 0, False, None, None, None
    m.issues = False
    _update_stale()


_stale_seen = [
    None
]  # what _update_stale last looked at (files' sizes and times), so the tick reads them only when they change


def _stale_inputs(m):
    def stat(path):
        try:
            info = os.stat(path)
            return info.st_size, info.st_mtime_ns
        except (OSError, TypeError):
            return None

    return (
        str(flow.job.folder),
        stat(flow.job.blend),
        stat(flow.job.state_file),
        stat(flow.job.folder / 'target'),
        stat(flow.job.video),
        stat(flow.bundle.finished),
        id(m.quick),
        id(m.result),
        repr(m.quick_stamp if m.quick else m.checked_stamp),
        m.practice,
        m.stale,
    )


def _update_stale(cached=False):
    """cached: from the tick, twice a second; nothing is read again while the files it depends on are as they were"""
    m = model.now
    if cached and flow.job and _stale_inputs(m) == _stale_seen[0]:
        return
    stamp = m.quick_stamp if m.quick else m.checked_stamp
    m.stale = bool(flow.job and (m.quick or m.result) and stamp != flow.job.stamp())
    if flow.job and not m.stale and not m.practice and not m.quick and (m.result or {}).get('outcome') == checks.PASSED:
        m.stale = not upload.finished_zip(flow.bundle, flow.job, soon=True)
    _stale_seen[0] = _stale_inputs(m) if flow.job else None


def changed():
    """The work is not what was checked"""
    m = model.now
    stamp = m.quick_stamp if m.quick else m.checked_stamp
    return m.stale or bool(
        flow.job and (bpy.data.is_dirty or m.unsaved or isinstance(stamp, dict) and stamp.get('links') != m.names())
    )


def reopen():
    """The work file was replaced by an earlier version. False when it cannot be opened (said in the panel)"""
    m = model.now
    try:
        flow._load(flow.job.blend)
    except Stop as stop:
        flow.say(stop)
        return False
    names, state = {p.object: p for p in m.people}, flow.job.state
    links = state.get('links') or {}
    retained = {p['object'] for p in state.get('people') or [] if p.get('retained')}
    found = people.find(people.scenedoc(flow.bundle), bpy.context.scene)
    m.people = []
    for p in found:
        person = names.get(p.name) or model.Person(p.name, str(links.get(p.name, '')))
        if (p.kind == 'standard') != (person.kind != 'kept'):  # the earlier version may have them otherwise
            person.kind = 'standard' if p.kind == 'standard' else 'kept'
        m.people.append(person)
    m.known, m.asked = {p.object: p for p in m.people}, 0
    if people.quaternions(p.name for p in found):
        m.unsaved = True
    flow.job.save_state(
        people=[
            {
                'object': p.object,
                'kind': p.kind,
                'from': p.object,
                # left as they were by the tasker: not rebuilt when the shot opens again
                **({'retained': True} if p.kind == 'kept' and p.object in retained else {}),
            }
            for p in m.people
        ]
    )
    from ..work import desk

    desk.opened(flow.job.state['people'])
    last_result()
    show_video()
    if not m.all_named():
        m.step, m.reached = 2, 2
    flow.ask(0)
    flow.refresh()
    bpy.app.timers.register(_look_through, first_interval=0.2)
    return True


def _look_through():
    """Blender sets the view itself right after it has loaded a file"""
    from .. import ui

    try:
        bpy.context.window_manager.m3ds_view = 'camera'
        ui.through_camera(True)
        look.show_all_frames()
    except Exception:  # noqa: BLE001 - only the view: the work is not touched
        traceback.print_exc()
    return None
