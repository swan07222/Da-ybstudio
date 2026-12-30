"""Opening a Blender, Maya or FBX file and giving the work back as one. The file itself is never written to: it becomes a shot folder in
jobs/ (start.blend, target/original.*, job.json), as one from the website is, so everything else works on it in the same way.
Pure Python (no bpy): the Studio window (studio.py window ...) and Blender's File menu both use it.

Blender reads and writes FBX, not Maya's own .ma and .mb. Those go through FBX with the Maya of this PC (mayapy), when it has one."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from types import SimpleNamespace
import zipfile

from . import fsutil, jobs, notes, setup_scene, storage, upload, versions
from .packcheck import Stop, Tools, run

BLENDER, MAYA, FBX = ('.blend',), ('.ma', '.mb'), ('.fbx',)
OPENS = (*BLENDER, *MAYA, *FBX, '.zip')
SAVES = (*BLENDER, *FBX, *MAYA)
SOURCE = 'source.json'  # in work/: the file a shot was made from, so that opening it again goes on with the same work
SAID = 'STUDIO '  # the scripts in in_blender/ answer with one line that begins so
HERE = Path(__file__).resolve().parent / 'in_blender'
TIMEOUT = 30 * 60


# ---------- Programs ----------


def mayapy():
    """The newest Maya's own Python on this PC, or None"""
    found = []
    for base in {os.environ.get('ProgramW6432'), os.environ.get('ProgramFiles'), r'C:\Program Files'} - {None}:
        found += Path(base).glob('Autodesk/Maya20*/bin/mayapy.exe')
    return max(found, key=lambda p: p.parent.parent.name) if found else None


def _run(bundle, args, env, what, cancelled=None):
    """The answer a script printed. Raises Stop with the end of what it said when there is none. cancelled() true ends the program and
    all it started (packcheck.Cancelled)"""
    with fsutil.work_folder(_scratch(bundle), 'convert-') as folder:
        try:
            tools = Tools(skills=bundle.skills, env=env, cancelled=cancelled)
            _, said = run(tools, args, folder / 'said.log', quiet=None, ceiling=TIMEOUT)
        except OSError as exc:
            raise Stop(
                f'{Path(args[0]).stem} 无法启动。请让安全软件允许它运行，再试一次。',
                f'{Path(args[0]).stem} could not be started. Let your security software run it, then try again.',
                fsutil.described(exc),
            ) from exc
    line = next((x for x in reversed(said.splitlines()) if x.startswith(SAID)), None)
    answer = json.loads(line[len(SAID) :]) if line else {'error': 'failed'}
    if answer.get('error') == 'maya' or (not line and Path(args[0]).stem.lower() == 'mayapy'):
        raise Stop(
            'Maya 没有启动成功，文件没有转换。请先打开一次 Maya，确认许可证有效，再试一次；也可以在 Maya 里导出 FBX 后打开 FBX。',
            'Maya did not start, so nothing was converted. Open Maya once and see that its licence is valid, then try again; or export FBX in Maya and open that.',
            said[-3000:],
        )
    if answer.get('error') == 'linked':
        names = '\n'.join(answer.get('files') or [])
        raise Stop(
            f'{what} 链接了别的 .blend 文件，别的电脑上没有它们。请在 Blender 里用“对象 > 关系 > 创建本地 > 全部”，保存后再试。',
            f'{what} links to other .blend files, which other PCs do not have. In Blender use Object > Relations > Make Local > All, save, then try again.',
            names,
        )
    if answer.get('error') == 'newer':
        raise Stop(
            f'{what} 是用更新的 Blender {answer.get("version", "")} 保存的，这里打不开。请用本机的 Blender 版本另存一份。',
            f'{what} was saved by a newer Blender ({answer.get("version", "")}) and cannot be opened here. Save it for this version.',
        )
    if answer.get('error'):
        raise Stop(
            f'{what} 无法转换。文件可能已损坏。',
            f'{what} could not be converted. The file may be damaged.',
            said[-3000:],
        )
    return answer


