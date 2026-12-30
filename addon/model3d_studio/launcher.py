"""What the Ybtianke Studio window (app/) asks for, as plain values: the shots in jobs/, adding shots to it, taking over another
version of a shot, and the tasks of a workspace. Kept apart from Blender's panels (no bpy), and the shots are read by the same jobs.py and
upload.py as everywhere else."""

from __future__ import annotations

import contextlib
import hashlib
from pathlib import Path
import re
from types import SimpleNamespace

from . import cards, conversion, exporting, fsutil, helpfile, jobs, selftest, storage, upload
from .jobs import is_link
from .packcheck import Stop

WAIT = jobs.WAIT  # seconds to wait while Blender or another window unpacks shots


def trouble(exc):
    """A Stop for an error nobody foresaw: what to do, with the error itself as its details"""
    said = fsutil.described(exc)
    if fsutil.no_room(exc):
        return Stop('电脑磁盘满了。请空出空间后重试。', "This PC's disk is full. Free some space and try again.", said)
    if isinstance(exc, OSError) and fsutil.busy(exc):
        return Stop(
            '文件正被别的程序使用，或不能读写。请关闭占用它的程序后重试。',
            'A file is in use by another program, or cannot be opened. Close that program and try again.',
            said,
        )
    return Stop(
        '操作没有完成。请重试；仍不行就生成求助文件发给分发人员。',
        'That did not work. Try again; if it still fails, make a help file and send it to your coordinator.',
        said,
    )


def _incoming(bundle):
    """Other versions of shots that are here already: {'<folder>/<shot>': Job}"""
    return {
        f'{p.parent.name}/{p.name}': jobs.Job(p)
        for p in sorted(Path(bundle.jobs).glob('.incoming/*/*'))
        if jobs.is_version(p) and p.is_dir() and jobs.NAME_RE.fullmatch(p.name) and jobs.inside(bundle.jobs, p)
    }


def _said(problem, lang):
    return getattr(problem, lang, '') if problem else ''


def _to_fix(job):
    """What the last check found, for the row of a shot that has to be fixed: {'first': [zh, en] of what to do first, 'more': how many
    others there are, 'score'}: the problems Blender's panel counts, in its order. {} when its report cannot be read"""
    last = job.state.get('last') or {}
    report = job.work_dir / 'checks' / re.sub(r'\W', '', str(last.get('check'))) / 'checker-raw.qc.json'
    raw = jobs.read_json(report, {})
    try:
        found = [c for c in cards.cards(raw) if cards.section(c) == 'fix']
    except (KeyError, TypeError, ValueError, AttributeError):
        found = []
    todo = [c for c in found if c.level == 'fail'] or found
    out = {'score': last.get('score')} if isinstance(last.get('score'), (int, float)) else {}
    return {**out, 'first': todo[0].title, 'more': len(todo) - 1} if todo else out


def _as_returned(job):
    """The shot was sent back and has not been saved since: what the reviewer asked for cannot be in it yet"""
    try:
        came = max(p.stat().st_mtime for p in (job.folder / 'review').glob('*.txt'))
        return not job.blend.is_file() or job.blend.stat().st_mtime <= came
    except (OSError, ValueError):
        return False


def state(bundle):
    """{'shots', 'versions', 'errors'}: every shot with what it is up to, the one worked on last first, the other versions that came
    of them, and the ZIPs that could not be used"""
    found, errors = jobs.load_all(bundle.jobs, wait=WAIT)
    shots = []
    for job in found:
        status, done = upload.shown(bundle, job)
        returned = job.returned
        shots.append(
            {
                'package': job.package,
                'fix': returned,
                'status': status,
                'zip': done.name if done else None,
                'title': job.title,
                'video': job.video is not None,
                'time': job.worked_on,
                'zh': _said(job.problem, 'zh'),
                'en': _said(job.problem, 'en'),
                **(_to_fix(job) if status == jobs.PROBLEMS else {}),
                **({'exported': exporting.was_exported(job)} if done else {}),
                **({'asReturned': True} if returned and _as_returned(job) else {}),
            }
        )
    versions = [
        {
            'key': key,
            'package': job.package,
            'fix': job.fix,
            'notes': job.notes[:2000],
            'own': (Path(bundle.jobs) / job.package).is_dir(),  # else it was removed since: there is nothing to back up
            # a shot the desktop app put here is updated there, or its link to the task would be lost
            'linked': (Path(bundle.jobs) / job.package / 'work/site.json').exists(),
            'zh': _said(job.problem, 'zh'),
            'en': _said(job.problem, 'en'),
        }
        for key, job in _incoming(bundle).items()
    ]
    shots.sort(key=lambda s: -s['time'])
    offered = {v['package'] for v in versions}
    return {
        'shots': shots,
        'versions': versions,
        # a ZIP whose only trouble is another version of a shot is shown as that version
        'errors': [
            {'zip': name, 'zh': stop.zh, 'en': stop.en}
            for name, stop in errors
            if not getattr(stop, 'conflicts', None) or not set(stop.conflicts) <= offered
        ],
    }


