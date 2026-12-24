"""Finished ZIPs: which of them are whole and current, and which were handed in elsewhere (a mark beside the shot).
Studio itself has no USB hand-in any more. The Ybtianke desktop app (../Da-desktop-app, studio-helper.py) still loads this file
and copies ZIPs to a USB stick with drives() and to_usb(): do not remove them before that project stops using them.
A ZIP made again after being marked (another size or time) counts as not handed in."""

import contextlib
import csv
import ctypes
import datetime
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

from . import fsutil, shot
from .packcheck import Stop

HAND_IN = 'Ybtianke-hand-in'  # the folder on the USB stick; the team leader uploads what is in it
OLD_HAND_IN = 'Model3D-hand-in'  # its name before Ybtianke: a stick may still have it; a ZIP in it counts, new copies go to HAND_IN
LIST = 'hand-in.csv'  # one line per ZIP copied there, so the leader can see what came and that it is whole


BIG = 32 << 20  # a ZIP this size or bigger is read beside the window when soon=True

_digests = {}  # (path, size, time written) -> sha256 of the ZIP as it was then; another write has another key
_loaded = set()  # the files of kept digests read by this process
KNOWN = 'zip-digests.json'  # in app/settings: {ZIP name: [size, time written, sha256]}, or the window would read every ZIP at each look
_reading = set()  # keys being read in a thread now
_lock = threading.Lock()


_stamp = fsutil.stamp  # the desktop app's helper (studio-helper.py) uses this name


def remember(path, digest):
    """The sha256 of a ZIP just written (the check worked it out in its own thread), so that it is not read again"""
    with contextlib.suppress(OSError):
        key = (str(path), *_stamp(path))
        with _lock:
            _digests[key] = digest
        _write_known(path, key, digest)


def _known_file(path):
    """Where the digests of the ZIPs in this ZIP's folder are kept, or None outside a tool folder"""
    settings = Path(path).parent.parent / 'app' / 'settings'
    return settings / KNOWN if Path(path).parent.name == 'finished' and settings.is_dir() else None


def _load_known(path):
    file = _known_file(path)
    if file is None or file in _loaded:
        return
    rows = shot.read_json(file, {})
    with _lock:
        _loaded.add(file)
        for name, row in rows.items():
            if isinstance(row, list) and len(row) == 3 and shot.SHA_RE.fullmatch(str(row[2])):
                _digests.setdefault((str(Path(path).parent / name), row[0], row[1]), row[2])


def _write_known(path, key, digest):
    file = _known_file(path)
    if file is None:
        return
    with contextlib.suppress(OSError), shot.STATE_LOCK:
        rows = {name: row for name, row in shot.read_json(file, {}).items() if (Path(path).parent / name).is_file()}
        row = [*key[1:], digest]
        if rows.get(Path(path).name) != row:
            fsutil.write_json(file, {**rows, Path(path).name: row}, indent=None, sync=False)


def _read(path, key):
    """Read the ZIP and keep its digest, when it was not written again meanwhile. None when it was"""
    digest = fsutil.sha256(path)
    if [*key[1:]] != _stamp(path):
        return None
    with _lock:
        _digests[key] = digest
    _write_known(path, key, digest)
    return digest


def _digest(path, stamp, soon):
    """The ZIP's sha256 as it is now. soon: a big one not read yet is read in a thread, and '' is the answer until it is done"""
    key = (str(path), *stamp)
    _load_known(path)
    with _lock:
        known = _digests.get(key)
        if known is None and soon and stamp[0] >= BIG:
            if key not in _reading:
                _reading.add(key)
                threading.Thread(target=_read_beside, args=(path, key), daemon=True).start()
            return ''
    return known if known is not None else _read(path, key)


def _read_beside(path, key):
    try:
        _read(path, key)
    except OSError:
        pass
    finally:
        with _lock:
            _reading.discard(key)


def finished_zip(bundle, job, *, verify=False, soon=False):
    """The ZIP of the shot's last passed check, if it is still in finished/. Its digest is read once per ZIP (size and time written);
    verify: read it again now. soon: from Blender's own thread, which must not stop for a big ZIP: one being read in a thread counts
    while its size and time are those of the check, and stops counting when it turns out other"""
    state = job.state
    last = state.get('last') or {}
    if job.status_in(state) != shot.READY or not last.get('zip_sha256') or not last.get('zip'):
        return None
    if last['zip'] != job.package + ('-repair' if job.fix else '') + '.zip':
        return None
    path = bundle.finished / last['zip']
    if path.parent != bundle.finished or shot.is_link(path) or not path.is_file():
        return None
    try:
        stamp = _stamp(path)
        if stamp[0] != last.get('zip_bytes'):
            return None
        if verify:
            digest = _read(path, (str(path), *stamp))
        else:
            digest = _digest(path, stamp, soon)
        if digest == '':
            return path  # being read beside the window
        if digest != last['zip_sha256'] or _stamp(path) != stamp:
            return None
        return path
    except OSError:
        return None


