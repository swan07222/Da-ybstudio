"""One writer per shot, input protection and recoverable delivery."""

from __future__ import annotations

import contextlib
import csv
import datetime
import hashlib
import io
import json
import os
import threading
import time
import uuid

from . import fsutil, shot, upload
from .packcheck import Stop

ARCHIVE_KEPT = 2  # archived ZIPs of a shot kept besides the one its last check made: the newest ones


def protect(hold, *paths):
    """Deny native replace, write and delete while an input or preview is in use."""
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes as w

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    op = api.CreateFileW
    op.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    op.restype = w.HANDLE
    api.CloseHandle.argtypes = [w.HANDLE]
    for path in paths:
        if path:
            handle = op(str(path), 0x80000000, 1, None, 3, 128, None)
            if handle == w.HANDLE(-1).value:
                raise ctypes.WinError(ctypes.get_last_error())
            hold.callback(api.CloseHandle, handle)


class Lease:
    """The OS releases the byte lock and read handles even on process death."""

    def __init__(self):
        self.stack = None

    def acquire(self, j):
        if self.stack:
            return
        j.work_dir.mkdir(parents=True, exist_ok=True)
        with contextlib.ExitStack() as hold:
            f = hold.enter_context((j.work_dir / '.writer').open('a+b'))
            try:
                fsutil.hold(f)
            except OSError:
                raise Stop(
                    '此镜头已打开。可以在“更多”里只读查看。',
                    'This shot is open in another window. Use Read-only view under More.',
                ) from None
            protect(hold, j.start, j.video)
            self.stack = hold.pop_all()

    def release(self):
        if self.stack:
            self.stack.close()
            self.stack = None


@contextlib.contextmanager
def writer(j):
    lease = Lease()
    lease.acquire(j)
    try:
        yield
    finally:
        lease.release()


def revision(stamp):
    return hashlib.sha256(json.dumps(stamp, sort_keys=True).encode()).hexdigest()[:12]


def archive(bundle, job, restore=False, *, synchronous=False):
    """Only ever move this shot's known output. Keep older bytes out of finished."""
    last = job.state.get('last') or {}
    name = last.get('zip')
    if name not in names(job):
        return
    active = bundle.finished / name
    if shot.is_link(active):
        return
    folder = job.work_dir / 'archive'
    digest = last.get('zip_sha256', '')
    if restore:
        if digest and len(digest) == 64 and digest.isalnum() and not active.exists():
            old = folder / (digest + '.zip')
            if not old.is_file():
                _name_all(folder)  # it may still be waiting for its name
            if old.is_file() and fsutil.sha256(old) == digest:
                bundle.finished.mkdir(exist_ok=True, parents=True)
                old.rename(active)
                upload.remember(active, digest)
        return
    if active.is_file():
        folder.mkdir(exist_ok=True, parents=True)
        held = folder / f'{uuid.uuid4().hex}{UNNAMED}'
        fsutil.replace(active, held)  # out of finished at once; reading it for its name can take a while
        if synchronous:
            _name_all(folder)
        else:
            threading.Thread(target=_name_all, args=(folder,), daemon=True).start()


UNNAMED = '.unnamed'  # an archived ZIP whose digest is still being read: it gets <sha256>.zip then
_naming = threading.Lock()


def _name_all(folder):
    """Give each archived ZIP still without one its name, <sha256>.zip. Runs beside the window, never touching Blender's data, and
    again in Blender's thread when a ZIP is wanted back before that was done. One at a time"""
    with _naming:
        for held in folder.glob('*' + UNNAMED):
            with contextlib.suppress(OSError):
                fsutil.replace(held, folder / (fsutil.sha256(held) + '.zip'))


def _drop_old(bundle, job):
    """The ZIP this shot had in another installation of Studio (shot.open_copy) leaves finished/: nobody approved it here"""
    old = job.state.get('old_zip')
    if not isinstance(old, dict):
        return
    active = bundle.finished / str(old.get('zip'))
    if active.name in names(job) and active.is_file() and not shot.is_link(active):
        digest = fsutil.sha256(active)
        if digest == old.get('zip_sha256'):
            folder = job.work_dir / 'archive'
            folder.mkdir(exist_ok=True, parents=True)
            try:
                fsutil.replace(active, folder / (digest + '.zip'), ())
            except OSError as exc:
                if fsutil.busy(exc):
                    return  # open in another program: the next time
                raise
    with shot.STATE_LOCK:
        job.write_state({k: v for k, v in job.read_state().items() if k != 'old_zip'})


def reconcile(bundle, job):
    if job.state.get('running'):
        return
    if (job.work_dir / 'publishing.json').exists():  # a passed check whose ZIP could not be put in its place yet
        recover_delivery(job, bundle.finished)
        if (job.work_dir / 'publishing.json').exists():
            return
    _drop_old(bundle, job)
    archive(bundle, job, job.status == shot.READY)


def names(job):
    """What this shot's finished ZIP may be called"""
    return (job.package + '.zip', job.package + '-repair.zip')


def in_the_way(target):
    """The Stop for a finished ZIP another program holds open, so that no other can take its place; None when it is free"""
    try:
        os.replace(target, target)
    except FileNotFoundError:
        return None
    except OSError as exc:
        if not fsutil.busy(exc):
            return None
        return Stop(
            f'finished/{target.name} 正被别的程序打开。请关闭那个程序，再检查一次。',
            f'finished/{target.name} is open in another program. Close that program, then check again.',
            str(exc),
        )
    return None


