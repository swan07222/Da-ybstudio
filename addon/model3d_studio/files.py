"""Opening a Blender, Maya or FBX file and giving the work back as one. The file itself is never written to: it becomes a shot folder in
jobs/ (start.blend, target/original.*, job.json), as one from the website is, so everything else works on it in the same way.
Pure Python (no bpy): the Studio window (studio.py window ...) and Blender's File menu both use it."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace

from . import conversion, fsutil, jobs, launcher, notes, setup_scene, storage, versions
from .packcheck import Stop, Tools, run

SOURCE = 'source.json'  # in work/: the file a shot was made from, so that opening it again goes on with the same work
# at the end of a file's name: which version of the same scene it is ("walk v2", "walk (2)", and what Studio's own export adds)
WHICH_VERSION = re.compile(r'(?:[\s_.-]*(?:v\d+|\(\d+\)|copy|副本|final|fixed|edited))+$')


def _scene_name(file):
    """The name of the scene a file belongs to, whichever version of it that is"""
    stem = Path(file).stem.casefold()
    return WHICH_VERSION.sub('', stem) or stem


def find_video(file):
    """(video, guess). video: the original that surely belongs to a file, of the same name beside it or in target/ as in a shot.
    guess: the only other video there, to be used only when the person says so; one that carries the name of another scene file in the
    folder is that one's. None where there is none"""
    file = Path(file)
    folder, stem = file.parent, file.stem.casefold()

    def there(at, kinds):
        try:
            return [p for p in sorted(at.iterdir()) if p.suffix.lower() in kinds and p.is_file()]
        except OSError:
            return []

    beside, given = there(folder, jobs.VIDEO_TYPES), there(folder / 'target', jobs.VIDEO_TYPES)
    sure = [p for p in beside if p.stem.casefold() == stem] or [
        p for p in given if p.stem.casefold() in (stem, 'original')
    ]
    taken = {_scene_name(p) for p in there(folder, (*conversion.BLENDER, *conversion.MAYA, *conversion.FBX))} - {
        _scene_name(file)
    }
    others = [p for p in given or beside if _scene_name(p) not in taken]
    return (sure[0], None) if sure else (None, others[0] if len(others) == 1 else None)


def _find_video(bundle, file, without, cancelled=None):
    """(the video beside a file or None, the question to put to the person or None): as find_video, but only with what can be opened as a
    video. 'bad' in the question: the one of the file's own name, which cannot"""
    video, guess = find_video(file)
    bad = video if video and not _is_video(bundle, video, cancelled) else None
    if bad:
        video = None
    if video or without:
        return video, None
    guess = guess if guess and _is_video(bundle, guess, cancelled) else None
    return None, {'need_video': True, 'guess': str(guess or ''), **({'bad': str(bad)} if bad else {})}


def _is_video(bundle, video, cancelled=None):
    with fsutil.work_folder(conversion._scratch(bundle), 'convert-') as folder:
        return setup_scene.is_video(_tools(bundle, cancelled), video, folder / 'is-video.log')


def _maya_or_stop(bundle, file):
    """A Maya file cannot be opened without Maya: said before the person is asked anything about it"""
    if file.suffix.lower() in conversion.MAYA and conversion.mayapy() is None:
        conversion._maya(bundle, '', file, '')


def _video_or_stop(bundle, video, cancelled=None):
    video = Path(video)
    if video.suffix.lower() not in jobs.VIDEO_TYPES or not video.is_file():
        raise Stop(
            '这个文件不能用作原片。请选择 .mp4、.mov、.mkv、.avi 或 .m4v 视频。',
            'That file cannot be the original video. Choose an .mp4, .mov, .mkv, .avi or .m4v video.',
            str(video),
        )
    if not _is_video(bundle, video, cancelled):
        raise Stop(
            f'“{video.name}”不能作为视频打开：文件是空的、已损坏，或者根本不是视频。请选择另一个视频。',
            f'“{video.name}” cannot be opened as a video: it is empty, damaged or not a video at all. Choose another one.',
            str(video),
        )
    return video


def _tools(bundle, cancelled=None):
    return Tools(
        skills=bundle.skills,
        ffmpeg=str(bundle.ffmpeg),
        ffprobe=str(bundle.ffprobe),
        env=bundle.env(),
        cancelled=cancelled,
    )


