"""Run inside Blender by use.py --tools: the practice shot from start to ZIP with every tool of Work on the way, by buttons and real mouse events"""

import os
from pathlib import Path
import shutil
import time

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from blender_side import expect, picture as picture_of, play, ready, say, window
from model3d_studio import flow, look, model, picture, texts, ui, versions, work
from model3d_studio.scene import pose_tools as P, scene_tools as S

out, short = Path(os.environ['USE_OUT']), os.environ.get('USE_STOP') == 'short'


def press(what, arg=''):
    with window():
        bpy.ops.m3ds.work(what=what, arg=str(arg))


def go_step(n):
    bpy.ops.m3ds.step(n=n)


def undo():
    area = look.areas()['view']
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0], area=area, region=area.regions[-1]):
        bpy.ops.ed.undo()


def view():
    area = look.areas()['view']
    return next(r for r in area.regions if r.type == 'WINDOW'), area.spaces.active.region_3d


def mouse(kind, value, xy):
    region, _ = view()
    bpy.context.window_manager.windows[0].event_simulate(
        type=kind, value=value, x=int(region.x + xy[0]), y=int(region.y + xy[1])
    )


def drag(start, by):
    """Press the left button, move, let go"""
    mouse('MOUSEMOVE', 'NOTHING', start)
    yield 0.15
    mouse('MOUSEMOVE', 'NOTHING', (start[0] + 1, start[1]))
    yield 0.15
    mouse('LEFTMOUSE', 'PRESS', start)
    yield 0.1
    for k in range(1, 7):
        mouse('MOUSEMOVE', 'NOTHING', (start[0] + by[0] * k / 6, start[1] + by[1] * k / 6))
        yield 0.05
    mouse('LEFTMOUSE', 'RELEASE', (start[0] + by[0], start[1] + by[1]))
    yield 0.3


def click(xy):
    mouse('MOUSEMOVE', 'NOTHING', xy)
    yield 0.15
    mouse('LEFTMOUSE', 'PRESS', xy)
    yield 0.1
    mouse('LEFTMOUSE', 'RELEASE', xy)
    yield 0.3


def on_screen(p):
    region, v = view()
    return location_3d_to_region_2d(region, v, p)


def rig():
    return picture.person()[1]


def hand(side='R'):
    r = rig()
    return r.matrix_world @ r.pose.bones[f'hand_ik.{side}'].head


def steady(before):
    """The poses are what they were"""
    return max(abs(a - b) for k, v in P.values(rig()).items() for a, b in zip(v, before[k])) < 1e-5


def keys():
    return len(P.pose_frames(rig()))


def gap():
    return P.gap(bpy.context.scene, picture.person()[0], S.people_names())


def said():
    return model.now.said and model.now.said[0]


class Scene:
    """The scene of now: undo and opening a file make Blender's old one worthless"""

    def __getattr__(self, key):
        return getattr(bpy.context.scene, key)


def story():
    wm, s = bpy.context.window_manager, bpy.context.scene
    yield 1
    yield from ready()
    if texts.language != os.environ.get('USE_LANG', 'en'):
        bpy.ops.m3ds.language(code=os.environ.get('USE_LANG', 'en'))
    bpy.ops.m3ds.do(what='practise')
    yield from ready()
    yield 1
    s, m = Scene(), model.now
    wm.m3ds_who = 'The person at the table'
    yield 0.3
    go_step(3)
    yield 0.5
    picture_of('01-work')
    yield from keyboard(wm, s, m)
    yield from posing(wm, s, m)
    yield from refused(wm, s, m)
    yield from taking(wm, s, m)
    yield from small_person(wm, s, m)
    yield from people(wm, s, m)
    yield from room(wm, s, m)
    yield from camera(wm, s, m)
    yield from small(wm, s, m)
    yield from earlier(wm, s, m)
    yield from fixing(wm, s, m)


def key(name, **more):
    region, _ = view()
    w = bpy.context.window_manager.windows[0]
    x, y = int(region.x + region.width * 0.8), int(region.y + region.height * 0.8)
    w.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    for value in ('PRESS', 'RELEASE'):
        w.event_simulate(type=name, value=value, x=x, y=y, **more)


def ruler(frames, high=None):
    """Press in the ruler of the timeline, over the first of these frames, move to the others, let go. high: not in the ruler, but this
    share of the timeline's height above its lower edge"""
    area = look.areas()['time']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    w = bpy.context.window_manager.windows[0]

    def simulate(kind, value, frame):
        x = region.view2d.view_to_region(frame, 0, clip=False)[0]
        w.event_simulate(
            type=kind,
            value=value,
            x=int(region.x + max(2, min(region.width - 3, x))),
            y=region.y + int(region.height * high if high else region.height - look.px(8)),
        )

    simulate('MOUSEMOVE', 'NOTHING', frames[0])
    yield 0.15
    simulate('LEFTMOUSE', 'PRESS', frames[0])
    yield 0.15
    for frame in frames[1:]:
        simulate('MOUSEMOVE', 'NOTHING', frame)
        yield 0.15
    simulate('LEFTMOUSE', 'RELEASE', frames[-1])
    yield 0.3


