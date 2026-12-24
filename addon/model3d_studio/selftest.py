"""Start-up test: is this portable folder whole, and can it work on this PC? Every failure says what to do."""

from __future__ import annotations

import contextlib
import re
import shutil
import subprocess
import uuid

from . import fsutil
from .jobs import read_json, sha256
from .packcheck import NO_WINDOW

NEED_FREE = 5 * 1024**3
# the packer and checker add up to about 140 characters below tmp/, and Windows stops at 260
LONGEST_ROOT = 100

COPY_AGAIN = ('请重新复制整个工具文件夹。', 'Copy the whole tool folder again.')
CHECKED = 'files-checked.json'  # in app/settings: {tool, files: {rel: [size, time written, sha256]}} of the files hashed before


def _run(bundle, args, timeout=90):
    try:
        done = subprocess.run(
            [str(a) for a in args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            env=bundle.env(),
            creationflags=NO_WINDOW,
            check=False,
        )
        return done.returncode, (done.stdout + done.stderr).decode('utf-8', 'replace')
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, str(exc)


def files(bundle, _, full=False):
    """Every file version.json lists is there with its size; those it gives a hash for have it. A file hashed at an earlier start and
    not written since (same size and time) is not read again, so a start from a USB stick stays quick. full: read them all (Repair)"""
    version = bundle.version
    # an update brings the portable folder's list, which has Blender's files in it; the installed Studio uses the PC's own Blender
    inside = (bundle.app / 'blender').is_dir()
    sizes, hashes = (
        {rel: v for rel, v in version[key].items() if inside or not rel.startswith('blender/')}
        for key in ('sizes', 'sha256')
    )
    bad = [
        rel
        for rel, size in sizes.items()
        if not (bundle.app / rel).is_file() or (bundle.app / rel).stat().st_size != size
    ]
    cache_file = bundle.settings / CHECKED
    cache = read_json(cache_file, {}) if not full else {}
    known = (
        cache.get('files') if cache.get('tool') == version.get('tool') and isinstance(cache.get('files'), dict) else {}
    )
    fresh = {}
    for rel, want in hashes.items():
        path = bundle.app / rel
        try:
            key = fsutil.stamp(path)
        except OSError:
            bad.append(rel)
            continue
        seen = known.get(rel)
        if isinstance(seen, list) and len(seen) == 3 and seen[:2] == key and seen[2] == want:
            fresh[rel] = seen
            continue
        got = sha256(path)
        if got != want:
            bad.append(rel)
        else:
            fresh[rel] = [*key, got]
    if fresh != known:
        with contextlib.suppress(OSError):
            fsutil.write_json(cache_file, {'tool': version.get('tool'), 'files': fresh}, indent=None, sync=False)
    if bad:
        return (
            f'{len(bad)} 个工具文件缺失或损坏。',
            f'{len(bad)} tool file(s) are missing or damaged.',
            COPY_AGAIN,
            '\n'.join(bad[:50]),
        )
    return None


def path(bundle, _):
    longest = max((bundle.root, bundle.scratch.parent), key=lambda p: len(str(p)))
    if len(str(longest)) > LONGEST_ROOT:
        return (
            '工具文件夹的路径太长。',
            'The path of the tool folder is too long.',
            ('请把它移到较短的位置，例如 D:\\Ybtianke。', 'Move it somewhere shorter, for example D:\\Ybtianke.'),
            f'{len(str(longest))}: {longest}',
        )
    return None


def onedrive(bundle, _):
    """Advice, never a failure (ADVICE): Studio works there, but OneDrive holds files while it copies them"""
    if any(part.casefold().startswith('onedrive') for part in bundle.root.parts):
        return (
            'Studio 的文件夹在 OneDrive 里。',
            'The Studio folder is inside OneDrive.',
            (
                '镜头文件很大，会占满 OneDrive，同步时文件也可能暂时打不开。建议把它移到 OneDrive 以外的位置。',
                'Shots are large: they fill OneDrive, and files may be locked while it copies them. Better move the folder outside OneDrive.',
            ),
            str(bundle.root),
        )
    return None


def write(bundle, _):
    for folder in dict.fromkeys((bundle.jobs, bundle.finished, bundle.temp, bundle.settings, bundle.scratch)):
        test = folder / f'.{uuid.uuid4().hex}'
        try:
            folder.mkdir(parents=True, exist_ok=True)
            test.write_bytes(b'x')
            test.unlink()
        except OSError as exc:
            return (
                '工具文件夹不能写入。',
                'The tool folder cannot be written to.',
                (
                    '请把它复制到电脑硬盘上，不要从光盘或只读的 U 盘运行。',
                    'Copy it to the PC\'s own disk; do not run it from a CD or a read-only USB stick.',
                ),
                f'{folder.name}: {exc}',
            )
    return None


def space(bundle, _):
    free = min(shutil.disk_usage(p if p.exists() else bundle.root).free for p in (bundle.root, bundle.scratch))
    if free < NEED_FREE:
        return (
            f'磁盘只剩 {free / 1024**3:.1f} GB。',
            f'Only {free / 1024**3:.1f} GB of disk space is left.',
            ('请至少空出 5 GB。', 'Free at least 5 GB.'),
            '',
        )
    return None


def blender(bundle, _):
    want = bundle.version['blender']
    if bundle.blender != bundle.app / 'blender/blender.exe' or not bundle.blender.is_file():
        # a Blender installed on this PC: any fix release of the series the tool is made for
        want = '.'.join(want.split('.')[:2])
    if not bundle.blender.is_file():
        return (
            f'这台电脑没有安装 Blender {want}。',
            f'Blender {want} is not installed on this PC.',
            (
                f'请安装 Blender {want}，或在 Ybtianke Studio 窗口里选择它。',
                f'Install Blender {want}, or choose it in the Ybtianke Studio window.',
            ),
            str(bundle.blender),
        )
    code, said = _run(bundle, [bundle.blender, '--version'])
    if code or not re.search(rf'Blender {re.escape(want)}(?![0-9])', said):
        return (
            'Blender 无法启动，或版本不对。',
            'Blender does not start, or is the wrong version.',
            (
                '请允许安全软件运行它；仍不行就重新复制整个工具文件夹。',
                'Let your security software run it. If it still fails, copy the whole tool folder again.',
            ),
            f'want {want}: {said[-1500:]}',
        )
    return None


def python(bundle, _):
    code, said = _run(bundle, [bundle.python, '-s', '-c', 'import numpy, zstandard; print("ok")'])
    if code or 'ok' not in said:
        return '自检程序无法启动。', 'The checker cannot start.', COPY_AGAIN, said[-1500:]
    return None


def ffmpeg(bundle, _):
    """The checker uses -vsync; an FFmpeg without it makes it skip the picture checks with no more than a warning"""
    code, said = _run(
        bundle,
        [
            bundle.ffmpeg,
            '-v',
            'error',
            '-f',
            'lavfi',
            '-i',
            'testsrc=s=64x64:d=0.5:r=24',
            '-vf',
            r"select='not(mod(n\,2))'",
            '-vsync',
            '0',
            '-f',
            'null',
            '-',
        ],
    )
    probe, also = _run(bundle, [bundle.ffprobe, '-version'])
    if code or re.search(r'Unrecognized option|Error', said) or probe:
        return '视频工具 FFmpeg 不能用。', 'The video tool FFmpeg does not work.', COPY_AGAIN, (said + also)[-1500:]
    return None


def render(bundle, temp):
    """One tiny picture through the graphics card the packer renders with"""
    out = temp / 'selftest.png'
    script = (
        "import bpy,sys; s=bpy.context.scene; s.render.engine='BLENDER_EEVEE'; s.render.resolution_x=s.render.resolution_y=32; "
        f"s.render.image_settings.file_format='PNG'; s.render.filepath={str(out)!r}; bpy.ops.render.render(write_still=True)"
    )
    code, said = _run(
        bundle,
        [
            bundle.blender,
            '-b',
            '--factory-startup',
            '--disable-autoexec',
            '--python-exit-code',
            '3',
            '--python-expr',
            script,
        ],
        timeout=300,
    )
    made = out.is_file()
    out.unlink(missing_ok=True)
    if code or not made:
        return (
            '这台电脑的显卡不能渲染白模视频。',
            "This PC's graphics cannot render the white-model video.",
            ('请更新显卡驱动，或换一台电脑。', 'Update the graphics driver, or use another PC.'),
            said[-1500:],
        )
    return None


CHECKS = {
    'files': files,
    'path': path,
    'write': write,
    'space': space,
    'python': python,
    'ffmpeg': ffmpeg,
    'blender': blender,
    'render': render,
    'onedrive': onedrive,
}
ADVICE = {'onedrive'}


def run(bundle, only=None, full=False):
    """[{id, ok, zh, en, do_zh, do_en, details, warn?}], one per test. warn: ok, with advice to show. full: hash every tool file again, also those hashed at an earlier start"""
    out = []
    for name, test in CHECKS.items():
        if only and name not in only:
            continue
        try:
            bad = files(bundle, bundle.scratch, full) if test is files else test(bundle, bundle.scratch)
        except Exception as exc:  # a damaged folder may break a test itself: that is a failure too, never a pass
            bad = ('工具文件夹不完整。', 'The tool folder is not complete.', COPY_AGAIN, fsutil.described(exc))
        if bad:
            out.append(
                {
                    'id': name,
                    'ok': name in ADVICE,
                    **({'warn': True} if name in ADVICE else {}),
                    'zh': bad[0],
                    'en': bad[1],
                    'do_zh': bad[2][0],
                    'do_en': bad[2][1],
                    'details': bad[3],
                }
            )
        else:
            out.append({'id': name, 'ok': True})
    return out