def take_video(bundle, video, target, cancelled=None):
    """The original video into a shot, at target. A phone stores an upright video sideways, with a mark that tells players to turn it.
    Neither Blender's scene nor the packer goes by that mark, so such a one gets upright frames here: the same ones, at the same times.
    → it was turned. The person's own file is only read"""
    video, target = Path(video), Path(target)
    with fsutil.work_folder(conversion._scratch(bundle), 'convert-') as folder:
        tools = _tools(bundle, cancelled)
        clock = setup_scene.turned(tools, video, folder / 'turned.log')
        if not clock:
            fsutil.atomic_copy(video, target)
            return False
        made = folder / f'upright{video.suffix.lower()}'
        args = [tools.ffmpeg, '-y', '-v', 'error', '-i', video, '-map', '0:v:0', '-map', '0:a:0?']
        args += ['-c:v', 'libx264', '-preset', 'fast', '-crf', '12', '-pix_fmt', 'yuv420p', '-c:a', 'copy']
        args += ['-fps_mode', 'passthrough', '-enc_time_base', 'demux', '-video_track_timescale', clock, made]
        code, said = run(tools, args, folder / 'upright.log', grows=(folder,), ceiling=conversion.TIMEOUT)
        same = False
        if not code and made.is_file():
            was, now = (setup_scene.probe_video(tools, v, folder / f'{v.stem}-facts.log') for v in (video, made))
            same = was['frames'] == now['frames'] and {was['width'], was['height']} == {now['width'], now['height']}
        if not same:
            raise Stop(
                f'“{video.name}”是横着保存的（手机视频常常这样），没能转正。请用别的程序把它另存为正的，再选一次。',
                f'“{video.name}” is stored sideways, as phones do, and could not be turned upright. Save it upright with another program, then choose it again.',
                said[-2000:],
            )
        fsutil.atomic_copy(made, target)
    return True


def shot_folder(file):
    """The shot folder a file is the starter of (<shot>/start.blend or <shot>/model_3d/x.blend, with its target/), or None"""
    file = Path(file)
    folder = (
        file.parent
        if file.name.lower() == 'start.blend'
        else file.parent.parent
        if file.parent.name == 'model_3d'
        else None
    )
    if folder and jobs.NAME_RE.fullmatch(folder.name) and jobs.Job(folder).problem is None:
        return folder
    return None


def _stamp(file):
    info = Path(file).stat()
    return {'path': os.path.normcase(os.path.abspath(file)), 'size': info.st_size, 'time': info.st_mtime_ns}


def _made_from(bundle, file, now):
    """(the shot made from this very file, the shot made from another copy of it, the file's sha256): Jobs or None, and '' when the file
    need not be read. now: _stamp(file)"""
    digest, copies = '', []
    for job in jobs.load_all(bundle.jobs)[0]:
        source = jobs.read_json(job.work_dir / SOURCE, None)
        if not isinstance(source, dict) or source.get('size') != now['size']:
            continue
        if all(source.get(k) == v for k, v in now.items()):
            return job, None, digest
        # a shot from before the digest was kept: its start file is the file itself, when that was a .blend taken as it is
        known = source.get('sha256') or (job.facts.get('sha256') or {}).get('start')
        digest = digest or jobs.sha256(file)
        if known == digest:
            if source.get('path') == now['path']:
                return job, None, digest  # only its time is another
            copies.append(job)
    return None, max(copies, key=lambda job: job.worked_on, default=None), digest


def package_name(title, salt):
    """A shot name for a file of any name: its Latin letters and digits, and a few signs that keep it apart from others"""
    words = '_'.join(re.findall(r'[a-z0-9]+', title.lower()))[:32].strip('_') or 'file'
    return f'{words}_{hashlib.sha256(salt.encode()).hexdigest()[:8]}-1'


def build(bundle, file, video, folder, title, *, source=None, whole=False, cancelled=None):
    """Make the shot folder of a file, whole or not at all. source: what to keep of the file (SOURCE); whole: as in to_blend.
    → the video was stored sideways and is upright there (take_video)"""
    turned = False
    file, folder = Path(file), Path(folder)
    if video is not None:
        video = _video_or_stop(bundle, video, cancelled)
    folder.parent.mkdir(parents=True, exist_ok=True)
    with fsutil.work_folder(folder.parent, '.open-') as holder:
        part = holder / folder.name
        conversion.to_blend(bundle, file, part / 'start.blend', whole=whole, cancelled=cancelled)
        facts = {'schema': jobs.SCHEMA, 'package': folder.name, 'title': title[:200]}
        facts['sha256'] = {'start': jobs.sha256(part / 'start.blend')}
        if video is None:
            facts['no_video'] = True
        else:
            copy = part / 'target' / f'original{video.suffix.lower()}'
            copy.parent.mkdir(parents=True, exist_ok=True)
            turned = take_video(bundle, video, copy, cancelled)
            facts['sha256']['video'] = jobs.sha256(copy)
            facts.update({'turned': True} if turned else {})
        jobs.write_json(part / 'job.json', facts)
        if source:
            jobs.write_json(part / 'work' / SOURCE, source)
        fsutil.replace(part, folder)
    return turned