def frames(s):
    """Left, Right and the ruler: they stay in the shot, and Ctrl+Z is for the last edit, wherever the playhead has gone since"""

    def sitting(f=20):
        here = s.frame_current
        s.frame_set(f)
        now = P.values(rig())
        s.frame_set(here)
        return max(abs(a - b) for k, v in now.items() for a, b in zip(v, before[k])) > 1e-3

    s.frame_set(20)
    before = P.values(rig())
    for name, away in (
        ('three presses of Right', lambda: [key('RIGHT_ARROW') for _ in range(3)] and ()),
        ('a drag in the ruler', lambda: ruler((20, 21, 23))),
    ):
        s.frame_set(20)
        press('ready_pose', 'sit')
        yield 0.2
        yield from away()
        yield 0.4
        expect(name + ' go to frame 23', s.frame_current == 23 and sitting(), s.frame_current)
        key('Z', ctrl=True)
        yield 0.4
        expect('after them one Ctrl+Z undoes the pose', not sitting() and s.frame_current == 23, s.frame_current)
        key('RIGHT_ARROW')
        yield 0.3
        key('Z', ctrl=True, shift=True)
        yield 0.4
        expect('and Ctrl+Shift+Z brings it back', sitting() and s.frame_current == 24, s.frame_current)
        key('Z', ctrl=True)
        yield 0.4
    for name, start, more, end in (
        ('RIGHT_ARROW', s.frame_end - 1, {}, s.frame_end),
        ('LEFT_ARROW', s.frame_start + 1, {}, s.frame_start),
        ('RIGHT_ARROW', 20, {'shift': True}, s.frame_end),
        ('LEFT_ARROW', 20, {'shift': True}, s.frame_start),
    ):
        s.frame_set(start)
        for _ in range(3):
            key(name, **more)
        yield 0.4
        expect(f'{name} {more or ""} stops at frame {end}', s.frame_current == end, s.frame_current)
    yield from ruler((40, s.frame_end + 30))
    expect('the ruler stops at the last frame', s.frame_current == s.frame_end, s.frame_current)
    s.frame_set(20)


def keyboard(wm, s, m):
    s.frame_set(20)
    before, names = P.values(rig()), sorted(o.name for o in s.objects)
    for name in ('X', 'G', 'R', 'S', 'TAB', 'DEL', 'A', 'M', 'H', 'N', 'T', 'NUMPAD_1', 'F3', 'Z'):
        key(name)
        yield 0.12
    key('A', shift=True)
    key('N', ctrl=True)
    key('A', ctrl=True)
    yield 0.4
    region, v = view()
    expect(
        "Blender's own keys do nothing",
        sorted(o.name for o in s.objects) == names
        and steady(before)
        and bpy.context.mode == 'OBJECT'
        and v.view_perspective == 'CAMERA'
        and s.frame_current == 20,
        bpy.context.mode,
        v.view_perspective,
        s.frame_current,
    )
    expect('H opens the list of keys', picture.legend_on())
    picture_of('01-keys')
    key('H')
    yield 0.3
    expect('and H puts it away', not picture.legend_on())
    for name, frame in (('RIGHT_ARROW', 21), ('LEFT_ARROW', 20), ('UP_ARROW', 24), ('DOWN_ARROW', 12)):
        key(name)
        yield 0.3
        expect(f'key {name}', s.frame_current == frame, s.frame_current)
    yield from frames(s)
    key('SPACE')
    yield 0.5
    expect('Space plays', bpy.context.screen.is_animation_playing)
    key('SPACE')
    yield 0.3
    expect('Space stops', not bpy.context.screen.is_animation_playing)
    stamp = flow.job.blend.stat().st_mtime_ns
    key('S', ctrl=True)
    yield 0.6
    expect('Ctrl+S saves', flow.job.blend.stat().st_mtime_ns != stamp)
    press('ready_pose', 'sit')
    yield 0.2
    key('Z', ctrl=True)
    yield 0.4
    s.frame_set(20)
    expect('the keys Ctrl+Z', steady(before))

    def off():
        return sum(not i.active for k in wm.keyconfigs.user.keymaps for i in k.keymap_items)

    locked = off()
    bpy.ops.m3ds.advanced()
    yield 1.5
    expect("Advanced has Blender's keys again", off() < locked, locked, off())
    picture_of('01-advanced')
    bpy.ops.m3ds.simple()
    yield 1
    yield from ready()
    yield 1
    expect('locked again', off() == locked, off())
    go_step(3)
    yield 0.3


