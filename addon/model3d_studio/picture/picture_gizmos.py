"""picture.py's handle groups over the picture, and what they show: the gap to the floor, lines, other frames' poses, the
camera's path and the tools' marks."""

from __future__ import annotations

import itertools

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Matrix, Vector

from .. import look, model
from ..scene import pose_tools, scene_tools
from ..scene.people import HEAD, TORSO, curves
from ..texts import t
from .. import picture


def camera_frame(region, view):
    """(lower left, upper right) of the camera's picture on screen, or None when not looking through it"""
    scene = bpy.context.scene
    camera = scene.camera
    if camera is None or view.view_perspective != 'CAMERA':
        return None
    spots = [
        location_3d_to_region_2d(region, view, camera.matrix_world @ p) for p in camera.data.view_frame(scene=scene)
    ]
    if any(p is None for p in spots):
        return None
    return (min(p.x for p in spots), min(p.y for p in spots)), (max(p.x for p in spots), max(p.y for p in spots))


def _free_hands():
    """May anything be changed by hand now"""
    m = model.now
    return (
        look.is_simple()
        and m.progress is None
        and m.preview is None
        and m.compare is None
        and m.step == 3
        and not m.issues
    )


class _Handles:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'WINDOW'
    bl_options = {'PERSISTENT', 'SHOW_MODAL_ALL'}

    def add(self, bone, radius, square=False):
        g = self.gizmos.new('M3DS_GT_handle')
        g.bone, g.radius, g.problem, g.square, g.held = bone, radius, False, square, None
        g.origin, g.off, g.size, g.others, g.shown = None, None, 1, (), True
        g.use_draw_modal = True
        self.handles.append(g)


def _size(region, view, rig):
    """How large the circles of a person are: 1 for one who is TALL on the screen, less for a smaller one, so that they do not cover them.
    Measured as if they stood upright in the picture: the circles stay as they are when somebody sits down or is seen from above"""
    height = sum(rig.data.bones[b].length for b in ('shin.L', 'thigh.L', 'pelvis', 'chest', 'head'))
    hips = rig.matrix_world @ rig.pose.bones['pelvis'].head
    up = view.view_matrix.inverted().to_3x3() @ Vector((0, height * rig.matrix_world.median_scale, 0))
    low, top = (location_3d_to_region_2d(region, view, p) for p in (hips, hips + up))
    if low is None or top is None:
        return 1
    return max(picture.LEAST, min(1, (top - low).length / look.px(picture.TALL)))


def _spot(region, view, rig, name):
    """Where the part of a person that a circle moves is in the view, or None"""
    bone = rig.pose.bones.get(name)
    if not bone:
        return None
    middle = bone.head if name in picture.AT_HEAD else (bone.head + bone.tail) / 2
    if name == 'master':  # under the hips: the master bone itself may lie anywhere on the floor
        hips = rig.pose.bones['pelvis'].head
        middle = Vector((hips.x, hips.y, bone.head.z))
    return location_3d_to_region_2d(region, view, rig.matrix_world @ middle)


class M3DS_GGT_handles(_Handles, bpy.types.GizmoGroup):
    bl_idname = 'M3DS_GGT_handles'
    bl_label = 'Body handles'

    @classmethod
    def poll(cls, context):
        # only the standard rig: another rig has bones with the same names that are not at the body, so circles there mislead
        return (
            _free_hands()
            and context.window_manager.m3ds_tab == 'people'
            and pose_tools.is_standard(picture.person()[1])
        )

    def setup(self, context):
        self.handles = []
        for bone, radius in picture.HANDLES.items():
            self.add(bone, radius)

    def draw_prepare(self, context):
        _, rig = picture.person()
        wrong = _wrong_foot(rig, _gap(context))
        region, view = context.region, context.region_data
        size = _size(region, view, rig) if rig else 1
        px, placed = look.px(size), []
        spots = {g.bone: _spot(region, view, rig, g.bone) if rig else None for g in self.handles}
        sight = any(
            p is not None and 0 < p.x < region.width and 0 < p.y < region.height
            for name, p in spots.items()
            if name != 'master'
        )
        for g in self.handles:
            g.size, g.others, g.off, g.origin = size, placed, None, None
            at = spots[g.bone]
            g.hide = at is None
            if at is not None:
                if g.bone == 'master':
                    own = at - Vector((0, 34 * px))  # below the feet, so that it does not cover them
                    at = _in_reach(region, own) if sight else own  # a near shot has the feet below the picture
                    g.off = own - at
                    if g.off.length > 1:
                        g.origin = own
                origin = at.copy()
                for i in range(8):
                    if not any((at - other).length < 18 * px for other in placed):
                        break
                    g.origin = origin
                    at = origin + Vector((34 * px * (-1 if g.bone.endswith('.L') else 1), 32 * px * i))
                placed.append(at)
                g.matrix_basis = Matrix.Translation((*at, 0))
                g.problem = g.bone == wrong