def open_file(bundle, file, video=None, without=False, choice='', cancelled=None):
    """Take a file into jobs/, or find the work begun on it. → {'package'} to open ('turned': its video was stored sideways); {'same':
    shot, 'title', 'time'} when a shot was made from a copy of this file elsewhere, with its name and when it was last worked on (choice
    says then: 'continue' that one, or 'new'); {'need_video': True, 'guess': a video or '', 'bad': the one of its name that cannot be
    opened} when no original of its name is there and nobody said to go on without; or what launcher.add says of a ZIP or shot folder"""
    file = Path(file)
    kind = file.suffix.lower()
    if kind not in conversion.OPENS:
        raise Stop(
            '只能打开 .blend、.ma、.mb、.fbx 或 .zip。', 'Only .blend, .ma, .mb, .fbx or .zip can be opened.', file.name
        )
    if not file.is_file():
        raise Stop('找不到这个文件。', 'That file is not there any more.', str(file))
    inside = file.resolve()
    root = Path(bundle.jobs).resolve()
    if inside.is_relative_to(root) and len(inside.relative_to(root).parts) > 1:
        name = inside.relative_to(root).parts[0]
        if jobs.NAME_RE.fullmatch(name):
            return {'package': name}  # a file of a shot that is here: that shot
    folder = shot_folder(file) if kind == '.blend' else None
    if kind == '.zip' or folder:
        out = launcher.add(bundle, [folder or file])
        names = out['added'] or ([folder.name] if folder and not out['versions'] else [])
        return {**out, 'package': names[0] if len(names) == 1 else ''}
    now = _stamp(file)
    job, copy, digest = _made_from(bundle, file, now)
    if job is None and copy is not None and choice != 'new':
        if choice != 'continue':
            return {'same': copy.package, 'title': copy.title, 'time': copy.worked_on}
        job = copy
    if job is not None:
        kept = jobs.read_json(job.work_dir / SOURCE, {})
        if not kept.get('sha256') or kept != {**now, 'sha256': kept['sha256']}:
            jobs.write_json(job.work_dir / SOURCE, {**now, 'sha256': digest or jobs.sha256(file)})
        return {'package': job.package}
    _maya_or_stop(bundle, file)
    if not video:
        video, question = _find_video(bundle, file, without, cancelled)
        if question:
            return question
    # a shot of the website keeps its name; a changed file is another shot, and the work on the one before stays
    name = file.stem if jobs.NAME_RE.fullmatch(file.stem) and not (root / file.stem).exists() else ''
    folder = root / (name or package_name(file.stem, json.dumps(now)))
    if (
        folder.exists()
    ):  # made from this file before, and gone on with from another copy of it since: 'new' is another shot
        folder = root / package_name(file.stem, f'{json.dumps(now)} {time.time_ns()}')
    turned = build(
        bundle,
        file,
        video,
        folder,
        file.stem,
        source={**now, 'sha256': digest or jobs.sha256(file)},
        cancelled=cancelled,
    )
    return {'package': folder.name, **({'turned': True} if turned else {})}


def source_of(job):
    """The file a shot was made from, or None"""
    path = (jobs.read_json(job.work_dir / SOURCE, None) or {}).get('path')
    return Path(path) if path else None


def set_video(bundle, job, video):
    """Give a shot opened without its original the video it needs for the final check. → it was stored sideways (take_video)"""
    if job.video is not None:
        raise Stop('这个镜头已经有原片了。', 'This shot has its original video already.')
    return _put_video(bundle, job, _video_or_stop(bundle, video))


