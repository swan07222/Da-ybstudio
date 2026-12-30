"""Run inside Blender without a window by test_panels.py: -- TOOL FOLDER. The side strip and the bar drawn into a stand-in layout that keeps
what is drawn, for an open shot as the window hands it over. One CASE line of JSON per case."""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
from mathutils import Vector

from blender_side import load, tell
import model3d_studio
from model3d_studio import cards, flow, icons, look, model, notes, texts, ui, work
from model3d_studio.work import camera_numbers
from model3d_studio.ui import ui_ops

tool = Path(sys.argv[sys.argv.index('--') + 1])
ASKED = """Please change these:
1. Frames 12 to 20: the left hand goes through the table.
2. At 0:01.5 the feet slide.
3. Keep the head still."""


class Drawn:
    """A UILayout that keeps what is drawn: {'text'} of a label, with 'do' and 'main' for a button, 'prop' for a property"""

    def __init__(self, top=None):
        self.top = top or self
        if top is None:
            self.items = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: Drawn(self.top)

    def grid_flow(self, columns=0, **kwargs):
        self.top.items.append({'text': '', 'columns': columns})
        return Drawn(self.top)

    def label(self, text='', icon='NONE', icon_value=0, translate=True):
        self.top.items.append({'text': text, 'sign': icon_value})

    def operator(self, name, text='', icon='NONE', icon_value=0, depress=False, emboss=True, translate=True):
        pressed = SimpleNamespace()
        self.top.items.append({'text': text, 'do': [name, pressed], 'main': depress, 'icon': icon, 'sign': icon_value})
        return pressed

    def prop(self, data, name, text='', **kwargs):
        self.top.items.append({'text': text, 'prop': name})

    def said(self):
        """For JSON: what each button does, as [operator, {property: value}]"""
        return [{**i, 'do': [i['do'][0], vars(i['do'][1])]} if 'do' in i else i for i in self.items]


class Job:
    """An open shot, as far as the strip and the desk ask"""

    problem, title, video, facts, marks, status = None, 'Shot 1', 'original.mp4', {}, [], 'working'

    def __init__(self, notes='', fix=True, state=None):
        self.package = 'pcase_t001-1'
        self.folder = Path(bpy.app.tempdir) / self.package
        self.work_dir = self.folder / 'work'
        self.blend = self.work_dir / f'{self.package}.blend'
        self.state_file = self.folder / 'state.json'
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.notes, self.fix, self.state = notes, fix, state or {}

    def save_state(self, **changes):
        self.state = {**self.state, **changes}

    def stamp(self):
        return {}


def context(width=370):
    return SimpleNamespace(
        window_manager=bpy.context.window_manager,
        scene=bpy.context.scene,
        region=SimpleNamespace(width=width, alignment='NONE'),
        screen=SimpleNamespace(is_animation_playing=False),
        area=None,
        preferences=bpy.context.preferences,
    )


def draw(panel=None, width=370):
    layout = Drawn()
    (panel or ui.M3DS_PT_side).draw(SimpleNamespace(layout=layout), context(width))
    return layout.said()


def opened(notes='', step=3, found=(), quick=True, outcome=None, **state):
    """The practice shot as a shot that is open. found: the ids of the cards it has"""
    load(tool / 'app/sample/start.blend')
    m, job = model.now, Job(notes, bool(notes), state)
    flow.job, m.local = job, job.state
    m.shots = [model.Shot(job.package, 'working', job.fix, [notes, notes], 0, None, job, job.title)]
    m.people[0].name = 'Man'
    m.step, m.reached = step, 4
    raw = {'findings': [{'id': i, 'level': level, 'msg': '人物_A: ' + i} for i, level in found]}
    m.cards = cards.cards(raw, m.names())
    if quick:
        m.quick, m.issues = {'saved': '10:42'}, step == 3
    elif outcome:
        m.result, m.report = {'outcome': outcome, 'score': 5}, raw
    return m, job


