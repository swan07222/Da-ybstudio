"""The selected person's movement read over a range of frames: feet above or in the floor, sliding, hands at a thing, sudden speed."""


class MotionRanges:
    """Collect contiguous observations in constant space for the most pronounced intervals."""

    def __init__(self):
        self.pending = {}
        self.best = []

    def observe(self, kind, side, frame, cm):
        key = kind, side
        if key in self.pending and self.pending[key][1] != frame - 1:
            self.finish(key)
        first, _, peak = self.pending.get(key, (frame, frame, 0))
        self.pending[key] = first, frame, max(cm, peak)

    def finish(self, key):
        a, b, peak = self.pending.pop(key)
        if a == b and key[0] == 'slide':
            return
        self.best.append((peak, a, b, *key))
        self.best.sort(reverse=True)
        del self.best[6:]

    def boundary(self):
        for key in list(self.pending):
            self.finish(key)


def drift(foot, support, previous):
    """Measure relative to the surface even on a rotating or translating platform."""
    if previous is None or previous[0] != support.name:
        return None
    return (foot - support.matrix_world @ previous[1]).xy.length * 100


def inside_target(obj, point):
    """A conservative hint for solid props. Require outward-facing exits in six directions."""
    from mathutils import Vector

    for axis in range(3):
        for sign in (-1, 1):
            direction = Vector((0, 0, 0))
            direction[axis] = sign
            hit, _, normal, _ = obj.ray_cast(point, direction)
            if not hit or normal.dot(direction) <= 0:
                return False
    return True


class _Scan:
    """The movement of one person read frame by frame: peaks {name: (amount, frame)}, and the ranges where something is off"""

    def __init__(self, root, rig, target, supports, people, cuts, objects):
        from . import pose_tools as pose
        from ..work import editing

        self.pose, self.editing = pose, editing
        self.rig, self.target, self.supports, self.people, self.cuts = rig, target, supports, people, cuts
        self.objects = objects
        meshes = pose.body_meshes(root)
        self.feet = {side: editing.foot_meshes(meshes, side) for side in 'LR'}
        self.peaks, self.ranges, self.missing = {}, MotionRanges(), set()
        self.prior, self.velocity, self.contacts = {}, {}, {}
        self.still = {}  # the boxes of things that never move, see ground.surface_bounds

    def peak(self, name, amount, frame):
        if amount > self.peaks.get(name, (0, 0))[0]:
            self.peaks[name] = (amount, frame)

    def look(self, f, deps, fps):
        """Read the frame the scene stands on"""
        if f in self.cuts:
            self.prior.clear()
            self.velocity.clear()
            self.contacts.clear()
            self.ranges.boundary()
        bounds = list(self.pose.surface_bounds(self.objects, deps, still=self.still))
        thing = self.target.evaluated_get(deps) if self.target else None
        if thing:
            self._body(f, thing)
        for side in 'LR':
            self._foot(f, side, bounds, deps)
            if thing:
                self._hand(f, side, thing)
        self._speed(f, fps)

    def _body(self, f, thing):
        matrix = thing.matrix_world
        back = matrix.inverted_safe()
        for bone in ('pelvis', 'chest'):
            local = back @ self.editing.point(self.rig, bone)
            if inside_target(thing, local):
                hit, nearest, _, _ = thing.closest_point_on_mesh(local)
                if hit:
                    self.ranges.observe('body', bone, f, (matrix @ nearest - matrix @ local).length * 100)

    def _foot(self, f, side, bounds, deps):
        key = 'foot_ik.' + side
        foot = self.editing.point(self.rig, key)
        low = self.editing.foot_low(self.rig, side, self.feet[side], deps)
        chosen = self.supports[side]
        suitable = (row for row in bounds if (row[0].name == chosen if chosen else row[0].name not in self.people))
        z, support = self.pose.surface_hit(suitable, low, 1.0)
        if z is None:
            if chosen:
                self.missing.add(side)
            self.prior.pop(key, None)
            return
        gap = low.z - z
        self.peak('gap', gap * 100, f)
        self.peak('sink', -gap * 100, f)
        if gap < -0.01:
            self.ranges.observe('sink', side, f, -gap * 100)
        if abs(gap) > 0.02:
            self.prior.pop(key, None)
            return
        cm = drift(foot, support, self.prior.get(key))
        if cm is not None:
            self.peak('slide', cm, f)
            if cm > 1:
                self.ranges.observe('slide', side, f, cm)
        self.prior[key] = support.name, support.matrix_world.inverted_safe() @ foot

    def _hand(self, f, side, thing):
        matrix = thing.matrix_world
        hand = self.editing.point(self.rig, 'hand_ik.' + side)
        local = matrix.inverted_safe() @ hand
        hit, nearest, normal, _ = thing.closest_point_on_mesh(local)
        if not hit:
            self.contacts.pop(side, None)
            return
        cm = (matrix @ nearest - hand).length * 100
        self.peak('hand_' + side, cm, f)
        if (local - nearest).dot(normal) < 0 and inside_target(thing, local):
            self.ranges.observe('inside', side, f, cm)
        elif cm > 5 and self.contacts.get(side, 0) >= 2:
            self.ranges.observe('release', side, f, cm)
        self.contacts[side] = self.contacts.get(side, 0) + 1 if cm <= 2 else 0

    def _speed(self, f, fps):
        for key in ('master', 'hand_ik.L', 'hand_ik.R'):
            pos = self.editing.point(self.rig, key)
            if key in self.prior:
                speed = (pos - self.prior[key]) * fps
                if key in self.velocity:
                    name = 'acceleration' if key == 'master' else 'wrist'
                    self.peak(name, (speed - self.velocity[key]).length * fps, f - 1)
                self.velocity[key] = speed
            self.prior[key] = pos


