"""flow.py's part for files: opening a Blender, Maya or FBX file, exporting the open shot, giving it its original video, and asking the
Studio window to submit a workspace's task. The slow part runs beside the window (conversion.py), never on Blender's own data."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import time

import bpy

from .. import checks, exporting, files, jobs, model
from ..packcheck import Stop
from .. import flow

SUBMIT = 'submit-request.json'  # in work/: "Finish and submit" was pressed here; the Studio window sends it and takes it away
SUBMITTED = 'submit-result.json'  # in work/: how far the Studio window is with it: {'state', 'zh', 'en', 'at'}
TASK = 'workspace.json'  # in work/: this shot is a task of a workspace (written by the Studio window)
ACCEPTED = 'accepted.json'  # in work/: the owner accepted the shot (written by the Studio window)


def open_path(path, video=None, without=False, choice=''):
    """Take the file into jobs/ and open it. No original found: the panel asks for one (model.asks_video, with a guess). The same file
    opened before from another place: it asks whether to go on with that shot (model.asks_same, see open_same)"""
    m = model.now
    if not flow.can_change():
        return
    if not choice and str(path) == m.asks_video:  # the answer about the video: what was chosen before it still holds
        choice = m.same_file[3] if m.same_file else ''
    m.trouble, m.asks_video, m.video_guess, m.video_bad, m.asks_same, m.help = None, '', '', '', '', False
    m.same_file = str(path), video, without, choice

    def todo(tell, cancelled):
        tell('files')
        out = files.open_file(flow.bundle, path, video, without, choice, cancelled)
        return out, None if out.get('need_video') or out.get('same') else jobs.load_all(flow.bundle.jobs)

    def then(result):
        out, found = result
        if out.get('need_video'):
            m.asks_video, m.video_guess, m.video_bad = str(path), out.get('guess') or '', out.get('bad') or ''
            return
        if out.get('same'):
            m.asks_same = out['same']
            return
        flow._list(found)
        name = out.get('package')
        if name:  # opened as soon as this task has ended; the list was read just now
            flow.go(flow.Going(name, flow.LISTED))
        elif not out.get('added'):
            raise _nothing_new(out, Path(path).name)

    flow._begin('take', todo, then)


def _nothing_new(out, name):
    """Why a ZIP brought no shot to the list: another version of one that is here, the same shots, or none at all"""
    versions = ', '.join(out.get('versions') or ())
    if versions:
        return Stop(
            f'{versions} 来了另一个版本。你的工作没有改动。请在 Studio 窗口里选择是否使用新版本。',
            f'Another version of {versions} came. Your work was not changed. Choose in the Studio window whether to use the new one.',
            name,
        )
    if out.get('there'):
        return Stop('这个 ZIP 里的镜头已经在列表里了。', 'The shots in that ZIP are in the list already.', name)
    return Stop('这个 ZIP 里没有镜头。', 'There is no shot in that ZIP.', name)


def open_same(again):
    """The answer to model.asks_same. again: go on with the shot made before, else make a new one"""
    if model.now.same_file:
        path, video, without, _ = model.now.same_file
        open_path(path, video, without, 'continue' if again else 'new')


def add_video(path):
    """The original of the open shot, its first one or another in place of it; then the shot is opened again, fitted to it"""
    j = flow.job
    if j is None or not flow.can_change():
        return

    def with_video():
        (files.set_video if j.video is None else files.replace_video)(flow.bundle, j, path)
        return jobs.Job(j.folder)

    flow._open(with_video)


def export(path):
    """The open shot's work as .blend, .fbx or, with Maya on this PC, .ma or .mb"""
    j, m = flow.job, model.now
    if j is None or not flow.can_change() or not flow.save():
        return
    m.trouble, m.exported = None, ''

    def then(target):
        m.exported = str(target)

    flow._begin('export', lambda tell, cancelled: exporting.export(flow.bundle, j, path, cancelled), then)


def is_task(j):
    """The shot is a task of a workspace, so it is submitted there"""
    return bool(j) and (j.work_dir / TASK).is_file()


