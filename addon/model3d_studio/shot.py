"""One shot's folder: what its job.json says, how far the work is (work/state.json), and its working copy.

A job folder comes from a USB stick: its job.json and its files are not trusted. No path in them may leave the folder.
start.blend is never written to; the work is work/<package>.blend. The other modules use these names through jobs.py.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import stat
import threading
import time

from . import fsutil, versions
from .bundle import installation
from .fsutil import sha256
from .packcheck import Stop

SCHEMA = 1
VIDEO_TYPES = ('.mp4', '.mov', '.mkv', '.avi', '.m4v')
NEW, WORKING, PROBLEMS, READY, BROKEN = 'new', 'working', 'problems', 'ready', 'broken'
# job.json: key -> (type, smallest allowed)
NUMBERS = {'frames': (int, 1), 'width': (int, 2), 'height': (int, 2), 'characters': (int, 0)}
# job.json: key -> the most letters it may have
TEXTS = {'blender': 100, 'qc_version': 100, 'min_tool_version': 100, 'notes': 20000, 'title': 20000}
SHA_RE = re.compile(r'[0-9a-f]{64}')
# This tool's own versions (app/version.json: 'tool', 'qc'), set at start; a job that asks for others is refused
OWN = {}
# state.json is read, changed and written again by Blender's own thread and by the check's thread: one at a time in this process
STATE_LOCK = threading.RLock()


def _file_key(path):
    """[size, time written] of a file, or None when it cannot be read"""
    try:
        return fsutil.stamp(path)
    except (OSError, TypeError):
        return None


def write_json(path, value):
    """Whole or not at all, also when the power goes (fsutil.atomic_write: tried again while Windows holds the file)"""
    fsutil.write_json(path, value)


def read_json(path, default=None):
    """The object in a JSON file; default when there is none, or it cannot be read"""
    value, how = _read_dict(path)
    return value if how == 'ok' else default


def _read_dict(path):
    """(value, how): how is 'ok', 'missing', 'damaged' (not JSON, or not an object) or 'unreadable' (held by another program now)"""
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return None, 'missing'
    except OSError:
        return None, 'unreadable'
    except (ValueError, RecursionError):  # RecursionError: brackets nested thousands deep
        return None, 'damaged'
    return (value, 'ok') if isinstance(value, dict) else (None, 'damaged')


NAME_SURROGATE = 0x20000000  # a reparse point that names another place: symbolic links and junctions (mount points)


def is_link(path):
    """A symbolic link or a Windows junction: both can lead out of the folder. Other reparse points are ordinary files to us:
    OneDrive's placeholders (files on demand, in redirected Documents folders), deduplicated and compressed files"""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(info.st_mode):
        return True
    if not getattr(info, 'st_file_attributes', 0) & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
        return False
    tag = getattr(info, 'st_reparse_tag', None)
    return True if tag is None else bool(tag & NAME_SURROGATE)


def inside(folder, path):
    """path, when it is a real file or folder under folder reached through no link; else None"""
    folder, path = Path(folder), Path(path)
    at = path
    while at != folder:
        if at == at.parent or is_link(at):
            return None
        at = at.parent
    return path if path.exists() else None


# ---------- job.json ----------


def know_versions(bundle):
    """Read this tool's versions once; without them no job is refused for its versions"""
    try:
        OWN['installation'] = installation(bundle)
        OWN.update({k: str(v) for k, v in bundle.version.items() if k in ('tool', 'qc')})
    except (OSError, ValueError):
        pass


def too_old(facts):
    """A Stop when the site wants a newer tool or another QC version than this one has, else None"""
    need, have = facts.get('min_tool_version'), OWN.get('tool')
    if need and have and fsutil.version_key(need) > fsutil.version_key(have):
        return Stop(
            f'这个镜头需要 Ybtianke Studio {need} 或更新版本，这个工具是 {have}。请在离线作业页下载新版。',
            f'This shot needs Ybtianke Studio {need} or newer; this one is {have}. Download the new one from the offline page.',
        )
    need, have = facts.get('qc_version'), OWN.get('qc')
    if need and have and fsutil.version_key(need) != fsutil.version_key(have):
        return Stop(
            f'网站用 QC {need} 检查，这个工具里是 QC {have}，结果会不一样。请在离线作业页下载相配的工具。',
            f'The site checks with QC {need}; this tool has QC {have}, so the results would differ. Download the matching tool from the offline page.',
        )
    return None