def posing(wm, s, m):
    s.frame_set(20)
    yield 0.5
    before, n, p = P.values(rig()), keys(), hand().copy()
    spot = on_screen(p)
    say('hand at', spot)
    yield from drag(spot, (50, 40))
    expect('a circle moves the hand', (hand() - p).length > 0.05, round((hand() - p).length, 3), said())
    expect('the pose is saved on this frame', 20 in P.pose_frames(rig()))
    s.frame_set(21)
    s.frame_set(20)
    expect('it stays after going to another frame', (hand() - p).length > 0.05)
    picture_of('02-dragged')
    undo()
    yield 0.3
    s.frame_set(20)
    expect('one Ctrl+Z takes it back', keys() == n and steady(before), keys(), n)
    expect('video back after undo', any(i.name.startswith(flow.VIDEO) for i in bpy.data.images))
    for bone, how in (
        ('chest', 'move'),
        ('head', 'move'),
        ('pelvis', 'move'),
        ('master', 'move'),
        ('foot_ik.L', 'height'),
        ('pelvis', 'turn'),
        ('hand_ik.L', 'turn'),
        ('forearm.L', 'move'),
        ('shin.R', 'move'),
        ('master', 'turn'),
    ):
        s.frame_set(20)
        yield 0.25
        before = P.values(rig())
        b = rig().pose.bones[bone]
        at = on_screen(rig().matrix_world @ (b.head if bone in picture.AT_HEAD else (b.head + b.tail) / 2)) - Vector(
            (0, look.px(34) if bone == 'master' else 0)
        )
        yield from drag(at, (45, 25))
        expect(f'drag {bone} {how}', not steady(before), said())
        undo()
        yield 0.2
    s.frame_set(20)
    # a click on a thing of the room, from People, opens Room on it (as every wall and chair of a starter file can be moved)
    yield from click(on_screen(Vector((1.35, 0.9, 0.74))))
    from model3d_studio import work as W

    expect(
        'a click on the table opens Room on it',
        wm.m3ds_tab == 'room' and W.picked() is not None and W.picked().name == 'table_top',
        wm.m3ds_tab,
        [o.name for o in bpy.context.selected_objects],
    )
    picture_of('03-table-arrows')
    W.choose_thing(None)
    wm.m3ds_tab = 'people'
    yield 0.2
    wm.m3ds_ghosts = True
    yield 0.4
    picture_of('03-ghosts')
    wm.m3ds_ghosts = False
    press('copy_pose')
    s.frame_set(30)
    press('paste_pose')
    expect('paste', said() == 'pose_pasted' and 30 in P.pose_frames(rig()))
    press('mirror_pose')
    expect('mirror', said() == 'pose_mirrored')
    press('page', 'ready')
    yield 0.3
    for name in P.READY:
        press('ready_pose', name)
        yield 0.15
        g = gap()
        expect(f'ready pose {name}', g is not None and abs(g) < 0.01, g)
        picture_of(f'04-pose-{name}')
    press('page', 'ready')
    for _ in range(len(P.READY) + 2):
        undo()
        yield 0.05
    s.frame_set(20)
    press('page', 'walk')
    wm.m3ds_from, wm.m3ds_to = 5, 40
    yield 0.4
    picture_of('05-walk')
    target = Vector((-1.3, -0.4, 0))
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='walk')
    yield 0.2
    expect('waits for a click', m.placing == 'walk')
    yield from click(on_screen(target))
    yield from ready()
    yield 0.4
    expect(
        'the walk is shown first',
        m.preview is not None and m.preview.key == 'walk' and m.preview.shown == 'after',
        said(),
    )
    s.frame_set(40)
    hips = rig().matrix_world @ rig().pose.bones['pelvis'].head
    expect('walked to the click', (hips.xy - target.xy).length < 0.05, [round(x, 2) for x in hips], said())
    s.frame_set(20)
    yield 0.3
    picture_of('05-walking')
    press('preview_keep')
    yield 0.3
    undo()
    yield 0.2
    if m.page:
        press('page', m.page)
    press('page', 'hold')
    s.frame_set(10)
    wm.m3ds_from, wm.m3ds_to = 8, 14
    was = P.values(rig())
    press('hold_pose')
    yield from ready()
    yield 0.3
    expect('hold is shown first', m.preview is not None and m.preview.key == 'hold', said())
    press('preview_drop')
    s.frame_set(10)
    expect('not kept: as it was', steady(was), said())
    press('hold_pose')
    yield from ready()
    yield 0.3
    press('preview_keep')
    expect('hold', said() == 'fix_kept', said())
    undo()
    yield 0.2
    s.frame_set(P.pose_frames(rig())[1])
    was = P.pose_frames(rig())
    press('shift', 1)
    expect('one later', P.pose_frames(rig()) != was, was, P.pose_frames(rig()))
    undo()
    yield 0.2
    # a range with a preview
    press('page', 'smooth')
    wm.m3ds_from, wm.m3ds_to = 10, 22
    s.frame_set(16)
    before, n = P.values(rig()), keys()
    press('smooth_range')
    yield from ready()
    yield 0.4
    expect('preview shown', m.preview is not None and m.preview.shown == 'after', said())
    picture_of('06-preview')
    press('preview_swap')
    s.frame_set(16)
    expect('before is shown as it was', steady(before))
    press('save_pose')
    expect('nothing else can be pressed', m.preview is not None and said() is None)
    press('preview_drop')
    s.frame_set(16)
    expect('not kept: as it was', steady(before) and keys() == n, keys(), n)
    expect('no action left over', len(bpy.data.actions) <= 1, [a.name for a in bpy.data.actions])
    press('page', m.page)
    yield 0.2


