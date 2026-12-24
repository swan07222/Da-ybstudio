"""The full check: pack a copy of the work, name the people, run the client's checker with the rebuild test, and put a ZIP in
finished/ only when it passed. Anything that stopped early or left a check out is "unfinished", never "passed"."""

from __future__ import annotations

import contextlib
import datetime
import importlib.util
import os
from pathlib import Path
import re
import shutil
import zipfile

from . import colours, fsutil, jobs, nowfile, setup_scene, space, storage, update, upload, versions
from .jobs import Job, read_json, sha256, write_json
from .packcheck import Cancelled, Stop, Tools, deliver, new_folder, pack, pack_and_check, remove_folder

NO_VIDEO = (
    '没有原片，不能做最终检查。请先添加原片视频。',
    'There is no original video, so the final check cannot run. Add the original video first.',
)
PASSED, PROBLEMS, UNFINISHED, CANCELLED = 'passed', 'problems', 'unfinished', 'cancelled'
# Findings by which the checker says it could not look at something. alignment_unverified is not here: this tool ships no person
# segmentation, and the tasker compares the outline by eye instead.
LEFT_OUT = {'decode_failed', 'bones_unprobed', 'no_character', 'rebuild_skipped', 'rebuild_unverified'}


def judge(answer):
    """(outcome, [what was left out]) of the checker's answer"""
    if answer.fails or answer.item.get('machine_status') == 'failed':
        return PROBLEMS, []
    left = [f"{f['id']}：{f['msg']}" for f in answer.findings if f['id'] in LEFT_OUT]
    left += [str(x) for x in answer.item.get('incomplete_reasons') or []]
    if answer.raw.get('machine_status') not in (None, answer.item.get('machine_status')):
        left.append('conflicting machine status')
    if answer.rebuild.get('consistent') is False:
        left.append('rebuild: inconsistent')
    if not answer.rebuild.get('compared'):
        left.append('rebuild: not compared')
    return (PASSED if answer.passed and not left else UNFINISHED), left


def own_names(said, links):
    """What the checker said, with the names it was given (colours.for_checker) as the tasker knows them again"""
    sent = colours.for_checker(links)
    back = {sent[who]: str(name) for who, name in links.items() if sent[who] != name}
    if not back:
        return said
    names = '|'.join(re.escape(n) for n in sorted(back, key=len, reverse=True))
    # 'red person' is not the beginning of 'red person 2'
    pattern = re.compile(rf'(?<![A-Za-z0-9])(?:{names})(?![A-Za-z0-9]| \d)')

    def mend(value):
        if isinstance(value, str):
            return pattern.sub(lambda m: back[m[0]], value)
        if isinstance(value, list):
            return [mend(v) for v in value]
        if isinstance(value, dict):
            return {k: mend(v) for k, v in value.items()}
        return value

    return mend(said)


