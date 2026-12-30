"""Run inside Blender by screens.py"""

import os
import time
import traceback

import bpy

from blender_side import paint, window
from model3d_studio import flow, look, model, sample, texts, ui

out, only = os.environ['SCREENS_OUT'], os.environ['SCREENS_ONLY']
look.EXTRA = float(os.environ['SCREENS_SCALE'])


def shot(name):
    if name and only in name:
        with window():
            bpy.ops.screen.screenshot(filepath=os.path.join(out, name + '.png'))


def screens():
    wm = bpy.context.window_manager
    if os.environ['SCREENS_LIGHT']:
        bpy.ops.m3ds.appearance(name='light')
    m = model.now
    for lang in ('en', 'zh'):
        if texts.language != lang:
            bpy.ops.m3ds.language(code=lang)
        m.step, m.reached, m.card, m.open, m.progress = 1, 1, 0, '', None
        m.shot, m.quick, m.issues, m.local = 2, None, False, {}  # a shot that was not sent back
        m.result = {'outcome': 'problems'}
        wm.m3ds_who, wm.m3ds_video, wm.m3ds_tab = '', 40, 'people'
        bpy.context.scene.frame_set(1)
        ui.through_camera(True)
        ui.redraw()
        yield f'{lang}-1-choose'
        # Help: the page, a help file made from it, an update waiting, after installing
        bpy.ops.m3ds.do(what='help')
        yield f'{lang}-6-help'
        if lang == 'en':  # the biggest text size, then back
            bpy.ops.m3ds.size(n=150)
            yield 'en-6-help-150'
            bpy.ops.m3ds.size(n=100)
        bpy.ops.m3ds.do(what='help_file')
        for _ in range(40):
            if m.helped:
                break
            yield ''
        yield f'{lang}-6-help-made'
        m.updates, m.previous, m.helped = (
            [{'name': 'studio-update-0.5.1.zip', 'version': '0.5.1', 'text': None, 'new': True}],
            '0.4.0',
            '',
        )
        yield f'{lang}-6-update'
        m.restart = '0.5.1'
        yield f'{lang}-6-restart'
        m.restart, m.updates, m.previous = '', [], ''
        flow.close_help()
        bpy.ops.m3ds.step(n=2)
        yield f'{lang}-2-question'
        wm.m3ds_who = 'Man in the red coat' if lang == 'en' else '穿红大衣的男人'
        yield f'{lang}-2-answered'
        wm.m3ds_who = (
            'Person in the long red winter coat beside the service entrance'
            if lang == 'en'
            else '站在服务入口旁边穿红色长款冬季外套的人物'
        )
        yield f'{lang}-2-long-label'
        wm.m3ds_who = 'Man in the red coat' if lang == 'en' else '穿红大衣的男人'
        bpy.ops.m3ds.step(n=3)
        wm.m3ds_video = 0
        bpy.context.scene.frame_set(24)
        yield f'{lang}-3-people'
        wm.m3ds_tab = 'room'
        yield f'{lang}-3-room'
        wm.m3ds_tab = 'camera'
        yield f'{lang}-3-camera'
        from model3d_studio.ui import ui_work

        for page in ui_work.PAGES:
            wm.m3ds_tab = {
                'lines': 'camera',
                'move_camera': 'camera',
                'cameras': 'camera',
                'make_room': 'room',
                'models': 'room',
                'more': 'room',
            }.get(page, 'people')
            m.page = page
            if page in ('feet', 'pin', 'walk', 'hold', 'smooth'):
                wm.m3ds_from, wm.m3ds_to = 24, 36
            if page == 'clip':  # a cabinet the person stands in, so that the page has something to show
                from model3d_studio import work

                me = bpy.data.meshes.new('cabinet')
                me.from_pydata(
                    [(x, y, z) for x in (0.05, 0.65) for y in (-0.3, 0.3) for z in (0, 0.9)],
                    [],
                    [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)],
                )
                cabinet = bpy.data.objects.new('cabinet', me)
                bpy.context.scene.collection.objects.link(cabinet)
                bpy.context.view_layer.update()
                m.thing = 'cabinet'
                work.clip_measure()
                # The measurement runs on Blender's timer. Keep its cabinet alive until it finishes.
                while flow.working():
                    yield ''
            ui.redraw()
            if page == 'models':  # Blender loads their small pictures beside the drawing, once they were asked for
                for _ in range(8):
                    yield ''
            yield f'{lang}-5-{page}'
            if page == 'clip':
                bpy.data.objects.remove(cabinet)
                m.thing, m.clip = '', None
        m.page = ''
        m.step = 4
        m.progress = {'kind': 'check', 'stage': 'render', 'n': 3, 'of': 5, 'done': 17, 'total': 48, 'seconds': 41}
        ui.redraw()
        yield f'{lang}-4-checking'
        m.progress = None
        m.step = 3
        sample.renew()
        bpy.ops.m3ds.step(n=4)
        yield f'{lang}-4-problem'
        bpy.ops.m3ds.card(n=0, open='how')
        yield f'{lang}-4-how-to'
        bpy.ops.m3ds.card(n=2, open='')
        wm.m3ds_video = 50
        yield f'{lang}-4-by-eye'
        yield from compared(m, lang)
        yield from sent_back(m, wm, lang)
        yield from looking(m, lang)
        yield from told(m, wm, lang)
    # Blender's own window and back
    bpy.ops.m3ds.advanced()
    yield 'zh-advanced'
    bpy.ops.m3ds.simple()
    for _ in range(8):
        yield ''
    m.step = 3
    wm.m3ds_tab = 'people'
    wm.m3ds_view = 'free'
    yield 'zh-back-to-simple'