def publish(job, staged, target, record):
    """The new ZIP goes to the shot's own archive first, with the intent beside it: whatever stops it after that, recover_delivery()
    puts it in its place later, and the minutes of checking are not lost"""
    folder = job.work_dir / 'archive'
    folder.mkdir(exist_ok=True)
    fsutil.replace(staged, folder / (record['zip_sha256'] + '.zip'))
    shot.write_json(job.work_dir / 'publishing.json', record)
    try:
        _put(job, target, record, fsutil.RETRY)
    except OSError as exc:
        if not fsutil.busy(exc):
            raise
        raise Stop(
            f'检查已通过，但 finished/{target.name} 正被别的程序打开。关闭那个程序后，Studio 会自动放好新的 ZIP。',
            f'The check passed, but finished/{target.name} is open in another program. Close that program, and Studio puts the new ZIP in its place.',
            str(exc),
        ) from exc


def _put(job, target, record, delays=()):
    """The archived ZIP of record to target; the one there goes to the archive. Again and again until it is done"""
    folder = job.work_dir / 'archive'
    new = folder / (record['zip_sha256'] + '.zip')
    if new.is_file():
        if target.exists():
            fsutil.replace(target, folder / (fsutil.sha256(target) + '.zip'), delays)
        target.parent.mkdir(parents=True, exist_ok=True)
        fsutil.replace(new, target, delays)
    job.save_state(last=record, uploaded=None)
    (job.work_dir / 'publishing.json').unlink(missing_ok=True)


def recover_delivery(job, finished):
    pending = job.work_dir / 'publishing.json'
    rec = shot.read_json(pending)
    if not rec:
        return
    name, digest = rec.get('zip'), str(rec.get('zip_sha256'))
    if name in names(job) and shot.SHA_RE.fullmatch(digest):
        file, new = finished / name, job.work_dir / 'archive' / (digest + '.zip')
        if file.is_file() and fsutil.sha256(file) == digest:
            job.save_state(last=rec, uploaded=None)
        elif new.is_file() and not shot.is_link(new) and not shot.is_link(file) and fsutil.sha256(new) == digest:
            try:
                _put(job, file, rec)
            except OSError as exc:
                if fsutil.busy(exc):
                    return  # still open in the other program: the next time
                raise
    pending.unlink(missing_ok=True)


def recover_shot(bundle, job):
    """Finish or undo what a check of this shot that was cut off left. True when one was; nothing while a check still runs"""
    state = job.state
    folders = [folder / str(state.get('running')) for folder in (bundle.temp, bundle.scratch)]
    interrupted = bool(state.get('running')) and not any(_running(folder) for folder in folders)
    if not interrupted and state.get('running'):
        return False
    if not (
        interrupted
        or (job.work_dir / 'publishing.json').exists()
        or state.get('old_zip')
        or (state.get('last') or {}).get('zip')
    ):
        return False
    try:
        with writer(job):
            recover_delivery(job, bundle.finished)
            if interrupted:
                with shot.STATE_LOCK:
                    job.write_state({k: v for k, v in job.read_state().items() if k != 'running'})
            reconcile(bundle, job)
    except (Stop, OSError):
        return False
    return interrupted


def _running(temp):
    """A check works in this folder: Windows refuses to rename the file it holds open"""
    try:
        os.replace(temp / 'running', temp / 'running')
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return False


def prune_archive(job, kept=ARCHIVE_KEPT):
    """Archived ZIPs (work/archive/<sha256>.zip) grow with every check that is made again: keep the one the shot's last check made
    (it may be put back into finished) and the newest few, delete the others. ZIPs still waiting for their name are left alone"""
    folder = job.work_dir / 'archive'
    if not shot.inside(job.folder, folder):
        return
    waiting = shot.read_json(job.work_dir / 'publishing.json', {}).get('zip_sha256')
    current = ((job.state.get('last') or {}).get('zip_sha256'), waiting)
    found = []
    for p in folder.glob('*.zip'):
        with contextlib.suppress(OSError):
            if p.is_file() and not shot.is_link(p) and shot.SHA_RE.fullmatch(p.stem):
                found.append((p.stat().st_mtime_ns, p))
    others = [p for _, p in sorted(found, reverse=True) if p.stem not in current]
    for p in others[kept:]:
        with contextlib.suppress(OSError):
            p.unlink()


def prune(job, limit=100 * 1024**2, days=30):
    """Prune generated diagnostics, and archived ZIPs beyond the newest few (prune_archive). Never touch scenes or snapshots."""
    prune_archive(job)
    root = job.work_dir / 'checks'
    latest = (job.state.get('last') or {}).get('check')
    size = 0
    files = [
        p
        for p in root.glob('*/**/*')
        if p.is_file()
        and p.suffix in ('.log', '.json', '.md')
        and p.relative_to(root).parts[0] != latest
        and shot.inside(root, p)
    ]
    for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
        info = p.stat()
        if size + info.st_size > limit or time.time() - info.st_mtime > days * 86400:
            p.unlink(missing_ok=True)
        else:
            size += info.st_size


def handoff(bundle, shots):
    folder = bundle.root / 'handoff'
    folder.mkdir(exist_ok=True)
    file = folder / 'verified.csv'
    text = io.StringIO(newline='')
    out = csv.writer(text)
    out.writerow(('package', 'repair', 'revision', 'zip', 'bytes', 'sha256', 'verified_at', 'manual_upload_mark'))
    for j in shots:
        state = j.state
        last = state.get('last') or {}
        if not state.get('running') and upload.finished_zip(bundle, j, verify=True) and last == j.state.get('last'):
            out.writerow(
                (
                    j.package,
                    int(j.fix),
                    revision(last['stamp']),
                    last['zip'],
                    last['zip_bytes'],
                    last['zip_sha256'],
                    datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
                    (state.get('uploaded') or {}).get('at', ''),
                )
            )
    fsutil.atomic_write(file, text.getvalue(), encoding='utf-8-sig')
    return file