def shown(bundle, job, soon=False):
    """(status, ZIP or None) of a shot as they are shown: one that passed but whose ZIP is gone is being worked on again. soon: as in
    finished_zip()"""
    status = job.status
    path = finished_zip(bundle, job, soon=soon) if status == shot.READY else None
    return (shot.WORKING if status == shot.READY and not path else status), path


def status_of(bundle, job, soon=False):
    return shown(bundle, job, soon)[0]


def _matches_digest(job, mark):
    return not mark.get('sha256') or mark['sha256'] == (job.state.get('last') or {}).get('zip_sha256')


MARK_REQUEST = (
    'mark-request.json'  # in work/: a mark the desktop app's helper left while Studio held the shot (studio-helper.py)
)


def _request(job, path):
    """The helper's mark request for this very ZIP (name and stamp), or None"""
    file = job.work_dir / MARK_REQUEST
    if not path or not file.exists():
        return None
    asked = shot.read_json(file, None)
    if (
        isinstance(asked, dict)
        and asked.get('zip') == path.name
        and asked.get('stamp') == _stamp(path)
        and _matches_digest(job, asked)
    ):
        return asked
    return None


def uploaded(bundle, job, soon=False):
    """When the tasker marked this shot's ZIP as uploaded, or None (also when the ZIP was made again since). A mark the app asked for
    while Studio held the shot counts already; take_mark_request() writes it into the state"""
    return _uploaded(job, finished_zip(bundle, job, soon=soon))


def _uploaded(job, path):
    mark = job.state.get('uploaded') or {}
    if path and mark.get('zip') == path.name and mark.get('stamp') == _stamp(path) and _matches_digest(job, mark):
        return mark.get('at')
    asked = _request(job, path)
    return asked.get('at') if asked else None


def take_mark_request(bundle, job):
    """Write the mark the desktop app asked for into the shot's state, when it is still for the ZIP in finished/; drop it either way.
    Call only while this Studio holds the shot (storage.writer). True when a mark was written"""
    file = job.work_dir / MARK_REQUEST
    if not file.exists():
        return False
    path = finished_zip(bundle, job)
    asked = _request(job, path)
    if asked:
        mark(bundle, job, True, to=str(asked.get('to') or ''), checked=True, at=str(asked.get('at') or '') or None)
    file.unlink(missing_ok=True)
    return bool(asked)


def waiting(bundle, found, soon=False):
    """[{'package', 'zip': Path}] of passed shots whose ZIP is not marked as uploaded. soon: as in finished_zip()"""
    out = []
    for job in found:
        path = finished_zip(bundle, job, soon=soon)
        if path and not _uploaded(job, path):
            out.append({'package': job.package, 'zip': path})
    return out


def mark(bundle, job, done=True, to='', checked=False, at=None):
    """checked: the ZIP was read and compared with its hash a moment ago (to_usb), so it is not read once more. at: when (now)"""
    path = finished_zip(bundle, job, verify=not checked)
    if done and path:
        job.save_state(
            uploaded={
                'zip': path.name,
                'stamp': _stamp(path),
                'at': at or datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                'to': to,
                'sha256': job.state['last']['zip_sha256'],
            }
        )
    elif not done:
        job.save_state(uploaded=None)
    if done is False or path:
        (job.work_dir / MARK_REQUEST).unlink(missing_ok=True)  # this mark, or its undoing, is the newer word


def drives():
    """[{'root': 'E:\\', 'name': 'E: KINGSTON'}] of the USB sticks (removable drives) plugged in now"""
    if sys.platform != 'win32':
        return []
    kernel = ctypes.windll.kernel32
    found, mask = [], kernel.GetLogicalDrives()
    for i in range(26):
        if not mask & (1 << i):
            continue
        root = f'{chr(65 + i)}:\\'
        if kernel.GetDriveTypeW(root) != 2:  # DRIVE_REMOVABLE
            continue
        label = ctypes.create_unicode_buffer(261)
        if not kernel.GetVolumeInformationW(root, label, 261, None, None, None, None, 0):
            continue  # a card reader with no card in it
        found.append({'root': root, 'name': f'{root[:2]} {label.value}'.strip()})
    return found