def refused(wm, s, m):
    """A circle that may not be taken says why, and the press is not taken for a click on what lies behind it, which would end the answer"""
    s.frame_set(s.frame_end + 12)
    yield 0.4
    yield from drag(on_screen(hand('L')), (30, 10))
    expect('after the last frame a circle says why', said() == 'outside_shot' and wm.m3ds_tab == 'people', said())
    picture_of('02-outside')
    s.frame_set(20)
    yield 0.2


def taking(wm, s, m):
    """A circle taken while the frames play slowly stands still with them. A pinned hand has its sign and its button, and is not taken"""
    wm.m3ds_from, wm.m3ds_to = 12, 30
    s.frame_set(20)
    bpy.ops.m3ds.desk(action='speed', arg='0.25')
    first = s.frame_current
    for _ in range(20):  # longer on a busy PC
        yield 0.2
        if s.frame_current > first + 1:
            break
    expect('¼× plays', m.play_range is not None and s.frame_current > first, first, s.frame_current)
    b = rig().pose.bones['pelvis']
    at = on_screen(rig().matrix_world @ ((b.head + b.tail) / 2))
    for x in (0, 1):
        mouse('MOUSEMOVE', 'NOTHING', (at[0] + x, at[1]))
        yield 0.15
    mouse('LEFTMOUSE', 'PRESS', at)
    yield 0.1
    taken = s.frame_current
    for k in range(1, 7):
        mouse('MOUSEMOVE', 'NOTHING', (at[0] + 6 * k, at[1] + 2 * k))
        yield 0.1
    mouse('LEFTMOUSE', 'RELEASE', (at[0] + 36, at[1] + 12))
    yield 0.4
    expect(
        'a circle taken while they play is saved on the frame it was taken on',
        m.said == ('pose_saved', {'n': taken}) and s.frame_current == taken and m.play_range is None,
        taken,
        s.frame_current,
        m.said,
    )
    undo()
    yield 0.2
    s.frame_set(20)
    wm.studio_handle = 'hand_ik.L'
    bpy.ops.m3ds.desk(action='pin')
    yield 0.4
    picture_of('02-pinned')
    s.frame_set(4)
    yield 0.4
    was = hand('L').copy()
    yield from drag(on_screen(was), (50, 40))
    expect('a pinned hand is not taken', said() == 'pin_stays' and (hand('L') - was).length < 1e-5, said())
    picture_of('02-pinned-elsewhere')
    press('unpin', 'hand_ik.L')
    expect('and is let go', not m.pins.get(rig().name), m.pins)


def small_person(wm, s, m):
    """Side by side in the largest text: the circles are small as the person is, and the mouse takes the right one all the same"""
    look.set_size(150)
    wm.m3ds_side = True
    yield 0.3
    yield from ready()
    yield 0.8

    def half():
        """The video beside the camera view: is it there, and how large"""
        space = next(
            a for a in bpy.context.window_manager.windows[0].screen.areas if a.type == 'IMAGE_EDITOR'
        ).spaces.active
        return [space.image and space.image.name, round(space.zoom[0], 3)]

    fitted = half()
    for bone in ('hand_ik.R', 'foot_ik.L', 'shin.R'):
        s.frame_set(4)
        yield 0.2
        before = P.values(rig())
        yield from drag(on_screen(rig().matrix_world @ rig().pose.bones[bone].head), (16, 8))
        expect(f'{bone} of a small person', wm.studio_handle == bone and not steady(before), wm.studio_handle, said())
        picture_of(f'02-small-{bone}')
        key('Z', ctrl=True)
        yield 0.3
        expect('Ctrl+Z leaves the video beside it as it was', half() == fitted and fitted[1] < 0.9, fitted, half())
    m.unsaved = True
    expect('and so does a save', flow.save() and half() == fitted, fitted, half())
    look.set_size(100)
    wm.m3ds_side = False
    yield 0.3
    yield from ready()
    yield 0.8
    s.frame_set(20)


def people(wm, s, m):
    press('page', 'add_remove')
    yield 0.3
    n = len(s.objects)
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='person')
    yield 0.2
    yield from click(on_screen(Vector((-1.2, 0.6, 0))))
    yield 0.5
    expect(
        'a person is added and asked about', len(m.people) == 2 and m.step == 2, [p.object for p in m.people], said()
    )
    picture_of('07-added')
    wm.m3ds_who = 'The second person'
    yield 0.3
    go_step(3)
    expect('the new person stands', abs(gap()) < 0.01, gap())
    expect('kept with the job', len(flow.job.state['people']) == 2)
    press('remove_person')
    expect('removed', len(m.people) == 1 and len(s.objects) == n, len(s.objects), n)
    undo()
    yield 0.3
    expect('undo brings the person back', len(m.people) == 2, [p.object for p in m.people])
    undo()
    yield 0.3
    expect('undo takes the person out again', len(m.people) == 1 and len(s.objects) == n, len(s.objects), n)
    if m.step != 3:
        go_step(3)


