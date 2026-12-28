"""flow.py's part before a shot is open: the start-up test, the list of shots, the practice and opening a shot."""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import traceback

import bpy

from .. import checks, jobs, model, notes, selftest, upload
from ..packcheck import Stop
from .. import flow


# ---------- Before a shot is open ----------


def this_pc():
    """A short sign of this PC (a digest of its name): the settings and help files never hold the name itself"""
    return hashlib.sha256(os.environ.get('COMPUTERNAME', '').encode('utf-8')).hexdigest()[:12]


def alive(pid):
    """Is a process of this number running"""
    if pid == os.getpid():
        return True
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes

    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.GetLastError() == 5  # access denied: it is there
    try:
        code = ctypes.c_ulong()
        return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
    finally:
        kernel.CloseHandle(handle)


def clear_practice(folder):
    """Practice copies of Studios that are no longer running (settings/practice/<process>): each is a whole shot"""
    for p in folder.iterdir() if folder.is_dir() else ():
        if p.is_dir() and p.name.isdigit() and not alive(int(p.name)):
            shutil.rmtree(p, ignore_errors=True)


def start(full=False):
    """Test the folder, clear what a crash left, list the shots. full: hash every tool file again (after the tool was found unfit:
    the tasker may have put files back), not only those not hashed at an earlier start"""
    m = model.now
    m.first = not flow.settings().get('practised')
    flow._load(None)

    def todo(tell, cancelled):
        with contextlib.suppress(OSError):
            clear_practice(flow.bundle.settings / 'practice')
        # the graphics card is slow to test: once for each PC and version of the tool. Every full check renders anyway
        here = f"{this_pc()} {flow.bundle.version.get('tool')} {flow.bundle.version.get('blender')}"
        done = flow.settings().get('rendered') == here
        bad = [
            r
            for r in selftest.run(flow.bundle, [k for k in selftest.CHECKS if not (done and k == 'render')], full=full)
            if not r['ok']
        ]
        if not bad and not done:
            flow.keep(rendered=here)
        return bad, [] if bad else checks.recover(flow.bundle), ([], []) if bad else jobs.load_all(flow.bundle.jobs)

    def then(result):
        bad, m.cut, found = result
        m.unfit = [{'text': [r['zh'], r['en']], 'do': [r['do_zh'], r['do_en']], 'details': r['details']} for r in bad]
        _list(found)
        m.resume = flow.settings().get('last_shot', '')
        if m.first and not m.unfit:  # a new PC: the guided practice starts by itself, once this task has ended
            bpy.app.timers.register(_first_practice, first_interval=0.3)

    flow._begin('start', todo, then)


def look_again():
    if model.now.unfit:
        return start(full=True)
    flow._begin('list', lambda tell, cancelled: jobs.load_all(flow.bundle.jobs), _list)


def _shot(j):
    return model.Shot(
        j.package,
        _status(j),
        j.returned,
        [j.notes, j.notes],
        len(j.marks),
        [j.problem.zh, j.problem.en] if j.problem else None,
        j,
        j.title,
        j.worked_on,
    )


def _status(j):
    status = j.status
    if status == jobs.READY and (not upload.finished_zip(flow.bundle, j, soon=True) or _pending_edit(j)):
        return jobs.WORKING
    return status


def _pending_edit(j):
    return bool(flow.job and j.folder == flow.job.folder and (bpy.data.is_dirty or flow._names_at or model.now.unsaved))


def _list(found):
    m = model.now
    chosen = m.current.name if m.current else None
    m.shots, m.zips = [_shot(j) for j in found[0]], [{'name': name, 'text': [s.zh, s.en]} for name, s in found[1]]
    m.shot = next((i for i, s in enumerate(m.shots) if s.name == chosen), 0)
    m.backups = []
    for p in flow.bundle.jobs.glob('.previous/*/*'):
        if p.is_dir() and jobs.NAME_RE.fullmatch(p.name) and jobs.inside(flow.bundle.jobs, p):
            with contextlib.suppress(OSError):
                m.backups.append((p.parent.stat().st_mtime, p))
    m.backups.sort(reverse=True)
    m.incoming = [
        jobs.Job(p)
        for p in flow.bundle.jobs.glob('.incoming/*/*')
        if p.is_dir() and jobs.NAME_RE.fullmatch(p.name) and jobs.inside(flow.bundle.jobs, p)
    ]


