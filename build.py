"""Build the portable folder from pinned local inputs: npm run offline-studio  (or: python build.py [--zip])

pins.json says where the inputs are and what they must hash to; a wrong hash stops the build. Nothing is downloaded.
    --pin   write the hashes of the inputs now on this PC into pins.json (after choosing another version on purpose)
    --installer  write dist/<version>/installer/app instead: the tool without Blender, for the Ybtianke Studio installer (app/)
    --zip   also write dist/<version>/Ybtianke-Offline-Studio-<version>.zip
    --update  also write dist/<version>/studio-update-<version>.zip: the add-on, skills and guide, signed with private/studio-signing/update-key.secret
              (a key that stays on this PC and never goes into the tool; the tool knows only its public half, in update.py). Refused when
              this folder has changes not committed to git (git status --porcelain), so a signed update is always a known commit
    --out DIR  build into DIR instead of dist/<version>, for a trial build beside the released one (not with --update)
    --check   only check the inputs against pins.json (and, with --update, the git tree): nothing is built or written

Every build records the git commit it was made from in version.json ("commit", "+changes" when the tree was not clean). ZIPs are
written with the commit's time on every entry and in a fixed order, so the same commit gives the same bytes. Key rotation:
docs/update-key-rotation.md.
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import zipfile

HERE = Path(__file__).resolve().parent
PINS = HERE / 'pins.json'
# the add-on's own write-whole-or-not-at-all helper, loaded by its file (the add-on package is imported later from the built folder)
_spec = importlib.util.spec_from_file_location('m3d_build_fsutil', HERE / 'addon/model3d_studio/fsutil.py')
fsutil = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fsutil)
sha256 = fsutil.sha256
PACKAGE = json.loads((HERE / 'package.json').read_text('utf-8'))
OUT = HERE / 'dist' / PACKAGE['version'] / 'Ybtianke-Offline-Studio'
SKILLS = ('white-model-reference-pack', 'white-model-script-qc')
SKIP = re.compile(r'(^|/)__pycache__(/|$)|\.(pdb|lib)$')  # caches, and what only developers of Blender need
# Parts of Blender Studio never uses, left out of app/blender (pins.json still hashes the whole input). Each with its reason; paths are
# relative to the Blender folder. About 195 MB less to copy to every PC.
LEAVE_OUT = re.compile(
    '|'.join(
        (
            # Cycles' GPU kernels for NVIDIA (CUDA, OptiX) and AMD (HIP). Studio renders with Eevee and Workbench (selftest.py, models.py, the
            # checker's masks); a starter scene set to Cycles is rendered by `blender -b --factory-startup` (the packer), which never turns a GPU
            # on, so Cycles renders it on the CPU as before. Cycles itself stays. (Not cycles_kernel_oneapi_aot.dll, Intel's: blender.exe
            # links it, and does not start without it)
            r'^\d+\.\d+/scripts/addons_core/cycles/lib/',
            # Open Image Denoise on GPUs (only Cycles' denoiser uses it, and only with a GPU turned on); its CPU device stays
            r'^blender\.shared/OpenImageDenoise_device_(cuda|hip|sycl)\.dll$',
            # Blender's own words in other languages: Studio sets its interface to Simplified Chinese or English only (ui_ops.use_language;
            # English needs no file). The list of languages and zh_HANS stay
            r'^\d+\.\d+/datafiles/locale/(?!languages$|zh_HANS/)',
            # Python's installers and build tools: Studio installs and compiles nothing (no network, no compiler on a tasker's PC); numpy,
            # zstandard and the rest of what the checker imports stay, and setuptools too (distutils-precedence.pth imports it at start)
            r'^\d+\.\d+/python/lib/ensurepip/',
            r'^\d+\.\d+/python/lib/site-packages/(pip|Cython|pyximport|mesonbuild|mesonpy)/',
            r'^\d+\.\d+/python/lib/site-packages/(pip-[^/]+\.dist-info|Cython-[^/]+\.egg-info|meson-[^/]+\.dist-info|meson_python-[^/]+\.dist-info)/',
            r'^\d+\.\d+/python/lib/site-packages/cython\.py$',
        )
    )
)
# hashed at every start; of Blender's other files only the size is looked at, or starting from a USB stick would take minutes
KEY = re.compile(r'^(?!blender/)|^blender/(blender\.exe|python313\.dll|\d+\.\d+/python/bin/[^/]+|license/[^/]+)$')

READ_ME = """Ybtianke Studio  {tool}