def inspect_motion():
    """Read the selected person's motion without modifying the scene or its QC report."""
    import bpy
    import time
    from .. import flow, model, work
    from . import frames, scene_tools

    m, scene, wm = model.now, bpy.context.scene, bpy.context.window_manager
    root, rig = work.who()
    if not flow.can_change() or not flow.job or not root or not rig:
        return
    first, last = work.span()
    if first > last:
        return
    target = scene.objects.get(wm.studio_target)
    if target and target.type != 'MESH':
        target = None
    fps = scene.render.fps / scene.render.fps_base
    cuts = frames.cuts()
    who = m.names().get(root.name, root.name)

    def scan(_):
        here, subframe = scene.frame_current, scene.frame_subframe
        started_scan = time.perf_counter()
        supports = {side: getattr(wm, 'studio_support_' + side.lower()) for side in 'LR'}
        people = scene_tools.people_names()
        objects = [
            o
            for o in scene.objects
            if o.type == 'MESH' and (o.name in supports.values() or ('' in supports.values() and o.name not in people))
        ]
        found = _Scan(root, rig, target, supports, people, cuts, objects)
        slow = (0, first)
        try:
            for f in range(first, last + 1):
                started = time.perf_counter()
                scene.frame_set(f)
                slow = max(slow, ((time.perf_counter() - started) * 1000, f))
                found.look(f, bpy.context.evaluated_depsgraph_get(), fps)
                flow.tell_progress(f - first + 1, last - first + 1, 'look')
                yield
        finally:
            scene.frame_set(here, subframe=subframe)
        found.peaks['slow'] = slow
        found.ranges.boundary()
        m.motion_review = dict(
            who=who,
            actor=root.name,
            first=first,
            last=last,
            target=target.name if target else '',
            peaks=found.peaks,
            ranges=sorted(found.ranges.best, key=lambda row: row[1]),
            missing=found.missing,
            seconds=time.perf_counter() - started_scan,
        )

    flow.begin('look', lambda tell, cancelled: None, scan)


def draw_motion(layout, context, m):
    from .. import work
    from ..work import desk
    from ..texts import t

    if not m.people or not work.who()[1]:
        return
    box = layout.box()
    a, b = work.span()
    desk.op(box, 'scan_motion', *desk.pair('scan_motion', a=a, b=b))
    report = m.motion_review
    if not report or report['actor'] != work.who()[0].name:
        return
    desk.words(box, *desk.pair('scan_last', name=report['who'], a=report['first'], b=report['last']))
    if report['target']:
        box.label(text=report['target'], translate=False)
    box.label(text=t('scan_elapsed', seconds=f"{report['seconds']:.2f}"), translate=False)
    if report['missing']:
        desk.words(box, *desk.pair('scan_support_missing'))
    if report['ranges']:
        desk.words(box, *desk.pair('scan_hint'))
        for cm, start, end, kind, side in report['ranges']:
            part = t('scan_' + side)
            label = t('scan_' + kind, part=part, cm=f'{cm:.1f}')
            span = str(start) if start == end else f'{start}–{end}'
            text = f'{span}  ·  {label}'
            desk.op(box, 'review_range', text, text, f'{start},{end}')
    for key, (value, frame) in report['peaks'].items():
        label = t('peak_' + key, value=f'{value:.2f}')
        desk.op(box, 'jump', f'{frame}  ·  {label}', f'{frame}  ·  {label}', frame)