def requests():
    m, job = opened(ASKED)
    keys = [r['key'] for r in notes.of_shot(job)]
    tell('asked', side=draw(), now=ui.now_text(), title=ui.ui_files.notes_title(m))
    m.step, m.issues = 4, False
    tell('asked_bar', bar=draw(ui.M3DS_PT_bar, 1366), narrow=draw(ui.M3DS_PT_bar, 900), tip=ui_ops.step_tip(3))
    tell('asked_finish', side=draw(), now=ui.now_text())
    m.step = 3
    tell('asked_fix', side=draw(), now=ui.now_text())
    bpy.context.window_manager.m3ds_fold_notes = True
    tell('asked_fold', side=draw())
    bpy.context.window_manager.m3ds_fold_notes = False

    # the tick: done, open again, and "ask" of an older Studio
    m.issues, states = True, []
    for old in (None, 1, 2):
        job.state = m.local = {'notes': {keys[0]: {'status': old} if old else {}}}
        bpy.ops.m3ds.desk(action='note_status', arg=keys[0])
        states.append(job.state['notes'][keys[0]]['status'])
    tell('tick', states=states, left=ui.left(m), side=draw())
    job.state = m.local = {'notes': {k: {'status': 1} for k in keys}}
    tell('all_ticked', left=ui.left(m), side=draw(), now=ui.now_text())

    # other frames for a request: the row opens on the frames it has, or on this one
    job.state = m.local = {}
    wm, ranges = bpy.context.window_manager, []
    bpy.context.scene.frame_set(7)
    for key in keys:
        bpy.ops.m3ds.desk(action='link_note', arg=key)
        ranges.append([wm.m3ds_from, wm.m3ds_to])
    opened_row = draw()
    wm.m3ds_from, wm.m3ds_to = 5, 9
    bpy.ops.m3ds.desk(action='link_frames', arg=keys[2])
    tell('link', ranges=ranges, open=opened_row, kept=job.state['notes'][keys[2]], closed=m.linking, side=draw())
    bpy.ops.m3ds.desk(action='review_range', arg='12,20')
    tell('go', frame=bpy.context.scene.frame_current, range=[wm.m3ds_from, wm.m3ds_to])


def both():
    """A problem and requests: they are counted together"""
    m, job = opened(ASKED, found=[('floating', 'fail')])
    tell('both', side=draw(), now=ui.now_text(), left=ui.left(m))
    m.step, m.issues = 3, False
    tell('both_fix', side=draw(), now=ui.now_text())


def problems():
    """Two problems, a suggestion and the card that asks to compare with the video"""
    found = [('floating', 'fail'), ('contact', 'fail'), ('limb_snap', 'warn'), (ui.ui_check.TO_COMPARE, 'warn')]
    m, job = opened(found=found)
    m.cards[0].frames, m.cards[0].frame = [3, 4, 5], 4
    order = [(c.id, c.level) for c in m.cards]
    shown = []
    for m.card in range(len(m.cards)):
        shown.append(draw())
    m.card = 0
    bpy.context.window_manager.m3ds_fold_frames = True
    listed = draw()
    bpy.ops.m3ds.desk(action='issue_frame', arg='5')
    bpy.context.window_manager.m3ds_fold_frames = False
    tell('problems', order=order, sides=shown, now=ui.now_text(), listed=listed, frame=bpy.context.scene.frame_current)
    m.step, m.quick, m.result, m.report = 4, None, {'outcome': 'problems', 'score': 2}, {}
    tell('problems_final', side=draw(), bar=draw(ui.M3DS_PT_bar, 1366))
    m.cards = [c for c in m.cards if c.level != 'fail']
    tell('only_advice', side=draw(), bar=draw(ui.M3DS_PT_bar, 1366))
    m.cards = []
    tell('nothing_to_fix', side=draw())


def compared():
    """Every pose the final check asks about was compared with the video"""
    m, job = opened(found=[(ui.ui_check.TO_COMPARE, 'warn')], step=4, quick=False, outcome='passed')
    asked = work.asked_frames(work.look_frames())
    before = draw()
    said = []
    for n in (len(asked) - 1, len(asked)):
        job.state['looked'] = {str(f): 'sign' for f in asked[:n]}
        ui.ui_check._seen.clear()
        said.append(draw())
    ui.show_card()
    tell('compared', n=len(asked), before=before, some=said[0], all=said[1], aside=bpy.context.window_manager.m3ds_side)


def close_look():
    """Show me goes closer with the whole person in view, and a check that ended leaves the whole picture"""
    wide, small = (
        ((1000, 600), (1000, 562)),
        ((450, 500), (450, 253)),
    )  # (the view, the whole picture in it): one view, half of two
    boxes = {
        'far away': ((0.45, 0.4, 0.55, 0.6), (0.5, 0.41), *wide),
        'standing': ((0.3, 0.1, 0.5, 0.7), (0.35, 0.1), *wide),
        'at the edge': ((0, 0, 0.2, 0.5), (0.02, 0.01), *wide),
        'side by side': ((0.3, 0.1, 0.5, 0.7), (0.35, 0.1), *small),
        'fills it': ((0, 0, 1, 1), (0.5, 0.2), *wide),
        'feet below it': ((0.3, 0, 0.6, 1), (0.4, -0.3), *wide),
    }
    seen = {k: [*v, *ui_ops.closer(*v)] for k, v in boxes.items()}
    m, job = opened(found=[('contact', 'fail')])
    m.cards[0].who, m.cards[0].frame = m.people[0].object, 4
    scene, zooms = bpy.context.scene, []
    zoom_to, ui_ops.zoom_to = ui_ops.zoom_to, lambda point, around: zooms.append(around)
    work.work_checks._show_open_card()
    checked = {'zooms': len(zooms), 'frame': scene.frame_current, 'rings': m.flash is not None}
    bpy.ops.m3ds.show()
    ui_ops.zoom_to = zoom_to
    person = [o for o in bpy.data.objects[m.cards[0].who].children_recursive if o.type == 'MESH' and not o.hide_render]
    tell('close_look', boxes=seen, checked=checked, zooms=len(zooms), corners=len(zooms[0]), meshes=len(person))
    behind = [*zooms[0], scene.camera.matrix_world @ Vector((0, 0, 1))]
    tell('close_look_box', all=[ui_ops._box(scene, points) for points in (zooms[0], [], behind)])


