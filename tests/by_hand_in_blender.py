"""Run inside Blender without a window by test_by_hand.py: -- TOOL FOLDER. What a tasker does by hand in Fix: poses, frames, circles, the
camera, with the buttons and with Undo. One CASE line of JSON per story."""

import math
import shutil
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bpy
from mathutils import Matrix, Vector

from job_side import View, card, click, desk, drag, fix_by_hand, play, press, redo, rig, said, turn, undo
from model3d_studio import flow, look, model, picture, texts, work
from model3d_studio.picture import picture_drag, picture_draw
from model3d_studio.scene import pose_tools as P, scene_tools as S
from model3d_studio.ui import editing_ui, ui_parts

wm = bpy.context.window_manager


def far(a, b):
    """How far two poses are apart: the biggest difference of a number"""
    return max(abs(x - y) for k in a for x, y in zip(a[k], b[k]))


def whose(held, poses):
    """The frame whose pose this is, or None"""
    frame = min(poses, key=lambda f: far(held, poses[f]))
    return frame if far(held, poses[frame]) < 1e-4 else None


def hold(m):
    """The pose of the playhead is held, inside the range and outside of it"""
    s = bpy.context.scene
    poses = P.poses_at(rig(), range(s.frame_start, s.frame_end + 1))
    held = {}
    for frame, (first, last) in ((20, (16, 30)), (30, (8, 14)), (5, (6, 12))):
        s.frame_set(frame)
        press('page', 'hold')
        wm.m3ds_from, wm.m3ds_to = first, last
        press('hold_pose')
        held[frame] = [whose(P.poses_at(rig(), (f,))[f], poses) for f in (first, (first + last) // 2, last)]
        press('preview_drop')
        press('page', m.page)
    return {'held': held}


ON_TABLE = Vector((1.35, 0.9, 0.74))
SQUARES = (((-1, -1, 0), (-1, 2, 0)), ((1, -1, 0), (1, 2, 0)), ((-1, 0, 0), (1, 0, 0)), ((-1, 2, 0), (1, 2, 0)))


def seen_from(place):
    """The four lines and two dots of the page Lines, as a video shot from there would have them"""
    s, c = bpy.context.scene, bpy.context.scene.camera
    was, c.matrix_world = c.matrix_world.copy(), place
    bpy.context.view_layer.update()
    lines = [[S.to_picture(s, c, Vector(p)) for p in pair] for pair in SQUARES]
    dots = [S.to_picture(s, c, p) for p in work._person_ends()]
    c.matrix_world = was
    bpy.context.view_layer.update()
    return {'lines': lines, 'dots': dots}


def lines(m):
    """The camera is matched to lines of the video; once that is kept, or the page is left another way, a click chooses again"""
    fix_by_hand('camera')
    out, moved = {}, Matrix.Translation((0.25, -0.2, 0.1)) @ bpy.context.scene.camera.matrix_world
    press('page', 'lines')
    m.lines = seen_from(moved)
    during = click(View(), ON_TABLE), picture_draw._hint(m, wm)
    desk('match')
    out['shown'] = m.preview and m.preview.key
    press('preview_keep')
    out['kept'] = [said(), picture_draw._hint(m, wm), *click(View(), ON_TABLE), m.thing]
    fix_by_hand('camera')
    m.thing = ''
    press('page', 'lines')
    m.page = ''  # as the link to the open problem leaves the page
    out['left'] = [picture_draw._hint(m, wm), *click(View(), ON_TABLE), m.thing]
    return {'during': during, **out}


def ranges(m):
    """What was typed, and where the playhead was, comes back when a change is not kept, also after more tries; kept, it stays"""
    s = bpy.context.scene
    out = {}

    def now():
        return [wm.m3ds_from, wm.m3ds_to, s.frame_current]

    for page, what, arg in (
        ('smooth', 'smooth_range', ''),
        ('smooth', 'smooth_jitter', ''),
        ('pin', 'pin', 'foot_ik.L'),
        ('hold', 'hold_pose', ''),
        ('feet', 'feet_range', ''),
    ):
        fix_by_hand()
        s.frame_set(20)
        press('page', page)
        wm.m3ds_from, wm.m3ds_to = (30, 44) if page == 'feet' else (10, 22)
        tries = [now()]
        for _ in range(2):
            press(what, arg)
            shown = sorted(m.preview.facts['frames'])
            tries.append([wm.m3ds_from, wm.m3ds_to, shown[0], shown[-1]])
            if page in ('smooth', 'pin'):  # made again on the same frames: they grow and shrink no more
                desk('range')
                tries.append([wm.m3ds_from, wm.m3ds_to, min(m.preview.facts['frames']), max(m.preview.facts['frames'])])
            press('preview_drop')
            tries.append(now())
        out[what] = tries
    # the fix of a problem shows which frames changed; another try, and then not kept
    fix = []
    for ending in ('preview_drop', 'preview_keep'):
        press('quick_check')
        m.card = next(i for i, c in enumerate(m.cards) if c.fix == 'feet_on_floor')
        s.frame_set(7)
        wm.m3ds_from, wm.m3ds_to = 3, 9
        press('fix', 'feet_on_floor')
        changed = sorted(m.preview.facts['frames'])
        fix.append(now())
        if ending == 'preview_drop':
            press('preview_wider')
            press(ending)
            fix.append(now())
    press('preview_keep')
    return {'tries': out, 'fix': fix, 'changed': [changed[0], changed[-1]], 'kept': [wm.m3ds_from, wm.m3ds_to]}


def hand():
    return rig().matrix_world @ rig().pose.bones['hand_ik.L'].head


def outside(m):
    """The playhead after the end of the shot: nothing can be kept there, and it is said why. What stands still may change all the same"""
    s, end = bpy.context.scene, bpy.context.scene.frame_end
    s.frame_set(end)
    press('drop_pose')  # the last key is before the end: a pose kept after it would bend the last frames
    s.frame_set(end - 3)
    press('copy_pose')
    camera, view = s.camera, View()

    def shot():
        poses = P.poses_at(rig(), range(s.frame_start, end + 1))
        path = []
        for f in range(s.frame_start, end + 1):
            s.frame_set(f)
            path.append((*(x for row in camera.matrix_world for x in row), camera.data.lens))
        s.frame_set(end + 6)
        return poses, path

    def bent(name):
        poses, path = shot()
        out[name] = [
            said(),
            max(far(poses[f], was[0][f]) for f in poses) < 1e-6,
            max(abs(a - b) for p, q in zip(path, was[1]) for a, b in zip(p, q)) < 1e-6,
        ]
        m.said = None

    out, was = {}, shot()
    out['a circle can be dragged'] = drag(view, 'hand_ik.L', hand(), (80, 60))
    bent('circle')
    for what, arg in (
        ('save_pose', ''),
        ('paste_pose', ''),
        ('ready_pose', 'sit'),
        ('mirror_pose', ''),
        ('feet_here', ''),
        ('sit_here', ''),
    ):
        press(what, arg)
        bent(what)
    wm.studio_handle, wm.studio_axis = 'hand_ik.L', 'up'
    desk('nudge', 1)
    bent('nudge')
    wm.m3ds_place = 'here'
    for what in ('turn_person', 'nudge_person'):
        press(what, 'left')
        bent(what)
    pages, m.cards = {}, []  # no problem to take the frames from
    for page in ('hold', 'smooth', 'walk'):
        press('page', page)
        pages[page] = [wm.m3ds_from, wm.m3ds_to]
    # a camera that stands still is the same on every frame; one with keys is not
    fix_by_hand('camera')
    height = camera.location.z
    wm.m3ds_cam_height += 0.4
    work.camera_rest(True)
    still = [said(), round(camera.location.z - height, 3)]
    S._camera_keys(camera, {f: camera.matrix_world.copy() for f in (1, 24, end - 6)}, {})
    was = shot()
    wm.m3ds_span = 'here'
    wm.m3ds_cam_height += 0.4
    work.camera_rest(True)
    bent('camera number')
    press('save_camera')
    bent('save_camera')
    out['an arrow can be dragged'] = drag(view, 'arrow:x', S.box_of(bpy.data.objects['table_top'])[0], (80, 0))
    bent('camera arrow')
    # a pose left there by an earlier version can still be taken away
    fix_by_hand()
    P.commit(rig(), end + 6, P.values(rig()))
    press('drop_pose')
    return {'refused': out, 'pages': pages, 'still': still, 'taken away': [said(), P.pose_frames(rig())[-1] < end]}


def steps(m):
    """An edit, then Right and Left: Ctrl+Z undoes the edit and leaves the playhead where it is, Ctrl+Shift+Z brings it back"""
    s = bpy.context.scene
    look._watch = True
    s.frame_set(20)
    before = P.values(rig())
    press('ready_pose', 'sit')

    def go(by, times=1, end=False):
        with bpy.context.temp_override(window=wm.windows[0]):
            for _ in range(times):
                bpy.ops.m3ds.frame('EXEC_DEFAULT', True, by=by, end=end)  # True: with the step a key would make
        return bpy.context.scene.frame_current

    def now():
        s = bpy.context.scene
        here = s.frame_current
        sits = far(P.poses_at(rig(), (20,))[20], before) > 1e-3
        return [here, sits, bpy.ops.ed.redo.poll()]

    out = {'edited': [go(1, 5), *now()[1:]], 'told': [said()]}
    undo()
    out['undone'] = now()
    out['told'].append(said())
    go(1, 3)
    out['redo is still there'] = now()
    redo()
    out['done again'] = now()
    out['ends'] = [go(1, 40), go(-1, 60), go(1, end=True), go(-1, end=True)]
    s = bpy.context.scene
    s.frame_set(s.frame_end + 6)
    out['back into the shot'] = go(-1)
    look._watch = False
    return out


def number(m):
    """A camera number is changed and Ctrl+Z pressed at once, before the change became a step: it alone is undone, now and later, and
    Ctrl+Shift+Z brings it back. For a camera that stands still and for one with keys"""
    out, look._watch = {}, True

    def path():
        s, c = bpy.context.scene, bpy.context.scene.camera
        here, places = s.frame_current, []
        for f in range(s.frame_start, s.frame_end + 1):
            s.frame_set(f)
            places.append(c.matrix_world.translation.z)
        s.frame_set(here)
        return places

    def same(a, b):
        return max(abs(x - y) for x, y in zip(a, b)) < 1e-5

    for kind in ('still', 'moving'):
        if kind == 'moving':
            camera = bpy.context.scene.camera
            S._camera_keys(
                camera,
                {f: Matrix.Translation((0, 0, 0.005 * f)) @ camera.matrix_world for f in range(1, 49, 2)},
                {},
            )
            work.step('A camera with keys')
            wm.m3ds_span = 'near'
        fix_by_hand()
        bpy.context.scene.frame_set(20)
        standing = P.values(rig())
        press('ready_pose', 'sit' if kind == 'still' else 'kneel')
        fix_by_hand('camera')
        bpy.context.scene.frame_set(24)
        first = path()
        wm.m3ds_cam_height += 0.4
        work.camera_rest(True)
        second = path()
        wm.m3ds_cam_height += 0.1
        undo()
        undone = path()
        time.sleep(0.7)
        flow._tick_once()  # the moment at which a change that waits becomes a step
        later = path()
        out[kind] = {'only the last': same(undone, second), 'and it stays': same(later, second)}
        redo()
        out[kind]['done again'] = round(path()[23] - second[23], 3)
        undo()
        undo()
        out[kind]['the one before'] = same(path(), first)
        out[kind]['the pose stays'] = far(P.poses_at(rig(), (20,))[20], standing) > 1e-3
        wm.m3ds_cam_height += 0.1
        redo()  # there is nothing to do again after a new change
        out[kind]['nothing to do again'] = round(path()[23] - first[23], 3)
    look._watch = False
    return out


class Strip:
    """The timeline, with 20 pixels a frame"""

    area = SimpleNamespace(type='DOPESHEET_EDITOR')
    region = SimpleNamespace(
        height=100,
        view2d=SimpleNamespace(
            region_to_view=lambda x, y: (x / 20, y), view_to_region=lambda f, y, clip=True: (f * 20, y)
        ),
    )

    def click(self, frame):
        """A click on this frame -> the number of the problem worked on then, and the playhead"""
        self.scene, op = bpy.context.scene, picture.M3DS_OT_range
        if op.poll(self):
            op.invoke(None, self, SimpleNamespace(mouse_region_x=frame * 20, mouse_region_y=10))
        return [model.now.card, bpy.context.scene.frame_current]


def in_hand(m):
    """ "Edit manually" goes on with the problem that was open: the picture, From and To, P, N and the red frames of the timeline"""
    s, out = bpy.context.scene, {}
    look._watch = True
    press('quick_check')

    def seen(frame):
        s.frame_set(frame)
        gap = picture._gap(bpy.context)
        return [gap and round(gap[0] * 100), picture._range()]

    def offered(*pages):
        found = {}
        for page in pages:
            press('page', page)
            found[page] = [wm.m3ds_from, wm.m3ds_to]
            press('page', page)
        return found

    def off():
        """The frames on which the person does not stand on the floor"""
        root, found = picture.person()[0], []
        for f in range(s.frame_start, s.frame_end + 1):
            s.frame_set(f)
            if abs(P.gap(s, root, S.people_names())) > 0.02:
                found.append(f)
        return found

    out['in the list'] = seen(36)
    bpy.ops.m3ds.step(n=3)
    out['by hand'] = seen(36)
    out['a frame that is right'] = seen(12)
    s.frame_set(38)
    out['offered'] = offered('feet', 'pin', 'smooth', 'hold', 'walk')
    out['off the floor'] = off()
    press('page', 'feet')
    press('feet_range')
    press('preview_keep')
    out['and after These frames'] = off()

    # several problems, the third a note; the fourth is about somebody else
    m.people.append(model.Person('人物_B', 'B'))
    m.cards = [card('contact', [34, 35]), card('limb_snap', [20]), card('foot_slide', [5, 6, 7, 40, 41], level='warn')]
    m.cards.append(card('person_jump', [30], who='人物_B'))

    def next_one(back=False):
        if picture.M3DS_OT_problem.poll(bpy.context):
            bpy.ops.m3ds.problem(back=back)
        return [m.card, s.frame_current, m.asked]

    def open_in_list(i):
        m.card, m.step, m.issues, m.asked, m.page = i, 3, True, 0, ''
        bpy.ops.m3ds.step(n=3)

    open_in_list(1)
    s.frame_set(9)
    out['a jump'] = offered('smooth')
    out['N'] = [next_one(), next_one(), next_one(), next_one(), next_one(True)]
    open_in_list(1)
    out['clicks'] = [Strip().click(34), Strip().click(35), Strip().click(6), Strip().click(12)]
    press('page', 'pin')
    at_page = [wm.m3ds_from, wm.m3ds_to]
    s.frame_set(44)
    press('page', 'pin')
    press('page', 'pin')
    out['From and To of a note taken'] = [at_page, [wm.m3ds_from, wm.m3ds_to]]
    next_one(True)
    out['and of the one before, on the open page'] = [m.page, wm.m3ds_from, wm.m3ds_to]
    m.page = ''

    # what is not worked on any more, and what never was
    s.frame_set(24)
    open_in_list(2)
    m.asked = 1
    out['another person'] = [picture._range(), offered('pin')]
    m.cards = m.cards[:3]
    out['another person without a problem'] = [picture._range(), offered('pin')]
    m.asked, m.card, m.cards = 0, 0, m.cards[2:]
    out['the same note'] = picture._range()
    m.cards = [card('foot_slide', [5, 6, 7, 40, 41], level='warn')]
    out['a note nobody opened'] = [picture._range(), offered('pin')]
    press('page', 'place')
    press('fix', 'compare')
    out['compared from the page Place'] = m.compare is not None
    look._watch = False
    return out


def playing(m):
    """A circle is taken while the frames of the range play slowly: they stand still, and the pose is saved on the frame it was taken on"""
    s, ticks, register = bpy.context.scene, [], bpy.app.timers.register
    wm.m3ds_from, wm.m3ds_to = 10, 30
    s.frame_set(20)
    bpy.app.timers.register = lambda call, **_: ticks.append(
        call
    )  # Blender runs none without a window: here they are run by hand
    try:
        desk('speed', 0.25)
    finally:
        bpy.app.timers.register = register

    def play_on(steps):
        for _ in range(steps):
            ticks[-1]()

    play_on(6)
    taken, shot = s.frame_current, range(s.frame_start, s.frame_end + 1)
    was, saved = P.poses_at(rig(), shot), P.pose_frames(rig())
    hand = rig().matrix_world @ rig().pose.bones['hand_ik.L'].head
    drag(View(), 'hand_ik.L', hand, (50, 40), during=lambda: play_on(8))
    now = P.poses_at(rig(), shot)
    return {
        'told': [said(), m.said[1]],
        'taken on': [taken, s.frame_current],
        'saved on': sorted(set(P.pose_frames(rig())) ^ set(saved)),
        'moved there': far(was[taken], now[taken]) > 1e-2,
        'plays': m.play_range is not None,
    }


def pins(m):
    """A pinned hand says so in the picture, on every frame, and there is a button to let it go; until then it is not dragged away"""
    s, out, signs, ways, offered = bpy.context.scene, {}, [], [], []
    s.frame_set(20)
    wm.studio_handle = 'hand_ik.L'
    desk('pin')
    picture._width = lambda text, size: 100
    picture._text = lambda x, y, text, *more: signs.append(text)
    picture._tris = lambda *shapes: None
    picture._line = lambda points, *more: ways.append((points[1] - points[0]).length)
    editing_ui.act = lambda layout, key, what, arg='', text='', **more: offered.append([what, arg, text])

    def hand():
        return rig().matrix_world @ rig().pose.bones['hand_ik.L'].head

    def shown(frame):
        """What is said in the picture on a frame, whether a line goes from the hand to its place, and what the strip offers"""
        s.frame_set(frame)
        signs.clear()
        ways.clear()
        offered.clear()
        picture._draw_pins(View().region, View().region_data)
        editing_ui.tools(MagicMock(), bpy.context, m)
        return [*signs, bool(ways), *offered]

    def dragged(**keys):
        was = hand()
        return [drag(View(), 'hand_ik.L', was, (60, 40), **keys), said(), round((hand() - was).length, 3)]

    out['on its frame'], out['on another'] = shown(20), shown(5)
    s.frame_set(20)
    out['dragged'], out['turned'] = dragged(), dragged(ctrl=True)
    desk('nudge', 1)
    out['nudged'] = said()
    told = []
    ui_parts.paragraph = lambda layout, context, text, **more: told.append(text)
    ui_parts.said(MagicMock(), View())
    out['it says'] = told
    m.people.append(model.Person('人物_B', 'B'))
    m.asked = 1
    out['of another person'] = shown(20)
    m.asked = 0
    press('unpin', 'hand_ik.L')
    out['let go'] = [*shown(20), dragged()[:2]]
    return out


def cuts(m):
    """With camera cuts a camera chosen or added is used from one cut to the next, and Undo gives the one before back"""
    s, first = fix_by_hand('camera') and bpy.context.scene, bpy.context.scene.camera
    press('use_camera', first.name)
    out = {'without cuts': m.said}
    for name in ('Camera_B', 'Camera_C'):
        s.collection.objects.link(bpy.data.objects.new(name, first.data.copy()))
    b, c = bpy.data.objects['Camera_B'], bpy.data.objects['Camera_C']
    c.hide_render = True  # Blender passes over the marker of a camera that is hidden in the render
    for frame, camera in ((5, first), (12, c), (24, b), (40, first)):
        s.timeline_markers.new(f'cut {frame}', frame=frame).camera = camera
    work.step('Cuts')

    def used():
        """[first frame, camera] of each stretch, as Blender goes through the shot"""
        scene, found = bpy.context.scene, []
        for f in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(f)
            if not found or found[-1][1] != scene.camera.name:
                found.append([f, scene.camera.name])
        return found

    out['before'] = used()
    s.frame_set(20)
    press('use_camera', 'Camera_C')
    out['chosen'] = [m.said, used()]
    undo()
    out['undone'] = used()
    bpy.context.scene.frame_set(30)
    press('add_camera')
    new = bpy.context.scene.camera.name
    out['added'] = [m.said, used(), new]
    bpy.context.scene.frame_set(48)
    press('use_camera', new)
    out['the last'] = [m.said, used()]
    return out


def behind(m):
    """With camera cuts the video stands behind every camera the cuts name, as strong as it is asked for. None of it is in the file"""
    s, first = bpy.context.scene, bpy.context.scene.camera
    flow.hide_video()
    for name in ('Camera_B', 'Camera_C'):
        s.collection.objects.link(bpy.data.objects.new(name, first.data.copy()))
    for frame, camera in ((1, first), (24, bpy.data.objects['Camera_B'])):
        s.timeline_markers.new(f'cut {frame}', frame=frame).camera = camera

    def seen():
        cameras = (bpy.data.objects[name].data for name in (first.name, 'Camera_B', 'Camera_C'))
        return [[(b.image.name, round(b.alpha, 2)) for b in c.background_images if b.image] for c in cameras]

    flow.show_video()
    wm.m3ds_video = 70
    out = {'shown': seen()}
    model.now.unsaved = True
    out['saved'] = [flow.save(), seen()]
    copy = shutil.copyfile(
        flow.job.blend, flow.job.blend.with_name('copy.blend')
    )  # Blender does not read from the open file
    with bpy.data.libraries.load(str(copy)) as (there, _):
        out['in the file'] = [name for name in there.images if name.startswith(flow.VIDEO)]
    return out


class Half:
    """The image editor beside the camera view, as far as Studio asks it. Like Blender's own, it shows what is put in in its full size"""

    def __init__(self):
        self.image_user, self.zoom, self._image = SimpleNamespace(), (1.0, 1.0), None

    image = property(lambda self: self._image, lambda self, image: self._put(image))
    zoom_percentage = property(lambda self: self.zoom[0] * 100, lambda self, size: self._size(size / 100))

    def _put(self, image):
        self._image, self.zoom = image, (1.0, 1.0)

    def _size(self, size):
        self.zoom = (size, size)


def beside(m):
    """Side by side: the video stays as large as it was over a save, and over an undo, which takes it out of its half"""
    half, out = Half(), {}
    area = SimpleNamespace(type='IMAGE_EDITOR', spaces=SimpleNamespace(active=half), tag_redraw=int)

    def now():
        return [getattr(half.image, 'name', half.image), round(half.zoom[0], 3)]

    with patch.object(look, 'main_window', lambda: SimpleNamespace(screen=SimpleNamespace(areas=[area]))):
        look.side_by_side(True)
        look.link_video()
        half.zoom_percentage = 25  # fitted
        out['shown'] = now()
        model.now.unsaved = True
        out['saved'] = [flow.save(), *now()]
        for key in ('undone', 'done again'):
            flow._before_undo()
            half.image = None
            flow._after_undo()
            out[key] = now()
        half.zoom_percentage = 60  # closer, by hand
        model.now.unsaved = True
        out['closer, saved'] = [flow.save(), *now()]
        look.side_by_side(False)
        half.image = 'a picture of their own'
        half.zoom_percentage = 40
        model.now.unsaved = True
        out['one view, saved'] = [flow.save(), *now()]
        flow._before_undo()
        flow._after_undo()
        out['one view, undone'] = now()
    return out


def earlier(m):
    """One frame earlier or later, where a pose is saved and where none is"""
    out = {}
    for where, frame in (('no pose', 20), ('a pose', 12)):
        bpy.context.scene.frame_set(frame)
        desk('single', -1)
        saved = P.pose_frames(rig())
        out[where] = [said(), m.trouble, m.preview and m.preview.key, 11 in saved, 12 in saved]
        press('preview_drop')
    return out


def notes(m):
    """What was noted while comparing is done once that pose matches, or all of them do; what was noted elsewhere stays open"""
    out = {}
    wm.studio_note = 'the lamp'
    desk('bookmark')
    flow.save()
    work.compare(False)
    turn()
    first, second = m.compare['frames'][:2]

    def left():
        return [[x['frame'], x['kind']] for x in m.local['bookmarks'] if not x['done']]

    press('compare_fix', 'people')
    out['differs'] = [[f - first for f, _ in left()[1:]], m.in_hand]
    press('compare_go_on')
    press('compare_fix', 'camera')
    press('compare_go_on')
    out['and again'] = [len(left()), m.compare['frames'][m.compare['i']] == first]
    press('compare_next')
    out['it matches'] = left()
    desk('unclear')
    press('compare_fix', 'people')
    out['the next two'] = [kind for _, kind in left()]
    bpy.context.scene.frame_set(second + 1)
    work.record.add_note('', 'adjust')  # noted on a frame beside the pose
    press('compare_go_on')
    asked = 0
    while m.compare and asked < 50:
        press('compare_next')
        asked += 1
    out['all match'] = [said(), left(), work.poses_to_compare()]
    return out


class Circle:
    """A circle of the picture as Blender holds one: placed, drawn, asked for the pointer"""

    is_highlight = False
    locals().update(
        (k, v) for k, v in vars(picture.M3DS_GT_handle).items() if k in ('_place', '_wanted', 'draw', 'test_select')
    )


def small(m):
    """The circles of a person who is large, smaller and very small in the picture, and when an elbow or a knee has one"""
    bpy.context.scene.frame_set(4)  # both arms hang
    hips, rings, names, again = rig().matrix_world @ rig().pose.bones['pelvis'].head, [], [], []

    def placed(high, aside=0):
        """A view in which somebody 1.75 m tall is this many px high, and the circles in it"""
        back = hips - Vector((aside, 1.75 * 500 * 50 / 18 / high, 0))
        view = View(Matrix.Translation(back) @ Matrix.Rotation(math.radians(90), 4, 'X'))
        view.region.tag_redraw = lambda: again.append(1)
        group = SimpleNamespace(gizmos=SimpleNamespace(new=lambda kind: Circle()))
        group.add = lambda *what: picture._Handles.add(group, *what)
        picture.M3DS_GGT_handles.setup(group, view)
        picture.M3DS_GGT_handles.draw_prepare(group, view)
        return view, {g.bone: g for g in group.handles}

    def taken(at):
        """The part whose circle a press there takes: Blender asks one after the other"""
        return next((bone for bone, g in circles.items() if g.test_select(view, at) == 0), None)

    def room(bone, at):
        """The px round a circle from which it is taken"""
        near = range(-24, 25, 2)
        return 4 * sum(taken((at.x + x, at.y + y)) == bone for x in near for y in near)

    def drawn():
        parts = []
        for bone, g in circles.items():
            rings.clear()
            g.draw(view)
            parts += [bone] if rings else []
        return parts

    def name():
        """Where the name of the right hand stands while it is held: over the person, or on which side of them"""
        circles['hand_ik.R'].held = True
        circles['hand_ik.R'].draw(view)
        circles['hand_ik.R'].held = None
        xs, (x, text) = [g._place()[0].x for g in circles.values()], names[-1]
        return 'right' if x > max(xs) else 'left' if x + 7 * len(text) + 20 < min(xs) else 'over'

    def joints(at):
        """The elbows and knees with a circle while the pointer is there; did the view know that it must be drawn again"""
        again.clear()
        taken(at)
        return [[bone for bone in drawn() if bone in P.BENDS], bool(again)]

    out, nothing = {}, lambda *a, **k: None
    with (
        patch.multiple(picture, _circle=lambda *a: rings.append(a) or [], _fill=nothing, _line=nothing),
        patch.multiple(
            picture, _text=lambda x, y, text, *a: names.append((x, text)), _width=lambda text, size: 7 * len(text)
        ),
        patch.object(picture_drag, 'gpu'),
        patch.object(look, 'px', lambda n: n),  # Blender has no text size without a window
    ):
        for person, high in (('large', 370), ('half as high', 185), ('tiny', 60)):
            view, circles = placed(high)
            away, spots = (1000, 600), {bone: g._place()[0] for bone, g in circles.items()}
            out[person] = {
                'radius': circles['hand_ik.R']._place()[1],
                'room': min(room(bone, at) for bone, at in spots.items()),
                'another is taken at': [bone for bone, at in spots.items() if taken(at) != bone],
            }
            taken(away)
            out[person]['drawn'] = len(drawn())
            out[person]['name'] = name()
        view, circles = placed(185, 4)
        out['near the right edge'] = name()
        view, circles = placed(370)
        elbow = circles['forearm.R']._place()[0]
        wm.studio_handle = 'chest'
        out['joints'] = [joints(at) for at in (away, (elbow.x, elbow.y + 25), away)]
        for chosen in ('foot_ik.L', 'forearm.R'):
            wm.studio_handle = chosen
            out['joints'].append(joints(away)[0])
    return out


def feet_below(m):
    """A near shot: the feet are below the picture. The circle of the whole person waits at the edge, and carries them as if it were there"""
    px, look.px = look.px, lambda n: n  # without a window Blender has no size for its circles
    hips = lambda: rig().matrix_world @ rig().pose.bones['pelvis'].head  # noqa: E731
    eye = Matrix.Translation(hips() + Vector((0, -1.6, 0.1))) @ Matrix.Rotation(math.radians(90), 4, 'X')

    def whole(view):
        """The circle of the whole person in that view: (where it is, the way to its own spot, where its line goes)"""
        group = SimpleNamespace(gizmos=SimpleNamespace(new=lambda kind: SimpleNamespace()))
        group.add = lambda *what: picture._Handles.add(group, *what)
        picture.M3DS_GGT_handles.setup(group, view)
        picture.M3DS_GGT_handles.draw_prepare(group, view)
        g = next(g for g in group.handles if g.bone == 'master')
        return g.matrix_basis.translation.xy, g.off, g.origin

    view = View(eye)
    at, way, line = whole(view)

    def carried(start, by, off=None):
        before = hips()
        drag(view, 'master', start, by, off=off)
        moved = [round(v, 3) for v in hips() - before]
        undo()
        return moved

    out = {
        'its own spot': round((at + way).y),
        'the circle': [round(v) for v in at],
        'a line': (line - at - way).length < 0.01,
    }
    out['carried'] = [[carried(at, by, way), carried(at + way, by)] for by in ((100, 0), (0, 30))]
    far, way, line = whole(View(Matrix.Translation((0, -4, 0)) @ eye))
    out['the feet are in the picture'] = [0 < far.y < 600, round(way.length), line is None]
    aside, *_ = whole(View(Matrix.Translation((3, 0, 0)) @ eye))
    out['out of sight'] = 0 < aside.x < 1000
    look.px = px
    return out


def keys_card(m):
    """The list of keys that was asked for, over pictures of several sizes: does the card stay in the picture and under its button, its words
    in the card, and which rows are there"""
    px, language, words, plate, out = look.px, texts.language, [], [], {}
    write = lambda x, y, text, size, colour: words.append((x, y, text, size))  # noqa: E731
    with (
        patch.multiple(picture, _fill=lambda points, colour: plate.extend(points), _line=lambda *a, **k: None),
        patch.multiple(picture_draw, _words=write, _ring=lambda *a: None),
    ):
        for name, (wide, high, scale, rings) in {
            'a laptop': (984, 585, 1, True),
            'its room': (984, 585, 1, False),
            'large text': (1106, 690, 1.5, True),
            'side by side': (460, 540, 1, True),
            'side by side, large text': (390, 480, 1.5, True),
        }.items():
            look.px = lambda n, scale=scale: n * scale
            for texts.language in ('zh', 'en'):
                words.clear(), plate.clear()
                region = SimpleNamespace(width=wide, height=high)
                button = picture._top_right(region, bpy.context.scene)[2][1]
                picture_draw._draw_legend(region, 'right', rings, button - 8 * scale)
                (left, low), (right, top) = map(min, zip(*plate)), map(max, zip(*plate))
                (_, _, title, _), *lines = words
                said = ''.join(text for _, _, text, _ in lines).replace(' ', '')
                out[f'{name}, {texts.language}'] = {
                    'in the picture': left >= 0 and right <= wide and low >= 0 and top < button,
                    'in the card': all(
                        left < x and x + picture._width(text, size) < right and low < y < top - 14 * scale
                        for x, y, text, size in lines
                    ),
                    'rows': [
                        k for k in (*picture_draw.RINGS, *picture_draw.KEYS) if texts.t(k).replace(' ', '') in said
                    ],
                }
    look.px, texts.language = px, language
    return {'all': [*picture_draw.RINGS, *picture_draw.KEYS], 'of the circles': [*picture_draw.RINGS], 'cards': out}


play(
    hold,
    lines,
    ranges,
    outside,
    steps,
    number,
    in_hand,
    playing,
    pins,
    cuts,
    behind,
    beside,
    earlier,
    notes,
    small,
    feet_below,
    keys_card,
)