FAT_LIMIT = (4 << 30) - 1  # the largest file FAT32 can hold
SPARE = 16 << 20  # bytes to leave free on a disk something is copied to
TOO_BIG_FOR_STICK = (
    '这个 U 盘是 FAT32 格式，放不下 4 GB 及以上的文件。请把 U 盘格式化为 exFAT（会清空 U 盘上的所有文件），或换一个 exFAT/NTFS 格式的 U 盘。',
    'This USB stick uses FAT32, which cannot hold files of 4 GB or more. Format the stick as exFAT (this erases everything on it), or use an exFAT or NTFS stick.',
)


def file_system(root):
    """'FAT32', 'exFAT', 'NTFS' … of the drive root is on; '' when it cannot be told"""
    if sys.platform != 'win32':
        return ''
    name = ctypes.create_unicode_buffer(64)
    root = str(Path(root).anchor or root)
    if not ctypes.windll.kernel32.GetVolumeInformationW(root, None, 0, None, None, None, name, 64):
        return ''
    return name.value


def _fail(exc):
    if getattr(exc, 'winerror', None) == 223:  # ERROR_FILE_TOO_LARGE
        return Stop(*TOO_BIG_FOR_STICK, str(exc))
    if fsutil.no_room(exc):
        return Stop(
            'U 盘满了。请换一个 U 盘，或在 U 盘上空出空间。',
            'The USB stick is full. Use another stick or free some space on it.',
            str(exc),
        )
    if fsutil.write_protected(exc):
        return Stop(
            'U 盘不能写入（写保护）。请打开写保护开关或换一个 U 盘。',
            'The USB stick cannot be written to (write-protected). Switch off the lock or use another stick.',
            str(exc),
        )
    return Stop(
        '复制到 U 盘时出错。请不要拔出 U 盘，再试一次。',
        'Copying to the USB stick went wrong. Keep the stick plugged in and try again.',
        fsutil.described(exc),
    )


