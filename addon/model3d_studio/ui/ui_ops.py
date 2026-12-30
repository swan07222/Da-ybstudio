"""ui.py's buttons: the operators of the four screens, what they do, the view and the tool's language."""

from __future__ import annotations

import contextlib
import math
import time

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from mathutils import Euler, Vector

from .. import cards, checks, flow, look, model, texts
from ..scene import people, pose_tools
from ..flow import redraw
from ..packcheck import Stop
from ..texts import Told, t
from .. import ui


# ---------- Buttons ----------


def ask(operator, context, event, key, **values):
    """Blender's question before a press goes on to execute: the texts key (title), key_about and key_go (the button)"""
    return context.window_manager.invoke_confirm(
        operator,
        event,
        title=t(key, **values),
        message=t(key + '_about'),
        confirm_text=t(key + '_go'),
        translate=False,
    )


class M3DS_OT_step(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.step', 'Step', {'INTERNAL'}
    n: IntProperty()
    why: StringProperty()  # the text of the tip, for a button that is more than its step

    @classmethod
    def description(cls, context, properties):
        """What this step is for, or why it cannot be opened yet (a step ahead is grey; hovering says what comes first)"""
        return t(properties.why) if properties.why else step_tip(properties.n)

    def execute(self, context):
        m = model.now
        if not flow.can_change():
            self.report({'INFO'}, t('step_wait_busy'))
            return {'CANCELLED'}
        if not (flow.before_switch() if self.n == 1 else flow.keep_names()):
            return {'CANCELLED'}
        if self.n == 1 and context.window_manager.m3ds_side:
            context.window_manager.m3ds_side = False
        if self.n <= m.reached or self.n == m.step + 1:
            if m.showing_cards:  # the tools go on with the problem that was open
                m.by_hand = m.open_card
            m.step, m.reached, m.open, m.trouble = self.n, max(m.reached, self.n), '', None
            m.issues = False
            m.asks_video = m.asks_same = m.helped = ''
            if m.compare:  # the picture stands as the comparison left it: beside the video, or only lines
                from .. import work

                work._leave_compare()
            m.page, m.said, m.compare, m.lines, m.placing, m.help = '', None, None, None, '', False
            flow.refresh()
        show_card() if m.showing_cards else mark_person(m.step == 2)
        redraw()
        return {'FINISHED'}


def next_language():
    codes = list(texts.LANGUAGES)
    return codes[(codes.index(texts.language) + 1) % len(codes)]


class M3DS_OT_language(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.language', 'Language', {'INTERNAL'}
    tip = 'language'
    code: StringProperty()

    @classmethod
    def description(cls, context, properties):
        other = properties.code or next_language()
        return t('language_tip', now=texts.LANGUAGES[texts.language], other=texts.LANGUAGES.get(other, other))

    def execute(self, context):
        texts.choose(self.code or next_language())
        use_language()
        flow.use_language(texts.language)
        redraw()
        return {'FINISHED'}


class M3DS_OT_advanced(Told, bpy.types.Operator):
    """Blender as it is, for those who know it; the button in the top bar leads back"""

    bl_idname, bl_label, bl_options = 'm3ds.advanced', 'Full Blender', {'INTERNAL'}
    tip = 'advanced_about'

    def invoke(self, context, event):
        """A pressed button asks first; a script (bpy.ops.m3ds.advanced()) goes straight to execute"""
        if not flow.can_change():
            return {'CANCELLED'}
        return context.window_manager.invoke_confirm(
            self, event, title=t('full_title'), message=t('full_warn'), confirm_text=t('full_go'), translate=False
        )

    def execute(self, context):
        if not flow.can_change():
            return {'CANCELLED'}
        look.full(context.window)
        redraw()
        return {'FINISHED'}


class M3DS_OT_simple(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.simple', 'Simple view', {'INTERNAL'}

    def execute(self, context):
        from .. import work

        look.simple()
        work.look_outside()
        if flow.job:
            from ..work import desk

            if people.quaternions(p.object for p in model.now.people):  # a rig may have been changed over there
                model.now.unsaved = True
            desk.audit()
        return {'FINISHED'}


class M3DS_OT_shot(Told, bpy.types.Operator):
    """Open a recent file"""

    bl_idname, bl_label, bl_options = 'm3ds.shot', 'Shot', {'INTERNAL'}
    n: IntProperty()

    def execute(self, context):
        if not flow.can_change() or not 0 <= self.n < len(model.now.shots):
            return {'CANCELLED'}
        model.now.shot = self.n
        open_at()
        redraw()
        return {'FINISHED'}


class M3DS_OT_card(Told, bpy.types.Operator):
    """Open a card, or its How to or Details"""

    bl_idname, bl_label, bl_options = 'm3ds.card', 'Card', {'INTERNAL'}
    n: IntProperty()
    open: StringProperty()

    def execute(self, context):
        m = model.now
        if self.open == 'others':  # the list of problems that do not come from the tasker's work: open or closed
            m.show_others = not m.show_others
            if not m.show_others and 0 <= m.card < len(m.cards) and cards.section(m.cards[m.card]) == 'other':
                m.card = next((i for i, c in enumerate(m.cards) if cards.section(c) != 'other'), m.card)
            redraw()
            return {'FINISHED'}
        if self.open == 'copy':  # the problem in words for the coordinator, on the clipboard
            if 0 <= self.n < len(m.cards):
                also = [m.cards[j] for j in ui.related(m.cards).get(self.n, [])]
                context.window_manager.clipboard = ui.coordinator_text(m, m.cards[self.n], also)
                m.copied_card = m.cards[self.n].id
            redraw()
            return {'FINISHED'}
        changed = self.n != m.card
        if changed:
            m.copied_card = None
            m.helped = ''
        m.open = '' if self.n == m.card and m.open == self.open else self.open
        m.card = self.n
        if changed and m.showing_cards and m.cards:
            m.shown = False
            if m.zoomed:
                through_camera(True)
            show_card()
        redraw()
        return {'FINISHED'}


class M3DS_OT_show(Told, bpy.types.Operator):
    """Go to the worst frame of the open card, look through the camera and outline the body part. near: closer to it too; else the whole
    picture stays"""

    bl_idname, bl_label, bl_options = 'm3ds.show', 'Show me', {'INTERNAL'}
    near: BoolProperty(default=True)

    def execute(self, context):
        m = model.now
        show_card()
        context.window_manager.m3ds_view = 'camera'
        through_camera(True)
        point = problem_point()
        if point is not None:
            if self.near:
                zoom_to(point, whole())
            m.flash = (point, time.monotonic())
            if not bpy.app.timers.is_registered(_flashing):  # a second press only starts the flash again
                bpy.app.timers.register(_flashing, first_interval=0.04)
        m.shown = True
        redraw()
        return {'FINISHED'}


class M3DS_OT_whole(Told, bpy.types.Operator):
    """The whole camera picture again"""

    bl_idname, bl_label, bl_options = 'm3ds.whole', 'Whole picture', {'INTERNAL'}

    def execute(self, context):
        through_camera(True)
        redraw()
        return {'FINISHED'}


FLASH = 1.6  # seconds


def _flashing():
    m = model.now
    view = look.areas().get('view')
    if view:
        view.tag_redraw()
    if not m.flash or time.monotonic() - m.flash[1] > FLASH:
        m.flash = None
        return None
    return 0.04


def _meshes(name):
    """What is seen of this person"""
    root = bpy.data.objects.get(name or '')
    return [o for o in ((root, *root.children_recursive) if root else ()) if o.type == 'MESH' and not o.hide_render]


def _corners(objects):
    """The corners of the boxes round these objects as they stand now, in the world"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    return [e.matrix_world @ Vector(c) for e in (o.evaluated_get(depsgraph) for o in objects) for c in e.bound_box]


def _about(card):
    """The body part or the thing a card is about, else None"""
    return bpy.data.objects.get(f'{card.who}_{card.part}') or bpy.data.objects.get(card.object or '')


def problem_point():
    """Where in the world the open card's problem is: its body part, the gap under the feet, or the middle of the person"""
    from ..picture import _gap

    m = model.now
    card = m.open_card if m.showing_cards else None
    if card is None:
        return None
    gap = _gap(bpy.context)
    if gap:
        return gap[1]
    part = _about(card)
    points = _corners([part] if part and part.type == 'MESH' else _meshes(card.who)[:20])
    return sum(points, Vector()) / len(points) if points else None


def whole():
    """The corners of what stays in view while Show me goes closer: the whole person, so that it is plain who it is, else the thing"""
    card = model.now.open_card
    return _corners(_meshes(card.who) or [o for o in (_about(card),) if o and o.type == 'MESH'])


NEAR, FAR = 2.2, 0.4  # Show me goes so much closer at most, or away, when the problem is outside the picture
EDGE = 0.07  # of the view stays free on each side


def closer(box, point, view, frame):
    """(how much closer, what stands in the middle) to look at the point with the whole box in view. box (x0, y0, x1, y1), point and the
    middle are places in the camera's picture (0 to 1), view and frame the sizes of the view and of the whole picture in it"""
    sides = [(min(box[k], point[k]), max(box[k + 2], point[k]), view[k], frame[k]) for k in (0, 1)]
    times = min(NEAR, *(room * (1 - 2 * EDGE) / max(1e-6, (b - a) * size) for a, b, room, size in sides))
    middle = []
    for p, (a, b, room, size) in zip(point, sides):
        half = room * (0.5 - EDGE) / (size * times)  # of what is seen then
        middle.append(min(max(p, b - half), a + half))
    return times, middle


def _box(scene, points):
    """What these places in the world take up of the camera's picture: (x0, y0, x1, y1) in it, the whole of it when that is not plain"""
    from bpy_extras.object_utils import world_to_camera_view

    seen = [world_to_camera_view(scene, scene.camera, p) for p in points]
    if not seen or min(p.z for p in seen) <= 0:
        return 0, 0, 1, 1
    low = [max(0, min(p[k] for p in seen)) for k in (0, 1)]
    high = [min(1, max(p[k] for p in seen)) for k in (0, 1)]
    return (*low, *high) if low[0] < high[0] and low[1] < high[1] else (0, 0, 1, 1)


def zoom_to(point, around=()):
    """From the whole picture in the camera view: closer to the point, as far as everything around it (places in the world) stays in view"""
    from bpy_extras.object_utils import world_to_camera_view

    area, scene = look.areas().get('view'), bpy.context.scene
    region = next((r for r in area.regions if r.type == 'WINDOW'), None) if area else None
    if not (region and scene.camera):
        return
    view, p = area.spaces.active.region_3d, world_to_camera_view(scene, scene.camera, point)
    if p.z <= 0:
        return
    render = scene.render
    aspect = render.resolution_x * render.pixel_aspect_x / (render.resolution_y * render.pixel_aspect_y)
    wide = min(region.width, region.height * aspect)  # the whole picture in the view (through_camera)
    size, frame = (region.width, region.height), (wide, wide / aspect)
    times, middle = closer(_box(scene, around), p[:2], size, frame)
    if times < FAR or 1 / 1.1 < times < 1.1:  # as good as the whole picture, which stays then
        return
    root = math.sqrt(2)
    scale = (root + view.view_camera_zoom / 50) ** 2 / 4  # Blender's own scale of the camera view
    view.view_camera_zoom = min(600, 50 * (2 * math.sqrt(scale * times) - root))
    view.view_camera_offset = [(middle[k] - 0.5) * frame[k] / (2 * scale * size[k]) for k in (0, 1)]
    model.now.zoomed = True
    area.tag_redraw()


# button -> what it does; the work is in flow.py
DO = {
    'look_again': flow.look_again,
    'practise': flow.practise,
    'skip_practice': flow.skip_practice,
    'marks': flow.show_marks,
    'check': flow.check,
    'cancel': flow.cancel,
    'folder': flow.show_finished,
    'compare_video': flow.make_compare_video,
    'help': flow.open_help,
    'close_help': flow.close_help,
    'guide': flow.open_guide,
    'help_folder': flow.show_help_folder,
    'help_file': lambda: flow.make_help_file(
        bpy.context.window_manager.m3ds_help_video, bpy.context.window_manager.m3ds_help_blend
    ),
    'begin_work': lambda: begin_work(),
    'issues': lambda: show_issues(),
    'end_practice': lambda: ui.end_practice(),
    'advanced': lambda: bpy.ops.m3ds.advanced('INVOKE_DEFAULT'),
    'install_update': flow.install_update,
    'go_back': flow.go_back,
    'look_updates': flow.look_for_updates,
    'save': lambda: save_work(),
    'help_file_blend': lambda: flow.make_help_file(False, True),
    'remove_here': lambda: ui.remove_here(),
    'restart_now': flow.restart_now,
    'without_video': lambda: flow.open_path(model.now.asks_video, without=True),
    'use_guess': lambda: flow.open_path(model.now.asks_video, model.now.video_guess),
    'same_continue': lambda: flow.open_same(True),
    'same_new': lambda: flow.open_same(False),
    'forget_file': lambda: forget_file(),
    'close_file': flow.close_file,
    'retry_save': flow.retry_save,
    'close_trouble': flow.dismiss_trouble,
    'close_recovered': flow.dismiss_recovered,
    'exported_folder': lambda: ui.show_exported(),
    'submit': flow.submit,
}


def forget_file():
    m = model.now
    m.asks_video = m.asks_same = m.video_guess = m.video_bad = ''


def save_work():
    """The Save button of the top bar: the same save as the one every minute (and Ctrl+S)"""
    if flow.job and flow.can_change():
        flow.save()


def open_at():
    """Open a shot that was begun where its work is, as Continue does: Identify only when a name is still missing"""
    from ..work import desk

    shot = model.now.current
    if (
        shot
        and shot.job
        and not shot.job.problem
        and flow.goes_on(shot)
        and not (flow.job and flow.job.folder == shot.job.folder)
    ):
        desk.resume(shot.name)
    else:
        flow.open_shot()


def show_issues():
    m = model.now
    m.step, m.issues, m.page, m.open = 3, True, '', ''
    show_card()


def begin_work():
    """From Prepare: the work is mostly done already, so first find what is left to fix. The last final check when it still
    holds, else Find problems (seconds); either way the problems are shown at once. If it fails, Work is open"""
    from .. import work

    m = model.now
    bpy.ops.m3ds.step(n=3)
    if m.step != 3:
        return
    if m.quick and m.cards and not flow.changed():  # found already, and nothing changed since
        m.issues, m.page = True, ''
        show_card()
        return
    if m.result and m.report and not m.quick and not flow.changed():
        m.step, m.reached = 4, 4
        focus = m.resume_at
        if focus:
            m.card = next((i for i, c in enumerate(m.cards) if list(cards.identity(c)) == focus.get('identity')), 0)
            m.resume_at = None
        show_card()
    else:
        work.quick_check()


def asked_version(what):
    m = model.now
    return m.previous if what == 'go_back' else next((u['version'] for u in m.updates if u['new']), '')


class M3DS_OT_do(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.do', 'Do', {'INTERNAL'}
    what: StringProperty()
    TIPS = {'help': 'stuck_tip', 'close_help': 'stuck_tip', 'save': 'save_tip'}  # the others: tip_do_<what>
    ASKS = ('install_update', 'go_back')  # a pressed button asks first: ask_<what>, _about, _go
    ENDS = ('check', 'submit')  # these ask only while a request of the reviewer is open

    @classmethod
    def description(cls, context, properties):
        key = cls.TIPS.get(properties.what, 'tip_do_' + properties.what)
        return t(key) if key in texts.TEXTS else ' '

    def invoke(self, context, event):
        if self.what in self.ASKS:
            return ask(self, context, event, 'ask_' + self.what, version=asked_version(self.what))
        asked = ui.left(model.now)[1] if self.what in self.ENDS else 0
        if asked:
            return ask(self, context, event, 'ask_' + self.what, what=ui.words_of('n_requests', asked))
        return self.execute(context)

    def cancel(self, context):
        """The question was not answered with a yes: back to the requests it was about"""
        if self.what in self.ENDS:
            context.window_manager.m3ds_fold_notes = True
            redraw()

    def execute(self, context):
        DO[self.what]()
        redraw()
        return {'FINISHED'}


class M3DS_OT_size(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.size', 'Text size', {'INTERNAL'}
    tip = 'text_size'
    n: IntProperty()

    def execute(self, context):
        look.set_size(self.n)
        flow.keep(text_size=self.n)
        redraw()
        return {'FINISHED'}


class M3DS_OT_appearance(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.appearance', 'Appearance', {'INTERNAL'}
    tip = 'appearance'
    name: StringProperty()

    def execute(self, context):
        flow.keep_appearance(self.name)
        look.set_colours(flow.is_dark())
        redraw()
        return {'FINISHED'}


class M3DS_OT_upload(Told, bpy.types.Operator):
    """The finished ZIP in its folder"""

    bl_idname, bl_label, bl_options = 'm3ds.upload', 'Show ZIP', {'INTERNAL'}
    package: StringProperty()
    tip = 'upload_tip_show'

    def execute(self, context):
        flow.show_zip(self.package)
        redraw()
        return {'FINISHED'}


class M3DS_OT_ask(Told, bpy.types.Operator):
    """Turn to this person"""

    bl_idname, bl_label, bl_options = 'm3ds.ask', 'Person', {'INTERNAL'}
    n: IntProperty()

    def execute(self, context):
        flow.ask(self.n)
        redraw()
        return {'FINISHED'}


class M3DS_OT_pose(Told, bpy.types.Operator):
    """Go to the next or previous key pose"""

    bl_idname, bl_label, bl_options = 'm3ds.pose', 'Pose', {'INTERNAL'}
    next: BoolProperty()

    def execute(self, context):
        now, frames = context.scene.frame_current, sorted(pose_frames())
        to = (
            next((f for f in frames if f > now), None)
            if self.next
            else next((f for f in reversed(frames) if f < now), None)
        )
        if to is not None:
            context.scene.frame_set(to)
        return {'FINISHED'}


class M3DS_OT_play(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.play', 'Play', {'INTERNAL'}

    def execute(self, context):
        # Play or stop, from whichever strip the button is in: the timeline is the one that plays, and every strip is drawn again so
        # the button's words (Play / Stop) follow at once, also when the playing stops by itself
        window = look.main_window()
        area = look.areas(window).get('time') if window else None
        region = next((r for r in area.regions if r.type == 'WINDOW'), None) if area else None
        try:
            if region:
                with context.temp_override(window=window, area=area, region=region):
                    if window.screen.is_animation_playing:
                        bpy.ops.screen.animation_cancel(restore_frame=False)
                    else:
                        bpy.ops.screen.animation_play()
            elif window.screen.is_animation_playing:
                bpy.ops.screen.animation_cancel(restore_frame=False)
            else:
                bpy.ops.screen.animation_play()
        finally:
            for a in window.screen.areas:
                a.tag_redraw()
        return {'FINISHED'}


def unblock_text(why):
    """For a button that cannot be used now: what is wrong and what makes it work ('blocked_' + key), else the words on the button"""
    return t('blocked_' + why) if 'blocked_' + why in texts.TEXTS else t(why)


class M3DS_OT_blocked(Told, bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.blocked', 'Not now', {'INTERNAL'}
    why: StringProperty()

    @classmethod
    def description(cls, context, properties):
        return unblock_text(properties.why)

    def execute(self, context):
        self.report({'INFO'}, unblock_text(self.why))
        return {'CANCELLED'}


def mark(objects):
    """Outline these objects, by selecting them; nothing stays selected otherwise"""
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objects)
    bpy.context.view_layer.objects.active = None


def mark_person(on):
    from ..picture import person

    root, _ = person()
    mark({o for o in (root, *root.children_recursive) if o.type == 'MESH'} if on and root else set())


def show_card():
    """Stand on the open card's worst frame and outline what it is about"""
    m = model.now
    card = m.open_card if m.showing_cards else None
    if card and ui.answered(card):  # it is listed no more: the first one that is, or none
        m.card = next(iter(ui.listing(m)[3]), m.card)
        card = m.open_card if not ui.answered(m.open_card) else None
    if card is None:
        return mark(set())
    if flow.job and not m.preview:
        from ..work import desk

        desk.activity()
        with contextlib.suppress(OSError):
            desk.local(focus={'identity': list(cards.identity(card)), 'frame': card.frame})
        if card.who:
            m.asked = next((i for i, p in enumerate(m.people) if p.object == card.who), m.asked)
    if card.frame is not None:
        bpy.context.scene.frame_set(card.frame)
    wm = bpy.context.window_manager
    if needs_eyes(card) and has_original() and not wm.m3ds_side and not m.no_auto_side and m.preview is None:
        wm.m3ds_side = True
    part = _about(card)
    if part:
        mark({part})
    else:
        mark_person(bool(card.who))


def needs_eyes(card):
    """Problems only a person can judge, against the video: then the video stands beside the camera view"""
    return card.group == 'eyes' or card.fix in ('compare', 'smooth', 'smooth_camera', 'choose_camera', 'place')


def pose_frames():
    from ..picture import person

    return set(pose_tools.pose_frames(person()[1]))


def through_camera(on):
    from ..picture import person

    area = look.areas().get('view')
    model.now.zoomed = False
    if not area:
        return
    view = area.spaces.active.region_3d
    if on:
        if bpy.context.scene.camera is None:
            return
        view.view_perspective = 'CAMERA'
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=look.main_window(), area=area, region=region):
            bpy.ops.view3d.view_center_camera()
    elif view.view_perspective == 'CAMERA':
        # start from the side, far enough to see both the person and the camera, so that where the camera stands is plain
        camera, (_, rig) = bpy.context.scene.camera, person()
        turn = Euler((math.radians(65), 0, (camera.matrix_world.to_euler('XYZ').z if camera else 0) + math.radians(70)))
        body = (
            rig.matrix_world @ rig.pose.bones['pelvis'].head
            if rig and 'pelvis' in rig.pose.bones
            else Vector((0, 0, 1))
        )
        view.view_perspective = 'PERSP'
        view.view_rotation = turn.to_quaternion()
        if camera:
            apart = (camera.matrix_world.translation - body).length
            view.view_location = body.lerp(camera.matrix_world.translation, 0.5)
            view.view_distance = max(6, apart * 1.5)
        else:
            view.view_location, view.view_distance = body, 6


def use_language():
    """Blender's own words follow (menus under Advanced, tooltips)"""
    view = bpy.context.preferences.view
    for code in ('zh_HANS', 'zh_CN') if texts.language == 'zh' else ('en_US',):
        try:
            view.language = code
            break
        except TypeError:
            continue
    view.use_translate_interface = view.use_translate_tooltips = True
    view.use_translate_new_dataname = False


def has_original():
    """The open shot has its original video (a sample screen shows one too; a read-only copy comes without)"""
    return flow.job.video is not None if flow.job else not model.now.peek


def side_changed(self, context):
    if self.m3ds_side and not has_original():
        self.m3ds_side = False
        return flow.say(Stop(*checks.NO_VIDEO))
    look.side_by_side(self.m3ds_side)
    m = model.now
    if self.m3ds_side:  # the video has its own half: over the camera view it would only be in the way
        m.over_strength, self.m3ds_video = self.m3ds_video, 0
        if m.looking == 'lines':
            m.looking = 'over'
    elif not self.m3ds_video and m.over_strength:
        self.m3ds_video = m.over_strength
    if not self.m3ds_side and model.now.showing_cards:
        model.now.no_auto_side = True


def set_video(self, context):
    for camera in flow.video_cameras():
        camera.show_background_images = self.m3ds_video > 0
        for image in camera.background_images:
            image.alpha = self.m3ds_video / 100


def step_tip(n):
    """The tip of a step button: what the step is for, or what has to come first when it is still grey"""
    m = model.now
    if n == m.step:
        return t('step_here')
    if m.progress or m.preview or m.peek or m.inspecting:
        return t('step_wait_busy')
    if n > m.reached:
        if flow.job is None:
            return t('step_wait_open')
        if not m.all_named():
            return t('step_wait_names')
        return t('step_wait_begin') if n == 3 or m.step == 2 else t('step_wait_find', b=t('quick_check'))
    if n == 3 and any(ui.left(m)):
        return t('to_problems', n=sum(ui.left(m)))
    return t(f'step_tip_{n}') if n in (1, 2, 3, 4) else ' '