def _blender(bundle, mode, source, target, cancelled=None):
    args = [
        bundle.blender,
        '-b',
        '--factory-startup',
        '--offline-mode',
        '--disable-autoexec',
        '--python-exit-code',
        '3',
    ]
    args += ['--python', HERE / 'convert.py', '--', mode, source, target]
    return _run(bundle, args, bundle.env(), Path(source).name, cancelled)


MAYA_ENV = 'YB_MAYA_ENV'  # the surroundings of the person, as JSON: the window starts studio.py without them
OF_MAYA = re.compile(r'(?i)PROGRAMDATA|ALLUSERSPROFILE|COMMONPROGRAMFILES.*|MAYA_.*|ADSK.*|PATH|TEMP')


def _maya_env():
    """Maya finds its licence and preferences through the surroundings of the person, unlike Studio's own programs"""
    env = dict(os.environ)
    try:
        given = json.loads(env.pop(MAYA_ENV, '') or '{}')
    except ValueError:
        given = {}
    if isinstance(given, dict):
        for name, value in given.items():
            if OF_MAYA.fullmatch(name) and isinstance(value, str):
                for same in [k for k in env if k.upper() == name.upper()]:
                    del env[same]
                env[name] = value
    return env


def _maya(bundle, mode, source, target, cancelled=None):
    program = mayapy()
    if program is None:
        raise Stop(
            '这台电脑没有安装 Maya，不能直接读写 .ma 和 .mb。请使用 FBX：在 Maya 里“文件 > 导出全部”，类型选 FBX。',
            'Maya is not on this PC, so .ma and .mb cannot be read or written. Use FBX: in Maya, File > Export All, type FBX.',
        )
    args = [program, HERE / 'maya_convert.py', mode, source, target]
    return _run(bundle, args, _maya_env(), Path(source).name, cancelled)


def to_blend(bundle, source, target, *, whole=False, cancelled=None):
    """Any file Studio opens, as a .blend of this Blender at target. whole: for another PC, so with its pictures packed in it, and
    refused when it links to other .blend files"""
    source, target = Path(source), Path(target)
    kind = source.suffix.lower()
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind in MAYA:
        with fsutil.work_folder(_scratch(bundle), 'maya-') as folder:
            fbx = folder / 'scene.fbx'
            _maya(bundle, 'to-fbx', source, fbx, cancelled)
            _blender(bundle, 'open', fbx, target, cancelled)
    elif _blender(bundle, 'whole' if whole and kind in BLENDER else 'open', source, target, cancelled).get('as_is'):
        fsutil.atomic_copy(source, target)
    if not target.is_file():
        raise Stop(f'{source.name} 无法打开。', f'{source.name} could not be opened.')


def from_blend(bundle, blend, target, cancelled=None):
    """A .blend as the kind target's name asks for: .blend, .fbx, .ma or .mb. Whole or not at all"""
    blend, target = Path(blend), Path(target)
    kind = target.suffix.lower()
    if kind not in SAVES:
        raise Stop('请选择 .blend、.fbx、.ma 或 .mb。', 'Choose .blend, .fbx, .ma or .mb.', target.name)
    if kind in MAYA and mayapy() is None:
        _maya(bundle, '', blend, target)  # says what to do instead, before minutes of work
    for old in target.parent.glob(f'.*.part{kind}'):  # left by an export that was stopped
        with contextlib.suppress(OSError):
            if re.fullmatch(rf'\.{re.escape(target.stem)}\.\d+\.part', old.stem) and _age(old) > 3600:
                old.unlink()
    # made where it goes: a .blend keeps its paths to pictures relative to the folder it is saved in
    part = target.with_name(f'.{target.stem}.{os.getpid()}.part{kind}')
    # a place that cannot be written to is an OSError here: Blender's own failure would be taken for a damaged file
    target.parent.mkdir(parents=True, exist_ok=True)
    part.touch()
    part.unlink()
    try:
        if kind in MAYA:
            with fsutil.work_folder(_scratch(bundle), 'maya-') as folder:
                fbx = folder / 'scene.fbx'
                _blender(bundle, 'save', blend, fbx, cancelled)
                _maya(bundle, 'from-fbx', fbx, part, cancelled)
        else:
            _blender(bundle, 'save', blend, part, cancelled)
        if not part.is_file():
            raise Stop('没有导出成功。', 'The export was not made.', target.name)
        fsutil.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target