def _is_shot(folder):
    """A shot folder, not just any folder called like one (a folder of returned ZIPs often is)"""
    return bool(jobs.NAME_RE.fullmatch(folder.name)) and any(
        (folder / name).exists() for name in ('job.json', 'start.blend', 'model_3d', 'target')
    )


def _sources(paths):
    """The shot folders and ZIPs named: each path itself, or what a folder of shots holds"""
    for path in map(Path, paths):
        if is_link(path):
            yield path, None
        elif path.is_file() and path.suffix.lower() == '.zip':
            yield path, 'zip'
        elif path.is_dir() and _is_shot(path):
            yield path, 'folder'
        elif path.is_dir():
            inner = [p for p in sorted(path.iterdir()) if not is_link(p)]
            inner = [
                (p, 'folder' if p.is_dir() else 'zip')
                for folder in (path, *(p for p in inner if p.is_dir() and jobs.NAME_RE.fullmatch(p.name)))
                if not (folder != path and _is_shot(folder))
                for p in sorted(folder.iterdir())
                if not is_link(p) and (_is_shot(p) if p.is_dir() else p.suffix.lower() == '.zip')
            ]
            yield from inner or [(path, None)]
        else:
            yield path, None


def _same(files, target):
    """Every file that came is in the shot already, the same, and neither has a review the other lacks"""
    if any(rel.lower().startswith('review/') for rel in files) != (target / 'review').is_dir():
        return False
    for rel, path in files.items():
        here = jobs.inside(target, target / rel)
        if not here or not here.is_file() or here.stat().st_size != path.stat().st_size:
            return False
    return all(fsutil.same_content(target / rel, path) for rel, path in files.items())


def _add_folder(folder, source):
    """'added', 'there' (the same shot) or 'version' (another version of a shot here: put aside in .incoming, as a ZIP's is)"""
    target, files = folder / source.name, jobs.shot_files(source)
    if not target.exists():
        jobs.copy_shot(files, target)
        return 'added'
    if _same(files, target):
        return 'there'
    listed = '\n'.join(f'{rel} {jobs.sha256(path)}' for rel, path in files.items())
    aside = folder / '.incoming' / hashlib.sha256(listed.encode()).hexdigest()[:16] / source.name
    if is_link(folder / '.incoming') or is_link(aside.parent):
        raise Stop('镜头文件夹不能是链接。', 'A shot folder cannot be a link.', source.name)
    if not aside.exists():
        jobs.copy_shot(files, aside)
    return 'version'


def _add_zip(folder, source):
    """(the ZIP's name in jobs/, this very ZIP was there already). Another ZIP of the same name (each return of a shot has the
    same one) gets a mark in its name, which job_archive leaves out again when it reads the shot's name"""
    target = folder / source.name
    if target.exists():
        if fsutil.same_content(target, source):
            return target.name, True
        target = folder / f'{source.stem}~{jobs.sha256(source)[:12]}{source.suffix}'
        if target.exists():
            return target.name, True
    fsutil.atomic_copy(source, target)
    return target.name, False


