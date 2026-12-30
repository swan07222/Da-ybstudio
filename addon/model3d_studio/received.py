"""Finished work that came from another PC, for the owner of a workspace. That it passed there is only what that PC says: a ZIP carries no
proof of its check. look() says whether it is a whole package of this shot; recheck() runs the final check on it again, here."""

import hashlib
import importlib.util
import json
import shutil
import zipfile
import zlib

from . import checks, job_archive, update
from .fsutil import sha256
from .packcheck import META, REBUILD_SCRIPT, Stop, check, new_folder, remove_folder

VIDEO = 'target/original.mp4'
NEEDED = (VIDEO, checks.COMPARISON, 'white_model/blendervid.mp4', REBUILD_SCRIPT, META)
BROKEN = (zipfile.BadZipFile, zlib.error, OSError, EOFError, RuntimeError, NotImplementedError, ValueError, KeyError)
MOST_META = 1024**2


def _not_whole(zh, en, details=''):
    return {'whole': False, 'video': '', 'zh': zh, 'en': en, 'details': details}


def look(file, package, video_sha=''):
    """{'whole', 'video': 'same' as the one handed out, 'other', or '' when nobody can tell, and why in 'zh' and 'en' when either is wrong}"""
    try:
        with zipfile.ZipFile(file) as archive:
            infos = archive.infolist()
            if len(infos) > job_archive.MAX_FILES or sum(i.file_size for i in infos) > job_archive.MAX_BYTES:
                return _not_whole('这个 ZIP 太大，不是完成的包。', 'This ZIP is too large to be a finished package.')
            names = {i.filename for i in infos}
            missing = [n for n in (*NEEDED, f'model_3d/{package}.blend') if n not in names]
            if len(names) != len(infos) or any(job_archive.safe_parts(n) is None for n in names) or missing:
                return _not_whole(
                    '这个 ZIP 不是完成的包，里面缺少必需的文件。',
                    'This ZIP is not a finished package: files it needs are missing.',
                    ', '.join(missing),
                )
            meta = archive.getinfo(META)
            said = json.loads(archive.read(meta).decode('utf-8-sig')) if meta.file_size <= MOST_META else None
            if not isinstance(said, dict) or said.get('id') != package:
                return _not_whole('这个包属于另一个镜头。', 'This package belongs to another shot.')
            damaged = archive.testzip()
            if damaged:
                return _not_whole('这个 ZIP 已损坏。', 'This ZIP is damaged.', damaged)
            with archive.open(VIDEO) as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    except BROKEN as exc:
        return _not_whole('这个文件不是能打开的 ZIP。', 'This file is not a ZIP that can be opened.', repr(exc))
    if video_sha and digest != video_sha:
        # the checker mends repeated frames in the video too: another video is a reason to check, not proof of a fault
        return {
            'whole': True,
            'video': 'other',
            'zh': '包里的原片和你发出的不一样（检查修复重复帧时也会这样）。建议在这台电脑上再检查一次。',
            'en': 'The original video in the package differs from the one you handed out (mending repeated frames does this too). Check it again on this PC.',
        }
    return {'whole': True, 'video': 'same' if video_sha else ''}


def _own_scripts(bundle):
    """The rebuild scripts this tool itself puts into packages. Only these may run here: the one in a package from elsewhere could do
    anything on this PC, so any other is left out, and the check then does not pass"""
    file = bundle.skills / 'white-model-reference-pack/scripts/codec_bundle.py'
    spec = importlib.util.spec_from_file_location('_model3d_codec_bundle', file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {hashlib.sha256(module.source().encode('utf-8')).hexdigest(), sha256(file.with_name('scene_codec.py'))}


def recheck(bundle, file, package, video_sha=''):
    """What look() says, and of a whole package also {'passed', 'score'} by this PC's own checker"""
    out = look(file, package, video_sha)
    if not out['whole']:
        return {**out, 'passed': False, 'score': None}
    bundle.scratch.mkdir(parents=True, exist_ok=True)
    with update.in_use(bundle):
        temp = new_folder(bundle.scratch)
        held = None
        try:
            # held open: Blender, which clears what unfinished checks left when it starts (checks.recover), sees that this one still runs
            held = (temp / 'running').open('w')
            # under a plain name of its own, away from the file the list names: whatever becomes of that one meanwhile
            copy = temp / f'{package}.zip'
            shutil.copyfile(file, copy)
            with zipfile.ZipFile(copy) as archive:
                script = hashlib.sha256(archive.read(REBUILD_SCRIPT)).hexdigest()
                frames = json.loads(archive.read(META).decode('utf-8-sig')).get('frames')
            known = script if script in _own_scripts(bundle) else None
            tools = checks.tools_of(bundle, temp)
            answer = check(tools, copy, temp / 'check', known, frames if isinstance(frames, int) else 0)
        finally:
            if held:
                held.close()
            remove_folder(temp)
    outcome, left = checks.judge(answer)
    if known is not None and outcome == checks.UNFINISHED:
        # nothing is known of the work then: it stays "not checked on this PC", and the owner is not told to send it back
        raise Stop(
            '这次检查没有做完，所以还不知道这个作品能不能通过。请再检查一次。',
            'The check could not be finished, so it is not known whether this work passes. Check it again.',
            '\n'.join(left),
        )
    out.update(passed=outcome == checks.PASSED, score=answer.item.get('score'))
    if known is None:
        out.update(
            zh='包里的重建脚本不是 Studio 自己的，没有运行，所以不能算通过。',
            en='The rebuild script in the package is not Studio’s own. It was not run, so the package cannot pass.',
        )
    elif not out['passed']:
        said = next((str(f.get('msg', '')) for f in answer.fails), '')
        out.update(
            zh='在这台电脑上没有通过检查。' + said[:200],
            en='It did not pass the check on this PC.' + (f' ({answer.fails[0]["id"]})' if answer.fails else ''),
        )
    return out


def of_task(bundle, file, package, video_sha='', again=False):
    """For studio.py window"""
    if not job_archive.NAME_RE.fullmatch(package):
        raise Stop('镜头名称不对。', 'That is no shot name.', package)
    return recheck(bundle, file, package, video_sha) if again else look(file, package, video_sha)
