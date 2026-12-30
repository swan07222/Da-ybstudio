"""What the buttons do: open a shot, prepare it, save it, check it. Slow work runs beside the window in a thread, which never touches
Blender's data; the timer _tick takes its result over and does Blender's part in small pieces, so that the window stays alive."""

from __future__ import annotations

import contextlib
import ctypes
import os
from pathlib import Path
import threading
import time
import traceback
import uuid

import bpy

from .. import jobs, look, model, nowfile, status, storage, texts, versions
from ..bundle import Bundle
from ..packcheck import Cancelled, Stop

PRACTICE = 'ppractice0_t001-1'
AUTOSAVE = 60  # seconds
VIDEO = 'M3DS original'  # the original behind the camera; never saved in the work file
STAGES = {
    'help': ('help',),
    'update': ('update',),
    'open': ('files', 'video', 'people'),
    'check': ('copy', 'pack', 'render', 'check', 'deliver'),
    'quick': ('export', 'measure'),
    'fix': ('fix',),
    'look': ('look',),
    'compare_video': ('copy', 'pack', 'render'),
    'take': ('files',),
}
WRONG = (
    '工具出错了，这一步没有完成。请再试一次。',
    'Something went wrong in the tool, so this step did not finish. Try again.',
)

ADDON = Path(__file__).resolve().parents[1]
bundle = Bundle(ADDON.parents[2])
jobs.know_versions(bundle)
_lease = storage.Lease()
job = None  # the open one
facts = {}  # its video (without one, its scene): width, height, rate, frames
_task = None
_opening = False
_names_at = 0.0  # when a name was last typed and not yet kept
_saved_at = 0.0
_operator = None  # the last operator Blender ran, to tell input in Studio from a playing animation


class Task:
    """Slow work: todo(tell, cancelled) in a thread, then then(result) in Blender, at once or as a generator step by step; fail(Stop) else.
    The thread only tells how far it is (tell); _tick alone puts that on the screen (progress), so the two never write over each other"""

    def __init__(self, kind, todo, then, fail=None, start=True):  # noqa: F811 - public task option, distinct from flow.start
        self.ident = uuid.uuid4().hex
        self.shot = job
        self.kind, self.then, self.fail = kind, then, fail or say
        self.stop, self.began, self.generator = threading.Event(), time.monotonic(), None
        self.result = self.error = None
        self.lock, self.told, self.stage, self.render_at = threading.Lock(), None, '', None
        self.thread = threading.Thread(target=self._run, args=(todo,), daemon=True)
        model.now.progress = {
            'id': self.ident,
            'kind': kind,
            'stage': '',
            'n': 1,
            'of': len(STAGES.get(kind, '1')),
            'done': 0,
            'total': 0,
            'seconds': 0,
        }
        if start:
            self.thread.start()

    def _run(self, todo):
        try:
            self.result = todo(self.tell, self.stop.is_set)
        except (Stop, Cancelled) as stop:
            self.error = stop
        except Exception as exc:
            self.error = Stop(*WRONG, f'{type(exc).__name__}: {exc}{where(exc)}')

    def tell(self, stage, done=0, total=0):
        """How far the work is: from the thread, or from Blender (a fix). Only kept here; progress() shows it"""
        with self.lock:
            if stage == 'render' and self.stage != 'render':
                self.render_at = time.monotonic()
            self.stage, self.told = stage, (stage, done, total)

    def progress(self, p):
        """The progress to show, from p, the one shown now: the step told last, the time passed, and the time left of a render"""
        with self.lock:
            told, render_at = self.told, self.render_at
        p = {**p, 'seconds': int(time.monotonic() - self.began)}
        if told is not None:
            stage, done, total = told
            names = STAGES.get(self.kind, ())
            p.pop('eta', None)
            if stage == 'render' and done >= 5 and total > done and render_at is not None:
                p['eta'] = round((time.monotonic() - render_at) * (total - done) / done)
            p.update(
                stage=stage, n=names.index(stage) + 1 if stage in names else len(names) or 1, done=done, total=total
            )
        return p

    def step(self):
        """Go on in Blender. False when all is done"""
        if self.error or self.stop.is_set() and self.kind != 'check':
            raise self.error or Cancelled()
        if self.generator is None and self.shot is not job:
            raise Cancelled()
        if self.generator is None:
            self.generator = self.then(self.result)
            if self.generator is None:
                return False
        until = time.monotonic() + 0.15
        while time.monotonic() < until:
            try:
                next(self.generator)
            except StopIteration:
                return False
        return True