def add(bundle, paths):
    """Copy shots (folders or ZIPs) into jobs/ and unpack them. Nothing there is written over.
    → {'added': [shot], 'there': [name], 'versions': [shot], 'skipped': [name]}: versions, the shots here already that came in
    another version, which waits for use_version()"""
    out = {'added': [], 'there': [], 'versions': [], 'skipped': []}
    folder = Path(bundle.jobs)
    folder.mkdir(parents=True, exist_ok=True)

    def here():
        return {p.name for p in folder.iterdir() if p.is_dir() and jobs.NAME_RE.fullmatch(p.name)}

    before, waiting, zips, copied = here(), set(_incoming(bundle)), [], []
    for source, kind in _sources(paths):
        if kind is None:
            out['skipped'].append(source.name)
        elif kind == 'folder':
            how = _add_folder(folder, source)
            if how == 'there':
                out['there'].append(source.name)
            elif how == 'version':
                out['versions'].append(source.name)
        else:
            name, known = _add_zip(folder, source)
            if known and jobs.all_here(folder, name):
                out['there'].append(source.name)
            else:  # new, or its shots were deleted since, or it could not be used the last time
                zips.append(name)
                if not known:
                    copied.append(name)
    failed = {name for name, _ in jobs.load_all(folder, again=zips, wait=WAIT)[1]}
    for name in (
        copied
    ):  # the person has the ZIP still; a second copy of gigabytes here serves nothing once its shots are out of it
        if name not in failed and jobs.all_here(folder, name):
            with contextlib.suppress(OSError):
                (folder / name).unlink()
    out['added'] = sorted(here() - before)
    out['versions'] = sorted({*out['versions'], *(k.split('/')[1] for k in set(_incoming(bundle)) - waiting)})
    if not out['added'] and not out['versions']:  # whole ZIPs that held only shots which are here already
        out['there'] += [name for name in zips if name not in failed]
    return out


def _open_elsewhere(job):
    """Blender has this shot open"""
    try:
        with storage.writer(job):
            return False
    except (Stop, OSError):
        return True


def use_version(bundle, key):
    """Take another version of a shot into use; the one here, with its work, is kept in jobs/.previous. → {'package', 'backup': '' when
    there was none here}"""
    job = _incoming(bundle).get(key)
    if job is None:
        raise Stop('这个版本已经不在了。', 'That version is no longer there.', key)
    here = jobs.Job(Path(bundle.jobs) / job.package)
    if here.folder.is_dir() and _open_elsewhere(here):
        raise Stop(
            '这个镜头正在 Blender 里打开。请先在 Blender 里关闭它。',
            'This shot is open in Blender. Close it there first.',
            job.package,
        )
    if here.folder.is_dir():
        storage.recover_shot(bundle, here)  # a check cut off by a crash would count as still running
    return {'package': job.package, 'backup': str(jobs.apply_revision(bundle.jobs, job.folder) or '')}


def unpack_tasks(folder, paths):
    """The shots in ZIPs, shot folders and folders of scene files, for files.make_task(), which takes one file for one task: the shots are
    unpacked in folder, which the one who asks takes away. → {'files': [file], 'failed': [{'title', 'zh', 'en', 'details'}]}"""
    place, out, failed = SimpleNamespace(jobs=Path(folder)), [], []
    paths = [Path(p) for p in paths]

    def not_used(name, stop):
        failed.append({'title': name, 'zh': stop.zh, 'en': stop.en, 'details': stop.details})

    def scenes(path):
        kinds = (*conversion.BLENDER, *conversion.MAYA, *conversion.FBX)
        return [p for p in sorted(path.iterdir()) if p.suffix.lower() in kinds and p.is_file()] if path.is_dir() else []

    came = add(place, paths)
    found, errors = jobs.load_all(place.jobs, wait=WAIT)
    for name, stop in errors:
        not_used(name, stop)
    for job in found:
        if job.problem:
            not_used(job.title, job.problem)
        else:
            out.append(str(job.start))
    for name in came['skipped']:
        inside = scenes(next(p for p in paths if p.name == name))
        out += map(str, inside)
        if not inside:
            not_used(name, Stop('里面没有镜头或三维文件。', 'There is no shot and no 3D file in it.'))
    return {'files': out, 'failed': failed}