def _in_reach(region, spot):
    """The place for a circle whose own spot is out of the view: the nearest one inside, over the line of help at the bottom"""
    near, edge, low = look.px(18), look.px(24), look.px(62)
    if near <= spot.x <= region.width - near and near <= spot.y <= region.height - near:
        return spot
    return Vector((max(edge, min(region.width - edge, spot.x)), max(low, min(region.height - edge, spot.y))))


def thing_places(region, view, o):
    """Where the circles and squares of a thing are in the view: {which: (place, the way from there to its own spot)}. In a near shot the
    foot of the furniture is below the picture: while something of the thing is in sight, its circles then wait at the edge"""
    from .. import work

    def seen(x, y, z):
        return location_3d_to_region_2d(region, view, o.matrix_world @ Vector((x, y, z)))

    lo, hi = scene_tools.box_of(o)
    mid = (lo + hi) / 2
    corners = [p for p in (seen(*c) for c in itertools.product(*zip(lo, hi))) if p is not None]
    sight = corners and all(
        min(p[i] for p in corners) < size and max(p[i] for p in corners) > 0
        for i, size in enumerate((region.width, region.height))
    )
    places = {}
    for key, spot in {'move': seen(mid.x, mid.y, lo.z), 'scale': seen(*hi)}.items():
        if spot is not None:
            at = _in_reach(region, spot) if sight else spot
            places[key] = at, spot - at
    if 'move' in places:
        at, beside = places['move'][0], look.px(48)
        side = -beside if at.x < region.width < at.x + beside + look.px(14) else beside
        places['turn'] = at + Vector((side, 0)), Vector((0, 0))
    if work.has_sides(o):  # a square changes one mesh: a thing of parts has none
        lo, hi = scene_tools.box_of(o, [o])
        mid = (lo + hi) / 2
        for key, spot in {
            '+x': (hi.x, mid.y, mid.z),
            '-x': (lo.x, mid.y, mid.z),
            '+y': (mid.x, hi.y, mid.z),
            '-y': (mid.x, lo.y, mid.z),
            '+z': (mid.x, mid.y, hi.z),
        }.items():
            places[key] = seen(*spot), Vector((0, 0))
    return places


class M3DS_GGT_thing(_Handles, bpy.types.GizmoGroup):
    bl_idname = 'M3DS_GGT_thing'
    bl_label = 'Handles of a thing'

    @classmethod
    def poll(cls, context):
        from .. import work

        return (
            _free_hands()
            and model.now.step == 3
            and context.window_manager.m3ds_tab == 'room'
            and work.chosen() is not None
        )

    def setup(self, context):
        self.handles = []
        self.add('thing:move', 18)
        self.add('thing:turn', 12)
        self.add('thing:scale', 12)
        for face in ('+x', '-x', '+y', '-y', '+z'):
            self.add('thing:' + face, 9, True)

    def draw_prepare(self, context):
        from .. import work

        places = thing_places(context.region, context.region_data, work.chosen())
        for g in self.handles:
            at, g.off = places.get(g.bone[6:], (None, None))
            g.hide = at is None
            if at is not None:
                g.origin = at + g.off if g.off.length > 1 else None
                g.matrix_basis = Matrix.Translation((*at, 0))