def _begin(*args):
    """Start a task. One at a time: while one runs the tasker is told to wait, and False is returned"""
    global _task
    if _task is not None:
        if not _stepping[0]:  # a press while one runs; from the end of a task (its then) nothing is said, as before
            say(Stop(*texts.TEXTS['busy_wait']))
        return False
    if args[0] != 'export':
        model.now.exported = ''  # said once; from here on it is about older work
    if model.now.edit_clock:
        key, _, seconds, count = model.now.edit_clock
        model.now.edit_clock = key, None, seconds, count
    _task = Task(*args)
    return True


begin = _begin
_stepping = [False]  # True while a task's Blender part runs (Task.step)


def working():
    return _task is not None


def can_change():
    """Shared gate for Studio navigation, preview, checks and keyboard saves."""
    m = model.now
    return not (
        working()
        or m.progress is not None
        or m.preview
        or m.peek
        or m.inspecting
        or m.placing
        or m.holding
        or m.restart
    )


def before_switch():
    """Commit pending names and edits before another scene replaces this one."""
    if not can_change():
        return False
    return not job or save()  # it writes only what is not in the work file yet


def tell_progress(done, total, stage='fix'):
    """From a task's part in Blender (a fix, the poses looked at)"""
    if _task:
        _task.tell(stage, done, total)


_tick_error = ['', 0]  # the last error of _tick, and how often it came again


def _tick():
    """Everything that goes on by itself: the running task, names and work kept. It must never stop, whatever goes wrong:
    Blender drops a timer whose function raises, and then nothing is saved again and a progress bar never goes away"""
    global _task
    try:
        return _tick_once()
    except Exception as exc:  # noqa: BLE001 - the timer has to live on
        last = traceback.extract_tb(exc.__traceback__)[-1:]
        sign = type(exc).__name__, str(exc), [(f.filename, f.lineno) for f in last]
        if sign != _tick_error[0]:  # printed once; the same error again is only counted (it would come twice a second)
            _tick_error[:] = [sign, 0]
            traceback.print_exc()
        else:
            _tick_error[1] += 1
            if _tick_error[1] in (10, 100) or _tick_error[1] % 1000 == 0:
                print(f'Studio: the same error again ({_tick_error[1]} times)')
        if _task is not None and not _task.thread.is_alive():
            _task, model.now.progress = None, None  # the task cannot end by itself any more: let the tasker go on
        with contextlib.suppress(Exception):
            redraw()
        return 0.5


def _idle():
    """Twice a second while no task runs: a failed backup said, names, a camera move and the work kept, and whether the check still holds"""
    from .. import work
    from ..work import desk

    if not versions.failures.empty() and not model.now.trouble:
        name, reason = versions.failures.get_nowait()
        say(
            Stop(
                '作品已保存，备份失败。请检查磁盘空间。',
                'Work saved. Backup failed. Check disk space and retry the backup.',
                f'{name} · {reason}',
            )
        )
        redraw()
    if _names_at and time.monotonic() - _names_at > 1:
        keep_names()
    work.camera_rest()  # before the tick, which may change the frame
    with contextlib.suppress(OSError, RuntimeError, ReferenceError):
        desk.tick()
    if job and (model.now.quick or model.now.result) and not model.now.preview:
        old = model.now.stale
        with contextlib.suppress(OSError):
            _update_stale(cached=True)
        if old != model.now.stale:
            refresh()
            redraw()
    if job and model.now.exported and unsaved():
        model.now.exported = ''
        redraw()
    if job and _new_notes():
        redraw()
    if job and submit_moved():
        redraw()
    if job and unsaved() and time.monotonic() - _saved_at > AUTOSAVE and not _busy():
        save()
    if job and _owns(job) and _take_mark_request(job):  # asked by the desktop app while the shot is open here
        refresh()
        redraw()


def _tick_once():
    from ..scene import fixes

    global _task
    task = _task
    if task is None:
        _idle()
        return 0.5
    p = model.now.progress
    if p is not None and p.get('id') == task.ident:
        model.now.progress = task.progress(p)
    redraw()
    if task.thread.is_alive():
        return 0.2
    error = None
    _stepping[0] = True
    try:
        if task.step():
            return 0.02
    except (Stop, Cancelled, fixes.Stuck) as stop:
        error = stop
    except Exception as exc:
        traceback.print_exc()
        error = Stop(*WRONG, f'{type(exc).__name__}: {exc}{where(exc)}')
    finally:
        _stepping[0] = False
    _task, model.now.progress = None, None
    if job is None:
        with contextlib.suppress(Exception):
            _lease.release()  # the shot was left while the task ran (another file was opened): let go of it now
    if error:
        _failed(task, error)
    redraw()
    return 0.2


