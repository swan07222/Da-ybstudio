"""What the programs run inside Blender share. blender_runs.py and use.py put this folder on Blender's path.
Without a window (*_in_blender.py of a test_*.py): scene, load, save, tell. In a window (use.py, screens.py): say, expect, picture, press,
ready, settled and play, which goes through a story step by step on Blender's timer."""

import json
import os
from pathlib import Path
import time
import traceback

import bpy

from model3d_studio import flow, look, model

# ---------- without a window ----------


def scene():
    return bpy.context.scene


def load(path):
    """The practice shot, or a copy of it, with its person known to the add-on -> (root, rig)"""
    bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False)
    model.now = model.Model()
    model.now.people = [model.Person('人物_A')]
    root = bpy.data.objects['人物_A']
    return root, next(o for o in root.children_recursive if o.type == 'ARMATURE')


def save(path):
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)


def tell(case, **values):
    """One case, as blender_runs.cases reads it"""
    print('CASE ' + json.dumps({'case': case, **values}, ensure_ascii=False, default=str), flush=True)


def prepare(doc, scene, stop_after=None):
    """people.prepare_people to its end, or stopped after some of its steps"""
    from model3d_studio.scene import people

    work = people.prepare_people(doc, scene)
    n = 0
    while True:
        try:
            next(work)
        except StopIteration as end:
            return end.value
        n += 1
        if stop_after is not None and n >= stop_after:
            work.close()
            return 'stopped'


# ---------- in a window ----------

_began = time.monotonic()


def say(*what):
    print('USE', f'{time.monotonic() - _began:.1f}', *what, flush=True)


def expect(name, ok, *more):
    """use.py fails when a line says FAIL"""
    say('ok  ' if ok else 'FAIL', name, *more)


def window():
    return bpy.context.temp_override(window=bpy.context.window_manager.windows[0])


def picture(name):
    with window():
        bpy.ops.screen.screenshot(filepath=str(Path(os.environ['USE_OUT']) / f'{name}.png'))


def press(operator, **options):
    module, name = operator.split('.')
    getattr(getattr(bpy.ops, module), name)(**options)


def ready():
    """Until nothing runs"""
    while model.now.progress is not None or look.building():
        yield 0.1


def settled():
    """Until nothing runs and nothing is about to: a shot just opened goes on to its problems and looks for them (flow.going)"""
    while model.now.progress is not None or look.building() or flow.working() or flow.going is not None:
        yield 0.2


def paint():
    """Windows may skip painting a covered window. Force a fresh frame for the capture and for the area sizes used while rebuilding the
    layout."""
    with window():
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)


def play(story, before=None, after=None):
    """Go through the story: each yield is the seconds until it goes on. before, after: done around every step. Then Blender closes"""

    def go():
        try:
            if before:
                before()
            wait = next(story)
            if after:
                after()
            return wait
        except StopIteration:
            say('done')
        except Exception:
            traceback.print_exc()
        bpy.ops.wm.quit_blender()

    bpy.app.timers.register(go, first_interval=1, persistent=True)
