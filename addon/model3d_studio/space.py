"""The disk space of the shots, for the Studio window: how much each takes, putting one aside in jobs/.previous and back, deleting one
kept there for good, and clearing what stopped programs left. Pure Python (no bpy)."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path
import re
import shutil
import stat
import time
import uuid

from . import fsutil, jobs, storage
from .packcheck import Stop

KEY, WAITING = re.compile(r'[0-9a-f]{32}'), re.compile(r'[0-9a-f]{16}')  # folders of .previous, and of .incoming
TRASH = '.trash-'  # jobs/.trash-<id>: being deleted
OF_JOBS = ('.open-*', '.copy-*', '.unpack-*', '.import-*', '.*.part', '*.part', '.incoming/*/tmp*')
OF_TEMP = ('export-*', 'maya-*', 'import-*', 'convert-*', 'sheet-*', 'delivery-*')
# of the window, without a lock: a task's files on their way, a comparison video to watch, work handed in without a check
OF_WINDOW = ('task-*', 'watch-*', 'submit/*')
DAY = 86400  # what has no lock (made by an older version, or a model waiting for a yes) counts as left only after a day


def size_of(path):
    """Bytes of a file or of all in a folder; links are not followed"""
    path = Path(path)
    total = 0
    with contextlib.suppress(OSError):
        if not path.is_dir():
            return path.stat().st_size
        for folder, inner, names in os.walk(path):
            inner[:] = [n for n in inner if not jobs.is_link(Path(folder) / n)]
            for name in names:
                with contextlib.suppress(OSError):
                    total += os.stat(os.path.join(folder, name), follow_symlinks=False).st_size
    return total


def _kept(bundle):
    root = Path(bundle.jobs)
    return [
        p
        for p in sorted(root.glob('.previous/*/*'))
        if KEY.fullmatch(p.parent.name) and jobs.NAME_RE.fullmatch(p.name) and p.is_dir() and jobs.inside(root, p)
    ]


def _waiting(bundle):
    """Other versions of shots, put aside until the person takes one into use"""
    root = Path(bundle.jobs)
    return [
        p
        for p in sorted(root.glob('.incoming/*/*'))
        if WAITING.fullmatch(p.parent.name) and jobs.NAME_RE.fullmatch(p.name) and p.is_dir() and jobs.inside(root, p)
    ]


def _newest(path):
    """When anything in a folder was written last. A download that is gone on with writes into a folder made long before"""
    times = [path.stat().st_mtime]
    for folder, _, names in os.walk(path):
        for name in names:
            with contextlib.suppress(OSError):
                times.append(os.stat(os.path.join(folder, name), follow_symlinks=False).st_mtime)
    return max(times)


def _to_send(bundle):
    """Finished work that waits until the owner's PC can be reached (app/workspace/member.js): it lies in tmp/submit, however long"""
    said = jobs.read_json(bundle.settings / 'workspace.json', {}).get('waiting')
    rows = said.values() if isinstance(said, dict) else ()
    return {
        os.path.normcase(os.path.abspath(str(row['file']))) for row in rows if isinstance(row, dict) and row.get('file')
    }


def _of_window(bundle):
    waits, now, out = _to_send(bundle), time.time(), []
    for pattern in OF_WINDOW:
        for path in bundle.temp.glob(pattern):
            with contextlib.suppress(OSError):
                if jobs.is_link(path) or os.path.normcase(os.path.abspath(path)) in waits:
                    continue
                if now - _newest(path) > DAY:
                    out.append(path)
    return out


def _leftovers(bundle):
    """What a killed or crashed program left: half-made folders and files nobody works in any more"""
    root, out = Path(bundle.jobs), list(Path(bundle.jobs).glob(TRASH + '*'))
    for pattern in OF_JOBS:
        out += [p for p in root.glob(pattern) if not jobs.is_link(p) and fsutil.abandoned(p, DAY)]
    for folder in {bundle.temp, bundle.scratch}:
        for pattern in OF_TEMP:
            out += [p for p in folder.glob(pattern) if not jobs.is_link(p) and fsutil.abandoned(p, DAY)]
    return out + _of_window(bundle)


def sizes(bundle):
    root = Path(bundle.jobs)
    root.mkdir(parents=True, exist_ok=True)
    return {
        'shots': {job.package: size_of(job.folder) for job in jobs.shots_in(root)},
        'kept': [
            {
                'key': f'{p.parent.name}/{p.name}',
                'package': p.name,
                'title': jobs.read_json(p / 'job.json', {}).get('title') or p.name,
                'bytes': size_of(p),
                'time': p.parent.stat().st_mtime,
                'waiting': WAITING.fullmatch(p.parent.name) is not None,
            }
            for p in (*_kept(bundle), *_waiting(bundle))
        ],
        'zips': sum(size_of(p) for p in jobs.unpacked_zips(root)),
        'leftovers': sum(size_of(p) for p in _leftovers(bundle)),
    }