def room(wm, s, m):
    wm.m3ds_tab = 'room'
    yield 0.4
    picture_of('08-room')
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='box')
    yield 0.2
    at = Vector((-1.2, 0.3, 0))
    yield from click(on_screen(at))
    o = work.chosen()
    expect(
        'a box is put on the floor',
        o is not None and abs(S.bottom(o)) < 0.002 and (o.location.xy - at.xy).length < 0.05,
        o and [round(x, 3) for x in o.location],
    )
    yield 0.4
    picture_of('08-box')
    lo, hi = S.box_of(o)
    size = S.size_of(o)
    yield from drag(on_screen(o.matrix_world @ Vector((0, 0, hi.z))), (0, 60))
    o = work.chosen()
    expect(
        'a square makes it higher',
        S.size_of(o)[2] > size[2] + 0.05 and abs(S.bottom(o)) < 0.002,
        [round(x, 2) for x in S.size_of(o)],
    )
    # the Delete key while the next one hangs on the pointer is for that one
    n = len(s.objects)
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='chair')
    yield 0.2
    mouse('MOUSEMOVE', 'NOTHING', on_screen(at))
    yield 0.2
    mouse('DEL', 'PRESS', on_screen(at))
    yield 0.3
    expect(
        'Delete takes the new thing off the pointer', not m.placing and len(s.objects) == n, m.placing, len(s.objects)
    )
    o = work.chosen()
    # onto the table: it must stand on it
    foot = on_screen(o.matrix_world @ Vector((0, 0, 0)))
    to = on_screen(Vector((1.35, 0.9, 0.75)))
    yield from drag(foot, (to - foot))
    o = work.chosen()
    expect(
        'moved onto the table it stands on it',
        abs(S.bottom(o) - 0.75) < 0.01,
        round(S.bottom(o), 3),
        [round(x, 2) for x in o.location],
    )
    yield 0.3
    picture_of('08-on-table')
    press('turn_thing', 15)
    press('copy_thing')
    press('drop_thing')
    press('page', 'make_room')
    yield 0.3
    picture_of('08-make-room')
    press('make_room')
    yield from ready()
    yield 0.4
    expect('room made', said() == 'room_made', said(), m.trouble)
    picture_of('08-made')
    for _ in range(7):
        undo()
        yield 0.1
    expect(
        'all taken back',
        not any(o.get(S.KIND) for o in bpy.context.scene.objects),
        [o.name for o in bpy.context.scene.objects if o.get(S.KIND)],
    )
    yield from made_of_parts(wm)
    # ready-made models: one from the library, and one added from a model file
    from model3d_studio.scene import models

    press('page', 'models')
    yield 0.4
    picture_of('08-models')
    found = models.found(flow.bundle)
    expect(
        'the library has ready-made models',
        len([x for x in found if x['where'] == 'library']) >= 20
        and all(x['thumb'] for x in found if x['where'] == 'library'),
        len(found),
    )
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='model:library/sofa')
    yield 0.2
    at = Vector((1.0, -0.5, 0))
    yield from click(on_screen(at))
    o = work.chosen()
    expect(
        'a sofa is put on the floor',
        o is not None
        and o.get(models.MODEL) == 'library/sofa'
        and abs(S.bottom(o)) < 0.01
        and (o.location.xy - at.xy).length < 0.1,
        o and [round(x, 3) for x in o.location],
    )
    expect(
        'the model is plain and packable',
        o is not None
        and not bpy.data.libraries
        and [m.name for m in o.data.materials] == ['道具灰']
        and not S.outside(flow.bundle),
        [x.name for x in bpy.data.libraries],
        o and [m.name for m in o.data.materials],
        S.outside(flow.bundle),
    )
    yield 0.3
    picture_of('08-sofa')
    # an own model, from an .obj written here
    obj = out / 'stool.obj'
    v = [(x, y, z) for z in (0, 0.5) for y in (-0.2, 0.2) for x in (-0.2, 0.2)]
    obj.write_text(
        ''.join(f'v {x} {z} {-y}\n' for x, y, z in v)
        + 'f 1 2 4 3\nf 5 7 8 6\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n',
        'utf-8',
    )
    before = len(bpy.context.scene.objects)
    existing = bpy.data.meshes.new('stool')
    made = models.add_file(flow.bundle, obj)
    own = models.by_id(flow.bundle, made)
    expect('the imported mesh has a distinct name', own and own['mesh'] != existing.name)
    bpy.data.meshes.remove(existing)
    expect(
        'a model file becomes one of My models',
        own and own['thumb'] and own['size'] == [0.4, 0.4, 0.5] and len(bpy.context.scene.objects) == before,
        own and own['size'],
    )
    try:
        models.add_file(flow.bundle, out / 'nothing.txt')
        expect('a wrong file is refused', False)
    except models.Unusable:
        expect('a wrong file is refused', True)
    wm.m3ds_models = 'own'
    yield 0.3
    picture_of('08-own-models')
    bpy.ops.m3ds.place('INVOKE_DEFAULT', kind='model:' + made)
    yield 0.2
    yield from click(on_screen(Vector((-1.0, -0.6, 0))))
    o = work.chosen()
    expect(
        'my model is put on the floor',
        o is not None and o.get(models.MODEL) == made and abs(S.bottom(o)) < 0.01 and not S.outside(flow.bundle),
    )
    token = models.remove_own(flow.bundle, made)
    expect('my model is taken out of the list', models.by_id(flow.bundle, made) is None and o.name in bpy.data.objects)
    expect(
        'and put back', models.undo_remove(flow.bundle, token) == made and models.by_id(flow.bundle, made) is not None
    )
    token = models.remove_own(flow.bundle, made)
    own_folder = flow.bundle.root / 'models'
    shutil.rmtree(own_folder / models.TRASH / token)  # only this test's: others there are a person's
    listed = (own_folder / 'models.json').read_bytes()
    try:
        for bad in ('[]', '{"x": 5}', '{'):
            (own_folder / 'models.json').write_text(bad, 'utf-8')
            models.refresh(flow.bundle)
            expect('a damaged list of models leaves the library', len(models.found(flow.bundle)) > 100, bad)
    finally:
        (own_folder / 'models.json').write_bytes(listed)
        models.refresh(flow.bundle)
    if (own_folder / 'models.json').read_text('utf-8').strip() == '{}':  # leave no trace of the test
        (own_folder / 'models.json').unlink()
        for folder in (own_folder / models.TRASH, own_folder):
            if not any(folder.iterdir()):
                folder.rmdir()
    wm.m3ds_models = 'furniture'
    for _ in range(2):
        undo()
        yield 0.1
    expect(
        'models taken back',
        not any(x.get(models.MODEL) for x in bpy.context.scene.objects),
        [x.name for x in bpy.context.scene.objects if x.get(models.MODEL)],
    )
    wm.m3ds_tab = 'people'


