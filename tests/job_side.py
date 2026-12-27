"""What the programs without a window share that work on an open shot as its buttons do (by_hand_in_blender.py, room_in_blender.py): a
Studio whose folders are the test's own, the practice shot open as a job, presses, Undo, and a view in which things can be dragged."""

from pathlib import Path
import shutil
import sys
import time
import traceback
from types import SimpleNamespace

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Matrix, Vector

from blender_side import tell
import model3d_studio
from model3d_studio import flow, model, picture, texts
from model3d_studio.bundle import Bundle
from model3d_studio.cards import Card
from model3d_studio.ui import work_buttons

tool, folder = map(Path, sys.argv[sys.argv.index('--') + 1 :][:2])
opened = []


def turn(seconds=90):
    """What the timers do, until nothing is on its way any more (Blender runs none without a window)"""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        flow._go()
        flow._tick_once()
        if flow.going is None and not flow.working() and not flow._names_at:
            return
        time.sleep(0.005)
    raise TimeoutError(f'{flow.going} {model.now.progress} {model.now.trouble}')


def open_shot(blend=None):
    """The practice shot, or another .blend with its video, as a new job that is open in Fix, with nothing pressed yet -> model.now"""
    if flow.job:
        flow.close_file()
    opened.append(f'pcase{len(opened) + 1:02}_t001-1')
    made = flow.bundle.jobs / opened[-1]
    (made / 'target').mkdir(parents=True)
    shutil.copyfile(blend or tool / 'app/sample/start.blend', made / 'start.blend')
    shutil.copyfile(tool / 'app/sample/original.mp4', made / 'target/original.mp4')
    flow.want(opened[-1])
    turn()
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.undo_push(message='Original')  # a window has this step from opening the file
    return fix_by_hand()


def fix_by_hand(tab='people'):
    """Fix with its tools, no page open"""
    m = model.now
    m.step, m.reached, m.issues, m.page, m.compare = 3, 4, False, '', None
    m.said = m.trouble = None
    bpy.context.window_manager.m3ds_tab = tab
    return m


def press(what, arg=''):
    """A button of Work, and what it began to its end -> the key of the answer"""
    bpy.ops.m3ds.work(what=what, arg=str(arg))
    turn()
    return said()


def desk(action, arg=''):
    """A button of the desk"""
    bpy.ops.m3ds.desk('EXEC_DEFAULT', action=action, arg=str(arg))
    turn()
    return said()


def undo():
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.undo()


def redo():
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.redo()


def said():
    return model.now.said and model.now.said[0]


def card(id_, frames, who='人物_A', level='fail', fix='smooth', thing=None, part=None):
    """A problem as the check gives one"""
    words = dict(title=[id_] * 2, text=[''] * 2, why=[''] * 2, do=[], message='')
    frame = frames[-1] if frames else None
    return Card(id_, level, 'you', **words, fix=fix, who=who, object=thing, part=part, frames=frames, frame=frame)


def rig():
    return picture.person()[1]


class View:
    """A view through the camera, or through a matrix, of which the circles and arrows ask what they ask of Blender's own"""

    def __init__(self, matrix=None, width=1000, height=600, lens=50):
        near, far, wide = 0.1, 1000, lens / 18  # like a camera of 36 mm that is fitted to the width
        matrix = matrix or bpy.context.scene.camera.matrix_world.normalized()
        picture_of = Matrix(
            (
                (wide, 0, 0, 0),
                (0, wide * width / height, 0, 0),
                (0, 0, (near + far) / (near - far), 2 * near * far / (near - far)),
                (0, 0, -1, 0),
            )
        )
        self.region = SimpleNamespace(width=width, height=height, x=0, y=0, type='WINDOW', tag_redraw=lambda: None)
        self.region_data = SimpleNamespace(
            view_matrix=matrix.inverted(),
            window_matrix=picture_of,
            perspective_matrix=picture_of @ matrix.inverted(),
            is_perspective=True,
            view_perspective='PERSP',
            view_location=Vector(),
            view_distance=5,
        )
        self.scene, self.window_manager = bpy.context.scene, bpy.context.window_manager
        self.screen = SimpleNamespace(is_animation_playing=False, areas=[])
        self.evaluated_depsgraph_get = bpy.context.evaluated_depsgraph_get

    def at(self, place):
        """Where a place of the scene is in this view"""
        return location_3d_to_region_2d(self.region, self.region_data, place)


def mouse(at, value='RELEASE', **more):
    """An event of the mouse there"""
    keys = {'shift': False, 'ctrl': False, 'alt': False}
    return SimpleNamespace(
        type='LEFTMOUSE',
        value=value,
        mouse_region_x=at[0],
        mouse_region_y=at[1],
        mouse_x=at[0],
        mouse_y=at[1],
        **keys | more,
    )


def click(view, place):
    """A click in the picture, on a place of the scene -> the answer to the event"""
    return sorted(work_buttons.M3DS_OT_pick.invoke(None, view, mouse(view.at(place))))


class Handle:
    """A circle, a square or an arrow of the picture, used as Blender uses one: pressed, moved, let go"""

    _start, invoke, modal, exit = (picture.M3DS_GT_handle.__dict__[k] for k in ('_start', 'invoke', 'modal', 'exit'))

    def __init__(self, bone):
        self.bone, self.held = bone, None


def drag(view, bone, at, by, during=None, off=None, **keys):
    """Drag one over the picture, from a place of the scene, or of the view (two numbers) -> did it move at all. during: called before it is
    let go. off: the way from the circle to its own spot, when that is outside the view"""
    handle, start = Handle(bone), Vector(at) if len(at) == 2 else view.at(at)
    handle.off = off
    handle.invoke(view, mouse(start, 'PRESS', **keys))
    if handle.held is None:
        return False
    for k in range(1, 9):
        handle.modal(view, mouse(start + Vector(by) * k / 8, 'MOUSEMOVE', **keys), set())
    if during:
        during()
    handle.exit(view, False)
    return True


def play(*stories):
    """Each story begins on a shot opened anew; what it returns is its case, or the error it ended with. Then Blender closes"""
    model3d_studio.register()
    b = flow.bundle = Bundle(tool)
    for name in ('settings', 'jobs', 'finished', 'temp', 'scratch'):
        setattr(b, name, folder / name)
        (folder / name).mkdir()
    model.now.unfit = []
    flow.changed = lambda: model.now.stale  # without a window a save leaves Blender's own mark of a change
    texts.choose('en')
    for story in stories:
        try:
            tell(story.__name__, **story(open_shot()))
        except Exception:
            tell(story.__name__, error=traceback.format_exc())
    sys.stdout.flush()
    sys.exit(0)
