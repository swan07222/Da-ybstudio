"""picture.py's drawing: the view, the video beside it, the line of what to do now and the timeline."""

from __future__ import annotations

import time

import blf
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
import gpu

from .. import look, model
from ..scene import pose_tools
from ..texts import pick, t
from .. import picture
from ..picture import PLATE, WHITE

INK = (0.08, 0.08, 0.08, 1)  # words on a light strip
HALF = (0.075, 0.075, 0.075, 0.85)  # as PLATE, a little lighter


# ---------- Drawing ----------


def _person_box(region, view, rig):
    """The person on the screen as a box (x0, y0, x1, y1), with room round it"""
    spots = []
    for name in picture.HANDLES:
        bone = rig.pose.bones.get(name) if rig else None
        p = location_3d_to_region_2d(region, view, rig.matrix_world @ bone.head) if bone else None
        if p is not None:
            spots.append(p)
    if not spots:
        return None
    pad = look.px(44)
    return (
        min(p.x for p in spots) - pad,
        min(p.y for p in spots) - pad,
        max(p.x for p in spots) + pad,
        max(p.y for p in spots) + pad,
    )


def _quiet_corner(region, view, text):
    """The hint stands bottom left, and moves to bottom right when the person is there; it stays while a handle is held"""
    if model.now.holding:
        return picture._corner
    box = _person_box(region, view, picture.person()[1])
    if box:
        w, h, edge = picture._width(text, 14) + look.px(20), look.px(14) + look.px(16), look.px(14)
        left, right = (edge, edge, edge + w, edge + h), (region.width - edge - w, edge, region.width - edge, edge + h)

        def hit(r):
            return r[0] < box[2] and box[0] < r[2] and r[1] < box[3] and box[1] < r[3]

        picture._corner = 'right' if hit(left) and not hit(right) else 'left'
    else:
        picture._corner = 'left'
    return picture._corner


RINGS = (
    'ring_drag',
    'ring_chosen',
    'ring_bad',
    'key_drag',
    'key_joint',
)  # the circles of a person, and the keys for them
KEYS = (
    'key_frame',
    'key_pose',
    'key_problem',
    'key_loop',
    'key_video',
    'key_space',
    'key_slow',
    'key_undo',
    'key_light',
    'key_hide',
)


def _draw_legend(region, side, rings, limit, avoid=None):
    """The keys, and (while handles are shown) what the circles and the keys for them mean; above the hint when the two would meet.
    limit: how high it may reach; avoid is (left, right, top) of the hint. The card is closed until asked for, so then it is there in every
    view: in a narrow one its long lines are broken, and in a low one the last keys are left out"""
    from ..ui import wrap

    line, size, pad, head, indent = look.px(19), 12, look.px(10), look.px(22), look.px(26 if rings else 0)
    most = min(region.width - look.px(28), max(region.width * 0.5, look.px(250))) - indent - pad * 2
    if most < look.px(80):
        return
    rows, title = [(k, wrap(t(k), most, size)) for k in (RINGS if rings else ()) + KEYS], t('keys_title')
    wide = max(picture._width(x, size) for x in [title, *(x for _, texts in rows for x in texts)]) + indent + pad * 2
    x = look.px(14) if side == 'left' else region.width - look.px(14) - wide
    y = look.px(14)
    if avoid and x < avoid[1] + look.px(8) and avoid[0] - look.px(8) < x + wide:
        y = avoid[2] + look.px(8)

    def high():
        return pad * 2 + head + line * sum(len(texts) for _, texts in rows)

    while len(rows) > 3 and y + high() > limit:
        rows.pop()
    rect = picture._corners(x, y, wide, high())
    picture._fill(rect, (0.075, 0.075, 0.075, 0.93))
    picture._line(rect, (0.36, 0.36, 0.36, 1), look.px(1), closed=True)
    _words(x + pad, y + high() - pad - look.px(13), title, 13, WHITE)
    base = y + high() - pad - head + look.px(5)
    for key, texts in rows:
        if key.startswith('ring_'):
            _ring(key, x + pad + look.px(8), base - line + look.px(5), look.px(6))
        for text in texts:
            base -= line
            _words(x + pad + indent, base, text, size, (0.9, 0.92, 0.94, 1))


def _words(x, y, text, size, colour):
    """Text without a plate"""
    blf.size(0, look.px(size))
    blf.color(0, *colour)
    blf.position(0, x, y, 0)
    blf.draw(0, text)


