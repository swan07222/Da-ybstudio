"""What is drawn over the 3D view and the timeline: body handles, hints, the height above the floor, problem frames."""

from __future__ import annotations

import math

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from .. import look, model
from ..scene.people import rig_of  # one for all of Studio; also reached as picture.rig_of

# the handles (hands, feet, elbows and knees in pairs): bone of the standard rig -> radius in px at 100%. An elbow or knee is where the
# two blocks of an arm or leg meet: the handle is at the head of the forearm or shin
HANDLES = {
    'master': 20,
    'pelvis': 16,
    'chest': 14,
    'head': 14,
    'hand_ik.L': 14,
    'hand_ik.R': 14,
    'foot_ik.L': 14,
    'foot_ik.R': 14,
    'forearm.L': 11,
    'forearm.R': 11,
    'shin.L': 11,
    'shin.R': 11,
}
AT_HEAD = ('master', 'hand_ik.L', 'hand_ik.R', 'foot_ik.L', 'foot_ik.R', 'forearm.L', 'forearm.R', 'shin.L', 'shin.R')
# a person this high on the screen (px at 100%) has circles of that size; those of a smaller one shrink along, down to this part of it
TALL, LEAST = 330, 0.45
_handlers = []


WHITE = (1, 1, 1, 1)
PLATE = (0.075, 0.075, 0.075, 0.9)  # behind the words over the picture


def _flat(kind, points, colour):
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.uniform_float('color', colour)
    batch_for_shader(shader, kind, {'pos': [(*p, 0) for p in points]}).draw(shader)


def _lines(kind, points, colour, width):
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
    shader.uniform_float('lineWidth', width)
    shader.uniform_float('color', colour)
    batch_for_shader(shader, kind, {'pos': [(*p, 0) for p in points]}).draw(shader)


def _fill(points, colour):
    _flat('TRI_FAN', points, colour)


def _line(points, colour, width, closed=False):
    points = list(points)
    _lines('LINE_STRIP', points + points[:1] if closed else points, colour, width)


def _tris(points, colour):
    """Many small shapes in one go; points are triangles, three after three"""
    if points:
        _flat('TRIS', points, colour)


def _segments(points, colour, width):
    """Many lines in one go; points are the two ends of each line, one after the other"""
    if points:
        _lines('LINES', points, colour, width)


def _corners(x, y, w, h):
    """A rectangle from its lower left corner, for _fill and _line"""
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _circle(x, y, r, n=40):
    return [(x + r * math.cos(i * math.tau / n), y + r * math.sin(i * math.tau / n)) for i in range(n)]


def _width(text, size):
    blf.size(0, look.px(size))
    return blf.dimensions(0, text)[0]


def _text(x, y, text, size, colour, back):
    """Text on a dark plate; x, y is the lower left corner of the plate"""
    gpu.state.blend_set('ALPHA')
    _label(x, y, text, size, colour, back, pad=10, room=1.6)


def _label(x, y, text, size, colour, back=(0.07, 0.075, 0.08, 0.82), pad=4, room=2):
    """Small text on a plate; x, y is the lower left corner; gives the width of the plate. room: how many pads the plate is higher
    than the text"""
    p = look.px(pad)
    w = _width(text, size) + 2 * p
    _fill(_corners(x, y, w, look.px(size) + p * room), back)
    blf.position(0, x + p, y + p, 0)
    blf.color(0, *colour)
    blf.draw(0, text)
    return w


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1)]


def _cross(x, y, r):
    """The two lines of an X, for _segments"""
    return [(x - r, y - r), (x + r, y + r), (x - r, y + r), (x + r, y - r)]


def _sign(shape, x, y, r):
    """Triangles of a small sign. Each kind of problem has its own shape as well as its own colour, so colour is never the only difference"""
    if shape == 'bar':
        return _rect(x - r * 1.3, y - r * 0.45, x + r * 1.3, y + r * 0.45)
    if shape == 'triangle':
        return [(x - r, y - r * 0.8), (x + r, y - r * 0.8), (x, y + r)]
    if shape == 'disc':
        ring = _circle(x, y, r, 10)
        return [q for i in range(10) for q in ((x, y), ring[i], ring[(i + 1) % 10])]
    if shape == 'cross':
        return _rect(x - r, y - r * 0.3, x + r, y + r * 0.3) + _rect(x - r * 0.3, y - r, x + r * 0.3, y + r)
    return _rect(x - r * 0.8, y - r * 0.8, x + r * 0.8, y + r * 0.8)