def made_of_parts(wm):
    """A chair of three boxes on one object, as in generated shots, is one thing for the mouse"""
    s = bpy.context.scene
    chair = bpy.data.objects.new('obj_08_auto_armchair_0', None)
    s.collection.objects.link(chair)
    chair.location, chair.rotation_euler.z = (-1.3, 0.2, 0), 0.4
    for name, size, at in (
        ('seat', (0.6, 0.6, 0.12), (0, 0, 0.38)),
        ('back', (0.6, 0.12, 0.5), (0, 0.24, 0.44)),
        ('foot', (0.5, 0.5, 0.38), (0, 0, 0)),
    ):
        o = S.make('box', size, at)
        o.name, o.parent = f'{chair.name}_{name}', chair
    bpy.context.view_layer.update()
    work.step('Chair of parts')
    yield 0.2
    yield from click(on_screen(chair.matrix_world @ Vector((0, 0.24, 0.8))))
    o = work.chosen()
    expect('a click on one part chooses the whole chair', o == chair, model.now.thing)
    yield 0.3
    picture_of('08-parts')
    foot, to = o.matrix_world.translation.copy(), Vector((-0.7, -0.5, 0))
    yield from drag(on_screen(foot), on_screen(to) - on_screen(foot))
    o = work.chosen()
    expect(
        'the big circle carries all of it',
        (o.location - to).length < 0.08 and abs(S.bottom(o)) < 0.002,
        [round(x, 3) for x in o.location],
    )
    n = len(bpy.context.scene.objects)
    key('DEL')
    yield 0.3
    expect('Delete takes all of it', len(bpy.context.scene.objects) == n - 4, n, len(bpy.context.scene.objects), said())
    for _ in range(3):
        undo()
        yield 0.1
    expect('and Ctrl+Z three times all of that', 'obj_08_auto_armchair_0' not in bpy.data.objects)


