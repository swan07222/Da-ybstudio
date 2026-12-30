"""picture.py's handles: the round and square handle, and what a drag on it moves (a person, a thing, an axis, a line)."""

from __future__ import annotations

import math
import time

import bpy
from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
import gpu
from mathutils import Matrix, Vector
from mathutils.geometry import intersect_line_plane

from .. import flow, look, model
from ..scene import fixes, geometry, people, pose_tools, scene_tools
from ..texts import t
from .. import picture
from . import paint


# elbow or knee -> the hand or foot it belongs to
BEND_OF = {people.LIMBS[lower]: end for _, lower, end in people.CHAINS}


class M3DS_GT_handle(bpy.types.Gizmo):
    """A handle that grows under the mouse: round ones move a person or thing, square ones pull a face or the end of a line"""

    bl_idname = 'M3DS_GT_handle'
    # off: the way to its own spot, when that is out of the view; size: of the circles of this person, 1 or less; others: where all of them are; shown: was it drawn the last time
    __slots__ = ('bone', 'radius', 'problem', 'square', 'held', 'origin', 'off', 'size', 'others', 'shown')

    def _place(self):
        return self.matrix_basis.translation.xy, look.px(self.radius * self.size) * (1.3 if self.is_highlight else 1)

    def _wanted(self, wm):
        """Is it drawn? The circle of an elbow or a knee only near the pointer, or when it or its hand or foot is the chosen part: four
        more circles on every person cover much of them"""
        end = BEND_OF.get(self.bone)
        if end is None or self.is_highlight or self.held or wm.studio_handle in (self.bone, end):
            return True
        (x, y), r = self._place()
        return any(math.dist(picture._pointer, p) <= 3 * r for p in ((x, y), self.origin or (x, y)))

    def _arrow(self):
        """(start, tip, colour) of an X, Y or Z arrow on screen"""
        (x, y), _ = self._place()
        return Vector(self.origin), Vector((x, y)), AXIS_COLOURS[self.bone[-1]]

    def draw(self, context):
        if self.bone.startswith('arrow:'):
            start, tip, colour = self._arrow()
            gpu.state.blend_set('ALPHA')
            hot = self.is_highlight or self.held
            way = (tip - start).normalized()
            side = Vector((-way.y, way.x)) * look.px(7 if hot else 6)
            back = tip - way * look.px(16 if hot else 14)
            paint.line([start, back], (*colour, 1), look.px(4 if hot else 3))
            paint.fill([tip, back + side, back - side], (*colour, 1))
            paint.text(
                tip.x + way.x * look.px(8) - look.px(4),
                tip.y + way.y * look.px(8) - look.px(6),
                self.bone[-1].upper(),
                13,
                (1, 1, 1, 1),
                (*[c * 0.5 for c in colour], 0.9),
            )
            gpu.state.blend_set('NONE')
            return
        wm = context.window_manager
        self.shown = self._wanted(wm)
        if not self.shown:
            return
        (x, y), r = self._place()
        gpu.state.blend_set('ALPHA')
        if getattr(self, 'origin', None) is not None:  # its own spot is over there
            paint.line([self.origin, (x, y)], (0.9, 0.95, 1, 0.85), look.px(2))
        if self.bone in picture.HANDLES and (self.is_highlight or self.held):
            from ..work.editing import handle_name

            label = handle_name(self.bone) + ' · ' + t('reach_' + wm.m3ds_reach)
            wide, at = paint.width(label, 14) + look.px(20), x + look.px(20)
            if self.size < 1:
                # beside a small person: over them it would hide what is moved
                first, last = min(p.x for p in self.others), max(p.x for p in self.others)
                at = last + look.px(20)
                if at + wide > context.region.width and first > context.region.width - last:
                    at = first - look.px(20) - wide  # no room there, and more on the other side
            paint.text(
                max(4, min(context.region.width - wide, at)),
                y + look.px(14),
                label,
                14,
                (1, 1, 1, 1),
                (0.03, 0.08, 0.16, 0.9),
            )
        points = paint.corners(x - r, y - r, 2 * r, 2 * r) if self.square else paint.circle(x, y, r)
        thin = max(0.6, self.size)
        paint.fill(points, (0.02, 0.025, 0.03, 0.55 * self.size))  # a small person is seen through it
        active = self.bone == wm.studio_handle
        paint.line(
            points,
            (
                *(look.BAD if self.problem else look.ACCENT if active else look.RING),
                1 if active or self.is_highlight else 0.76,
            ),
            look.px(4 if self.is_highlight else 3) * thin,
            closed=True,
        )
        if self.problem:  # a cross in a red circle and a dot in a yellow one: the ring colour is never the only sign
            paint.segments(paint.cross(x, y, r * 0.45), (*look.BAD, 1), look.px(3) * thin)
        elif active:
            paint.fill(paint.circle(x, y, r * 0.3, 16), (*look.ACCENT, 1))
        gpu.state.blend_set('NONE')

    def test_select(self, context, location):
        if self.bone.startswith('arrow:'):  # the whole arrow, as in Blender
            start, tip, _ = self._arrow()
            p, d = Vector(location), tip - start
            k = max(0, min(1, (p - start).dot(d) / max(d.length_squared, 1e-6)))
            return 0 if (start + d * k - p).length <= look.px(8) and k > 0.15 else -1
        if self.bone in picture.HANDLES:
            picture._pointer = tuple(location)
            if self.shown != self._wanted(context.window_manager):
                context.region.tag_redraw()
        (x, y), r = self._place()
        far = math.dist(location, (x, y))
        # a small circle is taken from a little beside it too, and where several are close together the nearest is meant
        near = far <= max(r + look.px(4), look.px(12)) and all(far <= math.dist(location, p) for p in self.others)
        return 0 if near else -1

    def _start(self, context, xy, event=None):
        from .. import work

        region, view = context.region, context.region_data
        if self.bone.startswith('arrow:'):
            o = work.picked()
            if o is None or context.window_manager.m3ds_span != 'whole' and work.outside(o):
                return None
            return AxisDrag(o, self.bone[-1], region, view, xy)
        if self.bone.startswith('line'):
            return LineDrag(self.bone, region, view, xy)
        if self.bone.startswith('thing'):
            # Alt: the thing alone, without what stands on it
            carry, off = not (event and event.alt), getattr(self, 'off', None)
            return ThingDrag(self.bone[6:], region, view, xy, carry, off)
        root, rig = picture.person()
        context.window_manager.studio_handle = self.bone
        if work.outside():
            return None
        # how the part moves is told by the keys held as the drag starts (no row of buttons): Ctrl turns, Alt up/down, both depth
        ctrl, alt = bool(event and event.ctrl), bool(event and event.alt)
        how = 'depth' if ctrl and alt else 'turn' if ctrl else 'height' if alt else 'move'
        if how != 'turn' and work.pinned(rig, self.bone):
            return None
        off = getattr(self, 'off', None)
        return PoseDrag(rig, self.bone, how, region, view, xy, off) if pose_tools.is_standard(rig) else None

    def invoke(self, context, event):
        # whatever plays stands still first, on the frame it shows: that is the frame the change is made on
        if context.screen.is_animation_playing:
            bpy.ops.screen.animation_cancel(restore_frame=False)
        picture.stop_loop()
        model.now.said, model.now.play_range = None, None
        self.held = self._start(context, (event.mouse_region_x, event.mouse_region_y), event)
        if self.held is None:
            model.now.said = model.now.said or ('cannot_pose', {})
            flow.redraw()
        model.now.holding = self.held is not None
        # the press goes no further, also when this may not be taken: else what lies behind it is chosen, and the reason goes away
        return {'RUNNING_MODAL'}

    def modal(self, context, event, tweak):
        if self.held is None:
            return {'RUNNING_MODAL'}
        self.held.move((event.mouse_region_x, event.mouse_region_y), 'PRECISE' in tweak)
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
        return {'RUNNING_MODAL'}

    def exit(self, context, cancel):
        held, self.held, model.now.holding = getattr(self, 'held', None), None, False
        if held:
            if cancel:
                held.cancel()
            else:
                held.done()
            flow.redraw()  # why nothing changed is said in the strip beside the picture