def _ring(key, x, y, r):
    """The circle of a handle as the keys card shows it: to drag, chosen (a dot in it) or wrong (a cross in it)"""
    colour = (*{'ring_drag': look.RING, 'ring_chosen': look.ACCENT, 'ring_bad': look.BAD}[key], 1)
    picture._line(picture._circle(x, y, r, 20), colour, look.px(2), closed=True)
    if key == 'ring_chosen':
        picture._fill(picture._circle(x, y, r * 0.35, 10), colour)
    elif key == 'ring_bad':
        picture._segments(picture._cross(x, y, r * 0.45), colour, look.px(1.5))


def _centred(region, y, text, size, back):
    """Text on a plate in the middle of the view"""
    w = picture._width(text, size) + look.px(20)
    picture._text((region.width - w) / 2, y, text, size, WHITE, back)


def _draw_corners(context, region, m, wm, hint_side, hint=None):
    """The frame and time in big letters, what is running, the keys card"""
    text, (x, y, _, _), (_, button, _, _) = picture._top_right(region, context.scene)
    picture._text(x, y, text, 20, WHITE, PLATE)
    if picture.looping():
        loop, top = picture._loop, region.height - look.px(14) - look.px(31)
        words = t('looping_slow' if loop['slow'] else 'looping', a=loop['a'], b=loop['b'])
        _centred(region, top, words, 15, (0.55, 0.16, 0.12, 0.95))
        _centred(region, top - look.px(30), t('loop_stops'), 12, PLATE)
    chip = t('light_on') if look.is_light() else t('heavy_scene', n=f'{picture._heavy:,}') if picture._heavy else ''
    if chip:
        picture._text(look.px(14), region.height - look.px(44) - look.px(40), chip, 12, (1, 0.93, 0.7, 1), PLATE)
    if picture.legend_on():
        side = 'right' if hint_side == 'left' else 'left'
        # up to the button that puts it away again
        _draw_legend(region, side, picture._free_hands() and wm.m3ds_tab == 'people', button - look.px(8), hint)


def _draw_safe(frame):
    """For a card about the crop: the edge of the picture and the usual safe areas, as lines (what was cropped is not told by the check, so only these are drawn)"""
    (x0, y0), (x1, y1) = frame
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    for scale, key in ((1, 'safe_edge'), (0.9, 'safe_area'), (0.8, 'safe_title')):
        a, b, c, d = cx - w * scale / 2, cx + w * scale / 2, cy - h * scale / 2, cy + h * scale / 2
        picture._line(
            [(a, c), (b, c), (b, d), (a, d)],
            (1, 1, 1, 0.9 if scale == 1 else 0.6),
            look.px(2.5 if scale == 1 else 1.5),
            closed=True,
        )
        if scale == 0.9 or h * 0.05 >= look.px(24):
            picture._label(a + look.px(6), d - look.px(24), t(key), 11, WHITE)


def _draw_marks(region, view, m):
    """For the problem worked on: where a foot slides, where a person or the camera jumps, the safe areas of a crop card"""
    card = picture._open_card()
    if card is None:
        return
    if card.id in picture.CROP:
        frame = picture.camera_frame(region, view)
        if frame:
            _draw_safe(frame)
    mark = picture._marks if picture._marks and picture._marks['key'] == picture._card_key(card) else None
    if not mark or (card.id == 'camera_jump' and view.view_perspective == 'CAMERA'):
        return
    red = (*look.BAD, 1)
    for path in mark['paths']:
        spots = [location_3d_to_region_2d(region, view, p) for p in path]
        spots = [p for p in spots if p is not None]
        if len(spots) < 2:
            continue
        picture._line(spots, red, look.px(3))
        picture._tris(picture._sign('disc', spots[0].x, spots[0].y, look.px(5)), red)
        picture._tris(picture._sign('disc', spots[-1].x, spots[-1].y, look.px(5)), red)
        if mark['label'] and path is mark['paths'][-1]:
            picture._label(
                spots[-1].x + look.px(10),
                spots[-1].y + look.px(8),
                mark['label'],
                13,
                WHITE,
                (0.45, 0.12, 0.1, 0.9),
            )


