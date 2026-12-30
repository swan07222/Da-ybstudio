"""Every page of the side strip drawn without a window, with models that are empty, half filled or broken (review 230, 18).
A page that raises would leave the strip blank for the tasker. Run in Blender, from the repository root:

    dist/<version>/Ybtianke-Offline-Studio/app/blender/blender.exe --background --factory-startup --python tests/ui_pages_in_blender.py

It draws into a stand-in layout, so nothing is shown and nothing is saved. Exit code 1 when a page failed, or when the line of what to do
now names a button that is not on the screen. STUDIO_ADDON: another add-on folder to draw (tests/run.py names the built one)."""

import os
from pathlib import Path
import re
import sys
import traceback
from types import SimpleNamespace

STUDIO = Path(__file__).resolve().parents[1]
for folder in (Path(os.environ.get('STUDIO_ADDON') or STUDIO / 'addon'), STUDIO / 'shared'):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import bpy  # noqa: E402

import model3d_studio  # noqa: E402
from model3d_studio import flow, model, ui, work  # noqa: E402
from model3d_studio.ui import ui_work  # noqa: E402


class Layout:
    """Takes every call of a UILayout and gives a layout back; properties can be set on what it gives. words: what the buttons of the
    whole drawing say"""

    def __init__(self, top=None):
        self.top = top or self
        if top is None:
            self.calls, self.words = 0, []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.top.calls += 1
            if name in ('operator', 'menu') or name == 'prop' and kwargs.get('toggle'):
                self.top.words.append(kwargs.get('text') or '')
            return Layout(self.top)

        return call


class Job:
    """An open shot, as far as a page asks"""

    package, title, problem, marks, notes = 'shot_1', 'Shot 1', None, [], ''

    def __init__(self, video='original.mp4', task=False, app=False):
        self.folder = Path(bpy.app.tempdir) / 'shot_1'
        self.work_dir = self.folder / 'work'
        self.blend = self.work_dir / 'shot_1.blend'
        self.video, self.task, self.app = video, task, app
        self.state, self.facts = {}, {}


def card(**values):
    base = dict(
        id='floating',
        level='fail',
        group='you',
        who='',
        part='',
        object='',
        frame=1,
        frames=[1, 2],
        fix='',
        title=['标题', 'Title'],
        text=['文字', 'Text'],
        why=['为什么', 'Why'],
        do=[],
        message='m',
        score_part='',
    )
    base.update(values)
    return SimpleNamespace(**base)


def models():
    """(name, how to make the model) for each case"""

    def empty(m):
        pass

    def no_shots(m):
        m.step, m.shots = 1, []

    def unfit(m):
        m.unfit = [{'text': ['不行', 'Not fit'], 'do': ['做', 'Do'], 'details': 'why'}]

    def trouble(m):
        m.trouble = {'text': ['出错', 'Wrong'], 'details': 'Traceback ...'}
        m.open = 'error_details'

    def helping(m):
        m.help = True

    def restart(m):
        m.restart = '2.0.0'

    def progress(m):
        m.progress = {'id': 'x', 'kind': 'look', 'stage': 'look', 'n': 1, 'of': 1, 'done': 3, 'total': 9, 'seconds': 75}

    def render(m):
        m.progress = {
            'id': 'x',
            'kind': 'check',
            'stage': 'render',
            'n': 3,
            'of': 5,
            'done': 30,
            'total': 90,
            'seconds': 200,
            'eta': 400,
        }

    def prepare(m):
        m.step, m.reached = 2, 2

    def work(m):
        m.step, m.reached = 3, 3

    def quick_only(m):
        m.step, m.reached, m.issues = 3, 4, True
        m.quick, m.report, m.result = {'before': None, 'after': None, 'saved': '10:00'}, None, None
        m.cards, m.card = [card()], 0

    def stale_card(m):
        quick_only(m)
        m.card = 5  # the list became shorter than the card that was open

    def broken_report(m):
        m.step, m.reached, m.issues = 4, 4, True
        m.result, m.report = {'outcome': 'failed'}, None
        m.cards, m.card, m.open = [card(score_part='geometry')], 0, 'details'

    def later_failed(m):
        m.step, m.reached = 4, 4
        m.result, m.report = {'outcome': 'passed', 'score': 5}, {}
        m.failed = {'at': '2026-12-23T10:00:00', 'zh': '磁盘满了', 'en': 'The disk is full'}

    def unfinished(m):
        m.step, m.reached = 4, 4
        m.result, m.report = {'outcome': 'unfinished', 'details': 'left out'}, {}

    def compare(m):
        m.step, m.compare = 3, {'frames': [1, 5, 9], 'signs': {}, 'i': 1, 'check': True}

    def asks_video(m):  # from the File menu while a shot is open
        work(m)
        m.asks_video, m.video_guess = 'C:/a/walk.blend', 'C:/a/walk-original.mp4'

    def bad_video(m):  # the video of the file's own name cannot be opened
        work(m)
        m.asks_video, m.video_bad = 'C:/a/walk.blend', 'C:/a/walk.mp4'

    def asks_same(m):
        work(m)
        m.asks_same = 'shot_1'

    def save_failed(m):
        work(m)
        m.trouble = {'text': ['没有保存', 'Not saved'], 'details': '', 'retry': 'save'}

    def several_fixed(m):  # a change shown for two people, one of whom needed nothing
        work(m)
        people = {'A': {1, 2}, 'B': set()}
        facts = {'frames': [1, 2], 'cm': 20.0, 'per_actor': people, 'left_out': {'B': 'only_jumps'}, 'notes': []}
        m.preview = SimpleNamespace(key='batch_feet', card=None, shown='after', size=0, facts=facts)

    def gone_page(m):
        work(m)
        m.page = 'no_such_page'

    def shots(m):
        m.shots = [
            model.Shot(f's{i}', 'broken' if i == 3 else 'problems', i == 4, ['改脚', 'Fix the feet'], 0, None)
            for i in range(12)
        ]
        m.shots[3].problem = ['文件坏了', 'The file is damaged']

    return [(name, fn) for name, fn in locals().items() if callable(fn) and name != 'card']