def compared(m, lang):
    """Every pose was compared with the video: that card is done"""
    from model3d_studio import work

    was, work.poses_compared = work.poses_compared, lambda: 12
    ui.ui_check._seen.clear()
    m.card, m.shown = 0, False
    bpy.ops.m3ds.step(n=4)
    yield f'{lang}-4-compared'
    work.poses_compared = was
    ui.ui_check._seen.clear()


def sent_back(m, wm, lang):
    """A shot the reviewer sent back: what they asked for in Fix, beside a problem, alone, and while a request gets its frames"""
    from model3d_studio import notes

    wm.m3ds_video, wm.m3ds_side, wm.m3ds_tab, m.shot = 0, False, 'people', 0
    keys = [r['key'] for r in ui.requests(m)]
    m.local = {'notes': {keys[0]: {'status': notes.DONE}}}
    m.quick, m.result = {'saved': '10:42'}, None
    bpy.ops.m3ds.step(n=3)
    wm.m3ds_fold_notes = True
    yield f'{lang}-7-asked-fix'
    wm.m3ds_fold_notes = False
    bpy.ops.m3ds.do(what='issues')
    yield f'{lang}-7-asked-problem'
    m.cards = [c for c in m.cards if c.level != 'fail']
    bpy.ops.m3ds.do(what='issues')
    wm.m3ds_side = False
    yield f'{lang}-7-asked'
    bpy.ops.m3ds.desk(action='link_note', arg=keys[1])
    yield f'{lang}-7-asked-link'
    m.linking = ''
    bpy.ops.m3ds.step(n=4)
    wm.m3ds_side = False
    yield f'{lang}-7-asked-finish'


def told(m, wm, lang):
    """A task of a workspace: what its owner said of it, short and long, over the tools and over the cards"""
    was, day = flow.task_words, time.strftime('%Y-%m-%d')
    short, long = {
        'zh': (
            '左手一直放在桌面上。',
            '左手一直放在桌面上，直到这个人转过身来，然后再松开。头部保持不动，两只脚都不要滑动。\n最后十帧要慢下来，和原视频一样。',
        ),
        'en': (
            'Keep the left hand on the table.',
            'Keep the left hand on the table until the man has turned round, then let it go. The head stays still.\n'
            'The last ten frames slow down, as in the original video.',
        ),
    }[lang]
    sample.renew()
    m.shot, m.quick, m.result, wm.m3ds_side = 1, {'saved': '10:42'}, None, False
    flow.task_words = lambda: {'instructions': short, 'due': day, 'urgent': False}
    bpy.ops.m3ds.step(n=2)
    yield f'{lang}-9-task-short'
    flow.task_words = lambda: {'instructions': long, 'due': '2026-01-05', 'urgent': True}
    bpy.ops.m3ds.step(n=3)
    yield f'{lang}-9-task-long'
    wm.m3ds_fold_task = True
    yield f'{lang}-9-task-open'
    wm.m3ds_fold_task = False
    bpy.ops.m3ds.do(what='issues')
    yield f'{lang}-9-task-problem'
    flow.task_words = was


def looking(m, lang):
    """The saved work of a submitted shot, open read only"""
    m.step, m.peek = 1, m.shots[2].name
    yield f'{lang}-8-read-only'
    m.peek = ''


steps, waiting = None, None


def go():
    global steps, waiting
    try:
        paint()
        if look.building():
            return 0.3
        if steps is None:
            steps = screens()
            return 1
        if waiting:
            shot(waiting)
        waiting = next(steps)
        ui.redraw()
        return 0.35
    except StopIteration:
        print('SCREENS done', [(a.type, a.width, a.height) for a in bpy.context.window_manager.windows[0].screen.areas])
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(go, first_interval=1, persistent=True)