# what kind of problem a card is about: (shape, colour); the timeline draws them in the problem row and beside the title of the open one
SIGNS = {
    'floor': ('bar', (0.96, 0.4, 0.32, 1)),
    'motion': ('triangle', (0.99, 0.62, 0.2, 1)),
    'camera': ('disc', (0.45, 0.7, 1, 1)),
    'clip': ('cross', (0.78, 0.58, 1, 1)),
    'other': ('box', (0.75, 0.78, 0.8, 1)),
}
FLOOR = (
    'contact',
    'no_ground',
    'floating',
    'floating_severe',
    'floating_static_offset',
    'floating_unverifiable',
    'foot_slide',
    'object_floating',
)
CROP = (
    'footage_cropped',
    'footage_stretched',
    'logo_crop_scale',
    'logo_crop_camera',
    'declared_vs_pixel',
    'shift_without_logo_crop',
    'letterbox',
    'letterbox_uncertain',
    'letterbox_mismatch',
)


def kind_of(card):
    """floor, motion, camera, clip or other"""
    if card.fix == 'smooth_camera' or card.id.startswith('camera'):
        return 'camera'
    if card.fix == 'smooth' or card.id in ('scale_jump', 'mid_clip_visibility'):
        return 'motion'
    if card.id in ('penetration', 'penetration_implausible', 'joint_gap'):
        return 'clip'
    return (
        'floor'
        if card.id in FLOOR or card.fix in ('feet_on_floor', 'pin_foot', 'add_floor', 'object_down')
        else 'other'
    )


def runs_of(frames):
    """[[first, last]] of the frames that follow each other"""
    runs = []
    for f in sorted(set(frames)):
        if runs and f == runs[-1][1] + 1:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    return runs


def person():
    """(root object, its armature) of the person being worked on"""
    m = model.now
    card = m.open_card if m.showing_cards else None
    name = card.who if card and card.who else m.people[min(m.asked, len(m.people) - 1)].object if m.people else None
    root = bpy.data.objects.get(name) if name else None
    return root, rig_of(root)


# ---------- Keys, buttons and cards over the picture ----------

_legend = None  # is the keys card shown; what the tasker chose is kept in studio.json
_corner = 'left'  # the corner of the picture the hint stands in
_loop = (
    None  # while a problem is played again and again: {'a', 'b', 'pos', 't', 'fps', 'slow', 'start', 'frame', 'here'}
)
_heavy = 0  # the faces of the scene when it is big, else 0
_marks = None  # lines over the picture for the problem worked on: {'key', 'paths', 'label'}
_seen = None
_marks_at = 0  # _changes[0] when _marks was worked out
_changes_seen = 0  # and at the last look of the watch
_beat = 0.0
_last_overlay = 40
_others = (0.0, frozenset(), '')
_pointer = (-1e4, -1e4)  # where the mouse was last seen over the picture: elbows and knees have a circle only near it
HEAVY = 800_000  # faces from which a PC may draw slowly (a guess to be adjusted by trying on a weak PC)

# Parts kept in modules of their own; their names are also reached here (other modules and the tests use them)
from .picture_drag import (  # noqa: E402, F401
    AXIS_COLOURS,
    AxisDrag,
    LineDrag,
    M3DS_GT_handle,
    PoseDrag,
    ThingDrag,
    middle_of,
)
from .picture_gizmos import (  # noqa: E402, F401
    CAMERA_COLOUR,
    M3DS_GGT_arrows,
    M3DS_GGT_handles,
    M3DS_GGT_lines,
    M3DS_GGT_thing,
    _Handles,
    _changed,
    _changes,
    _draw_camera,
    _draw_ghosts,
    _draw_lines,
    _draw_pins,
    _draw_tools,
    _free_hands,
    _gap,
    _gap_seen,
    _ghost_sticks,
    _ghosts,
    _measure_gap,
    _on_frame,
    _tag,
    camera_frame,
    camera_spots,
    sample_neighbors,
)
from .picture_view import (  # noqa: E402, F401
    M3DS_GGT_view,
    M3DS_GT_button,
    M3DS_OT_frame,
    M3DS_OT_keys,
    M3DS_OT_light,
    M3DS_OT_loop,
    M3DS_OT_loop_stop,
    M3DS_OT_overlay,
    M3DS_OT_problem,
    M3DS_OT_range,
    M3DS_OT_ruler,
    _card_key,
    _errors,
    _frame_text,
    _loop_tick,
    _make_marks,
    _once,
    _open_card,
    _range,
    _shown,
    _top_right,
    _watch,
    _watch_once,
    back_to_camera,
    legend_on,
    listed,
    looping,
    stop_loop,
    stretch,
    to_frame,
    toggle_legend,
    toggle_loop,
)
from .picture_draw import (  # noqa: E402, F401
    _draw_corners,
    _draw_legend,
    _draw_marks,
    _draw_now,
    _draw_safe,
    _draw_time,
    _draw_video_side,
    _draw_view,
    _other_frames,
    _person_box,
    _quiet_corner,
    _seconds,
)


