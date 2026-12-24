"""A change that is shown but not yet decided on, the state before it, and the frames it must leave as they were."""

from __future__ import annotations

import contextlib
import math
import weakref

import bpy

from .fcurves import curves, own_action


class Stuck(Exception):
    """The fix cannot be made; the key of a text says why"""


def relay(steps, told):
    """The steps of a generator told as part of a longer work: told(done, total) is what is yielded. Gives back what it returns"""
    while True:
        try:
            done, total = next(steps)
        except StopIteration as end:
            return end.value
        yield told(done, total)


def at_once(steps):
    """What a generator returns, worked through in one go"""
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


class _State:
    """Everything of an object or camera that a fix may change"""

    def __init__(self, owner):
        self.owner = owner
        ad = owner.animation_data
        self.action = ad.action if ad else None
        self.slot = ad.action_slot.identifier if self.action and ad.action_slot else None
        self.matrix = owner.matrix_basis.copy() if isinstance(owner, bpy.types.Object) else None
        # every way a bone can be turned is kept, with its scale: a rig may turn its bones by Euler angles
        self.pose = (
            {
                b.name: (
                    b.location.copy(),
                    b.rotation_mode,
                    b.rotation_quaternion.copy(),
                    b.rotation_euler.copy(),
                    tuple(b.rotation_axis_angle),
                    b.scale.copy(),
                )
                for b in owner.pose.bones
            }
            if getattr(owner, 'pose', None)
            else {}
        )
        self.lens = (owner.lens, owner.shift_x, owner.shift_y) if isinstance(owner, bpy.types.Camera) else None

    def put(self):
        o = self.owner
        if self.action is None:
            if o.animation_data:
                o.animation_data.action = None
        else:
            ad = o.animation_data or o.animation_data_create()
            ad.action = self.action
            ad.action_slot = (
                next((s for s in self.action.slots if s.identifier == self.slot), None) or self.action.slots[0]
            )
        if self.matrix is not None:
            o.matrix_basis = self.matrix
        for name, (loc, mode, quaternion, euler, axis_angle, scale) in self.pose.items():
            b = o.pose.bones[name]
            b.location, b.rotation_mode, b.rotation_quaternion, b.rotation_euler, b.scale = (
                loc,
                mode,
                quaternion,
                euler,
                scale,
            )
            b.rotation_axis_angle = axis_angle
        if self.lens:
            o.lens, o.shift_x, o.shift_y = self.lens


class Preview:
    """A change that is shown but not yet decided on"""

    def __init__(self, key, owners, work, size=0):
        self.lock = contextlib.ExitStack()
        self.unlock = weakref.finalize(self, self.lock.close)
        self.key, self.owners, self.work, self.size = key, owners, work, size
        self.facts, self.made, self.shown, self.card = {}, [], 'after', None
        self._hold()

    def _hold(self):
        self.other, copies = [], {}
        for o in self.owners:
            s = _State(o)
            if own_action(
                o
            ):  # another object moves by it too: the change goes into a copy, and thrown away this one has it back
                s.real = None
            elif s.action:
                name = s.action.name
                if name not in copies:  # a camera and its lens may share one
                    copies[name] = s.action.copy()
                s.action = copies[name]  # the fix works on the real one
                s.real = name
            self.other.append(s)

    def run(self):
        """Generator: make the change. The curves as they were are read from the copies _hold keeps, and only where keys changed"""
        self.facts = yield from self.work(self)
        for o, held in zip(self.owners, self.other):
            _restore(o, _held_curves(held), set(self.facts['frames']))
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)
        bpy.context.view_layer.update()

    def swap(self):
        now = [_State(o) for o in self.owners]
        for s in self.other:
            s.put()
        for s, n in zip(self.other, now):
            n.real = getattr(s, 'real', None)
        self.other = now
        self.shown = 'before' if self.shown == 'after' else 'after'
        for o in self.made:
            o.hide_viewport = self.shown == 'before'
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)

    def finish(self, keep):
        """Keep the change or throw it away, as if it had never been made"""
        self.unlock()
        if (self.shown == 'after') != keep:
            self.swap()
        away = {s.action.name: getattr(s, 'real', None) for s in self.other if s.action}
        now = {
            s.action.name: s.owner.animation_data.action
            for s in self.other
            if s.action and s.owner.animation_data and s.owner.animation_data.action
        }
        for name, real in away.items():
            action = bpy.data.actions[name]
            if action.users > action.use_fake_user:  # something else moves by it too
                continue
            bpy.data.actions.remove(action)
            if real and now.get(name):
                now[name].name = real
        for o in self.made:
            if keep:
                o.hide_viewport = False
            else:
                mesh = o.data
                bpy.data.objects.remove(o)
                if mesh and not mesh.users:
                    bpy.data.meshes.remove(mesh)
        self.other, self.made = [], []
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)


def directly(owners, work, protected=()):
    """A change made at once, without showing it first, yet with what a preview promises: the frames it does not name look as they did,
    and a protected pose stays (Stuck, with nothing changed). Gives back what the change says of itself"""
    p = Preview('', owners, work)
    try:
        at_once(p.run())
        if set(protected) & set(p.facts['frames']):
            raise Stuck('protected_motion')
    except BaseException:
        p.finish(False)
        raise
    p.finish(True)
    return p.facts


def held_copy(owner):
    """The curves of an owner as they are now, kept beside it for as_before; drop_copy takes them away again"""
    held = _State(owner)
    held.action = held.action.copy() if held.action else None
    return held