def _draw_gap(context, region, view):
    """How high the foot of the problem worked on is over the floor, or how deep in it"""
    gap = picture._gap(context)
    if not gap or abs(gap[0]) <= 0.005:
        return
    a, b = (location_3d_to_region_2d(region, view, p) for p in gap[1:])
    if not (a and b):
        return
    x, red = max(a.x, b.x) + look.px(34), (*look.BAD, 1)
    for y in (a.y, b.y):
        picture._line([(x - look.px(14), y), (x + look.px(14), y)], red, look.px(3))
    picture._line([(x, a.y), (x, b.y)], red, look.px(3))
    words = t('gap_above' if gap[0] > 0 else 'gap_below', n=f'{abs(gap[0]) * 100:.1f}')
    wide = picture._width(words, 18) + look.px(20)
    left = x + look.px(20) if x + look.px(20) + wide <= region.width else x - look.px(20) - wide
    picture._text(max(0, left), (a.y + b.y) / 2 - look.px(17), words, 18, WHITE, HALF)


def _draw_flash(region, view, m):
    """Two rings that grow round the part Show me points at"""
    if not m.flash:
        return
    at = location_3d_to_region_2d(region, view, m.flash[0])
    age = time.monotonic() - m.flash[1]
    if at and age < 1.6:
        for k in (0, 0.5):
            grow = (age * 1.6 + k) % 1
            ring = picture._circle(at.x, at.y, look.px(18 + 70 * grow))
            picture._line(ring, (1, 0.85, 0.2, 1 - grow), look.px(4), closed=True)


def _draw_side_name(context, region, key):
    """Which half of Side by side this is, and the frame both show"""
    top = region.height - look.px(44)
    if key == 'video_side':
        words = f"{t(key)} · {t('frame', n=context.scene.frame_current)}"
    else:  # the frame is in the other corner of this half; where both have no room, the name goes under it
        words, (corner, *_), _ = t(key), *picture._top_right(region, context.scene)[1:]
        if look.px(14) * 3 + picture._width(words, 15) > corner:
            top -= look.px(40)
    picture._text(look.px(14), top, words, 15, WHITE, HALF)


def _hint(m, wm):
    """The key of the line at the bottom of the picture: what a click or a drag does now; '' when there is none"""
    if m.progress is not None:
        return ''
    if m.compare:
        return 'hint_compare'
    if m.preview:
        return 'hint_preview'
    if not (m.step == 2 and m.people or m.step == 3 and not m.issues):
        return ''
    if m.placing:
        return f'hint_place_{m.placing}'
    if m.matching:
        return 'hint_lines'
    if m.step == 3 and wm.m3ds_tab == 'room' and m.thing in bpy.data.objects:
        return 'hint_thing'
    return f'hint_{wm.m3ds_tab}' if m.step == 3 and wm.m3ds_tab != 'people' else f'hint_{m.step}'


def _draw_hint(region, view, key):
    """The hint in the corner where the person is not → the corner, (left, right, top) of the hint"""
    if not key:
        return 'left', None
    words = t(key)
    side = _quiet_corner(region, view, words)
    size, room = 14, region.width - look.px(28)
    while size > 9 and picture._width(words, size) + look.px(20) > room:  # a half of Side by side is narrow
        size -= 1
    wide = picture._width(words, size) + look.px(20)
    x = look.px(14) if side == 'left' else region.width - look.px(14) - wide
    picture._text(x, look.px(14), words, size, (0.94, 0.95, 0.955, 1), PLATE)
    return side, (x, x + wide, look.px(14) + look.px(14) + look.px(16))


def _draw_view():
    context, m = bpy.context, model.now
    region, view, wm = context.region, context.region_data, context.window_manager
    gpu.state.blend_set('ALPHA')
    _draw_gap(context, region, view)
    if m.step >= 2 and m.progress is None:
        picture._draw_camera(region, view)
        picture._draw_tools(region, view, m, wm)
        _draw_marks(region, view, m)
    _draw_flash(region, view, m)
    if look.is_side_by_side() and view.view_perspective == 'CAMERA':
        _draw_side_name(context, region, 'camera_side')
    if picture._free_hands() and wm.m3ds_tab == 'people':
        if wm.m3ds_ghosts and not look.is_light():
            picture._draw_ghosts(region, view)
        picture._draw_pins(region, view)
    if m.matching:
        picture._draw_lines(region, view)
    side, spot = _draw_hint(region, view, _hint(m, wm))
    if picture._shown():
        _draw_corners(context, region, m, wm, side, spot)