def take_task(bundle, source):
    """A workspace's task, downloaded to source, into jobs/. The work begun on it before is gone on with. → 'added' or 'there'"""
    source = Path(source)
    given = jobs.Job(source)
    if not jobs.NAME_RE.fullmatch(source.name) or given.problem:
        raise Stop(
            '这个任务的文件不完整。请再下载一次。',
            'The files of this task are not whole. Download it again.',
            str(given.problem or source.name),
        )
    given.open_check()
    here = jobs.Job(Path(bundle.jobs) / source.name)
    if here.folder.exists():
        if (
            here.facts.get('sha256') == given.facts.get('sha256')
            and here.start
            and fsutil.same_content(here.start, given.start)
        ):
            return 'there'
        raise Stop(
            f'这台电脑上已有另一个叫 {source.name} 的镜头。请先在 jobs 文件夹里给它改名或移走。',
            f'This PC already has another shot called {source.name}. Move that folder out of jobs first.',
            source.name,
        )
    jobs.copy_shot(jobs.shot_files(source), here.folder)
    return 'added'


def find(bundle, package):
    """The shot of that name in jobs/"""
    folder = Path(bundle.jobs) / str(package)
    if not jobs.NAME_RE.fullmatch(str(package)) or not folder.is_dir():
        raise Stop('找不到这个镜头。', 'That shot is not there any more.', str(package))
    job = jobs.Job(folder)
    if job.problem:
        raise job.problem
    return job


def submission(bundle, package, folder):
    """What to submit of a workspace's task: its finished ZIP once the final check passed, or, for a task without an original video,
    its saved work, which nobody can check. → {'file', 'checked', 'score', 'sha256', 'size', 'saved': when the work was, in ms}"""
    job = find(bundle, package)
    saved = int(job.blend.stat().st_mtime * 1000) if job.blend.is_file() else 0
    mark = jobs.work_mark(job)
    if job.video is not None:
        file = upload.finished_zip(bundle, job, verify=True)
        if file is None:
            raise Stop(
                '最终检查还没有通过。请在 Blender 里做最终检查，再提交。',
                'The final check has not passed yet. Run it in Blender, then submit.',
                package,
            )
        last = job.state.get('last') or {}
        _keep_taken(job, mark)
        return {
            'file': str(file),
            'checked': True,
            'score': last.get('score'),
            'sha256': last['zip_sha256'],
            'size': file.stat().st_size,
            'saved': saved,
        }
    file = exporting.snapshot(bundle, job, Path(folder) / f'{package}.blend')
    _keep_taken(job, mark)
    return {
        'file': str(file),
        'checked': False,
        'score': None,
        'sha256': jobs.sha256(file),
        'size': file.stat().st_size,
        'saved': saved,
    }


def _keep_taken(job, mark):
    """Which work was taken to be sent, so that Blender can say when it has changed since"""
    record = job.work_dir / jobs.TAKEN
    with contextlib.suppress(OSError):  # without it Blender only says less: the work is sent all the same
        record.unlink(missing_ok=True)
        jobs.write_json(record, {'work': mark})


def check_pc(bundle):
    """What the start-up test finds wrong, every tool file read again. The installed Studio repairs its files itself: no folder to
    copy again, as the portable one has"""
    bad = [r for r in selftest.run(bundle, full=True) if not r['ok'] or r.get('warn')]
    for r in bad:
        if r['do_zh'] == selftest.COPY_AGAIN[0]:
            r['do_zh'] = '请关闭 Studio 再打开，它会自动修复；仍不行就重新安装。'
            r['do_en'] = 'Close Studio and open it again: it repairs them. If that fails, install it again.'
    return bad


def help_file(bundle):
    """The help file, with the facts of the shot last worked on"""
    job = None
    try:
        last = (jobs.read_json(bundle.settings / 'studio.json', {}) or {}).get('last_shot')
        folder = Path(bundle.jobs) / str(last or '')
        if last and jobs.NAME_RE.fullmatch(str(last)) and folder.is_dir():
            job = jobs.Job(folder)
    except (Stop, OSError):
        pass  # a help file without the shot is better than none
    return helpfile.make(bundle, job)