def refresh():
    """The shots' states, after a check or when going back to the list"""
    m = model.now
    for s in m.shots:
        if s.job:
            s.status = _status(s.job)


_notes_seen = [None, None]  # the open shot, and the reviewer's files in it as they were last


def _new_notes():
    """The reviewer's notes that came while the shot is open here are shown at once. True when there are new ones"""
    j, m, seen = flow.job, model.now, []
    with contextlib.suppress(OSError):
        with os.scandir(j.folder / 'review') as files:
            seen = sorted((f.name, f.stat().st_size, f.stat().st_mtime_ns) for f in files)
    from .. import work

    was, _notes_seen[:] = list(_notes_seen), [j.folder, seen]
    if was[0] != j.folder or was[1] == seen or not seen:
        return False
    for i, s in enumerate(m.shots):
        if s.job and s.job.folder == j.folder:
            m.shots[i] = _shot(s.job)
    # a request that comes again is open again, as the window writes it too (files.review), whoever is first
    m.local['notes'] = notes.asked_again(j.state.get('notes'), j.notes)
    if not (m.preview or m.compare or m.progress):
        work.tell('sent_back_now')
    return True


def _take_mark_request(j):
    """The desktop app's "mark as uploaded" for a shot this Studio holds (only a file check when there is none). True when written"""
    try:
        return upload.take_mark_request(flow.bundle, j)
    except (OSError, Stop) as error:
        print('Studio: the mark asked by the desktop app was not written:', error)
        return False


def _owns(shot):
    return flow.job is not None and flow.job.folder == shot.folder and flow._lease.stack is not None


def show_zip(package):
    """The shot's finished ZIP in Explorer, read again first"""
    shot = next((s.job for s in model.now.shots if s.job and s.job.package == package), None)
    path = upload.finished_zip(flow.bundle, shot, verify=True) if shot and not _pending_edit(shot) else None
    if path:
        return upload.show(path)
    flow.say(
        Stop('文件已更改或不存在，请重新做最终检查。', 'The shot or ZIP changed or is missing. Run Final check again.')
    )
    refresh()


def show_marks():
    """The reviewer's marked pictures, in Windows' own viewer"""
    shot = model.now.current
    for p in shot.job.marks[:6] if shot and shot.job else ():
        if not flow.open_file(p):
            break


def show_finished():
    if flow.job and not model.now.practice:
        show_zip(flow.job.package)


def practise():
    """A fresh practice shot, kept apart from the real ones"""
    skip_practice()
    model.now.help = False
    folder = flow.bundle.settings / 'practice' / str(os.getpid()) / flow.PRACTICE

    def find_job():
        sample = flow.bundle.app / 'sample'
        shutil.rmtree(folder, ignore_errors=True)
        (folder / 'target').mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample / 'start.blend', folder / 'start.blend')
        shutil.copyfile(sample / 'original.mp4', folder / 'target/original.mp4')
        return jobs.Job(folder)

    flow._open(find_job)


def _first_practice():
    try:
        if flow._task is not None:
            return 0.3
        if model.now.first and not flow.job and flow.going is None:
            practise()
    except Exception as exc:  # noqa: BLE001 - a one-time timer that raises would leave nothing said
        traceback.print_exc()
        flow.say(Stop(*flow.WRONG, f'{type(exc).__name__}: {exc}{flow.where(exc)}'))
    return None


def skip_practice():
    flow.keep(practised=True)
    model.now.first = False


def open_shot():
    m, shot = model.now, model.now.current
    if flow.job and shot.job and shot.job.folder == flow.job.folder:  # it is open already
        m.step = min(3, m.reached)
    elif shot.job and shot.job.problem:
        flow.say(shot.job.problem)
    elif shot.job:
        flow._open(lambda: shot.job)