classes = (
    M3DS_GT_handle,
    M3DS_GT_button,
    M3DS_GGT_handles,
    M3DS_GGT_thing,
    M3DS_GGT_arrows,
    M3DS_GGT_lines,
    M3DS_GGT_view,
    M3DS_OT_overlay,
    M3DS_OT_frame,
    M3DS_OT_problem,
    M3DS_OT_loop,
    M3DS_OT_loop_stop,
    M3DS_OT_light,
    M3DS_OT_keys,
    M3DS_OT_range,
    M3DS_OT_ruler,
)
_keymaps = []


def _keys():
    """V video, N and Shift+N the next and the earlier problem, P and L play it again and again (L slowly), Esc stops that, Shift+L Light mode,
    H the keys card; a click on a red stretch of the timeline opens its card; Left and Right (or Alt and the wheel) one frame, with
    Shift the first and the last. They work only in the simple window"""
    config = bpy.context.window_manager.keyconfigs.addon
    if config:
        keymap = config.keymaps.new(name='Frames', space_type='EMPTY')  # every strip of the window, as Blender's own
        for key, by, end in (
            ('LEFT_ARROW', -1, False),
            ('RIGHT_ARROW', 1, False),
            ('LEFT_ARROW', -1, True),
            ('RIGHT_ARROW', 1, True),
            ('WHEELUPMOUSE', -1, False),
            ('WHEELDOWNMOUSE', 1, False),
        ):
            wheel = key.startswith('WHEEL')
            item = keymap.keymap_items.new('m3ds.frame', key, 'PRESS', shift=end, alt=wheel, repeat=not wheel)
            item.properties.by, item.properties.end = by, end
            _keymaps.append((keymap, item))
        keymap = config.keymaps.new(name='Time Scrub', space_type='EMPTY')  # the ruler
        _keymaps.append((keymap, keymap.keymap_items.new('m3ds.ruler', 'LEFTMOUSE', 'PRESS')))
    for name, space in (('3D View', 'VIEW_3D'), ('Dopesheet', 'DOPESHEET_EDITOR')) if config else ():
        keymap = config.keymaps.new(name=name, space_type=space)
        for key, idname, shift, props in (
            ('V', 'm3ds.overlay', False, {}),
            ('N', 'm3ds.problem', False, {'back': False}),
            ('N', 'm3ds.problem', True, {'back': True}),
            ('P', 'm3ds.loop', False, {'slow': False}),
            ('L', 'm3ds.loop', False, {'slow': True}),
            ('ESC', 'm3ds.loop_stop', False, {}),
            ('L', 'm3ds.light', True, {}),
            ('H', 'm3ds.keys', False, {}),
        ):
            item = keymap.keymap_items.new(idname, key, 'PRESS', shift=shift)
            for k, v in props.items():
                setattr(item.properties, k, v)
            _keymaps.append((keymap, item))
        if space == 'DOPESHEET_EDITOR':
            _keymaps.append((keymap, keymap.keymap_items.new('m3ds.range', 'LEFTMOUSE', 'PRESS')))


def _safe(draw):
    """A draw callback that never leaves the blend state set (the rest of Blender's drawing would be see-through) and prints an
    error once, not on every redraw"""

    def safe():
        try:
            draw()
        except Exception:  # noqa: BLE001 - one wrong drawing must not stop the others
            _once(draw.__name__)
        finally:
            gpu.state.blend_set('NONE')

    safe.__name__ = draw.__name__
    return safe


def register():
    for c in classes:
        bpy.utils.register_class(c)
    for space, draw in (
        (bpy.types.SpaceView3D, _draw_view),
        (bpy.types.SpaceDopeSheetEditor, _draw_time),
        (bpy.types.SpaceImageEditor, _draw_video_side),
        (bpy.types.SpaceProperties, _draw_now),
    ):
        _handlers.append((space, space.draw_handler_add(_safe(draw), (), 'WINDOW', 'POST_PIXEL')))
    _keys()
    if _changed not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_changed)
    bpy.app.timers.register(_watch, first_interval=1, persistent=True)


def unregister():
    global _loop
    for timer in (_watch, _loop_tick):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
    _loop = None
    if _changed in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_changed)
    while _keymaps:
        keymap, item = _keymaps.pop()
        keymap.keymap_items.remove(item)
    while _handlers:
        space, handler = _handlers.pop()
        space.draw_handler_remove(handler, 'WINDOW')
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