def _draw_video_side():
    """The name of each half, so that the tasker knows which is the video, and the frame both show"""
    context = bpy.context
    if not look.is_simple() or context.area.type != 'IMAGE_EDITOR':
        return
    gpu.state.blend_set('ALPHA')
    _draw_side_name(context, context.region, 'video_side')


def _draw_now():
    """The line 'what to do now' at the top of the side strip, bigger than the rest; the panel leaves room for it"""
    from .. import ui

    context = bpy.context
    if not look.is_simple() or look.areas().get('side') != context.area:
        return
    lines = ui.now_lines(context)
    if not lines:
        return
    region = context.region
    size = look.px(ui.NOW_SIZE)
    top = region.view2d.view_to_region(0, 0, clip=False)[1] - look.px(8)
    height = len(lines) * size * 1.45 + look.px(14)
    left, right = look.px(10), region.width - look.px(10)
    gpu.state.blend_set('ALPHA')
    picture._fill(
        picture._corners(left, top - height, right - left, height),
        look.tone((0.19, 0.19, 0.19, 1), (0.86, 0.86, 0.86, 1)),
    )
    picture._fill(
        picture._corners(left, top - height, look.px(3), height), look.tone((0.86, 0.86, 0.86, 1), (0.2, 0.2, 0.2, 1))
    )
    blf.size(0, size)
    blf.color(0, *look.tone(WHITE, INK))
    for i, line in enumerate(lines):
        blf.position(0, left + look.px(12), top - look.px(9) - size * (1.45 * i + 1.05), 0)
        blf.draw(0, line)


def _other_frames(rig):
    """Frames with a pose of the other people (looked up once a second at most)"""
    now, key = time.monotonic(), rig.name if rig else ''
    if picture._others[2] != key or now - picture._others[0] > 1:
        found = set()
        for p in model.now.people:
            other = picture.rig_of(bpy.data.objects.get(p.object))
            if other is not None and other != rig:
                found.update(pose_tools.pose_frames(other))
        picture._others = (now, frozenset(found), key)
    return picture._others[1]


def _seconds(scene, region, at):
    """Ticks and numbers for the seconds, low in the strip, beside Blender's own frame numbers above"""
    fps = scene.render.fps / scene.render.fps_base
    if fps <= 0:
        return
    zero = at(scene.frame_start)
    per = at(scene.frame_start + fps) - zero
    if per < 1:
        return
    step = next((s for s in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if per * s >= look.px(46)), 1200)
    ticks, words = [], []
    for s in range(0, int((scene.frame_end - scene.frame_start) / fps) + 1, step):
        x = zero + s * per
        if -look.px(40) <= x <= region.width:
            ticks += [(x, 0), (x, look.px(8))]
            words.append((x, t('sec_label', n=s)))
    picture._segments(ticks, look.tone((0.77, 0.77, 0.77, 0.8), (0.35, 0.35, 0.35, 0.9)), look.px(1.5))
    blf.size(0, look.px(11))
    blf.color(0, *look.tone((0.82, 0.82, 0.82, 0.9), INK))
    for x, text in words:
        blf.position(0, x + look.px(3), look.px(18), 0)
        blf.draw(0, text)


def _draw_poses(at, y, wide, mine, others):
    """The poses: of the person asked about as diamonds, of the others small and dim"""
    small, dim = look.px(5), []
    for f in others - mine:
        x = at(f)
        if -small <= x <= wide + small:
            dim += [(x - small, y), (x, y - small), (x + small, y), (x - small, y), (x + small, y), (x, y + small)]
    picture._tris(dim, look.tone((0.67, 0.67, 0.67, 0.5), (0.4, 0.4, 0.4, 0.6)))
    r, full, edges = look.px(8), [], []
    for f in mine:
        x = at(f)
        if -r <= x <= wide + r:
            left, low, right, top = (x - r, y), (x, y - r), (x + r, y), (x, y + r)
            full += [left, low, right, left, right, top]
            edges += [left, low, low, right, right, top, top, left]
    picture._tris(full, look.tone((0.91, 0.91, 0.91, 1), (0.16, 0.16, 0.16, 1)))
    picture._segments(edges, look.tone((0.05, 0.05, 0.05, 1), WHITE), look.px(1.5))