def silent():
    """A silent original: the checker says so of each of the three videos"""
    m, job = opened(step=4, quick=False, outcome='passed')
    names = ('original', 'whitemodel', 'comparison')
    raw = {'findings': [{'id': 'no_audio', 'level': 'warn', 'msg': f'{name} 没有音轨'} for name in names]}
    m.cards, m.show_others, m.card, m.open = cards.cards(raw), True, 0, 'details'
    tell('silent', side=draw())


def task():
    """What the owner said of a task, read from the file the Studio window writes"""
    day = lambda n: (date.today() + timedelta(days=n)).isoformat()  # noqa: E731
    long = 'Keep the left hand on the table until the man has turned round, then let it go.\nThe head stays still.'
    m, job = opened(found=[('floating', 'fail')])

    def told(case, state=None, **said):
        (job.work_dir / 'workspace.json').write_text(json.dumps({'task': 't3', **said}), 'utf-8')
        flow.flow_files._told[0] = None
        flow.submit_state = lambda: state and {'state': state, 'zh': '', 'en': ''}
        tell(case, side=draw())

    told('task_none')
    told('task_problem', instructions=long, due=day(9))
    m.step, m.issues = 3, False
    told('task_long', instructions=long, due=day(9), urgent=True)
    bpy.context.window_manager.m3ds_fold_task = True
    told('task_open', instructions=long, due=day(9), urgent=True)
    bpy.context.window_manager.m3ds_fold_task = False
    told('task_short', instructions='Slower.', due=day(0))
    told('task_late', due=day(-3), urgent=True)
    told('task_sent', state='sent', instructions='Slower.', due=day(-3), urgent=True)
    tell('days', last=day(-3), next=day(9))
    m, job = opened(ASKED)  # the website's own shot: its reviewer's notes are its instructions
    told('task_again', instructions=ASKED + '\nMind the shadow.')
    told('task_same', instructions=ASKED)
    m.peek = job.package
    told('task_peek', instructions='Slower.')
    m.peek, flow.submit_state = '', lambda: None


def looking():
    """The saved work of a shot open read only"""
    m, job = opened()
    flow.job = None
    m.step, m.reached, m.peek, m.shots[0].title = 1, 1, job.package, 'Kitchen 4'
    buttons = draw(ui.M3DS_PT_buttons)
    bar = draw(ui.M3DS_PT_bar, 1366)
    tell('looking', side=draw(), now=ui.now_text(), bar=bar, buttons=buttons, unknown=ui.peeked(model.Model(peek='p9')))
    m.peek = ''
    tell('no_look', now=ui.now_text())


def pages():
    """The pages of Fix, and the end of a practice"""
    m, job = opened(quick=False)
    wm, shown = bpy.context.window_manager, {}
    for wm.m3ds_tab in ('people', 'room', 'camera'):
        shown[wm.m3ds_tab] = draw()
    scene = bpy.context.scene
    camera, scene.camera = scene.camera, None
    shown['no camera'] = draw()
    scene.camera = camera
    m.page, numbers = 'move_camera', {}
    for code in ('zh', 'en'):
        texts.choose(code)
        numbers[code] = {i['prop']: i['text'] for i in draw() if i.get('prop', '').startswith('m3ds_cam_')}
    tell('camera_numbers', **numbers, units=camera_numbers.CAMERA)
    m.page, wm.m3ds_tab = '', 'people'
    tell('fix_pages', **shown, tip=texts.t('tip_save_pose'))
    m, job = opened(step=4, quick=False, outcome='passed')
    m.report |= {'score': 5, 'dimensions': {part: {'score': 5} for part in cards.PARTS_OF_SCORE}}
    tell('score', side=draw(), wide=draw(width=600))
    m.practice = True
    tell('practice_over', side=draw(), now=ui.now_text())