1. 把镜头文件夹或批量 ZIP 放进 jobs 文件夹。
   Put shot folders or batch ZIPs into the jobs folder.
2. 双击 Start Ybtianke.bat。第一次会先检查工具，然后可以做五分钟练习。
   Double-click Start Ybtianke.bat. The first time it tests the tool, then offers a five-minute practice.
3. 用“文件 > 打开”选文件，再按顺序做：识别、修改、完成。工作会自动保存。
   Open a file from the File menu, then follow Identify, Fix, Finish. Your work saves automatically.
4. 通过的 ZIP 在 finished 文件夹。只上传那里的 ZIP。
   ZIPs that passed are in the finished folder. Upload only those.

使用指南：app\\guide\\guide-zh.html（界面里点“帮助”也能打开）。遇到解决不了的问题，在“帮助”里生成求助文件发给分发人员。
Guide: app\\guide\\guide-en.html (also under Help in the window). If you cannot solve a problem, make a help file under Help and send it to your coordinator.
更新：把 studio-update-x.y.z.zip 放进这个文件夹，在“帮助”里安装。
Update: put studio-update-x.y.z.zip into this folder and install it under Help.

studio.bat 只做检查，不打开界面。
studio.bat only tests and checks, without the window.

请把工具放在短路径，例如 D:\\Ybtianke，并至少留 5 GB 空间。不需要联网，也不需要管理员权限。
Keep the tool in a short path such as D:\\Ybtianke with 5 GB free. No internet and no admin rights are needed.
"""

SOURCES = """This folder redistributes free software under the GNU GPL. The programs are unchanged; debug files only developers need (.pdb, .lib) are left out,
and so are parts of Blender this tool never uses: the GPU render kernels, the interface in languages other than Chinese and English, and
Python's installers and build tools (pip, ensurepip, Cython, Meson).

Blender {blender}   licence: app/blender/license, app/blender/copyright.txt   source: https://download.blender.org/source/
FFmpeg {ffmpeg} ({ffmpeg_build})   licence: app/ffmpeg/LICENSE   build notes: app/ffmpeg/README.txt
    source: https://ffmpeg.org/releases/ffmpeg-{ffmpeg}.tar.xz   builder: https://www.gyan.dev/ffmpeg/builds/