def read_back(path):
    """sha256 of a file as it is on the disk itself, not as Windows still holds it in memory: a stick that lost the end of a write
    shows it here. Falls back to an ordinary read where the uncached one is not possible"""
    if sys.platform != 'win32':
        return fsutil.sha256(path)
    from ctypes import wintypes as w

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    api.CreateFileW.restype = w.HANDLE
    api.ReadFile.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    api.VirtualAlloc.argtypes = [w.LPVOID, ctypes.c_size_t, w.DWORD, w.DWORD]
    api.VirtualAlloc.restype = w.LPVOID
    api.VirtualFree.argtypes = [w.LPVOID, ctypes.c_size_t, w.DWORD]
    api.CloseHandle.argtypes = [w.HANDLE]
    # GENERIC_READ, share read, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING | FILE_FLAG_SEQUENTIAL_SCAN
    handle = api.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x20000000 | 0x08000000, None)
    if handle == w.HANDLE(-1).value:
        return fsutil.sha256(path)
    size = 1 << 20  # a whole number of sectors of any disk; VirtualAlloc gives aligned memory
    buffer = api.VirtualAlloc(None, size, 0x3000, 0x04)
    try:
        if not buffer:
            return fsutil.sha256(path)
        value, got = hashlib.sha256(), w.DWORD(0)
        while True:
            if not api.ReadFile(handle, buffer, size, ctypes.byref(got), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if not got.value:
                return value.hexdigest()
            value.update(ctypes.string_at(buffer, got.value))
    finally:
        if buffer:
            api.VirtualFree(buffer, 0, 0x8000)
        api.CloseHandle(handle)


def _copy(path, target, want, tell=lambda n: None):
    """path to target through a .part file, flushed to the stick and read back: a stick pulled out too early never leaves a
    whole-looking ZIP behind. The ZIP is hashed while it is copied (so it is read once), and the copy is read back from the stick
    itself. tell(n): n more bytes copied"""
    part = fsutil.part_name(target)
    stamp = _stamp(path)
    try:
        value = hashlib.sha256()
        with path.open('rb') as src, part.open('wb') as dst:
            for block in iter(lambda: src.read(1 << 20), b''):
                value.update(block)
                dst.write(block)
                tell(len(block))
            dst.flush()
            os.fsync(dst.fileno())
        if value.hexdigest() != want or _stamp(path) != stamp:
            raise Stop(
                'finished 里的 ZIP 刚刚变了或已损坏，没有交出。请重新检查这个镜头。',
                'The ZIP in finished changed or is damaged, so it was not handed in. Check the shot again.',
                path.name,
            )
        remember(path, want)
        if read_back(part) != want:
            raise Stop(
                '复制到 U 盘的文件不完整。请换一个 U 盘再试。',
                'The copy on the USB stick is not whole. Try again with another stick.',
            )
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def _changed(details=''):
    return Stop('文件已改变，请重试。', 'The ZIP changed. Retry handoff.', details)


def _plan(items, root):
    """[(job, ZIP, its sha256, the same ZIP on the stick already or None)]"""
    plan = []
    for job, path in items:
        last = job.state.get('last') or {}
        want = last.get('zip_sha256')
        if not want or last.get('zip') != path.name:
            raise _changed()
        places = (root / HAND_IN / path.name, root / OLD_HAND_IN / path.name)
        plan.append((job, path, want, next((p for p in places if _whole(p, path, want)), None)))
    return plan


def _room(root, sizes):
    """The bytes to copy. Stop when the stick cannot take them"""
    need = sum(sizes)
    if any(size > FAT_LIMIT for size in sizes) and file_system(root).upper().startswith('FAT'):
        raise Stop(*TOO_BIG_FOR_STICK)
    if need and shutil.disk_usage(root / HAND_IN).free < need + SPARE:
        raise Stop(
            f'U 盘空间不够：需要 {need / 1e6 + 17:.0f} MB。请换一个 U 盘，或空出空间。',
            f'Not enough space on the USB stick: {need / 1e6 + 17:.0f} MB is needed. Use another stick or free some space.',
        )
    return need


def _mark_copied(bundle, job, path, want, target, to):
    """Mark a shot whose ZIP is on the stick. Only with the shot's write lock held"""
    # Another process or a reconnected stick may have replaced an already
    # verified file. Read outside the global lock so other shots can save.
    if not _whole(target, path, want) or finished_zip(bundle, job, verify=True) != path:
        raise _changed(job.package)
    with shot.STATE_LOCK:
        if (
            (job.state.get('last') or {}).get('zip_sha256') != want
            or finished_zip(bundle, job) != path
            or not target.is_file()
        ):
            raise _changed(job.package)
        mark(bundle, job, True, to=to, checked=True)


def to_usb(bundle, found, root, hold=lambda job: contextlib.nullcontext(), tell=lambda done, total: None):
    """Copy the passed ZIPs of these shots into root/Ybtianke-hand-in and mark them as handed in (hold(job): the shot's
    write lock while it is marked). Returns [(package, 'copied' | 'already')]. Raises Stop when the stick is missing, full
    or fails. Touches no Blender data, so it can run in a thread; tell(done, total): bytes copied so far, of all"""
    root = Path(root)
    # the digest known for each ZIP (read once per ZIP); the copy below reads each ZIP again anyway and compares it
    items = [(job, finished_zip(bundle, job)) for job in found]
    items = [(job, path) for job, path in items if path]
    if not items:
        raise Stop('没有已通过检查的 ZIP 可以交出。', 'There is no passed ZIP to hand in.')
    if not root.is_dir():
        raise Stop(
            '找不到这个 U 盘。请插好 U 盘后按“再看一次”。',
            'That USB stick is not there. Plug it in and press “Look again”.',
        )
    folder = root / HAND_IN
    try:
        folder.mkdir(exist_ok=True)
        plan = _plan(items, root)
        need = _room(root, [path.stat().st_size for _, path, _, existing in plan if not existing])
        done, moved = [], [0]
        tell(0, need)

        def went(n):
            moved[0] += n
            tell(moved[0], need)

        for job, path, want, existing in plan:
            target = existing or folder / path.name
            if not existing:
                _copy(path, target, want, went)
            with hold(job):
                _mark_copied(bundle, job, path, want, target, root.drive or str(root))
                if not existing:
                    _listed(folder, job, path, want, bundle.version.get('tool', ''))
            done.append((job.package, 'already' if existing else 'copied'))
        return done
    except OSError as exc:
        raise _fail(exc) from exc


def _whole(target, path, want):
    """This ZIP is already at target, the same size and hash"""
    return target.is_file() and target.stat().st_size == path.stat().st_size and read_back(target) == want


def _listed(folder, job, path, want, tool):
    """A line in hand-in.csv for the team leader. The list only describes the copies: when it cannot be written (open in Excel,
    which locks it) the line goes into hand-in-<time>.csv beside it, and when that fails too the good copy still counts"""
    row = (
        job.package,
        int(bool(job.fix)),
        path.name,
        path.stat().st_size,
        want,
        datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        tool,
    )
    for file in (folder / LIST, folder / f"{Path(LIST).stem}-{datetime.datetime.now():%Y%m%d-%H%M%S}.csv"):
        try:
            new = not file.is_file()
            with file.open('a', encoding='utf-8-sig' if new else 'utf-8', newline='') as f:
                out = csv.writer(f)
                if new:
                    out.writerow(('package', 'repair', 'zip', 'bytes', 'sha256', 'copied_at', 'tool'))
                out.writerow(row)
                f.flush()
                os.fsync(f.fileno())
            return file
        except OSError:
            continue
    return None


def show(path):
    """Explorer, with the file selected"""
    subprocess.Popen(['explorer', f'/select,{path}'])