def _writable(func, path, _):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _delete(path):
    if path.is_dir():
        with contextlib.suppress(OSError):
            shutil.rmtree(path, onexc=_writable)
    else:
        with contextlib.suppress(OSError):
            path.unlink()
    return not path.exists()


def clean(bundle, zips=False):
    """Delete the leftovers. zips: the ZIPs in jobs/ whose shots are all unpacked, too; only when the person asked. → {'freed': bytes}"""
    freed = 0
    for path in (*_leftovers(bundle), *(jobs.unpacked_zips(bundle.jobs) if zips else ())):
        size = size_of(path)
        if _delete(path):
            freed += size
    for folder in Path(bundle.jobs).glob('.incoming/*'):
        with contextlib.suppress(OSError):
            folder.rmdir()  # only an empty one goes
    return {'freed': freed}


def _find(bundle, key, waiting=False):
    found = (*_kept(bundle), *(_waiting(bundle) if waiting else ()))
    folder = next((p for p in found if f'{p.parent.name}/{p.name}' == key), None)
    if folder is None:
        raise Stop('这个镜头已经不在了。', 'That shot is no longer there.', str(key))
    return folder


def _in_use(package, exc=None):
    return Stop(
        '这个镜头的文件正在使用。请先在 Blender 里关闭它，再试一次。',
        'The files of this shot are in use. Close it in Blender first, then try again.',
        f'{package} {exc or ""}'.strip(),
    )


def archive_shot(bundle, package):
    """Put a shot aside, with its work and its finished ZIP. → {'key'} for restore_shot"""
    root = Path(bundle.jobs)
    if not jobs.NAME_RE.fullmatch(str(package)) or not jobs.inside(root, root / str(package)):
        raise Stop('找不到这个镜头。', 'That shot is not there any more.', str(package))
    job = jobs.Job(root / package)
    if not job.folder.is_dir():
        raise Stop('找不到这个镜头。', 'That shot is not there any more.', str(package))
    if (job.work_dir / 'site.json').exists():
        raise Stop('请在桌面应用中更新任务。', 'Update this linked task in the desktop app.', package)
    storage.recover_shot(bundle, job)
    token = uuid.uuid4().hex
    with jobs.import_lock(root):
        aside = root / '.previous' / token / package
        if jobs.is_link(root / '.previous'):
            raise Stop('镜头文件夹不能是链接。', 'A shot folder cannot be a link.', package)
        try:
            with storage.writer(job):
                storage.archive(bundle, job, synchronous=True)
            aside.parent.mkdir(parents=True)
            fsutil.replace(job.folder, aside)
        except (Stop, OSError) as exc:
            with contextlib.suppress(OSError):
                aside.parent.rmdir()
            with contextlib.suppress(Stop, OSError), storage.writer(job):
                storage.reconcile(bundle, job)  # its ZIP back into finished
            if isinstance(exc, OSError) and not fsutil.busy(exc):
                raise
            raise _in_use(package, exc) from exc
    return {'key': f'{token}/{package}'}


def restore_shot(bundle, key):
    """Back into jobs/. When a shot of that name is there, the two change places. → {'package', 'backup': key or ''}"""
    root, folder = Path(bundle.jobs), _find(bundle, key)
    here = jobs.Job(root / folder.name)
    if here.folder.exists():
        storage.recover_shot(bundle, here)
        backup = jobs.apply_revision(root, folder)
        backup = f'{backup.parent.name}/{backup.name}'
    else:
        backup = ''
        with jobs.import_lock(root):
            try:
                fsutil.replace(folder, here.folder)
            except OSError as exc:
                raise (_in_use(folder.name, exc) if fsutil.busy(exc) else exc) from exc
        job = jobs.Job(here.folder)
        with contextlib.suppress(Stop, OSError), storage.writer(job):
            storage.reconcile(bundle, job)
    with contextlib.suppress(OSError):
        folder.parent.rmdir()
    return {'package': folder.name, 'backup': backup}


def delete_kept(bundle, key):
    """Delete a shot kept in jobs/.previous, or a version waiting in .incoming, for good. The person has said yes. → {'freed': bytes}"""
    root, folder = Path(bundle.jobs), _find(bundle, key, waiting=True)
    size = size_of(folder)
    doomed = root / f'{TRASH}{uuid.uuid4().hex}'
    try:
        fsutil.replace(folder, doomed)  # all of it or nothing: a file held open stops it here
    except OSError as exc:
        raise (_in_use(folder.name, exc) if fsutil.busy(exc) else exc) from exc
    with contextlib.suppress(OSError):
        folder.parent.rmdir()
    if not _delete(doomed):
        time.sleep(1)
        _delete(doomed)  # else clean() finishes it
    return {'freed': size}