def _failed(task, error):
    """The task's own fail handler; when that raises too, the first error is still shown, not lost"""
    if task.generator is not None:
        with contextlib.suppress(Exception):
            task.generator.close()
    try:
        task.fail(error)
    except Exception:  # noqa: BLE001 - the original error is what the tasker must see
        traceback.print_exc()
        say(error)


def where(exc):
    """' (people.py:559 difference)': the last place in Studio's own code an error passed, for the help file"""
    mine = [f for f in traceback.extract_tb(exc.__traceback__) if ADDON in Path(os.path.abspath(f.filename)).parents]
    if not mine:
        return ''
    file = Path(os.path.abspath(mine[-1].filename)).relative_to(ADDON).as_posix()  # with its folder: 'flow/__init__.py'
    return f' ({file}:{mine[-1].lineno} {mine[-1].name})'


def _busy():
    """Not while the tasker plays, drags or types"""
    m = model.now
    if m.preview or m.holding:
        return True
    window = look.main_window()
    return window is not None and (window.screen.is_animation_playing or len(window.modal_operators) > 0)


def cancel():
    if _task:
        _task.stop.set()


def cancelling():
    return bool(_task) and _task.stop.is_set()


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            area.tag_redraw()


def say(stop, retry=''):
    """Show why something did not work, in the panel. retry: 'save' when saving again is the answer; the next save that works takes it away"""
    model.now.trouble = (
        None
        if isinstance(stop, Cancelled)
        else {'text': [stop.zh, stop.en], 'details': stop.details, **({'retry': retry} if retry else {})}
    )
    redraw()


def dismiss_trouble():
    model.now.trouble = None


def dismiss_recovered():
    model.now.recovered = ''
    if job:
        job.save_state(recovered='')


def unsaved():
    """The open shot has edits that are not in its work file"""
    m = model.now
    return bool(job and not (m.peek or m.inspecting) and (bpy.data.is_dirty or m.unsaved or _names_at))


def open_file(path):
    """A file or folder in Windows' own program for it; a failure is said in the panel, not shown as Python's error"""
    try:
        os.startfile(path)
        return True
    except OSError as exc:
        say(Stop(*texts.TEXTS['cannot_open_file'], f'{path}: {exc}'))
        return False


# ---------- What the tool remembers about itself ----------

_settings = {}  # file -> (its size and time, what it holds): the panels ask on every redraw


def settings():
    """Studio's own settings (studio.json)"""
    return _read('studio.json')


def _read(name):
    """A file of settings; read again only when it changed"""
    path = bundle.settings / name
    try:
        info = path.stat()
        seen = info.st_size, info.st_mtime_ns
    except OSError:
        seen = None
    if seen is None or seen != _settings.get(path, (None,))[0]:
        _settings[path] = seen, jobs.read_json(path, {})
    return dict(_settings[path][1])


def keep(**changes):
    with contextlib.suppress(OSError):
        jobs.write_json(bundle.settings / 'studio.json', {**settings(), **changes})


APPEARANCES = 'dark', 'light', 'system'


def appearance():
    """Dark, light or as Windows is: one choice for Blender and the Studio window, which keeps it in window.json"""
    chosen = _read('window.json').get('theme')
    return chosen if chosen in APPEARANCES else 'dark'


def keep_appearance(name):
    with contextlib.suppress(OSError):
        jobs.write_json(bundle.settings / 'window.json', {**_read('window.json'), 'theme': name})


def is_dark():
    if appearance() != 'system':
        return appearance() == 'dark'
    with contextlib.suppress(OSError):
        import winreg

        key = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as at:
            return not winreg.QueryValueEx(at, 'AppsUseLightTheme')[0]
    return False


def use_language(language=None):
    if language:
        keep(language=language)
    else:
        # chosen here, in the Studio window, or in the desktop app that started Studio; else the language of Windows
        window = jobs.read_json(bundle.settings / 'window.json', {}).get('lang')
        asked = settings().get('language'), window, os.environ.get('MODEL3D_APP_LANG'), windows_language()
        texts.choose(next(code for code in asked if code in texts.LANGUAGES))


def windows_language():
    """'zh' on a Chinese Windows, else 'en', as the Studio window has it"""
    if os.name != 'nt':
        return 'zh'
    return 'zh' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 4 else 'en'  # 4: LANG_CHINESE