def blend_series(bundle, blend):
    """'5.3' of a .blend, read by the packer's own reader"""
    spec = importlib.util.spec_from_file_location(
        '_model3d_blender_runtime', bundle.skills / 'white-model-reference-pack/scripts/blender_runtime.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = module.blend_version(blend)
    return f'{found[0]}.{found[1]}' if found else None


def check_series(bundle, blend):
    have, want = blend_series(bundle, blend), '.'.join(bundle.version['blender'].split('.')[:2])
    if have is None:
        raise Stop(
            '工程文件已损坏。请回到更早的保存，或向分发人员重新要一份。',
            'The work file is damaged. Go back to an earlier save, or ask your coordinator for a new copy.',
        )
    if have != want:
        raise Stop(
            f'这个工程是 Blender {have} 做的，本工具用的是 {want}。请向分发人员要 {want} 的起始文件。',
            f'This file was made with Blender {have}; this tool uses {want}. Ask your coordinator for a {want} starter file.',
        )


def tools_of(bundle, temp, progress=None, cancelled=None, **env):
    """The tool folder's own programs, working in temp. env: more of their surroundings"""
    return Tools(
        skills=bundle.skills,
        python=str(bundle.python),
        blender=str(bundle.blender),
        ffmpeg=str(bundle.ffmpeg),
        ffprobe=str(bundle.ffprobe),
        env={**bundle.env(temp), **env},
        progress=progress,
        cancelled=cancelled,
    )


def _space(bundle, video, facts):
    # rendered pictures, then the package four times over (payload, ZIP, read back, checker's copy)
    need = facts['frames'] * facts['width'] * facts['height'] * 2 + video.stat().st_size * 10 + 1024**3
    if min(shutil.disk_usage(p).free for p in (bundle.temp, bundle.scratch)) < need:
        raise Stop(
            f'磁盘空间不够，这次检查约需 {need / 1024**3:.1f} GB。',
            f'Not enough free disk space: this check needs about {need / 1024**3:.1f} GB.',
        )


def _copy_to_pack(bundle, job, tools, temp, blend=None, copied=lambda: None):
    """(a copy of the saved work at its video's exact speed, what the video is). blend: the work file, when it was opened already;
    copied(): called as soon as the copy is there"""
    tools.tell('copy')
    job.verify_video()
    copy = temp / 'in' / f'{job.package}.blend'
    copy.parent.mkdir()
    shutil.copyfile(blend or job.open_copy(), copy)
    copied()
    check_series(bundle, copy)
    facts = setup_scene.probe_video(tools, job.video, temp / 'video.log')
    _space(bundle, job.video, facts)
    setup_scene.exact_speed(tools, copy, facts['rate'], temp / 'speed.log')
    return copy, facts


COMPARISON = 'comparison/comparison.mp4'  # where the packer puts the original over the white model


def free_target(target):
    """target, or 'name (2).mp4' beside it when a player holds the one from before (Windows then refuses to write over it)"""
    target = Path(target)
    n, path = 1, target
    while path.exists():
        try:
            os.replace(path, path)  # changes nothing, and is refused exactly when the real one would be
            break
        except OSError:
            n += 1
            path = target.with_name(f'{target.stem} ({n}){target.suffix}')
    return path


def take_comparison(package, target):
    """The comparison video of a package made by the packer, written whole to target, or beside it when that is held (free_target).
    Returns where it is"""
    with zipfile.ZipFile(package) as archive:
        name = next((n for n in archive.namelist() if n == COMPARISON or n.endswith('/' + COMPARISON)), None)
        if name is None:
            raise Stop('打包结果里没有对比视频。', 'The packer made no comparison video.')
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix('.part')
        try:
            with archive.open(name) as src, part.open('wb') as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            target = free_target(target)
            fsutil.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    return target


def _may_write(folder):
    """Before minutes of rendering: the folder the video goes to takes files"""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fsutil.atomic_write(folder / '.write-test', b'', sync=False).unlink()
    except OSError as exc:
        raise Stop(
            '这个文件夹不能写入，没有开始渲染。请选择别的位置，或空出磁盘空间。',
            'That folder cannot be written to, so rendering did not start. Choose another place, or free some disk space.',
            str(exc),
        ) from exc


def compare_video(bundle, job, folder, *, progress=None, cancelled=None):
    """Render the saved work beside its video, as the client's packer does, without checking it. Returns where the video is:
    folder/<package>.mp4, numbered when a player holds the one from before"""
    if job.video is None:
        raise Stop(*NO_VIDEO)
    _may_write(folder)
    bundle.temp.mkdir(parents=True, exist_ok=True)
    temp = new_folder(bundle.scratch)
    lock = None
    in_use = contextlib.ExitStack()
    try:
        in_use.enter_context(update.in_use(bundle))
        lock = (temp / 'running').open('w')
        tools = tools_of(bundle, temp, progress, cancelled)
        copy, facts = _copy_to_pack(bundle, job, tools, temp)
        made = pack(tools, copy, job.package, temp / 'pack', {'source': job.video}, facts['frames'])
        return take_comparison(made, folder / f'{job.package}.mp4')
    finally:
        in_use.close()
        if lock:
            lock.close()
        remove_folder(temp)


def full_check(bundle, job, *, leased=False, expected=None, **options):
    result = None
    nowfile.tell(checking=True)  # the app may show that a check runs (Studio's window only)
    try:
        with update.in_use(bundle), contextlib.nullcontext() if leased else storage.writer(job):
            if expected is not None and job.stamp() != expected:
                raise Stop('镜头已改变，请重新加入队列。', 'Shot changed since queueing. Queue this version again.')
            result = _full_check(bundle, job, **options)
            return result
    finally:
        counts = result and result.get('outcome') != CANCELLED and not result.get('kept')
        done = nowfile.check_of(result) if counts else None
        nowfile.tell(checking=False, **({'check': done} if done else {}))


def _full_check(bundle, job, *, links=None, **options):
    """Check the job's work. Returns the result, also kept in work/checks/<time>/result.json. options: as in _Check"""
    check = _Check(bundle, job, **options)
    result = check.result
    try:
        check.run(links)
    except Cancelled:
        result['outcome'] = CANCELLED
    except Stop as stop:
        result.update(outcome=UNFINISHED, zh=stop.zh, en=stop.en, details=stop.details)
    except OSError as exc:
        zh, en = DISK_FULL if fsutil.no_room(exc) else FILE_TROUBLE
        result.update(outcome=UNFINISHED, zh=zh, en=en, details=fsutil.described(exc))
    finally:
        check.finish()
    return result


DISK_FULL = (
    '磁盘满了，检查没有完成。请空出空间后再检查一次。',
    'The disk is full, so the check did not finish. Free some space and check again.',
)
FILE_TROUBLE = (
    '文件读写出错，检查没有完成。请再检查一次。',
    'A file could not be read or written, so the check did not finish. Check again.',
)


class _Check:
    """One full check: its work folder, what the shot was when it began (stamp), and its result.
    ask(characters) -> {character: person in the video}; the answers are kept with the job. finished: another folder for the ZIP."""

    def __init__(self, bundle, job, *, ask=None, progress=None, cancelled=None, finished=None):
        self.bundle, self.job = bundle, job
        self.ask, self.progress, self.cancelled, self.finished = ask, progress, cancelled, finished
        self.temp = self.lock = self.stamp = None
        self.began = datetime.datetime.now()
        bundle.temp.mkdir(parents=True, exist_ok=True)
        self.result = {
            'package': job.package,
            'started': self.began.isoformat(timespec='seconds'),
            'outcome': UNFINISHED,
            'score': None,
            'findings': [],
            'left_out': [],
        }

    @property
    def zip_name(self):
        return f"{self.job.package}{'-repair' if self.job.fix else ''}.zip"

    def unchanged(self):
        if self.cancelled and self.cancelled():
            raise Cancelled()
        if self.job.stamp() != self.stamp:
            raise Stop(
                '检查期间工程、原片或人物名称有改动，请重新检查。',
                'The scene, video or names changed during the check. Check again.',
            )

    def ask_and_keep(self, characters):
        given = self.ask(characters) if self.ask else None
        if given:
            self.unchanged()
            self.job.save_state(links=given)
            self.stamp['links'] = given
        return colours.for_checker(given) if given else given

    def run(self, links):
        bundle, job = self.bundle, self.job
        if job.video is None:
            raise Stop(*NO_VIDEO)
        blend = job.open_copy()
        # the save the tool made just before this check says so in the list of earlier saves
        versions.label_newest(job, 'check')
        if links is not None and links != job.state.get('links'):
            job.save_state(links=links)
        self.stamp = job.stamp()
        held = storage.in_the_way((self.finished or bundle.finished) / self.zip_name)
        if held:
            raise held  # said now, not after minutes of rendering
        if self.finished is None:
            storage.reconcile(bundle, job)
        self.temp = new_folder(bundle.scratch)
        self.lock = (self.temp / 'running').open('w')
        job.save_state(running=self.temp.name)
        tools = tools_of(bundle, self.temp, self.progress, self.cancelled)
        copy, facts = _copy_to_pack(bundle, job, tools, self.temp, blend, self.unchanged)
        package, answer = pack_and_check(
            tools,
            copy,
            job.package,
            self.temp,
            options={'source': job.video},
            frames=facts['frames'],
            links=colours.for_checker(self.stamp['links']),
            ask=self.ask_and_keep,
        )
        keep = self.take(answer)
        if self.result['outcome'] == PASSED:
            tools.tell('deliver')
            self.deliver(package, answer, keep)

    def take(self, answer):
        """What the checker said, into the result; its own reports stay with the job. → their folder"""
        links = self.stamp['links']
        self.result.update(
            machine_status=answer.item.get('machine_status'),
            score=answer.item.get('score'),
            characters=answer.characters,
            findings=own_names(answer.findings, links),
            rebuild=answer.rebuild,
            names_needed=answer.needs_names,
        )
        self.result['outcome'], left_out = judge(answer)
        self.result['left_out'] = own_names(left_out, links)
        keep = self.job.work_dir / 'checks' / self.temp.name
        keep.mkdir(parents=True)
        for name in ('raw.qc.json', 'report.md', 'result.json'):
            with contextlib.suppress(OSError):
                shutil.copyfile(answer.report_dir / name, keep / f'checker-{name}')
        return keep

    def deliver(self, package, answer, keep):
        """The ZIP of a passed check into finished/"""
        job, result = self.job, self.result
        folder = self.finished or self.bundle.finished
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / self.zip_name
        self.unchanged()
        # beside finished/, not in the scratch folder: that may be another disk, and publishing is one rename
        with fsutil.work_folder(self.bundle.temp, 'delivery-') as holder:
            staged = holder / target.name
            deliver(package, answer, staged)
            digest, size = sha256(staged), staged.stat().st_size
            self.unchanged()
            result.update(zip=target.name, zip_sha256=digest, zip_bytes=size, mended=bool(answer.mended))
            record = {k: result[k] for k in ('outcome', 'score', 'zip', 'zip_sha256', 'zip_bytes')}
            write_json(keep / 'result.json', result)
            self.unchanged()
            storage.publish(job, staged, target, dict(record, check=self.temp.name, stamp=self.stamp))
        upload.remember(target, digest)  # read here, in the check's thread: Blender need not read the ZIP again

    def finish(self):
        """However it ended: what is kept of it, and the work folder away"""
        bundle, job, result = self.bundle, self.job, self.result
        if self.lock:
            self.lock.close()
        result['seconds'] = round((datetime.datetime.now() - self.began).total_seconds(), 1)
        if not self.temp:
            return
        if result['outcome'] == UNFINISHED and _still_good(job):
            result['kept'] = True
        elif self.finished is None and result['outcome'] not in (PASSED, CANCELLED):
            with contextlib.suppress(OSError):
                if not (job.work_dir / 'publishing.json').exists():
                    storage.archive(bundle, job)
        _keep(job, self.temp, result, self.stamp)
        with contextlib.suppress(OSError):
            if self.finished is None:
                storage.reconcile(bundle, job)
            storage.prune(job)
        remove_folder(self.temp)


NOT_RUN = (
    '这次检查没有做完，但这个镜头之前已经通过，结果仍然有效。',
    'This check did not finish. The shot had passed before, and that still counts.',
)


def _still_good(job):
    """The last check passed, of this very work: a repeat of it that could not run takes nothing away"""
    last = job.state.get('last') or {}
    return last.get('outcome') == PASSED and last.get('stamp') == job.stamp()


def _keep(job, temp, result, stamp):
    """The result and the logs stay with the job, the rest of the work folder goes. A full disk must not hide the result itself"""
    with contextlib.suppress(OSError):
        keep = job.work_dir / 'checks' / temp.name
        for log in temp.rglob('*.log'):
            if log.stat().st_size and 'native-temp' not in log.parts:
                target = keep / 'logs' / '-'.join(log.relative_to(temp).parts[-2:])
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(log, target)
        if not (job.work_dir / 'publishing.json').exists():
            write_json(keep / 'result.json', result)
    with contextlib.suppress(OSError, Stop), jobs.STATE_LOCK:  # Stop: a damaged state.json is not written over
        gone = ('running',) if result['outcome'] == CANCELLED else ('running', 'failed')
        state = {k: v for k, v in job.read_state().items() if k not in gone}
        if result.get('kept'):
            state['failed'] = {
                'check': temp.name,
                'at': result['started'],
                'zh': result.get('zh') or NOT_RUN[0],
                'en': result.get('en') or NOT_RUN[1],
            }
        elif result['outcome'] not in (CANCELLED, PASSED) and not (job.work_dir / 'publishing.json').exists():
            state['last'] = {
                'check': temp.name,
                'outcome': result['outcome'],
                'score': result['score'],
                'stamp': stamp,
                'zip': result.get('zip'),
                'zip_sha256': result.get('zip_sha256'),
                'zip_bytes': result.get('zip_bytes'),
            }
        job.write_state(state)


def history(job, limit=8):
    """The scores of this shot's checks that gave one, oldest first (the last few): 'Check 3: 4.5 (+0.5)'. A check that was cut off, or
    did not finish, has none"""
    found = []
    for file in (job.work_dir / 'checks').glob('*/result.json'):
        result = read_json(file, {})
        score = result.get('score')
        if (
            result.get('outcome') in (PASSED, PROBLEMS)
            and isinstance(score, (int, float))
            and not isinstance(score, bool)
        ):
            found.append((str(result.get('started', '')), float(score)))
    return [score for _, score in sorted(found)][-limit:]


def recover(bundle):
    """After a crash or a power cut: clear what unfinished checks left. Returns the packages whose check was cut off"""
    cut = []
    for temp in sorted(p for folder in {bundle.temp, bundle.scratch} for p in folder.glob('[0-9]*')):
        try:
            (temp / 'running').unlink(missing_ok=True)
        except PermissionError:
            continue  # Windows holds the file of a check that is still running
        remove_folder(temp)
    for part in bundle.finished.glob('*.part'):
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
    with contextlib.suppress(OSError):
        space.clean(bundle)
    for file in bundle.jobs.glob('*/work/state.json'):
        if storage.recover_shot(bundle, Job(file.parent.parent)):
            cut.append(file.parent.parent.name)
    return cut
