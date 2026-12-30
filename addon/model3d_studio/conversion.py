"""A scene file of another kind as a .blend of this Blender, and back: the programs that do it run beside the window, each fresh for one file.
Pure Python (no bpy).

Blender reads and writes FBX, not Maya's own .ma and .mb. Those go through FBX with the Maya of this PC (mayapy), when it has one."""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import re
import time

from . import fsutil
from .packcheck import Stop, Tools, run

BLENDER, MAYA, FBX = ('.blend',), ('.ma', '.mb'), ('.fbx',)
OPENS = (*BLENDER, *MAYA, *FBX, '.zip')
SAVES = (*BLENDER, *FBX, *MAYA)
SAID = 'STUDIO '  # the scripts in in_blender/ answer with one line that begins so
HERE = Path(__file__).resolve().parent / 'in_blender'
TIMEOUT = 30 * 60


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
