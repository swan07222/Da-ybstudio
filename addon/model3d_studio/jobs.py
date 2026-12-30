"""The shots in jobs/: find them, unpack batch ZIPs into them, and put another version of a shot in the place of one.

ZIPs and folders come from a USB stick: they are not trusted, and no path in them may leave its folder. One shot's own folder is
shot.py; its names are used from here as well.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
import re
import shutil
import time
from types import SimpleNamespace
import uuid

from . import fsutil, storage
from .fsutil import sha256
from .job_archive import DISK_RESERVE, no_space, plan_batch, safe_parts as safe_parts
from .packcheck import NAME_RE, Stop
from .shot import (
    OWN,
    PROBLEMS as PROBLEMS,
    READY as READY,
    SCHEMA as SCHEMA,
    STATE_LOCK as STATE_LOCK,
    VIDEO_TYPES as VIDEO_TYPES,
    WORKING as WORKING,
    Job,
    inside,
    is_link,
    know_versions as know_versions,
    read_json,
    write_json,
)

# ---------- Shot folders ----------

TAKEN = 'submitted-work.json'  # in work/: {'work'}, the work file as it was when it was last taken to be submitted


def work_mark(job):
    """[size, time written] of the work file, another once it is saved again; None without one"""
    try:
        return fsutil.stamp(job.blend)
    except OSError:
        return None


LOCK = '.import.lock'  # in jobs/: one program at a time unpacks or exchanges shots there
WAIT = 60  # seconds to wait for it


@contextlib.contextmanager
def import_lock(root, wait=WAIT):
    """Hold jobs/ for unpacking or exchanging shots, waiting while another window does. Stop when that takes too long"""
    until = time.monotonic() + wait
    with contextlib.ExitStack() as stack:
        while True:
            try:
                stack.enter_context(fsutil.lock(Path(root) / LOCK))
                break
            except PermissionError as exc:
                if time.monotonic() > until:
                    raise Stop(
                        'Blender 或另一个 Studio 窗口正在解压镜头。请等它完成后再试。',
                        'Blender or another Studio window is unpacking shots now. Wait until it has finished, then try again.',
                        str(exc),
                    ) from exc
            time.sleep(0.2)
        yield


def shot_files(folder):
    """{path in the shot: file} of a shot folder as it came: no links, and not its work/ (local state comes from no one else)"""
    out = {}

    def walk(at, parts):
        for p in sorted(at.iterdir()):
            if is_link(p) or (not parts and p.name.lower() == 'work'):
                continue
            if p.is_dir():
                walk(p, (*parts, p.name))
            elif p.is_file():
                out['/'.join((*parts, p.name))] = p

    walk(Path(folder), ())
    return out


def copy_shot(files, target):
    """The files of shot_files() to target, whole or not at all"""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with fsutil.work_folder(target.parent, '.copy-') as holder:
        part = holder / target.name
        part.mkdir()
        for rel, path in files.items():
            (part / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, part / rel)
        fsutil.replace(part, target)


# ---------- Batch ZIPs ----------


def _same_files(target, files):
    """An identical reimport is harmless. Never replace a locally edited shot."""
    for archive, info, rel in files:
        path = inside(target, target.joinpath(*rel))
        if not path or not path.is_file() or path.stat().st_size != info.file_size:
            return False
        with archive.open(info) as incoming, path.open('rb') as current:
            for block in iter(lambda: incoming.read(1 << 20), b''):
                if current.read(len(block)) != block:
                    return False
    return True


def _extract(part, files, repair):
    if repair:
        (part / 'review').mkdir()
    for source, info, rel in files:
        out = part.joinpath(*rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        with source.open(info) as src, out.open('xb') as dst:
            shutil.copyfileobj(src, dst, 1 << 20)


def _put(jobs_dir, files, repair, target, free):
    """Unpack one shot beside the others, then rename it to target: whole or not at all. free: the bytes there are → what is left"""
    need = sum(info.file_size for _, info, _ in files)
    if need > free:
        raise no_space()
    with fsutil.work_folder(jobs_dir, '.import-') as tmp:
        part = tmp / target.name
        part.mkdir()
        _extract(part, files, repair)
        fsutil.replace(part, target)
    return free - need


def _same_shot(target, files, repair):
    """The shot that came is the one here already, its review notes too"""
    review = repair or any(rel[0].casefold() == 'review' for _, _, rel in files)
    return review == (target / 'review').is_dir() and _same_files(target, files)


def _not_unpacked(name, exc):
    """The Stop for a ZIP that could not be unpacked. passing: another time it may work"""
    if fsutil.no_room(exc):
        return no_space(str(exc))
    if isinstance(exc, OSError) and fsutil.busy(exc):
        stop = Stop(
            f'{name} 没有解压：文件正被别的程序使用（例如杀毒软件或 OneDrive）。请稍后再试。',
            f'{name} was not unpacked: another program (a virus scanner or OneDrive, for example) is using its files. Try again in a moment.',
            str(exc),
        )
        stop.passing = True
        return stop
    return Stop(f'{name} 无法解压，请检查文件。', f'Cannot unpack {name}. Check the file and try again.', str(exc))


def import_zip(file, jobs_dir):
    """Combine each shot and its loose review notes before publishing the folder."""
    file, jobs_dir = Path(file), Path(jobs_dir)
    made, there, conflicts = [], [], []
    revision = None  # where the other versions in this ZIP go: named by its sha256, read at most once however many shots conflict
    try:
        with contextlib.ExitStack() as stack:
            plan, repairs = plan_batch(stack, file, jobs_dir)
            free = shutil.disk_usage(jobs_dir).free - DISK_RESERVE
            for package, files in plan.items():
                target, repair = jobs_dir / package, package in repairs
                if is_link(target):
                    raise Stop('镜头文件夹不能是链接。', 'A shot folder cannot be a link.', package)
                if not target.exists():
                    free = _put(jobs_dir, files, repair, target, free)
                    made.append(package)
                elif _same_shot(target, files, repair):
                    there.append(package)
                else:
                    conflicts.append(package)
                    # Keep a separately inspectable revision, never overlay the working folder.
                    revision = revision or jobs_dir / '.incoming' / sha256(file)[:16]
                    if not is_link(revision.parent) and not is_link(revision):
                        revision.mkdir(exist_ok=True, parents=True)
                        if not (revision / package).exists():
                            free = _put(jobs_dir, files, repair, revision / package, free)
    except Stop:
        raise
    except Exception as exc:  # noqa: BLE001 - a damaged ZIP raises almost anything, and must not keep the other shots from opening
        raise _not_unpacked(file.name, exc) from exc
    if conflicts:
        names = ', '.join(conflicts)
        stop = Stop(
            f'{names} 已有不同版本。已保留原工作。请先查看新版本，再选择要使用的版本。',
            f'{names} already has different files. Local work was kept. Inspect the incoming shot before choosing a revision.',
        )
        stop.conflicts = list(conflicts)
        raise stop
    return made, there


CONFLICTS = '.conflicts.json'  # {ZIP name: {mark, shots, zh, en, tool}}: a batch that clashed with local work is not read again until it
# or one of those shot folders changes; one that cannot be used (no shots named) not until it, or the tool, changes


def _shots_mark(jobs_dir, packages):
    """What the clashing shot folders are now: moved away (as the message asks) or changed, the batch is read again"""
    out = {}
    for package in packages:
        with contextlib.suppress(OSError):
            info = (jobs_dir / package).stat()
            out[package] = info.st_mtime_ns
            continue
        out[package] = None
    return out


def recover_revision(root):
    """The old folder is the rollback copy until the staged directory takes its place."""
    journal = root / '.revision.json'
    if not journal.exists():
        return
    record = read_json(journal)
    if (
        not isinstance(record, dict)
        or not NAME_RE.fullmatch(str(record.get('package')))
        or not re.fullmatch('[a-f0-9]{32}', str(record.get('id')))
    ):
        raise OSError('Invalid revision record')
    target = root / record['package']
    previous = root / '.previous' / record['id'] / target.name
    if not target.exists():
        if not inside(root, previous):
            raise OSError('Missing revision backup')
        fsutil.replace(previous, target)
    journal.unlink()


VERSION = re.compile(
    '[0-9a-f]{16}'
)  # a folder of .incoming that import_zip() made; any other (review-...) is only to look at


def is_version(folder):
    """A shot in .incoming that may be taken into use. The desktop app puts read-only copies for reviewers beside these"""
    return VERSION.fullmatch(Path(folder).parent.name) is not None


def apply_revision(root, incoming):
    """Standalone imports only. Desktop-linked shots must retain the desktop task mapping. → where the shot it replaces is kept, or None
    when there is none here any more (it was removed while this one waited)"""
    root = Path(root)
    with import_lock(root):
        recover_revision(root)
        restoring = incoming.parent.parent == root / '.previous' and re.fullmatch('[a-f0-9]{32}', incoming.parent.name)
        if (
            (not restoring and incoming.parent.parent != root / '.incoming')
            or not NAME_RE.fullmatch(incoming.name)
            or not inside(root, incoming)
            or not incoming.is_dir()
        ):
            raise OSError('Missing incoming shot')
        target = root / incoming.name
        alone = not restoring and not target.exists() and not is_link(target) and is_version(incoming)
        if (
            not (alone or inside(root, target) and target.is_dir())
            or (not restoring and (incoming / 'work').exists())
            or is_link(incoming / 'work')
            or is_link(target / 'work')
        ):
            raise OSError('Check the revision folders')
        old, new = Job(target), Job(incoming)
        if new.problem:
            raise new.problem
        new._verify('start', new.start)
        new.verify_video()
        if alone:
            fsutil.replace(incoming, target)
            return None
        if any((j.work_dir / 'site.json').exists() for j in (old, new)):
            raise Stop('请在桌面应用中更新任务。', 'Update this linked task in the desktop app.')
        if any(j.state.get('running') or (j.work_dir / 'publishing.json').exists() for j in (old, new)):
            raise Stop(
                '这个镜头正在检查。请等检查完成，或先在 Blender 里取消。',
                'This shot is being checked. Wait until the check has ended, or cancel it in Blender first.',
            )
        token = uuid.uuid4().hex
        previous = root / '.previous' / token / target.name
        if is_link(root / '.previous'):
            raise OSError('Invalid backup folder')
        previous.parent.mkdir(parents=True)
        bundle = SimpleNamespace(finished=root.parent / 'finished')
        try:
            with storage.writer(old):
                write_json(root / '.revision.json', {'id': token, 'package': target.name})
                storage.archive(bundle, old, synchronous=True)
            # On Windows the writer's open handles must close before the folder moves.
            fsutil.replace(target, previous)
            fsutil.replace(incoming, target)
        finally:
            recover_revision(root)
            active = Job(target)
            with storage.writer(active):
                storage.reconcile(bundle, active)
        return previous


def load_all(jobs_dir, unpacked=None, *, again=(), wait=WAIT):
    """Every job in the folder, its ZIPs unpacked first: ([Job], [(ZIP name, Stop)]).
    unpacked: a dict that gets, for each ZIP unpacked now, the shots it made or found there already ({ZIP name: [package]}).
    again: names of ZIPs to read also when that was done before. wait: seconds to wait while another window unpacks (then a Stop);
    with nothing to unpack there is no waiting"""
    root = Path(jobs_dir)
    root.mkdir(parents=True, exist_ok=True)
    todo, errors = _zips(root, again)
    if todo or (root / '.revision.json').exists():
        with import_lock(root, wait):
            recover_revision(root)
            errors = _unpack(root, again, unpacked)
    return shots_in(root), errors


HELD = '.zips.json'  # {ZIP name: {mark, shots}} of the ZIPs unpacked. Apart from .unpacked.json, whose form the desktop app reads


def all_here(root, name):
    """The shots this ZIP was unpacked to are all still here. False also when that is not known"""
    root = Path(root)
    row = read_json(root / HELD, {}).get(name)
    try:
        return (
            row['mark'] == fsutil.stamp(root / name)
            and bool(row['shots'])
            and all((root / shot).is_dir() for shot in row['shots'])
        )
    except (OSError, KeyError, TypeError):
        return False


def unpacked_zips(root):
    """The ZIPs in jobs/ whose shots are all here: only the space they take is left of them"""
    root = Path(root)
    return [p for p in sorted(root.glob('*.zip')) if not is_link(p) and all_here(root, p.name)]


def shots_in(root):
    return [Job(p) for p in sorted(Path(root).iterdir()) if p.is_dir() and not is_link(p) and NAME_RE.fullmatch(p.name)]


def _zips(root, again=()):
    """([(ZIP, mark)] to unpack, [(ZIP name, Stop)] of those known not to be usable as they are)"""
    done, known = read_json(root / '.unpacked.json', {}), read_json(root / CONFLICTS, {})
    todo, errors = [], []
    for file in sorted(root.glob('*.zip')):
        try:
            mark = fsutil.stamp(file)
        except OSError:
            continue  # gone since
        seen = known.get(file.name)
        if file.name in again:
            todo.append((file, mark))
        elif done.get(file.name) == mark:
            continue
        elif (
            isinstance(seen, dict)
            and seen.get('mark') == mark
            and isinstance(seen.get('shots'), dict)
            and (seen['shots'] or seen.get('tool') == OWN.get('tool'))
            and _shots_mark(root, seen['shots']) == seen['shots']
        ):
            stop = Stop(str(seen.get('zh', '')), str(seen.get('en', '')), str(seen.get('details', '')))
            if seen['shots']:
                stop.conflicts = list(seen['shots'])
            errors.append((file.name, stop))
        else:
            todo.append((file, mark))
    return todo, errors


def _unpack(root, again, unpacked):
    """Unpack what is new. Returns the errors of all ZIPs. Only with import_lock() held"""
    todo, errors = _zips(root, again)
    done, known = read_json(root / '.unpacked.json', {}), read_json(root / CONFLICTS, {})
    for file, mark in todo:
        try:
            made, there = import_zip(file, root)
        except Stop as stop:
            errors.append((file.name, stop))
            done.pop(file.name, None)
            known.pop(file.name, None)
            if not getattr(stop, 'passing', False):
                known[file.name] = {
                    'mark': mark,
                    'shots': _shots_mark(root, getattr(stop, 'conflicts', ())),
                    'zh': stop.zh,
                    'en': stop.en,
                    'details': stop.details,
                    'tool': OWN.get('tool'),
                }
        else:
            if unpacked is not None:
                unpacked[file.name] = [*made, *there]
            done[file.name] = mark
            known.pop(file.name, None)
            with contextlib.suppress(OSError):
                held = {name: v for name, v in read_json(root / HELD, {}).items() if (root / name).exists()}
                write_json(root / HELD, {**held, file.name: {'mark': mark, 'shots': sorted({*made, *there})}})
        with contextlib.suppress(OSError):
            write_json(root / '.unpacked.json', done)
        with contextlib.suppress(OSError):
            if known or (root / CONFLICTS).exists():
                write_json(root / CONFLICTS, known)
    return sorted(errors, key=lambda e: e[0])