def _scratch(bundle):
    bundle.scratch.mkdir(parents=True, exist_ok=True)
    return bundle.scratch


def _age(file):
    return time.time() - file.stat().st_mtime


# ---------- Opening ----------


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
    taken = {_scene_name(p) for p in there(folder, (*BLENDER, *MAYA, *FBX))} - {_scene_name(file)}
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
    with fsutil.work_folder(_scratch(bundle), 'convert-') as folder:
        return setup_scene.is_video(_tools(bundle, cancelled), video, folder / 'is-video.log')


def _maya_or_stop(bundle, file):
    """A Maya file cannot be opened without Maya: said before the person is asked anything about it"""
    if file.suffix.lower() in MAYA and mayapy() is None:
        _maya(bundle, '', file, '')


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
    with fsutil.work_folder(_scratch(bundle), 'convert-') as folder:
        tools = _tools(bundle, cancelled)
        clock = setup_scene.turned(tools, video, folder / 'turned.log')
        if not clock:
            fsutil.atomic_copy(video, target)
            return False
        made = folder / f'upright{video.suffix.lower()}'
        args = [tools.ffmpeg, '-y', '-v', 'error', '-i', video, '-map', '0:v:0', '-map', '0:a:0?']
        args += ['-c:v', 'libx264', '-preset', 'fast', '-crf', '12', '-pix_fmt', 'yuv420p', '-c:a', 'copy']
        args += ['-fps_mode', 'passthrough', '-enc_time_base', 'demux', '-video_track_timescale', clock, made]
        code, said = run(tools, args, folder / 'upright.log', grows=(folder,), ceiling=TIMEOUT)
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
        to_blend(bundle, file, part / 'start.blend', whole=whole, cancelled=cancelled)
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
    from . import launcher  # it uses this module for what it hands in

    file = Path(file)
    kind = file.suffix.lower()
    if kind not in OPENS:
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


# ---------- Exporting ----------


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
        return from_blend(bundle, blend, target, cancelled)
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
    if kind != 'zip' and kind not in SAVES:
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
                with fsutil.work_folder(_scratch(bundle), 'export-') as holder:
                    blend = blend_in(file, holder / 'work.blend') if file.suffix.lower() == '.zip' else file
                    from_blend(bundle, blend, target)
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


# ---------- Tasks of a workspace ----------


def make_task(bundle, file, folder, video=None, without=False, cancelled=None):
    """A file as a task to hand to others: its shot folder under folder. → {'package', 'title', 'video', 'source': the file's sha256, by which
    the same file added again is known, 'instructions'?: what the shot's
    own notes ask for, 'turned'?: the video was stored sideways}, or {'need_video', 'guess'} as open_file()"""
    file, folder = Path(file), Path(folder)
    if file.suffix.lower() not in (*BLENDER, *MAYA, *FBX):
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


def snapshot(bundle, job, target):
    """The saved work of a shot without an original, to hand in unchecked. The shot is held meanwhile, so it is one whole save"""
    with contextlib.ExitStack() as stack:
        with contextlib.suppress(
            Stop
        ):  # open in Blender: its file is replaced whole on every save, so a copy is one save too
            stack.enter_context(storage.writer(job))
        return fsutil.atomic_copy(job.blend if job.blend.is_file() else job.start, target)