"""

BAT = """@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONHOME="
set "PYTHONPATH="
for /d %%d in ("%~dp0app\\blender\\*.*") do if exist "%%d\\python\\bin\\python.exe" set "PY=%%d\\python\\bin\\python.exe"
if not defined PY (
  echo The tool folder is not complete. Copy the whole folder again.
  pause
  exit /b 1
)
if exist "%~dp0app\\.update-journal" (
  "%PY%" -I "%~dp0app\\recover.py"
  if errorlevel 1 (
    if "%~1"=="" pause
    exit /b 1
  )
)
"%PY%" -s "%~dp0app\\studio.py" %*
set "CODE=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %CODE%
"""


# Blender with the tool's own settings folder; nothing of another Blender on the PC is read or changed
START = """@echo off
setlocal
chcp 65001 >nul
set "MODEL3D_SAMPLE="
set "BLENDER_SYSTEM_SCRIPTS=%~dp0app\\scripts"
set "BLENDER_USER_RESOURCES=%~dp0app\\settings\\blender"
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONHOME="
set "PYTHONPATH="
if not exist "%~dp0tmp" mkdir "%~dp0tmp"
set "TEMP=%~dp0tmp"
set "TMP=%~dp0tmp"
if exist "%~dp0app\\.update-journal" (
  for /d %%d in ("%~dp0app\\blender\\*.*") do if exist "%%d\\python\\bin\\python.exe" "%%d\\python\\bin\\python.exe" -I "%~dp0app\\recover.py"
  if exist "%~dp0app\\.update-journal" (
    echo.
    echo The tool did not start: the last update needs repair. See the message above, or app\\settings\\recover.log.
    pause
    exit /b 1
  )
)
start "" "%~dp0app\\blender\\blender.exe" --app-template Model3D --offline-mode --disable-autoexec --window-maximized
"""


def tree(folder):
    """{path: file}, caches and debug files left out"""
    found = {p.relative_to(folder).as_posix(): p for p in sorted(Path(folder).rglob('*')) if p.is_file()}
    return {rel: p for rel, p in found.items() if not SKIP.search(rel)}


def tree_hash(folder):
    value = hashlib.sha256()
    for rel, p in tree(folder).items():
        value.update(f'{sha256(p)}  {rel}\n'.encode())
    return value.hexdigest()


def git(*args):
    """A read-only git command in this folder: its output, or None when git or the repository is not there"""
    try:
        done = subprocess.run(
            ['git', '-C', str(HERE), *args], capture_output=True, text=True, encoding='utf-8', check=False, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def source_state():
    """(commit, changes): the commit this folder is at, and the files changed since (git status --porcelain)"""
    commit = git('rev-parse', 'HEAD')
    changes = git('status', '--porcelain', '--untracked-files=normal', '--', '.')
    return commit, ([] if changes is None else [line for line in changes.splitlines() if line.strip()])


def zip_time(commit):
    """The time written on every ZIP entry: the commit's (the same commit gives the same bytes), else a fixed one"""
    stamp = git('log', '-1', '--format=%ct', commit) if commit else None
    when = (
        datetime.datetime.fromtimestamp(int(stamp), datetime.timezone.utc)
        if stamp and stamp.isdigit()
        else datetime.datetime(2026, 1, 1)
    )
    return max(when.timetuple()[:6], (1980, 1, 1, 0, 0, 0))


def add(z, arcname, path=None, data=None, when=(1980, 1, 1, 0, 0, 0)):
    """One ZIP entry with a fixed time and attributes: nothing of this PC's clock or file times goes in"""
    info = zipfile.ZipInfo(arcname, when)
    info.create_system = 0
    if arcname.endswith('/'):
        info.external_attr = 0x10
        z.writestr(info, b'')
        return
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0x20  # FILE_ATTRIBUTE_ARCHIVE, as Windows' own ZIPs have
    if data is not None:
        z.writestr(info, data)
        return
    with Path(path).open('rb') as src, z.open(info, 'w', force_zip64=True) as dst:
        shutil.copyfileobj(src, dst, 1 << 20)


def need(label, have, want):
    if have != want:
        sys.exit(f'{label}: the hash is not the pinned one.\n  pinned {want}\n  found  {have}\nNothing was built.')
    print(f'  ok {label}')


def copy_tree(source, target, leave_out=None):
    """Make target hold exactly source's files (fast when little changed); leave_out: a pattern of paths not to copy"""
    want = {rel: p for rel, p in tree(source).items() if not (leave_out and leave_out.search(rel))}
    for rel, p in tree(target).items() if target.exists() else ():
        if rel not in want:
            p.unlink()
    for folder in (
        sorted((d for d in target.rglob('*') if d.is_dir()), key=lambda d: len(d.parts), reverse=True)
        if target.exists()
        else ()
    ):
        if not any(folder.iterdir()):
            folder.rmdir()  # emptied by a file left out now
    for rel, p in want.items():
        out = target / rel
        if out.is_file() and fsutil.same_content(out, p):
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, out)