def of_app(j):
    """The desktop app put this shot here for a task of the website, so it is uploaded there"""
    return bool(j) and (j.work_dir / 'site.json').is_file()


def submit():
    """Finish and submit: only when the final check passed (or the task has no original video to check against)"""
    j, m = flow.job, model.now
    if not is_task(j) or not flow.can_change() or not flow.save():
        return
    if j.video is not None and (flow.changed() or (m.result or {}).get('outcome') != checks.PASSED):
        return flow.say(Stop('请先通过最终检查，再提交。', 'Pass the final check first, then submit.'))
    try:
        (j.work_dir / SUBMITTED).unlink(missing_ok=True)  # what the window said of the time before
        jobs.write_json(j.work_dir / SUBMIT, {'package': j.package})
    except OSError as exc:
        flow.say(Stop('没有提交成功。请再试一次。', 'It was not submitted. Try again.', str(exc)))
    _said[0] = None
    flow.redraw()


_said = [None, None]  # (shot folder, second), the answer: the panels ask on every redraw
_told = [None, None]  # the same for the task's own words


def submit_state():
    """How far the submitting is, as the Studio window wrote it: {'state': 'sending', 'waiting', 'sent' or 'failed', 'zh', 'en'};
    'asked' while it has not answered yet; 'changed' when it was sent but the work is another now, and the owner has not accepted what
    was sent; None when nothing was submitted from here"""
    j = flow.job
    if j is None:
        return None
    key = str(j.folder), int(time.monotonic())
    if _said[0] != key:
        result = jobs.read_json(j.work_dir / SUBMITTED, None)
        if isinstance(result, dict) and result.get('state') in ('sending', 'waiting', 'sent', 'failed'):
            answer = {'state': result['state'], 'zh': str(result.get('zh') or ''), 'en': str(result.get('en') or '')}
        elif (j.work_dir / SUBMIT).is_file():
            answer = {'state': 'asked', 'zh': '', 'en': ''}
        else:
            answer = None
        # (the Studio window takes work/workspace.json away as soon as the work arrived, so a sent shot is mostly no task any more)
        if answer and answer['state'] == 'sent' and not (j.work_dir / ACCEPTED).is_file() and _changed_since_taken(j):
            answer = {'state': 'changed', 'zh': '', 'en': ''}
        _said[:] = key, answer
    return _said[1]


_shown = [None]


def submit_moved():
    """What the panel says of submitting is another than when this was asked last: the Studio window writes it, and nothing in Blender
    redraws for that"""
    j = flow.job
    now = (str(j.folder), (submit_state() or {}).get('state'), is_task(j)) if j else None
    before, _shown[0] = _shown[0], now
    return now != before


def _changed_since_taken(j):
    """The work is not what was taken to be sent: saved since, or changed and not saved yet. A shot sent before this was kept says no"""
    record = jobs.read_json(j.work_dir / jobs.TAKEN, None)
    taken = record.get('work') if isinstance(record, dict) else None
    return bool(taken) and (bpy.data.is_dirty or model.now.unsaved or jobs.work_mark(j) != taken)


def task_words():
    """What the owner said of the open task, as the Studio window wrote it: {'instructions', 'due' ('2026-12-31' or ''), 'urgent'};
    None when it says nothing (a window older than these words too)"""
    j = flow.job
    if j is None:
        return None
    key = str(j.folder), int(time.monotonic())
    if _told[0] != key:
        _told[:] = key, _task_words(jobs.read_json(j.work_dir / TASK, None))
    return _told[1]


def _task_words(value):
    if not isinstance(value, dict):
        return None
    words, due = value.get('instructions'), value.get('due')
    try:
        due = due if date.fromisoformat(due).isoformat() == due else ''
    except (TypeError, ValueError):
        due = ''
    said = {
        'instructions': words.strip() if isinstance(words, str) else '',
        'due': due,
        'urgent': value.get('urgent') is True,
    }
    return said if any(said.values()) else None