def _draw_notes(at, high, m):
    """The frames with a note still open, and the protected ones, as small bars in two rows"""
    notes = [item['frame'] for item in m.local.get('bookmarks', []) if not item.get('done')]
    notes.extend(f for item in m.local.get('notes', {}).values() for f in item.get('range', []))
    half = look.px(2.5)
    for row, frames, colour in (
        (0.69, notes, look.tone((1, 0.73, 0.28, 1), (0.7, 0.42, 0, 1))),
        (0.87, m.local.get('protected', []), look.tone((0.29, 0.93, 0.76, 1), (0, 0.48, 0.36, 1))),
    ):
        h = row * high
        picture._tris([p for f in set(frames) for p in picture._rect(at(f) - 3, h - half, at(f) + 3, h + half)], colour)


_signs = [None, None, ()]  # the cards, the zoom of the timeline and the signs worked out for them


def _problem_signs(cards, at, region):
    """[(triangles, colour)] of the problems, one sign on each frame of a kind. The same while the timeline stands still, as during
    playing, when it is drawn again on every frame: so worked out again only for other cards (they are never changed in place, a
    check makes a new list) or another zoom"""
    r, high, view = look.px(5), region.height, region.view2d
    # the frames at both edges, as numbers with decimals: view_to_region (at) gives whole pixels, too coarse to tell two zooms apart
    zoom = (
        view.region_to_view(0, 0)[0],
        view.region_to_view(region.width, 0)[0],
        region.width,
        high,
        r,
        look.tone(1, 0.68),
    )
    if _signs[0] is not cards or _signs[1] != zoom:
        kinds = {}
        for c in cards:
            kinds.setdefault(picture.kind_of(c), set()).update(c.frames)
        made = []
        for kind, frames in kinds.items():
            shape, colour = picture.SIGNS[kind]
            colour = (*(c * zoom[-1] for c in colour[:3]), 1)  # darker on a light strip
            made.append(([p for f in frames for p in picture._sign(shape, at(f), high * 0.13, r)], colour))
        _signs[:] = [cards, zoom, made]
    return _signs[2]


def _draw_stretches(at, region, frames, card):
    """The frames of the problem worked on, or of the change shown, as a band; the name of the problem, with its sign, at the start of each"""
    title = pick(card.title) if card else ''
    shape, colour = picture.SIGNS[picture.kind_of(card) if card else 'other']
    red, high = (*look.BAD, 1), region.height
    # Keep the full label visible even for findings near the end of the timeline.
    label_width = picture._width(title, 12) + look.px(30)
    ly, last, box = high * 0.52, 0, look.px(12) + look.px(8)
    for a, b in picture.runs_of(frames):
        x0, x1 = at(a - 0.5), at(b + 0.5)
        picture._fill([(x0, 0), (x1, 0), (x1, high), (x0, high)], (0.9, 0.42, 0.36, 0.19))
        for x in (x0, x1):
            picture._line([(x, 0), (x, high)], red, look.px(2))
        picture._line([(x0, look.px(3)), (x1, look.px(3))], red, look.px(5))
        lx = max(look.px(4), min(x0 + look.px(5), region.width - label_width))
        if title and x1 > 0 and x0 < region.width and lx >= last:
            wide = look.px(18)
            picture._fill(picture._corners(lx, ly, wide, box), (0.07, 0.075, 0.08, 0.82))
            picture._tris(picture._sign(shape, lx + look.px(9), ly + box / 2, look.px(5)), colour)
            last = lx + wide + picture._label(lx + wide, ly, title, 12, WHITE) + look.px(8)


def _draw_time():
    """Seconds; poses (the person asked about as diamonds, the others small and dim); problems by kind; notes; the one worked on as a band with its name"""
    from ..ui import pose_frames

    context, m = bpy.context, model.now
    region, scene = context.region, context.scene
    if not look.is_simple() or m.step == 1:
        return
    gpu.state.blend_set('ALPHA')
    view = region.view2d

    def at(f):
        return view.view_to_region(f, 0, clip=False)[0]

    _seconds(scene, region, at)
    _draw_poses(at, region.height * 0.4, region.width, pose_frames(), _other_frames(picture.person()[1]))
    _draw_notes(at, region.height, m)
    for triangles, colour in _problem_signs(m.cards, at, region):
        picture._tris(triangles, colour)
    if m.progress is not None:
        return
    card = m.in_hand if not m.preview else None
    frames = m.preview.facts.get('frames', []) if m.preview else card.frames if card else []
    if frames:
        _draw_stretches(at, region, frames, card)