def check_facts(facts, package):
    """Why job.json cannot be used: [] when it can"""
    bad = []
    if facts.get('schema') != SCHEMA:
        bad.append(f'schema: {facts.get("schema")!r}')
    if facts.get('package') != package:
        bad.append(f'package: {facts.get("package")!r} (folder: {package})')
    for key in ('fix', 'no_video'):
        if not isinstance(facts.get(key, False), bool):
            bad.append(key)
    for key, (kind, least) in NUMBERS.items():
        if key in facts and (type(facts[key]) is not kind or facts[key] < least):
            bad.append(key)
    if 'fps' in facts and not (
        isinstance(facts['fps'], str) and re.fullmatch(r'[1-9]\d{0,5}(/[1-9]\d{0,5})?', facts['fps'])
    ):
        bad.append('fps')
    for key, most in TEXTS.items():
        if key in facts and not (isinstance(facts[key], str) and len(facts[key]) <= most):
            bad.append(key)
    hashes = facts.get('sha256', {})
    if (
        not isinstance(hashes, dict)
        or set(hashes) - {'start', 'video'}
        or any(not isinstance(v, str) or not SHA_RE.fullmatch(v) for v in hashes.values())
    ):
        bad.append('sha256')
    return bad


class Job:
    """One shot's folder"""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.package = self.folder.name
        self.work_dir = self.folder / 'work'
        self.blend = self.work_dir / f'{self.package}.blend'
        self.state_file = self.work_dir / 'state.json'
        self.problem = None
        self.recovered = ''  # the earlier save open_copy() brought back because the work file was gone
        self.facts = {}
        self._state = {}  # as it was read last
        try:
            self._look()
        except Exception as exc:  # noqa: BLE001 - its files come from a stick: whatever is wrong with one shot must not hide the others
            self.problem = Stop(
                '这个镜头的文件不能读取。请向分发人员重新要一份。',
                'The files of this shot cannot be read. Ask your coordinator for a new copy.',
                fsutil.described(exc)[:500],
            )

    def _look(self):
        """Read job.json and see whether all parts are there; what is wrong goes into problem"""
        damaged = self._mend_state()
        file = self.folder / 'job.json'
        if file.exists():
            facts = read_json(file) if inside(self.folder, file) else None
            bad = ['JSON'] if facts is None else check_facts(facts, self.package)
            if bad:
                self.problem = Stop(
                    '任务说明 job.json 有误，请向分发人员重新要一份。',
                    'job.json is damaged. Ask your coordinator for a new copy.',
                    ', '.join(bad),
                )
            else:
                self.facts = facts
                self.problem = too_old(facts)
        if not self.problem and damaged:
            self.problem = Stop(
                '这个镜头的进度文件 work/state.json 损坏了，也没有可用的备份。工作文件没有动。请在“帮助”里生成求助文件发给分发人员。',
                'This shot\'s progress file work/state.json is damaged and has no usable backup. Your work file was not touched. '
                'Make a help file under Help and send it to your coordinator.',
                str(self.state_file),
            )
        if not self.problem and self.video is None and not self.facts.get('no_video'):
            self.problem = Stop(
                '缺少原片（target 文件夹）。请向分发人员重新要一份。',
                'The original video (target folder) is missing. Ask your coordinator for a new copy.',
            )
        elif not self.problem and self.start is None:
            self.problem = Stop(
                '缺少起始工程 start.blend。请向分发人员重新要一份。',
                'The starter file start.blend is missing. Ask your coordinator for a new copy.',
            )

    @property
    def title(self):
        """What a person calls it: the name of the file it was opened from, else the shot's name"""
        return self.facts.get('title') or self.package

    @property
    def fix(self):
        return bool(self.facts.get('fix')) or (self.folder / 'review').is_dir()

    @property
    def returned(self):
        """Sent back, and not accepted since (work/accepted.json, written by the Studio window for a task of a workspace). Only for what is
        shown: the work itself stays the repair of a shot that was sent back (fix)"""
        try:
            done = (self.work_dir / 'accepted.json').stat().st_mtime
            return self.fix and any(p.stat().st_mtime > done for p in (self.folder / 'review').glob('*.txt'))
        except OSError:
            return self.fix

    def _one(self, folder, types, first):
        if not inside(self.folder, folder) or not folder.is_dir():
            return None
        files = [p for p in sorted(folder.iterdir()) if p.suffix.lower() in types and p.is_file() and not is_link(p)]
        return next((p for p in files if p.stem == first), files[0] if len(files) == 1 else None)

    @property
    def video(self):
        return self._one(self.folder / 'target', VIDEO_TYPES, 'original')

    @property
    def start(self):
        """The file to begin from: start.blend, or the sent-back work in today's batches"""
        return inside(self.folder, self.folder / 'start.blend') or self._one(
            self.folder / 'model_3d', ('.blend',), self.package
        )

    @property
    def notes(self):
        texts = [self.facts.get('notes', '')]
        if inside(self.folder, self.folder / 'review'):
            for p in sorted((self.folder / 'review').glob('*.txt')):
                with contextlib.suppress(OSError):  # one note another program holds must not hide the shots
                    if not is_link(p) and p.stat().st_size < 100000:
                        texts.append(p.read_text('utf-8-sig', 'replace'))
        return '\n'.join(t.strip() for t in texts if t.strip())

    @property
    def marks(self):
        folder = self.folder / 'review'
        return (
            [
                p
                for p in sorted(folder.glob('mark-*'))
                if p.suffix.lower() in ('.jpg', '.jpeg', '.png') and not is_link(p)
            ]
            if inside(self.folder, folder)
            else []
        )

    # ---------- How far it is ----------
    # state.json is the shot's progress; state.json.bak is the version before the last write. A damaged state.json is never taken for
    # an empty one (that would forget the people, the links and the last check): the backup takes its place, the damaged file is kept
    # beside it, and without a backup the shot stops with a message and nothing more is written.
    @property
    def backup_file(self):
        return self.state_file.with_name(self.state_file.name + '.bak')

    def damaged_state(self):
        return _read_dict(self.state_file)[1] == 'damaged'

    def _mend_state(self):
        """A damaged state.json is put aside (state.json.bad-<time>) and the backup takes its place, when there is a good one. True when it is
        damaged still"""
        if not self.damaged_state():
            return False
        backup, how = _read_dict(self.backup_file)
        if how != 'ok':
            return True
        with STATE_LOCK, contextlib.suppress(OSError):
            # copied, not moved: on a full disk the damaged file stays, so the shot is never taken for a new one
            shutil.copyfile(
                self.state_file, self.state_file.with_name(f"state.json.bad-{datetime.datetime.now():%Y%m%d-%H%M%S}")
            )
            write_json(self.state_file, backup)
        return self.damaged_state()

    @property
    def state(self):
        """The progress, for looking at. While another program holds the file: as it was read last"""
        value, how = _read_dict(self.state_file)
        if how == 'unreadable':
            return dict(self._state)
        if how != 'ok':
            value = _read_dict(self.backup_file)[0] or {}
        self._state = value
        return dict(value)

    def _settled(self):
        """(value, how) of state.json, waiting while another program holds it. OSError when it goes on: what is in it is not known,
        and a change made to nothing would throw the rest away"""
        for wait in (*fsutil.RETRY, None):
            value, how = _read_dict(self.state_file)
            if how != 'unreadable':
                return value, how
            if wait is not None:
                time.sleep(wait)
        raise OSError(f'{self.state_file} is held by another program')

    def read_state(self):
        """The progress, to change it and write it again"""
        value, how = self._settled()
        return value if how == 'ok' else _read_dict(self.backup_file)[0] or {}

    def write_state(self, value):
        """state.json whole, the version before kept as state.json.bak. Raises Stop instead of writing over a damaged state.json"""
        with STATE_LOCK:
            old, how = self._settled()
            if how == 'damaged' and self._mend_state():
                raise Stop(
                    '这个镜头的进度文件 work/state.json 损坏了，没有写入。请在“帮助”里生成求助文件发给分发人员。',
                    'This shot\'s progress file work/state.json is damaged, so nothing was written. Make a help file under Help and send it to your coordinator.',
                    str(self.state_file),
                )
            if how == 'ok' and old != value:
                with contextlib.suppress(OSError):
                    write_json(self.backup_file, old)
            write_json(self.state_file, value)
            self._state = dict(value)

    def save_state(self, **changes):
        with STATE_LOCK:
            self.write_state({**self.read_state(), **changes})

    def stamp(self):
        return self._stamp(self.state)

    def _stamp(self, state):
        """All inputs to a result. Older scene-only stamps need a fresh check."""

        def file_stamp(path):
            key = _file_key(path)
            return key and [path.name, *key]

        return {
            'scene': file_stamp(self.blend),
            'video': file_stamp(self.video),
            'links': state.get('links') or {},
            'qc': OWN.get('qc'),
            'repair': self.fix,
            'installation': OWN.get('installation'),
        }

    @property
    def status(self):
        return self.status_in()

    def status_in(self, state=None):
        """status, going by a state that was read already"""
        if self.problem:
            return BROKEN
        if not self.blend.is_file():
            return NEW
        state = self.state if state is None else state
        if state.get('running') or (self.work_dir / 'publishing.json').exists():
            return WORKING
        last = state.get('last') or {}
        if isinstance(last, dict) and last.get('stamp') == self._stamp(state):
            if last.get('outcome') == 'passed':
                return READY
            if last.get('outcome') == 'problems':
                return PROBLEMS
        return WORKING

    def _verify(self, key, path):
        want = (self.facts.get('sha256') or {}).get(key)
        if want:
            # the video: read once per file (size and time written), as video_digest() keeps it; the start file is small
            got = self.video_digest() if key == 'video' and path == self.video else sha256(path)
            if got != want:
                raise Stop(
                    f'{path.name} 损坏或被改过。请向分发人员重新要一份。',
                    f'{path.name} is damaged or was changed. Ask your coordinator for a new copy.',
                )

    def video_digest(self):
        """The video's sha256, read once per file: state.json keeps it with the size and time the file had then, and a video written
        again has another. '' for a shot opened without one. Touches no Blender data, so any thread may ask"""
        if self.video is None:
            return ''
        seen = _file_key(self.video)
        known = self.state.get('video_digest') or {}
        if seen and known.get('key') == seen and SHA_RE.fullmatch(str(known.get('sha256', ''))):
            return known['sha256']
        return self._remember_video(sha256(self.video), seen)

    def _remember_video(self, digest, seen):
        """Keep it only when the file is still as it was before it was read, and only in a shot that is already being worked on"""
        if seen and _file_key(self.video) == seen and self.work_dir.is_dir():
            with contextlib.suppress(OSError):
                self.save_state(video_digest={'key': seen, 'sha256': digest})
        return digest

    def verify_video(self):
        """The video is the one the coordinator sent: nothing may alter it. A shot opened without one has nothing to alter"""
        if self.video is not None:
            self._verify('video', self.video)

    def open_check(self):
        """Raises Stop when the start file or the video is not the one that was sent"""
        self._verify('start', self.start)
        self.verify_video()

    def open_copy(self):
        """The working copy, made from the start file the first time. Never made again over work that exists"""
        if self.problem:
            raise self.problem
        state = self.read_state()
        if OWN.get('installation') and state.get('installation') != OWN['installation']:
            # Retain imported files and notes, but never trust another installation's preparation or approvals.
            if state:
                write_json(self.work_dir / 'imported-state.json', state)
            kept = {k: v for k, v in state.items() if k in ('links', 'notes', 'bookmarks', 'protected')}
            last = state.get('last')
            if isinstance(last, dict) and last.get('zip'):
                # its ZIP may lie in finished/ and is no result of this installation: storage.reconcile() takes it out
                kept['old_zip'] = {k: last.get(k) for k in ('zip', 'zip_sha256')}
            self.write_state({**kept, 'installation': OWN['installation']})
        if not self.blend.exists() and not self._bring_back_newest():
            self.open_check()
            self.work_dir.mkdir(exist_ok=True)
            fsutil.atomic_copy(self.start, self.blend)
        return self.blend

    def _bring_back_newest(self):
        """The work file is gone (deleted, or taken away by a virus scanner) but earlier saves are here: the newest whole one takes its
        place, never silently the starter file"""
        saves = versions.all_of(self)
        for save in saves:
            with contextlib.suppress(OSError):
                versions.bring_back(self, save)
                self.recovered = save.name
                return True
        if saves:
            raise Stop(
                '工作文件不见了，更早的保存也读不出来。请在“帮助”里生成求助文件发给分发人员，不要删除这个镜头的文件夹。',
                'The work file is gone and its earlier saves cannot be read. Make a help file under Help and send it to your coordinator; do not delete this shot\'s folder.',
                str(self.blend),
            )
        return False

    @property
    def worked_on(self):
        """When the shot was last saved, else when it came (seconds)"""
        for path in (self.blend, self.folder):
            with contextlib.suppress(OSError):
                return path.stat().st_mtime
        return 0.0
