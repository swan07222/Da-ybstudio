"""Preview invariants measured from Blender's evaluated scene, not requested deltas."""

import bpy
import numpy as np
from .. import model
from .preview import Stuck
from .frames import bounds, conflict, cuts  # noqa: F401  (kept here for the callers that ask guard)

MOVED = 0.001  # a coordinate that changes more than this (metres, or a matrix entry) has moved


def watched(p):
    owners = {o for o in p.owners if isinstance(o, bpy.types.Object)}
    own = owners | {c for o in owners for c in o.children_recursive}
    for o in bpy.context.scene.objects:
        if o.type in ('ARMATURE', 'CAMERA', 'MESH', 'EMPTY'):
            yield o, o in own


def level(owner):
    if owner.type == 'ARMATURE' and 'master' in owner.pose.bones:
        return owner.matrix_world @ owner.pose.bones['master'].head
    return owner.matrix_world.translation.copy()


class _Watch:
    """The numbers that say where everything watched is on the frame of now, read in one go as one row: the matrix of every object, of
    every bone of a rig, and what a camera sees"""

    def __init__(self, objects):
        self.objects = objects
        self.rigs = [(n, o) for n, o in enumerate(objects) if o.type == 'ARMATURE']
        self.cameras = [(n, o) for n, o in enumerate(objects) if o.type == 'CAMERA']
        self.find()

    def find(self):
        """Look the objects up in the scene again: some may have been added since"""
        self.every = bpy.context.scene.objects
        at = {o: i for i, o in enumerate(self.every)}
        self.rows = np.array([at[o] for o in self.objects], np.int64)

    def read(self):
        """(the row, the object each number of it belongs to)"""
        matrices = np.empty(len(self.every) * 16, np.float32)
        self.every.foreach_get('matrix_world', matrices)
        out = [matrices.reshape(-1, 16)[self.rows].ravel()]
        owner = [np.repeat(np.arange(len(self.objects)), 16)]
        for n, o in self.rigs:
            bones = np.empty(len(o.pose.bones) * 16, np.float32)
            o.pose.bones.foreach_get('matrix', bones)
            out.append(bones)
            owner.append(np.full(len(bones), n))
        for n, o in self.cameras:
            d = o.data
            out.append(np.array((d.lens, d.shift_x, d.shift_y, d.ortho_scale), np.float32))
            owner.append(np.full(4, n))
        return np.concatenate(out), np.concatenate(owner)


class _Film:
    """The rows of all frames, kept small: of a frame only the numbers that are not as on the frame before. Read back in the same order"""

    def __init__(self):
        self.changes, self.last = [], None

    def add(self, row):
        if self.last is None:
            self.changes.append((slice(None), row))
        else:
            at = np.nonzero(row != self.last)[0].astype(np.int32)
            self.changes.append((at, row[at]) if len(at) * 2 < len(row) else (slice(None), row))
        self.last = row

    def play(self):
        row = np.empty_like(self.last)
        for at, values in self.changes:
            row[at] = values
            yield row


def run(p):
    s = bpy.context.scene
    here, frames = s.frame_current, range(s.frame_start, s.frame_end + 1)
    pairs = list(watched(p))
    objects, mine = [o for o, _ in pairs], [own for _, own in pairs]
    watch, film = _Watch(objects), _Film()
    owner = p.owners[0] if p.owners else None
    protected = set(model.now.local.get('protected', []))
    baseline = {}
    try:
        for i, f in enumerate(frames):
            s.frame_set(f)
            film.add(watch.read()[0])
            if p.key == 'feet_on_floor':
                baseline[f] = level(owner)
            yield i + 1, len(frames) * 3
        s.frame_set(here)
        for n, total in p.run():
            yield len(frames) + int(len(frames) * n / max(total, 1)), len(frames) * 3
        changed = set(p.facts.get('frames', []))
        if (
            p.key in ('pin_foot', 'smooth', 'smooth_camera', 'timing', 'contact')
            and changed
            and conflict(min(changed), max(changed))
        ):
            raise Stuck('protected_motion')
        per_actor = p.facts.get('per_actor', {})
        allowed = {
            obj: per_actor[o.name] for o in p.owners if o.name in per_actor for obj in (o, *o.children_recursive)
        }
        may = [(n, allowed.get(o, changed)) for n, (o, own) in enumerate(zip(objects, mine)) if own]
        watch.find()
        maximum = 0
        for i, (f, original) in enumerate(zip(frames, film.play())):
            s.frame_set(f)
            now, owner_of = watch.read()
            if now.shape != original.shape:
                raise Stuck('protected_motion')
            free = np.zeros(len(objects), bool)  # these may move on this frame
            if f not in protected:
                free[[n for n, on in may if f in on]] = True
            held = ~free[owner_of]
            with np.errstate(invalid='ignore'):  # what is not a number is not where it was
                same = np.abs(np.subtract(now, original, dtype=np.float64)) <= MOVED
            if not np.all(same[held]):
                raise Stuck('protected_motion')
            if baseline:
                maximum = max(maximum, (level(owner) - baseline[f]).length)
            yield 2 * len(frames) + i + 1, len(frames) * 3
        if baseline:
            p.facts['cm'] = maximum * 100
    finally:
        s.frame_set(here)