def open_shots():
    """(name, the job, how to make the model, the work changed since it was checked) for a shot that is open"""

    def fixing(m):
        m.step, m.reached = 3, 3

    def found(m):
        m.step, m.reached, m.issues = 3, 3, True
        m.quick, m.cards = {'saved': '10:00'}, [card(fix='feet_on_floor')]

    def clean(m):
        found(m)
        m.cards = []

    def finish(m):
        m.step, m.reached = 4, 4

    def finish_after_quick(m):
        clean(m)
        m.step, m.reached, m.issues = 4, 4, False

    def problems(m):
        finish(m)
        m.result, m.report, m.cards = {'outcome': 'problems', 'score': 3}, {}, [card()]

    def passed(m):
        finish(m)
        m.result, m.report = {'outcome': 'passed', 'score': 5, 'zip': 'shot_1.zip', 'zip_bytes': 5e6}, {}

    cases = (fixing, found, clean, finish, finish_after_quick, problems, passed)
    for make in cases:
        for changed in (False, True):
            yield make.__name__, Job(), make, changed
    for make in (fixing, found, clean, finish):
        for changed in (False, True):
            yield make.__name__ + ' without a video', Job(video=None), make, changed
    yield 'a task passed', Job(task=True), passed, False
    yield 'a task of the desktop app passed', Job(app=True), passed, False
    yield 'a task without a video', Job(video=None, task=True), finish, False


SENDING = [
    None,
    *({'state': s, 'zh': '', 'en': ''} for s in ('asked', 'sending', 'waiting', 'sent', 'changed', 'failed')),
]


def named(text):
    """The buttons a line of what to do now names: the words in quotes"""
    return re.findall('“([^”]+)”', text)


def pages():
    """The work pages too"""
    return list(ui_work.PAGES)


def open_ones(context):
    """The pages of an open shot: they draw, and the button named at the top of the strip is one of them"""
    failed = []
    kept = {name: getattr(flow, name) for name in ('job', 'changed', 'is_task', 'of_app', 'submit_state', 'task_words')}
    poses, work.poses_to_compare = work.poses_to_compare, lambda: 12
    flow.is_task = lambda j: bool(j) and j.task
    flow.of_app = lambda j: bool(j) and j.app
    said = {
        'instructions': 'Keep the left hand on the table.\nThe head stays still.',
        'due': '2026-01-05',
        'urgent': True,
    }
    flow.task_words = lambda: said if flow.is_task(flow.job) else None
    try:
        for name, job, make, changed in open_shots():
            for sending in SENDING if job.task else SENDING[:1]:
                for lang in ('zh', 'en'):
                    model.now, flow.job = model.Model(), job
                    flow.changed, flow.submit_state = lambda: changed, lambda: sending
                    ui.texts.choose(lang)
                    make(model.now)
                    panel, case = SimpleNamespace(layout=Layout()), f'{name}, changed {changed}, {sending} ({lang})'
                    try:
                        ui.M3DS_PT_side.draw(panel, context)
                        now = ui.now_text()
                    except Exception:  # noqa: BLE001
                        failed.append((case, traceback.format_exc()))
                        continue
                    missing = [b for b in named(now) if b not in panel.layout.words and b != ui.t('file')]
                    if job.app and '桌面应用' not in now and 'desktop app' not in now:
                        failed.append((case, f'does not say where it goes next: {now}'))
                    if missing or not now:
                        failed.append(
                            (case, f'now: {now}\nnot on the screen: {missing}\nbuttons: {panel.layout.words}')
                        )
    finally:
        work.poses_to_compare = poses
        for name, value in kept.items():
            setattr(flow, name, value)
    return failed


def main():
    model3d_studio.register()
    failed = []
    context = SimpleNamespace(
        window_manager=bpy.context.window_manager,
        scene=bpy.context.scene,
        region=SimpleNamespace(width=420, alignment='NONE'),
        screen=SimpleNamespace(is_animation_playing=False),
        area=None,
        preferences=bpy.context.preferences,
    )
    panel = SimpleNamespace(layout=Layout())
    try:
        for name, make in models():
            for lang in ('zh', 'en'):
                model.now = model.Model()
                ui.texts.choose(lang)
                make(model.now)
                try:
                    ui.M3DS_PT_side.draw(panel, context)
                except Exception:  # noqa: BLE001 - all the pages are tried, then each failure is listed
                    failed.append((f'{name} ({lang})', traceback.format_exc()))
        for page in pages():
            model.now = model.Model()
            m = model.now
            m.step, m.reached, m.page = 3, 3, page
            try:
                ui.M3DS_PT_side.draw(panel, context)
            except Exception:  # noqa: BLE001
                failed.append((f'work page {page}', traceback.format_exc()))
        failed += open_ones(context)
    finally:
        model.now = model.Model()
        model3d_studio.unregister()
    for name, text in failed:
        print(f'FAILED {name}\n{text}')
    print(
        f'{len(models()) * 2 + len(pages())} drawings ({panel.layout.calls} calls of the layout), {len(failed)} failed'
    )
    return not failed


if __name__ == '__main__':
    ok = main()
    sys.stdout.flush()
    if not ok:
        sys.exit(1)