def check_library():
    folder = HERE / 'library'
    catalog = json.loads((folder / 'models.json').read_text('utf-8'))
    if len(catalog) < 26:
        sys.exit('Incomplete model library. Rebuild it with library-src/make_library.py.')
    required = [
        HERE / 'addon/model3d_studio/scene/models.py',
        HERE / 'library-src/make_library.py',
        HERE / 'library-src/catalog_more.py',
    ]
    required.extend(folder / entry[key] for entry in catalog.values() for key in ('file', 'thumb'))
    for path in set(required):
        if not path.is_file() or not path.stat().st_size:
            sys.exit(f'Missing or empty model library input {path}')


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('--zip', '--pin', '--update', '--check', '--installer'):
        parser.add_argument(name, action='store_true')
    parser.add_argument('--out', type=Path)
    ns = parser.parse_args()
    if ns.out and ns.update:
        sys.exit('--out is for trial builds; an update is only made from dist/<version>. Nothing was built.')
    return ns


def need_committed(commit, changes):
    """A signed update must be a known commit"""
    if commit is not None and not changes:
        return
    listed = ''.join(f'\n  {line}' for line in changes[:20])
    sys.exit(
        (
            'git is not there, or this folder is not a git repository'
            if commit is None
            else f'this folder has changes that are not committed:{listed}'
        )
        + '\nCommit them first: a signed update must be a known commit. Nothing was built.'
    )


def places(pins):
    """{key of pins.json: where that input is}; ends the build when one is not there"""
    found = {key: (HERE / pins[key]['path']).resolve() for key in ('blender', 'ffmpeg', 'skills', 'packcheck')}
    for p in found.values():
        if not p.exists():
            sys.exit(f'Not found: {p}\nSee pins.json.')
    return found


def write_pins(pins, inputs):
    skills = inputs['skills']
    pins['blender']['sha256_tree'], pins['ffmpeg']['sha256'] = tree_hash(inputs['blender']), sha256(inputs['ffmpeg'])
    pins['skills']['sha256'] = {s: tree_hash(skills / s) for s in SKILLS}
    pins['skills']['release_sha256'] = sha256(skills / 'RELEASE.json')
    fsutil.atomic_write(PINS, json.dumps(pins, ensure_ascii=False, indent=2) + '\n')


def check_inputs(pins, inputs):
    """Every input has the pinned hash, or the build ends"""
    skills = inputs['skills']
    print('Inputs')
    need(f"Blender {pins['blender']['version']}", tree_hash(inputs['blender']), pins['blender']['sha256_tree'])
    need(f"FFmpeg {pins['ffmpeg']['version']}", sha256(inputs['ffmpeg']), pins['ffmpeg']['sha256'])
    for s in SKILLS:
        need(s, tree_hash(skills / s), pins['skills']['sha256'][s])
    # RELEASE.json says which QC version the tool checks with (version.json "qc"; jobs refuse another): pinned like the skills
    need('skills RELEASE.json', sha256(skills / 'RELEASE.json'), pins['skills'].get('release_sha256'))


def validate_library(blender):
    subprocess.run(
        [
            blender / 'blender.exe',
            '-b',
            '--factory-startup',
            '--disable-autoexec',
            '--offline-mode',
            '--python-exit-code',
            '2',
            '--python',
            HERE / 'library-src/validate.py',
        ],
        check=True,
    )


def copy_parts(app, inputs, with_blender):
    """The programs, the skills, the add-on and the other small parts into app/"""
    if with_blender:
        copy_tree(inputs['blender'], app / 'blender', LEAVE_OUT)
    (app / 'ffmpeg').mkdir(exist_ok=True)
    with zipfile.ZipFile(inputs['ffmpeg']) as archive:
        for name in ('bin/ffmpeg.exe', 'bin/ffprobe.exe', 'LICENSE', 'README.txt'):
            entry = next(n for n in archive.namelist() if n.endswith('/' + name))
            (app / 'ffmpeg' / Path(name).name).write_bytes(archive.read(entry))
    for s in SKILLS:
        copy_tree(inputs['skills'] / s, app / 'skills' / s)
    addon = app / 'addon/model3d_studio'
    # Include caches in the destination scan so rebuilds also remove them from older bundles.
    copy_tree(HERE / 'addon/model3d_studio', addon, re.compile(r'(^|/)\.(ruff|pytest|mypy)_cache/'))
    copy_tree(HERE / 'template', app / 'scripts/startup/bl_app_templates_system')
    copy_tree(HERE / 'tests/sample', app / 'sample')
    copy_tree(HERE / 'guide', app / 'guide')
    copy_tree(
        HERE / 'library', addon.parent / 'library'
    )  # inside addon/, so an update can bring new models (update.FOLDERS)
    shutil.rmtree(app / 'library', ignore_errors=True)  # where earlier builds put it
    # the pack-and-check logic (first written for the website's packing kit; kept here since the website copy was dropped)
    shutil.copyfile(inputs['packcheck'], addon / 'packcheck.py')
    shutil.copyfile(addon / 'recovery.py', app / 'recover.py')
    shutil.copyfile(HERE / 'studio.py', app / 'studio.py')