going = None  # flow_app.Going: the shot on its way to the screen

# Parts kept in modules of their own; their names are also reached here (other modules and the tests use them)
from .flow_help import (  # noqa: E402, F401
    close_help,
    go_back,
    install_update,
    look_for_updates,
    make_help_file,
    open_guide,
    open_help,
    restart_now,
    show_help_folder,
)
from .flow_shots import (  # noqa: E402, F401
    _first_practice,
    _list,
    _new_notes,
    _owns,
    _take_mark_request,
    alive,
    clear_practice,
    look_again,
    open_shot,
    practise,
    refresh,
    show_finished,
    show_marks,
    show_zip,
    skip_practice,
    start,
    this_pc,
)
from .flow_prepare import (  # noqa: E402, F401
    _load,
    _open,
    _opened,
    ask,
    confirm_names,
    fit,
    floor_below,
    keep_before_preparation,
    keep_names,
    name_typed,
    seen_best,
)
from .flow_save import (  # noqa: E402, F401
    _after_load,
    _after_save,
    _after_undo,
    _before_frame,
    _before_save,
    _before_undo,
    _look_through,
    _update_stale,
    changed,
    check,
    close_file,
    empty,
    full_check,
    hide_video,
    last_result,
    leave_view,
    let_go,
    make_compare_video,
    plain_view,
    reopen,
    retry_save,
    save,
    save_copy,
    show_video,
    video_cameras,
)
from .flow_app import (  # noqa: E402, F401
    LISTED,
    OPENING,
    Going,
    _go,
    _now_tick,
    _status_tick,
    go,
    goes_on,
    tell_now,
    want,
)
from .flow_files import (  # noqa: E402, F401
    add_video,
    export,
    is_task,
    of_app,
    open_path,
    open_same,
    submit,
    submit_moved,
    submit_state,
    task_words,
)


# ---------- Start and end ----------

HANDLERS = {
    'save_pre': _before_save,
    'save_post': _after_save,
    'undo_pre': _before_undo,
    'redo_pre': _before_undo,
    'undo_post': _after_undo,
    'redo_post': _after_undo,
    'load_post': _after_load,
    'frame_change_pre': _before_frame,
}


def register():
    for name, call in HANDLERS.items():
        getattr(bpy.app.handlers, name).append(call)
    bpy.app.timers.register(_tick, first_interval=0.5, persistent=True)
    if not bpy.app.background:
        nowfile.start(bundle.settings)
        bpy.app.timers.register(_now_tick, first_interval=1, persistent=True)
        bpy.app.timers.register(_status_tick, first_interval=0.5, persistent=True)


def unregister():
    for timer in (_tick, _now_tick, _status_tick, _go, _look_through, _first_practice):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
    for name, call in HANDLERS.items():
        if call in getattr(bpy.app.handlers, name):
            getattr(bpy.app.handlers, name).remove(call)
    if nowfile.tracker is not None:
        with contextlib.suppress(Exception):
            nowfile.tracker.leave()
        nowfile.tracker = None
    status.remove(bundle.temp)


def leave():
    """Blender closes: stop what runs and keep the work"""
    if nowfile.tracker is not None:
        with contextlib.suppress(Exception):
            nowfile.tracker.leave()
    status.remove(bundle.temp)  # the desktop app then knows Studio has closed
    if _task:
        _task.stop.set()
        if _task.kind in ('open', 'check'):  # these clean up after themselves; the start-up test changes nothing
            _task.thread.join(5)  # not long: Windows takes a window that does not close for a hung one
    if job:
        if model.now.preview:
            try:
                model.now.preview.finish(False)
            except Exception:  # noqa: BLE001 - the save below matters more
                traceback.print_exc()
            model.now.preview = None
        if model.now.placing:
            _drop_placed()
        if _undo_fix_task():
            save()
    _lease.release()


def _drop_placed():
    """The thing that hangs on the pointer until the click is not part of the shot"""
    o = bpy.data.objects.get(model.now.footprint)
    if o:
        from ..scene.scene_tools import remove

        remove(o)
    model.now.placing = model.now.footprint = ''


def _undo_fix_task():
    """A fix half made is taken back, so that the edits before it can be saved. False when that is not possible"""
    if _task is None or _task.kind != 'fix' or _task.generator is None:
        return True
    try:
        _task.generator.close()
        _task.fail(Cancelled())
        return True
    except Exception:  # noqa: BLE001 - then the last save stays as it is
        traceback.print_exc()
        return False