class M3DS_GGT_arrows(_Handles, bpy.types.GizmoGroup):
    bl_idname = 'M3DS_GGT_arrows'
    bl_label = 'X, Y and Z arrows'

    @classmethod
    def poll(cls, context):
        from .. import work

        return _free_hands() and context.window_manager.m3ds_tab in ('room', 'camera') and work.picked() is not None

    def setup(self, context):
        self.handles = []
        for axis in 'xyz':
            self.add('arrow:' + axis, 8)

    def draw_prepare(self, context):
        from .. import work

        o = work.picked()
        region, view = context.region, context.region_data
        centre = picture.middle_of(o) if o else None
        start = location_3d_to_region_2d(region, view, centre) if centre is not None else None
        for g in self.handles:
            g.hide = True
            if start is None:
                continue
            ahead = location_3d_to_region_2d(
                region, view, centre + Vector([0.1 if 'xyz'[i] == g.bone[-1] else 0 for i in range(3)])
            )
            if ahead is None or (ahead - start).length < 1:
                continue  # this axis points at the eye: no arrow to hold
            g.origin = start
            g.matrix_basis = Matrix.Translation((*(start + (ahead - start).normalized() * look.px(80)), 0))
            g.hide = False


class M3DS_GGT_lines(_Handles, bpy.types.GizmoGroup):
    bl_idname = 'M3DS_GGT_lines'
    bl_label = 'Lines to match the camera'

    @classmethod
    def poll(cls, context):
        return _free_hands() and model.now.matching and context.region_data.view_perspective == 'CAMERA'

    def setup(self, context):
        self.handles = []
        for i in range(4):
            for end in (0, 1):
                self.add(f'line:end:{i}:{end}', 9, True)
        for i in (0, 1):
            self.add(f'line:dot:{i}', 12)

    def draw_prepare(self, context):
        frame, held = camera_frame(context.region, context.region_data), model.now.lines
        for g in self.handles:
            g.hide = frame is None or held is None
            if not g.hide:
                _, kind, i, *end = g.bone.split(':')
                p = held['dots'][int(i)] if kind == 'dot' else held['lines'][int(i)][int(end[0])]
                g.matrix_basis = Matrix.Translation((*_on_frame(frame, p), 0))


def _on_frame(frame, p):
    (x0, y0), (x1, y1) = frame
    return Vector((x0 + (x1 - x0) * p.x, y0 + (y1 - y0) * p.y))


_changes = [0]  # depsgraph updates seen: what is drawn from the scene is worked out again only after one
_gap_seen = [None, None]


@bpy.app.handlers.persistent
def _changed(*_):
    _changes[0] += 1


def _gap(context):
    """(height in metres, point on the body, point on the floor) when the problem worked on is about the floor and this is one of its frames.
    Measured once per frame and change of the scene: the handles and the drawing of the view both ask on every redraw"""
    m = model.now
    card = m.in_hand if m.progress is None and not m.preview else None
    key = (_changes[0], context.scene.frame_current, id(card), m.asked, len(m.people))
    if _gap_seen[0] != key:
        _gap_seen[:] = [key, _measure_gap(context, card)]
    return _gap_seen[1]


def _wrong_foot(rig, gap):
    """The handle of the foot the gap was measured at"""
    if gap is None or abs(gap[0]) <= 0.005 or not pose_tools.is_standard(rig):
        return None
    return min(
        ('foot_ik.L', 'foot_ik.R'), key=lambda b: (rig.matrix_world @ rig.pose.bones[b].head - gap[1]).to_2d().length
    )


def _measure_gap(context, card):
    root, rig = picture.person()
    if not (card and rig and card.id in ('contact', 'floating') and context.scene.frame_current in card.frames):
        return None
    depsgraph = context.evaluated_depsgraph_get()
    low = pose_tools._low(pose_tools.body_meshes(root), depsgraph)
    if low is None:
        return None
    z = pose_tools.surface(context.scene, depsgraph, low, {o.name for o in root.children_recursive}, 2)
    return None if z is None else (low.z - z, low, Vector((low.x, low.y, z)))