def write_version(app, held, values, qc, commit, changes):
    """app/version.json: the versions, the commit, and the hash or size of every file"""
    # recover.py stays outside the parts an update replaces (it must run when a swap was cut off), so no update can bring it:
    # listed here, the start-up file test of a tool updated from an older one would fail for good
    listed = {rel: p for rel, p in held.items() if rel != 'recover.py'}
    version = {
        **values,
        'bundleRevision': PACKAGE['bundleRevision'],
        'kit': qc['version'],
        'qc': qc['qc_version'],
        'commit': (commit or 'unknown') + ('+changes' if changes else ''),
        'sha256': {rel: sha256(p) for rel, p in listed.items() if KEY.search(rel)},
        'sizes': {rel: p.stat().st_size for rel, p in listed.items() if not KEY.search(rel)},
    }
    fsutil.atomic_write(app / 'version.json', json.dumps(version, ensure_ascii=False, indent=1))
    return version


def write_zip(out, held, file, when):
    """The whole portable folder as one ZIP"""
    app = out / 'app'
    part = fsutil.part_name(file)
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            for rel in ('READ-ME-FIRST.txt', 'studio.bat', 'Start Ybtianke.bat'):
                add(z, f'{OUT.name}/{rel}', out / rel, when=when)
            for rel, p in sorted([*held.items(), ('version.json', app / 'version.json')]):
                add(z, f'{OUT.name}/app/{rel}', p, when=when)
            for d in ('jobs', 'finished'):
                add(z, f'{OUT.name}/{d}/', when=when)
        fsutil.replace(part, file)
    finally:
        part.unlink(missing_ok=True)
    print(f'Wrote {file} ({file.stat().st_size / 1e6:.0f} MB) sha256 {sha256(file)}')


def main():
    ns = arguments()
    base = ns.out.resolve() if ns.out else OUT.parent
    commit, changes = source_state()
    if ns.update:
        need_committed(commit, changes)
    check_library()
    pins = json.loads(PINS.read_text('utf-8'))
    inputs = places(pins)
    if ns.pin:
        write_pins(pins, inputs)
    check_inputs(pins, inputs)
    print(f"Source: commit {commit or 'unknown'}" + (f' with {len(changes)} changed file(s)' if changes else ''))
    if ns.check:
        print('Checked only: nothing was built.')
        return

    if ns.zip or ns.update:
        validate_library(inputs['blender'])
    out = base / ('installer' if ns.installer else OUT.name)
    app = out / 'app'
    if ns.out and app.exists() and not (app / 'version.json').exists() and any(app.iterdir()):
        sys.exit(f'{app} is not an earlier build, and files in it would be deleted. Nothing was built.')
    app.mkdir(parents=True, exist_ok=True)
    copy_parts(app, inputs, with_blender=not ns.installer)
    tool = PACKAGE['version']
    qc = json.loads((inputs['skills'] / 'RELEASE.json').read_text('utf-8'))
    values = {
        'tool': tool,
        'blender': pins['blender']['version'],
        'ffmpeg': pins['ffmpeg']['version'],
        'ffmpeg_build': pins['ffmpeg']['build'],
    }
    when = zip_time(commit)
    (app / 'SOURCES.txt').write_text(SOURCES.format(**values), 'utf-8', newline='\r\n')
    if not ns.installer:
        (out / 'READ-ME-FIRST.txt').write_text(READ_ME.format(**values), 'utf-8-sig', newline='\r\n')
        (out / 'studio.bat').write_text(BAT, 'ascii', newline='\r\n')
        (out / 'Start Ybtianke.bat').write_text(START, 'ascii', newline='\r\n')
        for d in ('jobs', 'finished'):
            (out / d).mkdir(exist_ok=True)
    held = {
        rel: p
        for rel, p in tree(app).items()
        if rel != 'version.json' and not rel.startswith(('settings/', 'previous/', '.update-'))
    }
    version = write_version(app, held, values, qc, commit, changes)
    print(f"Built {out} ({sum(p.stat().st_size for p in held.values()) / 1e9:.2f} GB, {len(held)} files)")
    if ns.zip and not ns.installer:
        write_zip(out, held, base / f'Ybtianke-Offline-Studio-{tool}.zip', when)
    if ns.update:
        write_update(app, held, version, tool, commit, when)