class PoseDrag(pose_tools.Drag):
    def done(self):
        from .. import work

        if (
            max(
                (abs(x - y) for k, v in pose_tools.values(self.rig).items() for x, y in zip(v, self.before.get(k, v))),
                default=0,
            )
            < 1e-6
        ):
            return  # not moved (or nothing to compare): no step for Ctrl+Z
        frame = bpy.context.scene.frame_current
        from ..scene import guard
        from ..work import editing

        held = '' if guard.conflict(frame, frame) else editing.keep_pins(self.rig, self.before)
        if held or guard.conflict(frame, frame):
            self.cancel()
            return work.tell_held(held)
        pose_tools.commit(self.rig, frame, self.before, bpy.context.window_manager.m3ds_reach)
        work.step('Move ' + self.bone)
        work.tell('pose_saved', n=frame)


def standing_on(o):
    """Everything that stands on a thing, and on that in turn: {thing: the height at which its pile stands on o}"""
    from ..work import editing

    room, out, todo = editing.Standing(), {}, [o]
    while todo:
        under = todo.pop()
        for other in room.on(under):
            if other != o and other not in out:
                out[other] = out[under] if under in out else room.bottom(other)
                todo.append(other)
    return out


class ThingDrag:
    """A thing of the room: put somewhere else, or one face pulled. What stands on it goes along. off: the way from the circle to its own
    spot, when that is outside the view; the drag is as if it were held there"""

    def __init__(self, what, region, view, xy, carry=True, off=None):
        from .. import work

        self.off = Vector((0, 0)) if off is None else Vector(off)
        self.what, self.region, self.view, self.xy = what, region, view, Vector(xy) + self.off
        self.o = work.chosen()
        self.before, self.scale = self.o.matrix_world.copy(), self.o.scale.copy()
        self.top = geometry.world_box(self.o, [self.o])[1].z
        self.piles = standing_on(self.o) if carry else {}
        self.carried = [(o, o.matrix_world.copy()) for o in self.piles]
        self.size = scene_tools.size_of(self.o, [self.o])  # what a square pulls: this mesh alone
        # what the mouse looks through while it moves
        self.mine = {x.name for o in (self.o, *(o for o, _ in self.carried)) for x in scene_tools.parts(o)}
        self.foot = scene_tools.bottom(self.o)
        self.centre = self._centre()
        self.start = self._floor(self.xy, self.foot)
        if what[0] in '+-':
            self.axis, self.side = 'xyz'.index(what[1]), 1 if what[0] == '+' else -1
            self.way = self.before.col[self.axis].to_3d().normalized() * self.side
            self.grip = self._along(self.xy)
        self.moved = False

    def _centre(self):
        lo, hi = scene_tools.box_of(self.o)
        return self.o.matrix_world @ Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))

    def _ray(self, xy):
        return region_2d_to_origin_3d(self.region, self.view, xy), region_2d_to_vector_3d(self.region, self.view, xy)

    def _floor(self, xy, z):
        eye, way = self._ray(xy)
        p = intersect_line_plane(eye, eye + way, Vector((0, 0, z)), Vector((0, 0, 1)))
        return p if p is not None and (p - eye).dot(way) > 0 and (p - eye).length < 100 else None

    def _along(self, xy):
        """How far along the face's direction the mouse is"""
        eye, way = self._ray(xy)
        n = way.cross(self.way).cross(way)
        return (eye - self.centre).dot(n) / self.way.dot(n) if abs(self.way.dot(n)) > 1e-4 else 0

    def move(self, xy, fine=False):
        o, xy = self.o, Vector(xy) + self.off
        self.moved = True
        if self.what == 'turn':
            deg = math.degrees((xy.x - self.xy.x) * 0.01)
            deg = deg if fine else round(deg / 5) * 5
            o.matrix_world = self.before
            bpy.context.view_layer.update()  # its parts go back too: they tell where its middle is
            scene_tools.turn_upright(o, math.radians(deg))
        elif self.what == 'scale':
            # bigger to the right, smaller to the left; it keeps standing where it stood
            f = 2 ** ((xy.x - self.xy.x) * 0.005)
            f = f if fine else max(0.05, round(f * 20) / 20)
            o.scale = self.scale * f
            bpy.context.view_layer.update()
            scene_tools.slide(o, self.centre - self._centre())
        elif self.what == 'move':
            # it stands on the level surface under the mouse, so that nothing hangs in the air
            eye, way = self._ray(xy)
            # what is under it outside the view nobody sees: there it keeps its height
            lies = o.get(scene_tools.KIND) in scene_tools.FLAT or self.off.length > 1
            now = (
                None
                if lies
                else scene_tools.under_ray(
                    bpy.context.scene,
                    bpy.context.evaluated_depsgraph_get(),
                    eye,
                    way,
                    self.mine | scene_tools.people_names(),
                )[0]
            )
            now = now or self._floor(xy, self.foot)
            if now is None or self.start is None:
                return
            by = now - self.start
            if not fine:
                by = Vector((round(by.x / 0.05) * 0.05, round(by.y / 0.05) * 0.05, by.z))
            o.matrix_world = Matrix.Translation(by) @ self.before
        else:
            size = self.size[self.axis] + self._along(xy) - self.grip
            size = size if fine else round(size / scene_tools.GRID) * scene_tools.GRID
            scene_tools.stretch(o, self.axis, self.side, size)
        bpy.context.view_layer.update()
        if self.carried:
            for other, was in self.carried:
                if self.what in ('move', 'turn'):
                    by = o.matrix_world @ self.before.inverted()
                elif self.what == 'scale':  # it stays on the part it stands on
                    by = Matrix.Translation((0, 0, (self.piles[other] - self.foot) * (f - 1)))
                else:
                    by = Matrix.Translation((0, 0, geometry.world_box(o, [o])[1].z - self.top))
                other.matrix_world = by @ was
            bpy.context.view_layer.update()

    def cancel(self):
        if self.what[0] in '+-':
            scene_tools.stretch(self.o, self.axis, self.side, self.size[self.axis])
        self.o.matrix_world = self.before
        for other, was in self.carried:
            other.matrix_world = was

    def done(self):
        from .. import work

        if self.moved:
            work.step('Change thing')