def _put_video(bundle, job, video):
    """video as the shot's original. Whenever this is cut off, the shot can still be opened: its facts name no digest meanwhile.
    → it was stored sideways (take_video)"""
    copy = job.folder / 'target' / f'original{video.suffix.lower()}'
    part = copy.with_name(copy.name + '.new')  # not of a video's name
    old = [
        p
        for p in (job.folder / 'target').glob('original.*')
        if p not in (part, copy) and p.suffix.lower() in jobs.VIDEO_TYPES
    ]
    facts_file, had = job.folder / 'job.json', job.facts
    try:
        turned = take_video(bundle, video, part)
        facts = {k: v for k, v in job.facts.items() if k not in ('no_video', 'turned')}
        facts.update({'turned': True} if turned else {})
        digests = {k: v for k, v in (facts.get('sha256') or {}).items() if k != 'video'}
        digest = jobs.sha256(part)
        jobs.write_json(facts_file, {**facts, 'sha256': digests})
        there = copy.exists()
        try:
            for path in old:  # can the old one go at all? A player may hold it
                os.replace(path, path)
            fsutil.replace(part, copy)
        except OSError:
            if not there:
                copy.unlink(missing_ok=True)
            jobs.write_json(facts_file, had)  # the old video, as it was
            raise
        for path in old:
            fsutil.unlink(path)
        jobs.write_json(facts_file, {**facts, 'sha256': {**digests, 'video': digest}})
        return turned
    finally:
        part.unlink(missing_ok=True)


def replace_video(bundle, job, video):
    """Another original for a shot opened from a file: the first one was the wrong one. The work is kept (a version of it is made first),
    while what was found with the old video, the preparation and the last check, is made again"""
    video = _video_or_stop(bundle, video)
    if source_of(job) is None or (job.work_dir / 'site.json').exists():
        raise Stop(
            '这个镜头的原片是随任务发来的，不能更换。如果原片不对，请联系分发人员。',
            'The original video of this shot came with the task and cannot be changed. If it is wrong, tell your coordinator.',
            job.package,
        )
    if job.video is None:
        with storage.writer(job):
            turned = set_video(bundle, job, video)
        return {'package': job.package, 'turned': turned}
    storage.recover_shot(bundle, job)
    # the lease must not hold the very file that is replaced
    shut = SimpleNamespace(work_dir=job.work_dir, start=job.start, video=None)
    with storage.writer(shut):
        if job.state.get('running'):
            raise Stop('这个镜头正在检查。', 'This shot is being checked.', job.package)
        if job.blend.is_file():
            versions.keep(job, always=True)
        storage.archive(bundle, job, synchronous=True)
        turned = _put_video(bundle, job, video)
        with jobs.STATE_LOCK:
            of_the_video = ('people', 'last', 'failed', 'uploaded', 'video_digest', 'video', 'length')
            job.write_state({k: v for k, v in job.read_state().items() if k not in of_the_video})
    return {'package': job.package, 'turned': turned}


# ---------- Tasks of a workspace ----------


def make_task(bundle, file, folder, video=None, without=False, cancelled=None):
    """A file as a task to hand to others: its shot folder under folder. → {'package', 'title', 'video', 'source': the file's sha256, by which
    the same file added again is known, 'instructions'?: what the shot's
    own notes ask for, 'turned'?: the video was stored sideways}, or {'need_video', 'guess'} as open_file()"""
    file, folder = Path(file), Path(folder)
    if file.suffix.lower() not in (*conversion.BLENDER, *conversion.MAYA, *conversion.FBX):
        raise Stop(
            '任务只能用 .blend、.ma、.mb 或 .fbx。', 'A task is made from a .blend, .ma, .mb or .fbx.', file.name
        )
    if not file.is_file():
        raise Stop('找不到这个文件。', 'That file is not there any more.', str(file))
    shot = shot_folder(file) if file.suffix.lower() == '.blend' else None
    if shot:
        made = folder / shot.name
        jobs.copy_shot(jobs.shot_files(shot), made)
        job = jobs.Job(made)
        if job.start.name != 'start.blend':  # the one shape members get
            fsutil.atomic_copy(job.start, made / 'start.blend')
            job = jobs.Job(made)
        return {**_task(job), 'instructions': job.notes[:5000]}
    _maya_or_stop(bundle, file)
    if not video:
        video, question = _find_video(bundle, file, without, cancelled)
        if question:
            return question
    name = file.stem if jobs.NAME_RE.fullmatch(file.stem) else package_name(file.stem, str(folder))
    turned = build(bundle, file, video, folder / name, file.stem, whole=True, cancelled=cancelled)
    return {**_task(jobs.Job(folder / name)), 'source': jobs.sha256(file), **({'turned': True} if turned else {})}


def _task(job):
    return {'package': job.package, 'title': job.title, 'video': job.video is not None}


def review(job, text):
    """The owner's words on a returned task, where the shot's own notes are. The work goes on where it was. A request that was marked as
    done and comes again was not done well enough: it is open again"""
    folder = job.folder / 'review'
    folder.mkdir(exist_ok=True)
    fsutil.atomic_write(folder / 'notes.txt', text[:20000])
    marks = job.state.get('notes') or {}
    again = notes.asked_again(marks, text)
    if again != marks:
        job.save_state(notes=again)