def signing_key():
    """(the secret key, its id in update.TRUSTED). model3d_studio must be importable"""
    from model3d_studio import signature, update

    # Never inside the app's repository: E:\Developing\Model3D\private\studio-signing (or MODEL3D_UPDATE_KEY)
    secret_file = Path(
        os.environ.get('MODEL3D_UPDATE_KEY') or HERE.parent / 'private' / 'studio-signing' / 'update-key.secret'
    )
    if not secret_file.is_file():
        sys.exit(f'No signing key at {secret_file}: no update was written.')
    secret = bytes.fromhex(secret_file.read_text('ascii').strip())
    public = signature.public_key(secret)
    key_id = next((k for k, v in update.TRUSTED.items() if v == public), None)
    if key_id is None:
        sys.exit('The signing key is not one of the trusted keys in update.py (TRUSTED): no update was written.')
    return secret, key_id


def write_update(app, held, version, tool, commit, when):
    """studio-update-<tool>.zip: what an update may replace (update.py FOLDERS and FILES), listed with hashes and signed with a key
    update.TRUSTED lists; then read back with the tool's own update.read(), as a tool would, before it counts as written"""
    sys.path.insert(0, str(app / 'addon'))  # the built add-on: it holds packcheck.py
    from model3d_studio import signature, update

    secret, key_id = signing_key()
    files = {
        rel: p for rel, p in sorted([*held.items(), ('version.json', app / 'version.json')]) if update.allowed(rel)
    }
    listed = json.dumps(
        {
            'schema': 1,
            'version': tool,
            'blender': version['blender'],
            'ffmpeg': version['ffmpeg'],
            'key': key_id,
            'commit': commit,
            'files': {rel: sha256(p) for rel, p in files.items()},
        },
        ensure_ascii=False,
        indent=1,
    ).encode('utf-8')
    file = OUT.parent / f'studio-update-{tool}.zip'
    part = fsutil.part_name(file)
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            add(z, 'update.json', data=listed, when=when)
            add(z, 'update.sig', data=signature.sign(secret, listed).hex(), when=when)
            for rel, p in files.items():
                add(z, f'app/{rel}', p, when=when)
        # the tool's own check, against this build's versions: an update it would refuse is never handed out
        try:
            got, _ = update.read(SimpleNamespace(version=version), part)
        except update.Stop as stop:
            sys.exit(
                f'The update just written fails the tool\'s own check: {stop.en} {stop.details}\nNo update was written.'
            )
        if got != tool:
            sys.exit(f'The update just written says version {got}, not {tool}: no update was written.')
        fsutil.replace(part, file)
    finally:
        part.unlink(missing_ok=True)
    print(
        f'Wrote {file} ({file.stat().st_size / 1e6:.0f} MB, {len(files)} files, key {key_id}, commit {commit}) sha256 {sha256(file)}'
    )


if __name__ == '__main__':
    main()