def camera(wm, s, m):
    wm.m3ds_tab = 'camera'
    s.frame_set(1)
    c = s.camera
    was, lens = c.matrix_world.copy(), c.data.lens
    press('page', 'move_camera')
    yield 0.3
    picture_of('09-move-camera')
    numbers = [wm.m3ds_cam_turn, wm.m3ds_cam_tilt, wm.m3ds_cam_lean, wm.m3ds_cam_height]
    for key in ('turn', 'tilt', 'lean', 'side', 'forward', 'height'):
        v = getattr(wm, 'm3ds_cam_' + key)
        setattr(wm, 'm3ds_cam_' + key, v + 0.3)
        expect(f'camera {key}', abs(getattr(wm, 'm3ds_cam_' + key) - v - 0.3) < 0.001)
        setattr(wm, 'm3ds_cam_' + key, v)
    expect('camera back where it was', (c.matrix_world.translation - was.translation).length < 1e-4, numbers)
    wm.m3ds_cam_height += 0.4
    wm.m3ds_cam_turn += 4
    yield 1.5
    press('page', 'move_camera')
    press('page', 'lines')
    yield 0.4
    picture_of('09-lines')
    # the lines of the true camera, and the person's dots, must bring the camera back
    region, v = view()
    frame = picture.camera_frame(region, v)
    end = m.lines['lines'][0][0].copy()
    yield from drag(picture._on_frame(frame, end), (30, 10))
    expect('a line follows the mouse', (m.lines['lines'][0][0] - end).length > 0.01)
    now, now_lens = c.matrix_world.copy(), c.data.lens
    c.matrix_world, c.data.lens = was, lens
    bpy.context.view_layer.update()
    ends = work._person_ends()
    lines = [
        [S.to_picture(s, c, Vector(p)) for p in pair]
        for pair in (
            ((-1, -1, 0), (-1, 2, 0)),
            ((1, -1, 0), (1, 2, 0)),
            ((-1, 0, 0), (1, 0, 0)),
            ((-1, 2, 0), (1, 2, 0)),
        )
    ]
    dots = [S.to_picture(s, c, p) for p in ends]
    c.matrix_world, c.data.lens = now, now_lens
    bpy.context.view_layer.update()
    m.lines = {'lines': lines, 'dots': dots}
    press('use_lines')
    yield 0.3
    expect(
        'the lines bring the camera back',
        (c.matrix_world.translation - was.translation).length < 0.02 and abs(c.data.lens - lens) < 0.3,
        said(),
        [round(x, 2) for x in c.matrix_world.translation],
        round(c.data.lens, 2),
    )
    expect('no shift', c.data.shift_x == 0 and c.data.shift_y == 0)
    c.matrix_world, c.data.lens = was, lens
    work.step('Back')
    wm.m3ds_tab = 'people'


def small(wm, s, m):
    s.frame_set(36)
    press('feet_here')
    expect('feet on floor here', abs(gap()) < 0.002 and said() == 'feet_put', gap(), said())
    undo()
    yield 0.2
    s.frame_set(36)
    press('sit_here')
    expect('sit answers', said() in ('sits', 'no_seat'), said(), gap())
    if said() == 'sits':
        undo()
        yield 0.2
    press('page', 'feet')
    wm.m3ds_from, wm.m3ds_to = 34, 38
    n = keys()
    press('feet_range')
    yield from ready()
    expect('feet on floor in a range, as a preview', m.preview is not None, said())
    if m.preview:
        press('preview_keep')
        yield 0.4
        yield from ready()
        s.frame_set(36)
        expect('kept', m.preview is None and abs(gap()) < 0.004, gap())
        undo()
        yield 0.3
        s.frame_set(36)
        expect('one Ctrl+Z takes a kept fix back', keys() == n and abs(gap() - 0.1) < 0.02, keys(), n, gap())
    wm.m3ds_tab = 'people'
    m.step, m.page = 3, ''
    press('page', 'pin')
    wm.m3ds_from, wm.m3ds_to = 5, 15
    press('pin', 'hand_ik.L')
    yield from ready()
    expect('keep a hand still, as a preview', m.preview is not None, said())
    if m.preview:
        at = []
        for f in range(5, 16):
            s.frame_set(f)
            at.append(hand('L').copy())
        expect('the hand is still', max((p - at[0]).length for p in at) < 0.001)
        press('preview_drop')
        yield 0.2
    press('page', m.page or 'pin')
    # cameras
    old = s.camera.name
    wm.m3ds_tab, wm.m3ds_view = 'camera', 'free'
    yield 0.5
    press('add_camera')
    yield 0.3
    new = s.camera.name
    expect(
        'a camera is added and looked through',
        new != old and view()[1].view_perspective == 'CAMERA' and s.camera.data.shift_x == 0,
        old,
        new,
    )
    press('save_camera')
    expect('save camera', said() == 'camera_saved')
    press('use_camera', old)
    expect('the first camera again', s.camera.name == old)
    for _ in range(2):
        undo()
        yield 0.2
    expect('undo takes the camera away', new not in bpy.data.objects and s.camera.name == old)
    wm.m3ds_tab = 'people'


def earlier(wm, s, m):
    r = rig()
    s.frame_set(20)
    before = P.values(r)
    flow.save()
    versions.keep(flow.job, always=True)
    n = len(versions.all_of(flow.job))
    kept = versions.all_of(flow.job)[0].name  # the button names the version by its file
    yield 1.2
    press('ready_pose', 'lie')
    flow.save()
    press('page', 'earlier')
    yield 0.3
    picture_of('10-earlier')
    press('go_back', kept)
    yield 0.8
    bpy.context.scene.frame_set(20)
    expect('back to the earlier version', steady(before), n, len(versions.all_of(flow.job)), said())
    expect('the later work is a version too', len(versions.all_of(flow.job)) == n + 1)
    expect('through the camera again', view()[1].view_perspective == 'CAMERA')