AXIS_COLOURS = {
    'x': (0.93, 0.25, 0.32),
    'y': (0.48, 0.8, 0.16),
    'z': (0.2, 0.52, 0.96),
}  # Blender's own colours for X, Y and Z


def middle_of(o):
    """The middle of a thing in the room, where its arrows start"""
    meshes = scene_tools.parts(o) if o.type in ('MESH', 'EMPTY') else []
    if meshes:
        lo, hi = scene_tools.box_of(o, meshes)
        return o.matrix_world @ ((lo + hi) / 2)
    return o.matrix_world.translation.copy()


class AxisDrag:
    """Blender's X, Y and Z arrows: the thing slides along one axis of the room. A thing that moves by itself (the camera, a bag) has its
    path moved on this frame only, on this frame and less and less on those near it, or in the whole shot, as m3ds_span says"""

    def __init__(self, o, axis, region, view, xy):
        self.o, self.index, self.region, self.view = o, 'xyz'.index(axis), region, view
        self.span = bpy.context.window_manager.m3ds_span
        people.own_action(o)
        if self.span != 'whole':  # with keys on X alone, a move along Z on this frame would go through the whole shot
            scene_tools._all_axes(o, 'location')
        self.way = Vector([1.0 if i == self.index else 0.0 for i in range(3)])
        self.centre = middle_of(o)
        self.grip = self._along(xy)
        self.by, self.moved = 0.0, False
        scene = bpy.context.scene
        self.frame = scene.frame_current
        self.whole = self.span == 'whole'
        self.weights = {self.frame: 1.0} if self.span == 'here' else scene_tools.span_weights(self.frame)
        if self.span == 'here':
            scene_tools._hold_shape(o, 'location', self.frame)
        # a metre that way as a change of its location: of one number, or of several when it hangs on something turned
        self.share = scene_tools.own_way(o, self.way)
        axes = [i for i in range(3) if abs(self.share[i]) > 1e-6 * self.share.length]
        self.keyed = [c for c in scene_tools.curves(o) if c.data_path == 'location' and c.array_index in axes]
        self.free = [i for i in axes if i not in {c.array_index for c in self.keyed}]
        # how the keys were: every move is worked out from them again, so that cancelling (and dragging back) is exact
        self.snap = [
            [
                (k.co.x, k.co.y, k.handle_left.x, k.handle_left.y, k.handle_right.x, k.handle_right.y)
                for k in c.keyframe_points
            ]
            for c in self.keyed
        ]
        self.base = o.location.copy()
        self.added = []
        self.held = fixes.held_copy(o) if self.keyed and self.span == 'near' else None
        self.shown_at = 0.0  # when the frame was last worked out again (at most 30 times a second while dragging)

    def _along(self, xy):
        eye, way = (
            region_2d_to_origin_3d(self.region, self.view, xy),
            region_2d_to_vector_3d(self.region, self.view, xy),
        )
        n = way.cross(self.way).cross(way)
        return (eye - self.centre).dot(n) / self.way.dot(n) if abs(self.way.dot(n)) > 1e-4 else 0.0

    def _restore(self):
        for c, frame in self.added:  # the keys put in
            k = next((k for k in c.keyframe_points if abs(k.co.x - frame) < 1e-6), None)
            if k is not None:
                c.keyframe_points.remove(k)
        self.added = []
        for c, keys in zip(self.keyed, self.snap):
            for k, (x, y, lx, ly, rx, ry) in zip(c.keyframe_points, keys):
                k.co.x, k.co.y, k.handle_left.x, k.handle_left.y, k.handle_right.x, k.handle_right.y = (
                    x,
                    y,
                    lx,
                    ly,
                    rx,
                    ry,
                )

    def _shift(self, metres):
        """The thing is `metres` from where it was"""
        for i in self.free:
            self.o.location[i] = self.base[i] + metres * self.share[i]
        if self.keyed:
            self._restore()
            for c in self.keyed:
                far = metres * self.share[c.array_index]
                was = {f: c.evaluate(f) for f in self.weights} if metres and not self.whole else {}
                there = set()
                for k in c.keyframe_points:
                    by = far * (1.0 if self.whole else self.weights.get(k.co.x, 0.0))
                    there.add(k.co.x)
                    k.co.y += by
                    k.handle_left.y += by
                    k.handle_right.y += by
                for f, y in was.items():
                    if f not in there:
                        c.keyframe_points.insert(f, y + far * self.weights[f], options={'FAST'})
                        self.added.append((c, f))
                c.update()
        self._show(force=metres == 0.0)

    def _show(self, force=False):
        """A moved path shows at once; a thing without keys has moved already. Worked out again at most 30 times a second while the
        mouse moves, and always when the drag ends"""
        if not self.keyed:
            if force:
                bpy.context.view_layer.update()
            return
        if force or time.monotonic() - self.shown_at > 1 / 30:
            self.shown_at = time.monotonic()
            scene = bpy.context.scene
            scene.frame_set(scene.frame_current)

    def move(self, xy, fine=False):
        by = self._along(xy) - self.grip
        by = by if fine else round(by / scene_tools.GRID) * scene_tools.GRID
        if by != self.by:
            self._shift(by)
            self.by, self.moved = by, True

    def cancel(self):
        self._shift(0.0)
        self.by = 0.0
        self._drop_copy()

    def _drop_copy(self):
        if self.held:
            fixes.drop_copy(self.held)
            self.held = None

    def done(self):
        from .. import work
        from ..scene import guard

        self._show(force=True)  # the last move may not be shown yet
        if not (self.moved and self.by):
            return self._drop_copy()
        # keys that moved: never on a protected pose, and (Near frames) never across a cut
        if self.keyed:
            frames = [k.co.x for c in self.keyed for k in c.keyframe_points] + [self.frame]
            near = [f for f, w in self.weights.items() if w]
            first, last = (min(frames), max(frames)) if self.whole else (min(near), max(near))
            if guard.conflict(int(first), int(last), cross=not self.whole):
                self.cancel()
                return work.tell('protected_motion')
        if self.held:  # the keys at the ends of the stretch must not bend what lies beyond
            fixes.as_before(self.o, self.held, {f for f, w in self.weights.items() if w})
            self._show(force=True)
        self._drop_copy()
        work.step('Move ' + self.o.name + ' along ' + 'XYZ'[self.index])


class LineDrag:
    """The end of a line, or a dot, that the camera is matched with"""

    def __init__(self, what, region, view, xy):
        _, kind, i, *end = what.split(':')
        held = model.now.lines
        self.list, self.i = (held['dots'], int(i)) if kind == 'dot' else (held['lines'][int(i)], int(end[0]))
        self.was, self.region, self.view, self.mouse = self.list[self.i].copy(), region, view, Vector(xy)
        self.by = Vector((0, 0))

    def move(self, xy, fine=False):
        frame = picture.camera_frame(self.region, self.view)
        if frame:
            (x0, y0), (x1, y1) = frame
            self.by += (Vector(xy) - self.mouse) * (0.2 if fine else 1)  # Shift in the middle of a drag makes no jump
            self.mouse = Vector(xy)
            p = self.was + Vector((self.by.x / (x1 - x0), self.by.y / (y1 - y0)))
            self.list[self.i] = Vector((min(1, max(0, p.x)), min(1, max(0, p.y))))

    def cancel(self):
        self.list[self.i] = self.was

    def done(self):
        pass
