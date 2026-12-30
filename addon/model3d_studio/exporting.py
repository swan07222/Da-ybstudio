"""The work of a shot as a file outside Studio: one shot or all finished ones, in any form; and which finished work was exported already.
Pure Python (no bpy)."""

from __future__ import annotations

import contextlib
from pathlib import Path
import re
import shutil
import time
import zipfile

from . import conversion, fsutil, jobs, storage, upload
from .packcheck import Stop


def safe_name(title):
    """A title as a file name Windows takes"""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', '_', title).strip(' .')[:100]
    return f'_{name}' if re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)', name) else name or 'shot'


def export(bundle, job, target, cancelled=None):
    """The saved work of a shot, as the kind of file target names; .zip: its finished ZIP, as it is. The finished work counts as exported then"""
    if Path(target).suffix.lower() != '.zip':
        made = _export(bundle, job, target, cancelled)
    else:
        file, target = upload.finished_zip(bundle, job), Path(target)
        if file is None:
            raise Stop(
                '最终检查还没有通过，所以还没有 ZIP。请先在 Blender 里做最终检查。',
                'There is no ZIP yet: the final check has not passed. Run it in Blender first.',
                job.package,
            )
        if target.resolve().is_relative_to(Path(bundle.root).resolve()):
            raise Stop(
                '请导出到 Studio 自己的文件夹以外。', "Export to a place outside Studio's own folder.", str(target)
            )
        try:
            _copy_out(file, target, (job.state.get('last') or {}).get('zip_sha256') or '')
        except OSError as exc:
            raise _not_written(exc) from exc
        made = target
    if upload.finished_zip(bundle, job):
        _remember_export(bundle, {'package': job.package, 'sha256': (job.state.get('last') or {}).get('zip_sha256')})
    return made


def _export(bundle, job, target, cancelled):
    if not job.blend.is_file():
        blend = job.start
    else:
        blend = job.blend
    if blend is None:
        raise Stop('这个镜头没有工程文件。', 'This shot has no work file.')
    target = Path(target)
    if target.resolve().is_relative_to(Path(bundle.jobs).resolve()):
        raise Stop('请导出到 Studio 自己的文件夹以外。', "Export to a place outside Studio's own folder.", str(target))
    try:
        return conversion.from_blend(bundle, blend, target, cancelled)
    except OSError as exc:
        raise _not_written(exc) from exc


def _not_written(exc):
    """A Stop for a file that could not be written where the person asked: what to do about it"""
    code, said = getattr(exc, 'winerror', None), fsutil.described(exc)
    if code == 223:  # ERROR_FILE_TOO_LARGE
        return Stop(*upload.TOO_BIG_FOR_STICK, said)
    if fsutil.no_room(exc):
        return Stop(
            '目标磁盘满了。请空出空间，或选择别的磁盘。',
            'That disk is full. Free some space on it, or choose another disk.',
            said,
        )
    if fsutil.write_protected(exc):
        return Stop(
            '目标磁盘是写保护的。请打开写保护开关，或选择别的位置。',
            'That disk is write-protected. Switch off its lock, or choose another place.',
            said,
        )
    if fsutil.busy(exc):
        return Stop(
            '不能写入这个位置：文件正被别的程序使用，或这个文件夹不让写。请关闭占用它的程序，或选择别的文件夹。',
            'It could not be written there: a program is using the file, or the folder does not allow it. Close that program, or choose another folder.',
            said,
        )
    return Stop(
        '写入时出错。请检查磁盘或 U 盘是否还连着，再试一次。',
        'Writing went wrong. See that the disk or USB stick is still connected, then try again.',
        said,
    )


def _copy_out(file, target, want=''):
    """A finished ZIP to where the person wants it, read back from that disk itself and compared. want: its digest at the check"""
    size = file.stat().st_size
    if size > upload.FAT_LIMIT and upload.file_system(target).upper().startswith('FAT'):
        raise Stop(*upload.TOO_BIG_FOR_STICK)
    free = shutil.disk_usage(target.parent).free
    if free < size + upload.SPARE:
        raise Stop(
            f'空间不够：这个文件需要 {size / 1e6:.0f} MB，那里只剩 {free / 1e6:.0f} MB。',
            f'Not enough space: this file needs {size / 1e6:.0f} MB and only {free / 1e6:.0f} MB is free there.',
            target.name,
        )
    digest = jobs.sha256(file)
    if want and digest != want:
        raise Stop(
            'finished 里的 ZIP 变了或已损坏。请重新检查这个镜头。',
            'The ZIP in finished changed or is damaged. Check the shot again.',
            file.name,
        )
    fsutil.atomic_copy(file, target)
    if upload.read_back(target) != digest:
        target.unlink(missing_ok=True)
        raise Stop(
            '复制的文件不完整。请换一个磁盘或 U 盘再试。',
            'The copy is not whole. Try again with another disk or USB stick.',
            file.name,
        )