def drop_copy(held):
    if held.action:
        bpy.data.actions.remove(held.action)
        held.action = None


def as_before(owner, held, changed):
    """Frames other than `changed` look again as in a held_copy"""
    _restore(owner, _held_curves(held), changed)


def _held_curves(held):
    """{(path, index): curve} of the copy of an action that a _State holds: the curves as they were before the fix"""
    action = held.action
    if action is None:
        return {}
    slot = next((x for x in action.slots if x.identifier == held.slot), None)
    if slot is None:
        return {}
    return {
        (c.data_path, c.array_index): c
        for layer in action.layers
        for strip in layer.strips
        for bag in getattr(strip, 'channelbags', ())
        if bag.slot_handle == slot.handle
        for c in bag.fcurves
    }


def _key_rows(c):
    return [
        (
            tuple(k.co),
            tuple(k.handle_left),
            tuple(k.handle_right),
            k.interpolation,
            k.easing,
            k.back,
            k.amplitude,
            k.period,
        )
        for k in c.keyframe_points
    ]


def _changed_span(old, new, first, last):
    """(first frame, last frame) where two curves can differ, None where they are the same. A piece of a curve between two keys
    depends only on those two keys, so the span runs from the unchanged key before the first changed one to the one after the last"""
    a, b = _key_rows(old), _key_rows(new)
    if a == b and not len(old.modifiers) and not len(new.modifiers) and old.extrapolation == new.extrapolation:
        return None
    if (
        len(old.modifiers)
        or len(new.modifiers)
        or old.extrapolation != new.extrapolation
        or 'LINEAR' in (old.extrapolation, new.extrapolation)
    ):
        return first, last
    gone, came = set(a) - set(b), set(b) - set(a)
    moved = [row[0][0] for row in gone | came]
    if not moved:
        return None
    kept = [row[0][0] for row in set(a) & set(b)]
    lo = max((x for x in kept if x < min(moved)), default=None)
    hi = min((x for x in kept if x > max(moved)), default=None)
    return (first if lo is None else max(first, math.floor(lo))), (last if hi is None else min(last, math.ceil(hi)))


def _restore(owner, old, changed):
    """Frames that a fix does not name must look as they did: where new keys bent a curve beyond them, draw that piece as it was.
    old: {(path, index): the curve as it was}. Only frames where the keys of a curve changed are compared (_changed_span)"""
    scene = bpy.context.scene
    first, last = scene.frame_start, scene.frame_end
    was = {}

    def before(key, f):
        if (key, f) not in was:
            was[key, f] = old[key].evaluate(f)
        return was[key, f]

    for _ in range(6):
        bent = False
        mine = curves(owner)
        by_key = {(c.data_path, c.array_index): c for c in mine}
        for c in mine:
            key = (c.data_path, c.array_index)
            if key not in old:
                continue
            span = _changed_span(old[key], c, first, last)
            if span is None:
                continue
            frames = range(span[0], span[1] + 1)
            sign = {}
            if c.data_path.endswith('rotation_quaternion'):  # v and -v are the same turn
                parts = [n for (path, n) in old if path == c.data_path and (path, n) in by_key]
                for f in frames:
                    sign[f] = (
                        1
                        if sum(before((c.data_path, n), f) * by_key[c.data_path, n].evaluate(f) for n in parts) >= 0
                        else -1
                    )

            whole_turns = c.data_path.endswith('rotation_euler')

            def value(f):
                was_there = before(key, f)
                if whole_turns:  # counted a whole turn further it is the same direction
                    return was_there + round((c.evaluate(f) - was_there) / math.tau) * math.tau
                return was_there * sign.get(f, 1)

            wrong = {f for f in frames if f not in changed and abs(value(f) - c.evaluate(f)) > 2e-4}
            if not wrong:
                continue
            bent = True
            # read before a key is added: value() looks at the curve that is being mended
            should = {f: value(f) for f in frames}
            keys = sorted(round(k.co.x) for k in c.keyframe_points)
            need = set()
            for a, b in runs(f for f in range(first, last + 1) if f not in changed):
                if not any(a <= f <= b for f in wrong):
                    continue
                inside = [f for f in wrong if a <= f <= b]
                a = max([a] + [k for k in keys if k <= min(inside)])
                b = min([b] + [k for k in keys if k >= max(inside)])
                for f in range(a, b + 1):
                    if f not in should:
                        should[f] = value(f)
                need |= thin({f: should[f] for f in range(a, b + 1)}, 1e-4) if b > a else {a}
            for f in need:
                c.keyframe_points.insert(f, should[f], options={'FAST'}).interpolation = 'LINEAR'
            c.update()
        if not bent:
            return


def runs(frames):
    """[[first, last]] of the unbroken stretches of some frames"""
    out = []
    for f in sorted(frames):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def thin(points, off):
    """The frames of a curve {frame: value} that are enough to draw it, no more than off away"""
    frames = sorted(points)
    need, todo = {frames[0], frames[-1]}, [(0, len(frames) - 1)]
    while todo:
        a, b = todo.pop()
        fa, fb = frames[a], frames[b]
        far, at = max(
            (
                (abs(points[frames[i]] - points[fa] - (points[fb] - points[fa]) * (frames[i] - fa) / (fb - fa)), i)
                for i in range(a + 1, b)
            ),
            default=(0, 0),
        )
        if far > off:
            need.add(frames[at])
            todo += [(a, at), (at, b)]
    return need