def in_hand(wm, s, m):
    """ "Edit manually" with a problem open: its red height stands beside the circles, and P, N and a click on its red frames work"""
    c = m.open_card
    go_step(3)
    s.frame_set(36)
    yield 0.8
    gap = picture._gap(bpy.context)
    expect('the red height stays', not m.showing_cards and gap is not None and abs(gap[0] - 0.1) < 0.02, gap and gap[0])
    picture_of('11-by-hand')
    key('P')
    yield 0.4
    loop = picture._loop
    expect('P plays its frames', loop is not None and loop['a'] <= 34 and 38 <= loop['b'] < s.frame_end, loop)
    key('P')
    yield 0.3
    s.frame_set(12)
    key('N')
    yield 0.4
    expect('N goes to it', s.frame_current == c.frame and not m.showing_cards, s.frame_current)
    yield from ruler((35,), 0.4)
    expect('a click on its red frames goes there', s.frame_current == 35, s.frame_current)
    press('page', 'feet')
    yield 0.4
    expect('its frames are in From and To', wm.m3ds_from <= 34 and wm.m3ds_to == 38, wm.m3ds_from, wm.m3ds_to)
    picture_of('11-by-hand-feet')
    press('page', 'feet')
    bpy.ops.m3ds.do(what='issues')
    yield 0.4
    expect('back in the list it is open', m.showing_cards and m.open_card is c, m.card)


def fixing(wm, s, m):
    # back to the shot as it came, so that the fix is all that changes
    version = versions.all_of(flow.job)[-1]
    press('go_back', version.name)
    yield 0.8
    press('quick_check')
    at = time.monotonic()
    yield 0.5
    picture_of('11-quick-running')
    yield from ready()
    yield 0.5
    say('quick check took', f'{time.monotonic() - at:.1f} s', [(c.level, c.id, c.frame) for c in m.cards], m.trouble)
    expect('quick check finds the floating person', any(c.id == 'contact' for c in m.cards))
    expect('issues open in Fix', m.step == 3 and m.issues and m.showing_cards)
    picture_of('11-quick')
    m.card = next(i for i, c in enumerate(m.cards) if c.id == 'contact')
    yield from in_hand(wm, s, m)
    bpy.ops.m3ds.show()
    press('fix', 'feet_on_floor')
    yield from ready()
    yield 0.4
    expect('preview of the fix', m.preview is not None, m.preview and m.preview.facts, said())
    picture_of('12-fix')
    stamp = flow.job.stamp()
    bpy.ops.m3ds.save()
    expect('preview cannot be saved', stamp == flow.job.stamp() and not flow.save())
    for which, frame in work.preview_frames(m.preview).items():
        press('preview_frame', which)
        expect('preview jumps to ' + which, s.frame_current == frame)
    press('preview_swap')
    yield 0.4
    picture_of('12-fix-before')
    press('preview_swap')
    press('preview_keep')
    yield 0.3
    yield from ready()
    yield 0.5
    expect(
        'the problem is gone in the quick check',
        m.quick and m.quick.get('card') is not None and m.quick['left'] is None,
        [(c.level, c.id) for c in m.cards],
        m.trouble,
    )
    picture_of('13-fixed')
    worst = max(
        abs(g) for f in range(s.frame_start, s.frame_end + 1) if (s.frame_set(f) or True) and (g := gap()) is not None
    )
    expect('on the floor in every frame', worst < 0.03, round(worst, 4))
    bpy.ops.m3ds.do(what='check')
    yield 0.6
    yield from ready()  # the poses are looked at in the background: longer on a busy PC
    expect('asked to compare first', m.compare is not None, m.compare and m.compare['frames'])
    picture_of('14-compare')
    for how in ('beside', 'lines', 'over'):
        press('looking', how)
        yield 0.3
        yield from ready()  # Beside builds the window again
        yield 0.5
        picture_of(f'14-compare-{how}')
        (x0, y0), (x1, y1) = picture.camera_frame(*view())
        wide = view()[0].width
        expect(
            f'{how}: all of it can be seen',
            x0 >= -2 and x1 <= wide + 2 and bpy.context.window_manager.m3ds_side == (how == 'beside'),
            round(x0),
            round(x1),
            wide,
        )
    if short:
        press('compare_back')
        (x0, _), (x1, _) = picture.camera_frame(*view())
        expect(
            'the usual view again',
            x1 - x0 > view()[0].width * 0.6
            and view()[0]
            and look.areas()['view'].spaces.active.shading.type == 'SOLID',
            round(x0),
            round(x1),
        )
        return
    while m.compare:
        press('compare_next')
        yield 0.2
    yield 0.5
    expect('full check runs', m.progress is not None and m.progress['kind'] == 'check', m.trouble)
    yield from ready()
    yield 0.8
    r = m.result or {}
    expect(
        'practice passed',
        r.get('outcome') == 'passed',
        r.get('outcome'),
        r.get('score'),
        [(c.level, c.id) for c in m.cards],
        r.get('left_out'),
        r.get('en'),
    )
    picture_of('15-passed')
    work.compare(True)
    expect('poses already seen are not asked again', m.compare is None and m.progress is not None)
    flow.cancel()
    yield from ready()


play(story(), after=ui.redraw)