def blend_in(archive, target):
    """The one .blend of a finished ZIP, written to target"""
    with zipfile.ZipFile(archive) as z:
        found = [i for i in z.infolist() if i.filename.lower().endswith('.blend') and not i.is_dir()]
        if len(found) != 1:
            raise Stop('ZIP 里没有唯一的工程文件。', 'The ZIP does not hold exactly one .blend.', Path(archive).name)
        with z.open(found[0]) as src, Path(target).open('wb') as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
    return Path(target)


def free_name(folder, stem, suffix, taken):
    """folder/stem.suffix, numbered when it is there already: an export writes over nothing"""
    n, path = 1, folder / f'{stem}{suffix}'
    while path.exists() or path in taken:
        n += 1
        path = folder / f'{stem} ({n}){suffix}'
    taken.add(path)
    return path


EXPORTED = 'exported.json'  # in work/: {'sha256', 'at'} of the finished ZIP whose work was exported last, in any form


def was_exported(job):
    """The finished work of a shot was exported as it is now, so another export would only make a second copy of it"""
    done = jobs.read_json(job.work_dir / EXPORTED, {}).get('sha256')
    return bool(done) and done == (job.state.get('last') or {}).get('zip_sha256')


def _remember_export(bundle, item):
    """In a file of its own: Blender may have the shot open, and state.json is its"""
    with contextlib.suppress(OSError):
        work = Path(bundle.jobs) / item['package'] / 'work'
        if item.get('sha256') and work.is_dir():
            jobs.write_json(work / EXPORTED, {'sha256': item['sha256'], 'at': int(time.time())})


def export_all(bundle, folder, kind, items, tell=lambda done, total: None):
    """Finished work to a folder: items [{'title', 'file', 'sha256'?, 'package'?, 'task'?}], each a finished ZIP or a .blend. kind 'zip': as
    it is, checked against its copy; '.blend', '.fbx', '.ma', '.mb': its scene. → {'done': [file name], 'tasks': [task of a workspace],
    'failed': [{'title', 'zh', 'en'}]}: one that fails does not keep the others from being made. A shot of this PC (package) remembers it"""
    folder = Path(folder)
    if not folder.is_dir():
        raise Stop('找不到这个文件夹。', 'That folder is not there.', str(folder))
    if folder.resolve().is_relative_to(Path(bundle.root).resolve()):
        raise Stop("请选择 Studio 自己的文件夹以外的位置。", "Choose a folder outside Studio's own.", str(folder))
    if kind != 'zip' and kind not in conversion.SAVES:
        raise Stop('不支持这种格式。', 'That kind of file cannot be made.', str(kind))
    out, taken = {'done': [], 'tasks': [], 'failed': []}, set()
    tell(0, len(items))
    for n, item in enumerate(items, 1):
        file = Path(item['file'])
        try:
            suffix = file.suffix.lower() if kind == 'zip' else kind
            # a ZIP of a website's shot keeps its name: the website knows it by that
            stem = file.stem if kind == 'zip' and item['title'] in file.stem else safe_name(item['title'])
            target = free_name(folder, stem, suffix, taken)
            if kind == 'zip':
                _copy_out(file, target, item.get('sha256') or '')
            else:
                with fsutil.work_folder(conversion._scratch(bundle), 'export-') as holder:
                    blend = blend_in(file, holder / 'work.blend') if file.suffix.lower() == '.zip' else file
                    conversion.from_blend(bundle, blend, target)
            out['done'].append(target.name)
            if item.get('task'):
                out['tasks'].append(item['task'])
            if item.get('package'):
                _remember_export(bundle, item)
        except (Stop, OSError, zipfile.BadZipFile) as exc:
            stop = exc
            if isinstance(exc, zipfile.BadZipFile):
                stop = Stop('这个 ZIP 已损坏，打不开。', 'This ZIP is damaged and cannot be opened.', str(exc))
            elif isinstance(exc, OSError):
                stop = _not_written(exc)
            out['failed'].append({'title': item['title'], 'zh': stop.zh, 'en': stop.en, 'details': stop.details})
        tell(n, len(items))
    return out


def finished_items(bundle, found, new=False):
    """The finished shots on this PC, for export_all. new: only those not exported as they are now"""
    items = []
    for job in found:
        path = upload.finished_zip(bundle, job)
        if path and not (new and was_exported(job)):
            digest = (job.state.get('last') or {}).get('zip_sha256')
            items.append({'title': job.title, 'file': str(path), 'sha256': digest, 'package': job.package})
    return items


def snapshot(bundle, job, target):
    """The saved work of a shot without an original, to hand in unchecked. The shot is held meanwhile, so it is one whole save"""
    with contextlib.ExitStack() as stack:
        with contextlib.suppress(
            Stop
        ):  # open in Blender: its file is replaced whole on every save, so a copy is one save too
            stack.enter_context(storage.writer(job))
        return fsutil.atomic_copy(job.blend if job.blend.is_file() else job.start, target)