def _draw_lines(region, view):
    frame, held = camera_frame(region, view), model.now.lines
    if not (frame and held):
        return
    for i, (p, q) in enumerate(held['lines']):
        a, b = _on_frame(frame, p), _on_frame(frame, q)
        picture._line(
            [a, b],
            (1, 0.15, 0.15, 1) if i == model.now.invalid_line else (0.95, 0.7, 0.25, 1) if i < 2 else (0.45, 0.8, 1, 1),
            look.px(3),
        )
        _tag(a.lerp(b, 0.5), t('line_deep' if i < 2 else 'line_side'))
    for p, key in zip(held['dots'], ('dot_feet', 'dot_head')):
        _tag(_on_frame(frame, p) + Vector((look.px(16), -look.px(8))), t(key))


def _tag(at, text):
    picture._text(at.x, at.y, text, 13, (1, 1, 1, 1), (0.1, 0.105, 0.11, 0.8))


def sample_neighbors():
    """Evaluate just the selected part, outside the draw callback. Always restore the playhead."""
    from .. import flow

    m, wm = model.now, bpy.context.window_manager
    root, rig = picture.person()
    if not pose_tools.is_standard(rig) or look.main_window() is None or look.main_window().screen.is_animation_playing:
        return
    scene = bpy.context.scene
    now, part = scene.frame_current, wm.studio_handle
    key = root.name, now, part
    if m.neighbors and m.neighbors[0] == key:
        return
    names = {ik: (upper, lower) for upper, lower, ik in pose_tools.CHAINS}
    names |= {pose_tools.LIMBS[lower]: (upper, lower) for upper, lower, _ in pose_tools.CHAINS}  # elbows and knees
    names |= {'head': (HEAD,), 'master': (TORSO,), 'pelvis': (TORSO,), 'chest': (TORSO,)}
    pieces = [o for o in pose_tools.body_meshes(root) if o.name.rsplit('_', 1)[-1] in names.get(part, ())]
    frames = pose_tools.pose_frames(rig)
    result = []
    try:
        for f in (max((x for x in frames if x < now), default=None), min((x for x in frames if x > now), default=None)):
            result.append([])
            if f is None:
                continue
            scene.frame_set(f)
            deps = bpy.context.evaluated_depsgraph_get()
            for o in pieces:
                points = pose_tools._points(o, deps)
                result[-1].append([Vector(p) for p in points[:: max(1, len(points) // 256)]])
    finally:
        scene.frame_set(now)
    m.neighbors = key, result
    flow.redraw()


def _draw_ghosts(region, view):
    """The saved poses before (dashed) and after this frame"""
    from mathutils.geometry import convex_hull_2d

    root, rig = picture.person()
    if not pose_tools.is_standard(rig):
        return
    sampled = model.now.neighbors
    key = root.name, bpy.context.scene.frame_current, bpy.context.window_manager.studio_handle
    if sampled and sampled[0] == key and any(sampled[1]):
        for pieces, color in zip(sampled[1], ((1, 0.75, 0.35), (0.4, 0.9, 0.75))):
            for points in pieces:
                projected = [q for p in points if (q := location_3d_to_region_2d(region, view, p)) is not None]
                if len(projected) < 3:
                    continue
                hull = [projected[i] for i in convex_hull_2d(projected)]
                if len(hull) >= 3:
                    picture._fill(hull, (*color, 0.16))
                    picture._line(hull, (*color, 0.85), look.px(1.5), closed=True)
        return
    for colour, dashed, sticks in _ghost_sticks(rig, key):
        handle = bpy.context.window_manager.studio_handle
        indices = {ik: [3 + i * 2, 4 + i * 2] for i, (_, _, ik) in enumerate(pose_tools.CHAINS)}
        for index, (p, q) in enumerate(sticks):
            if handle in indices and index not in indices[handle]:
                continue
            a, b = location_3d_to_region_2d(region, view, p), location_3d_to_region_2d(region, view, q)
            if a and b:
                n = max(1, round((a - b).length / look.px(12))) if dashed else 1
                for k in range(n):
                    picture._line(
                        [a.lerp(b, k / n), a.lerp(b, (k + (0.55 if dashed else 1)) / n)], colour, look.px(2.5)
                    )


_ghosts = [None, ()]


def _ghost_sticks(rig, key):
    """The sticks of the saved poses before and after this frame: worked out once per frame and change of the scene, not on every redraw"""
    key = (key, rig.name, _changes[0])
    if _ghosts[0] != key:
        now, frames = bpy.context.scene.frame_current, pose_tools.pose_frames(rig)
        out = []
        for f, colour, dashed in (
            (max((f for f in frames if f < now), default=None), (1, 0.75, 0.35, 0.9), True),
            (min((f for f in frames if f > now), default=None), (0.4, 0.9, 0.75, 0.9), False),
        ):
            out.append((colour, dashed, list(pose_tools.sticks(rig, f)) if f is not None else []))
        _ghosts[:] = [key, out]
    return _ghosts[1]


CAMERA_COLOUR = (*look.ACCENT, 1)


def camera_spots(camera, frames):
    """Where the camera is on these frames, from its own keys"""
    loc = {c.array_index: c for c in curves(camera) if c.data_path == 'location'}
    parent = camera.parent.matrix_world if camera.parent else Matrix()
    return [parent @ Vector([loc[i].evaluate(f) if i in loc else camera.location[i] for i in range(3)]) for f in frames]


def camera_path(camera, scene):
    """Where the camera is through the shot (a camera without keys stands still: no path)"""
    if not any(c.data_path == 'location' for c in curves(camera)):
        return []
    first, last = scene.frame_start, scene.frame_end
    return camera_spots(camera, range(first, last + 1, max(1, (last - first) // 120)))


def _draw_camera(region, view):
    """In Free view: the camera as a pyramid pointing where it looks, its path through the shot, and an arrow at the edge
    when it is out of sight. Blender's own camera drawing is switched off with the other extras, so that the view stays clean"""
    scene = bpy.context.scene
    camera = scene.camera
    if not camera or view.view_perspective == 'CAMERA':
        return
    path = [location_3d_to_region_2d(region, view, p) for p in camera_path(camera, scene)]
    path = [p for p in path if p]
    for a, b in zip(path[::2], path[1::2]):  # dashed: where it goes during the shot
        picture._line([a, b], (*CAMERA_COLOUR[:3], 0.6), look.px(2))
    m = camera.matrix_world.normalized()
    size = max(0.4, (m.translation - view.view_location).length * 0.08)
    corners = [m @ (c * size / max(0.001, abs(c.z))) for c in camera.data.view_frame(scene=scene)]
    apex = location_3d_to_region_2d(region, view, m.translation)
    ends = [location_3d_to_region_2d(region, view, c) for c in corners]
    w, h = region.width, region.height
    if apex and all(ends) and 0 <= apex.x <= w and 0 <= apex.y <= h:
        for e in ends:
            picture._line([apex, e], CAMERA_COLOUR, look.px(2.5))
        picture._line(ends, CAMERA_COLOUR, look.px(2.5), closed=True)
        top = location_3d_to_region_2d(
            region, view, (corners[0] + corners[3]) / 2 + m.to_3x3() @ Vector((0, size * 0.45, 0))
        )
        if top:  # the triangle marks the top of the picture
            picture._fill([ends[0], ends[3], top], (*CAMERA_COLOUR[:3], 0.85))
        _tag(apex + Vector((look.px(14), look.px(8))), t('camera_here'))
        return
    # out of sight: an arrow on the edge of the view, towards the camera
    centre = Vector((w / 2, h / 2))
    target = (
        apex
        if apex
        else centre
        + (centre - location_3d_to_region_2d(region, view, 2 * view.view_location - m.translation, default=centre))
    )
    d = target - centre
    if d.length < 1:
        return
    d.normalize()
    k = min((w / 2 - look.px(40)) / max(abs(d.x), 1e-6), (h / 2 - look.px(40)) / max(abs(d.y), 1e-6))
    tip = centre + d * k
    side = Vector((-d.y, d.x)) * look.px(12)
    picture._fill([tip, tip - d * look.px(26) + side, tip - d * look.px(26) - side], CAMERA_COLOUR)
    label = tip - d * look.px(34)
    _tag(
        Vector(
            (
                min(max(label.x - look.px(60), look.px(8)), w - look.px(170)),
                min(max(label.y - look.px(12), look.px(60)), h - look.px(40)),
            )
        ),
        t('camera_way'),
    )


def _draw_tools(region, view, m, wm):
    frame = camera_frame(region, view)
    if frame:
        _draw_wipe(frame, m, wm.studio_wipe)
        if m.drawer == 'framing' and wm.m3ds_advanced:  # the points are drawn while their drawer is on screen
            _draw_landmarks(region, view, frame, m.landmarks)
    if m.trail and not m.preview:
        _draw_trail(region, view, m.trail)
    if m.placing == 'thing':
        _draw_footprint(region, view, m)


PINNED = (0.29, 0.93, 0.76, 1)  # as the protected poses on the timeline: what stays where it is


def _draw_pins(region, view):
    """The place where each pinned hand and foot of the person is held, with a line to it on the frames where it is still somewhere else"""
    from ..work.editing import handle_name, point

    _, rig = picture.person()
    for bone, place in model.now.pins.get(rig.name, {}).items() if rig else ():
        at, now = (location_3d_to_region_2d(region, view, p) for p in (place, point(rig, bone)))
        if at is None:
            continue
        if now is not None and (now - at).length > 1:
            picture._line([now, at], PINNED, look.px(2))
        picture._tris(picture._sign('box', at.x, at.y, look.px(5)), PINNED)
        words = t('pinned_here', limb=handle_name(bone))
        left = min(at.x + look.px(20), region.width - picture._width(words, 13) - look.px(24))
        _tag(Vector((left, at.y - look.px(8))), words)


def _draw_wipe(frame, m, ratio):
    """The video over the left part of the picture"""
    # kept by its name: an undo may have taken the picture out of the file
    image = bpy.data.images.get(m.wipe_image) if m.wipe and isinstance(m.wipe_image, str) else None
    if image is None or bpy.context.scene.frame_current != m.wipe_frame:
        return
    (x, y), (u, v) = frame
    d = x + (u - x) * ratio
    shader = gpu.shader.from_builtin('IMAGE')
    shader.bind()
    shader.uniform_sampler('image', gpu.texture.from_image(image))
    batch_for_shader(
        shader,
        'TRI_FAN',
        {'pos': [(x, y), (d, y), (d, v), (x, v)], 'texCoord': [(0, 0), (ratio, 0), (ratio, 1), (0, 1)]},
    ).draw(shader)
    picture._line([(d, y), (d, v)], (0.95, 0.95, 1, 1), 2)


def _draw_landmarks(region, view, frame, landmarks):
    """Each point of the room, tied to the place in the picture it was matched with"""
    for p, q in landmarks:
        a = location_3d_to_region_2d(region, view, Vector(p))
        b = _on_frame(frame, Vector(q))
        if a is not None:
            picture._line([a, b], (1, 0.65, 0.2, 1), 2)
            picture._line(picture._circle(*b, 6), (0.2, 0.95, 1, 1), 2, True)


def _draw_trail(region, view, trail):
    """The way a part or the camera goes, with its first and last frame"""
    points = [location_3d_to_region_2d(region, view, p) for _, p, _ in trail]
    for p, q in zip(points, points[1:]):
        if p and q:
            picture._line([p, q], (0.2, 0.91, 1, 0.9), look.px(2))
    ends = max(1, len(points) - 1)
    for p, row in zip(points[::ends], trail[::ends]):
        if p:
            _tag(p, str(row[0]))


def _draw_footprint(region, view, m):
    """The ground a thing being put down will take, and what it will stand on"""
    o = bpy.data.objects.get(m.footprint)
    if not o:
        return
    lo, hi = scene_tools.box_of(o)
    pts = [
        location_3d_to_region_2d(region, view, o.matrix_world @ Vector((x, y, lo.z)))
        for x, y in [(lo.x, lo.y), (hi.x, lo.y), (hi.x, hi.y), (lo.x, hi.y)]
    ]
    if all(pts):
        picture._line(pts, (0.35, 1, 0.7, 1), 2, True)
        _tag(pts[0], m.placing_on)