def ends():
    """From and To on every page that asks for frames, and the button beside each"""
    m, job = opened(quick=False)
    wm, scene, drawn = bpy.context.window_manager, bpy.context.scene, {}
    for m.page in ('feet', 'pin', 'walk', 'smooth', 'hold'):
        drawn[m.page] = draw()
    wm.m3ds_from, wm.m3ds_to, taken = 5, 9, []

    def take(frame, end):
        scene.frame_set(frame)
        bpy.ops.m3ds.desk(action='use_frame', arg=end)
        taken.append([wm.m3ds_from, wm.m3ds_to])

    take(17, 'to')
    take(12, 'from')
    m.preview = SimpleNamespace(key='smooth')  # the preview can be made again on other frames
    take(20, 'to')
    m.preview = None
    take(scene.frame_end + 40, 'to')
    m.page = 'hold'
    scene.frame_set(17)
    tell('ends', pages=drawn, taken=taken, last=scene.frame_end, hold=draw(), tip=texts.TEXTS['tip_desk_use_frame'])
    m.page = ''


def lines():
    """Texts broken into lines, at every width a strip can have"""
    said = {}
    for code in ('zh', 'en'):
        texts.choose(code)
        words = {'what': ui.words_of('n_problems', 1), 'b': texts.t('quick_check')}
        said[code] = [ui.wrap(texts.t('now_fix_n_1', **words), width) for width in range(60, 400, 7)]
    tell('lines', **said, broken=ui.wrap('first line\n第二行', 390))


def question():
    """Final check and Finish and submit ask first while a request is open"""
    m, job = opened(ASKED)
    keys = [r['key'] for r in notes.of_shot(job)]
    asked, ran = [], []
    asking = SimpleNamespace(
        window_manager=SimpleNamespace(
            invoke_confirm=lambda op, event, **words: asked.append(words) or {'RUNNING_MODAL'}, m3ds_fold_notes=False
        )
    )

    def press(what):
        button = SimpleNamespace(what=what, ASKS=ui_ops.M3DS_OT_do.ASKS, ENDS=ui_ops.M3DS_OT_do.ENDS)
        button.execute = lambda context: ran.append(what) or {'FINISHED'}
        ui_ops.M3DS_OT_do.invoke(button, asking, None)
        return button

    for what in ('check', 'submit', 'guide'):
        press(what)
    ui_ops.M3DS_OT_do.cancel(press('check'), asking)
    tell('question', asked=asked, ran=list(ran), opened=asking.window_manager.m3ds_fold_notes)
    asked.clear(), ran.clear()
    job.state = m.local = {'notes': {k: {'status': 1} for k in keys}}
    press('check')
    opened('')  # never sent back
    press('submit')
    tell('no_question', asked=asked, ran=ran)


def recent():
    """The list: what is still open of a shot that was sent back"""
    m, job = opened(ASKED)
    first = notes.of_shot(job)[0]['key']
    job.state = {'notes': {first: {'status': 1}}}
    m.step, flow.job = 1, None
    tell('recent', side=draw())


def messages():
    """What must not be missed: a video warning, an earlier save, why Identify is back, work changed since it was sent"""
    m, job = opened()
    m.lacks, m.length = ['video_sideways', 'other_length'], [40, 48]
    tell('warn_fix', side=draw())
    m.page, m.issues = 'walk', False
    tell('warn_page', side=draw())
    m.page, m.lacks = '', []
    job.state, m.recovered = {'recovered': 'save.blend'}, 'save.blend'
    m.step = 4
    bpy.ops.m3ds.step(n=3)  # moving on does not take it away
    tell('recovered', side=draw())
    bpy.ops.m3ds.do(what='close_recovered')
    tell('recovered_closed', side=draw(), kept=job.state.get('recovered'))
    m.step = 2
    work.tell('names_guessed', b=texts.t('start_work'))
    tell('said_identify', side=draw())
    m, job = opened(step=4, quick=False, outcome='passed')
    flow.is_task, flow.submit_state = lambda j: True, lambda: {'state': 'changed', 'zh': '', 'en': ''}
    tell('changed', side=draw(), now=ui.now_text())
    flow.is_task = lambda j: False
    tell('changed_ask', side=draw(), now=ui.now_text())
    flow.is_task, flow.submit_state = lambda j: False, lambda: None


def main():
    model3d_studio.register()
    flow.changed, flow.is_task, flow.submit_state = lambda: False, lambda j: False, lambda: None
    look.px = round  # without a window Blender knows no display scale
    icons._made = {
        k: SimpleNamespace(icon_id=k) for k in ('good', 'warn', 'bad', 'none', 'blank')
    }  # a sign by its name
    texts.choose('en')
    for story in (
        requests,
        both,
        problems,
        compared,
        silent,
        close_look,
        task,
        looking,
        pages,
        ends,
        lines,
        question,
        recent,
        messages,
    ):
        story()
    flow.job = None


main()
