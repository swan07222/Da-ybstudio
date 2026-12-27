"""Where every part of a person is on every frame, and the body cut into its parts: what a rebuild is made from and compared with."""

from __future__ import annotations

import math

from mathutils import Matrix, Vector

from . import geometry
from .rig_names import CHAINS, HEAD, LOWER_OF, PARENT, PARTS, TORSO


def _unscaled(m):
    loc, rot, _ = m.decompose()
    return Matrix.LocRotScale(loc, rot, None)


class Measure:
    """Where every part of a person is on every frame, as (head, tail, rotation) in the world"""

    def __init__(self, person):
        self.person = person
        self.frames, self.heads, self.tails, self.turns, self.low = [], [], [], [], []
        self.ends, self.shapes = None, {}
        self.broken = (
            False  # the body has no shape to copy on some frame (folded flat, parts on one point): it stays as it is
        )

    def _matrices(self, depsgraph):
        p = self.person
        if p.kind == 'parts':
            return {part: o.evaluated_get(depsgraph).matrix_world.copy() for part, o in p.parts.items()}
        rig = p.rig.evaluated_get(depsgraph)
        return {part: rig.matrix_world @ rig.pose.bones[a].matrix for part, (a, _) in p.bones.items()}

    def _part_ends(self, m):
        """{part: (begin, end)} of loose parts, from their boxes and from what hangs on what"""
        far, world = {}, {}
        for part, o in self.person.parts.items():
            low, high = geometry.box_of(o, [o])
            size, mid = [(high[i] - low[i]) * o.matrix_world.to_scale()[i] for i in range(3)], (low + high) / 2
            axis = 2 if part == HEAD else size.index(max(size))
            a, b = mid.copy(), mid.copy()
            a[axis], b[axis] = low[axis], high[axis]
            far[part] = (m[part] @ a, m[part] @ b)
        middle = {k: (a + b) / 2 for k, (a, b) in far.items()}
        for part, (a, b) in far.items():
            next_ = HEAD if part == TORSO else LOWER_OF.get(part)
            if next_:  # the end away from the next part
                first = (a - middle[next_]).length > (b - middle[next_]).length
            else:
                first = (a - middle[PARENT[part]]).length < (b - middle[PARENT[part]]).length
            world[part] = (a, b) if first else (b, a)
        for upper, lower, _ in CHAINS:  # two parts meet in the middle of their overlap
            joint = (world[upper][1] + world[lower][0]) / 2
            world[upper], world[lower] = (world[upper][0], joint), (joint, world[lower][1])
        return world

    def _bone_ends(self, depsgraph):
        """{part: (begin, end)} from the bones that carry the parts"""
        rig = self.person.rig.evaluated_get(depsgraph)
        world = {
            part: (rig.matrix_world @ rig.pose.bones[a].head, rig.matrix_world @ rig.pose.bones[b].tail)
            for part, (a, b) in self.person.bones.items()
        }
        for upper, lower, _ in CHAINS:  # a limb bone may end short of the next one
            world[upper] = (world[upper][0], world[lower][0])
        return world

    def _setup(self, depsgraph, m):
        """The two ends and the front of every part in its own coordinates, from the first frame; and the body's shapes"""
        p = self.person
        world = self._part_ends(m) if p.kind == 'parts' else self._bone_ends(depsgraph)
        world[TORSO] = (world[TORSO][0], world[HEAD][0])
        up = world[TORSO][1] - world[TORSO][0]
        side = (world['左大腿'][0] - world['右大腿'][0]) + (world['左大臂'][0] - world['右大臂'][0])
        front = side.cross(up.normalized()) if up.length > 1e-6 else Vector()
        if (
            up.length <= 1e-6
            or front.length <= 1e-6
            or not all(math.isfinite(x) for a, b in world.values() for x in (*a, *b))
        ):
            self._broken()  # no up or no front to measure the body by: nothing would be right
            return
        up, front = up.normalized(), front.normalized()
        marker = next((o for o in p.meshes if '朝向' in o.name and o.parent == p.parts.get(TORSO)), None)
        self.swap = False
        if marker:
            to = (
                sum((marker.evaluated_get(depsgraph).matrix_world @ v.co for v in marker.data.vertices), Vector())
                / max(1, len(marker.data.vertices))
                - (world[TORSO][0] + world[TORSO][1]) / 2
            )
            if to.dot(front) < 0:  # the sides are named as the viewer sees them
                self.swap, front = True, -front
        self.ends = {}
        for part, (a, b) in world.items():
            along = (b - a).normalized()
            ahead = front if abs(along.dot(front)) < 0.85 else (up if along.dot(front) > 0 else -up)
            inverse = geometry.inverse(_unscaled(m[part]))
            self.ends[part] = (inverse @ a, inverse @ b, inverse.to_3x3() @ geometry.frame(along, ahead))
        self._shapes(depsgraph, m)

    def _broken(self):
        self.broken, self.ends, self.swap = True, {}, False
        self.shapes = {part: [] for part in PARTS}

    def _shapes(self, depsgraph, m):
        """The body cut into its parts: {part: [(points, faces, materials, face materials, face smooth)]}, points in the part's own (head, rotation) frame"""
        p = self.person
        self.shapes = {part: [] for part in PARTS}
        owner = {}
        for part, o in p.parts.items():
            for x in (o, *(c for c in o.children_recursive if c in p.objects)):
                owner.setdefault(x, part)
        for o in p.meshes:
            if o.hide_render:
                continue
            e = o.evaluated_get(depsgraph)
            mesh = e.to_mesh()
            points = [e.matrix_world @ v.co for v in mesh.vertices]
            if p.kind == 'parts':
                of = [owner[o]] * len(points)
            else:
                of = self._weights(o, mesh, m)
            # a mirrored object (a negative scale) turns its faces inside out in the world: they are turned back
            turn = (lambda f: f[::-1]) if e.matrix_world.to_3x3().determinant() < 0 else (lambda f: f)
            faces = {}
            for f in mesh.polygons:
                votes = [of[i] for i in f.vertices]
                faces.setdefault(max(set(votes), key=votes.count), []).append(
                    (turn(list(f.vertices)), f.material_index, f.use_smooth)
                )
            for part, mine in faces.items():
                used = sorted({i for f, *_ in mine for i in f})
                new = {i: k for k, i in enumerate(used)}
                a, _, turned = self.ends[part]
                to = geometry.inverse(_unscaled(m[part]) @ Matrix.LocRotScale(a, turned.to_quaternion(), None))
                self.shapes[part].append(
                    (
                        [to @ points[i] for i in used],
                        [[new[i] for i in f] for f, *_ in mine],
                        [s.material for s in o.material_slots],
                        [k for _, k, _ in mine],
                        [x for *_, x in mine],
                    )
                )
            e.to_mesh_clear()

    def _weights(self, o, mesh, m):
        """The part each point of a skinned body moves with. mesh: the evaluated mesh the points come from. With Subdivision or Mirror it
        has other points than the object's own mesh: then its own weights are read (Blender carries them through those modifiers)"""
        count = len(mesh.vertices)
        rig, p = self.person.rig, self.person
        bone_part = {}
        for part, (a, b) in p.bones.items():
            bone_part[a] = bone_part[b] = part
        for bone in rig.data.bones:  # fingers and toes go with the limb they hang on
            at = bone
            while at and at.name not in bone_part:
                at = at.parent
            if at:
                bone_part[bone.name] = bone_part[at.name]
        if o.parent_type == 'BONE' and o.parent == rig:
            return [bone_part.get(o.parent_bone, TORSO)] * count
        groups = {g.index: bone_part.get(g.name) for g in o.vertex_groups if g.name in rig.data.bones}
        source = o.data.vertices if len(o.data.vertices) == count else mesh.vertices
        of, weighed = [], False
        for v in source:
            sums = {}
            for g in v.groups:
                if groups.get(g.group):
                    sums[groups[g.group]] = sums.get(groups[g.group], 0) + g.weight
            weighed = weighed or bool(sums)
            of.append(max(sums, key=sums.get) if sums else TORSO)
        if len(of) != count or (source is mesh.vertices and not weighed and groups):
            print(f'Studio: the weights of {o.name} do not fit its {count} points; all of it goes with the torso')
            return [TORSO] * count
        return of

    def take(self, frame, depsgraph):
        """Read one frame; the scene stands on it"""
        m = self._matrices(depsgraph)
        if self.ends is None:
            self._setup(depsgraph, m)
        heads, tails, turns = {}, {}, {}
        for part, (a, b, turn) in self.ends.items():
            at = _unscaled(m[part])
            heads[part], tails[part] = at @ a, at @ b
            turns[part] = (at.to_3x3() @ turn).to_quaternion()
            if not all(math.isfinite(x) for x in (*heads[part], *tails[part], *turns[part])):
                self._broken()
        low = geometry.lowest_of([o for o in self.person.meshes if not o.hide_render], depsgraph)
        if math.isinf(
            low
        ):  # none of the bound meshes can be measured (hidden in the render, or not bound): use any mesh of the person
            low = geometry.lowest_of([o for o in self.person.objects if o.type == 'MESH'], depsgraph)
        if math.isinf(low):
            low = None  # still nothing: the lowest point is not compared, the joints still are
        self.frames.append(frame)
        self.heads.append(heads)
        self.tails.append(tails)
        self.turns.append(turns)
        self.low.append(low)

    def has_body(self):
        """Did the first frame give any shape to copy?"""
        return any(points for shapes in self.shapes.values() for points, *_ in shapes)

    def finish(self):
        """Put left and right the right way round, when the file names them as the viewer sees them"""
        if not self.swap:
            return

        def other(part):
            return {'左': '右', '右': '左'}.get(part[0], part[0]) + part[1:]

        for rows in (self.heads, self.tails, self.turns):
            rows[:] = [{other(k): v for k, v in row.items()} for row in rows]
        self.shapes = {other(k): v for k, v in self.shapes.items()}
        self.swap = False
