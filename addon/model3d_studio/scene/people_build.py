"""The standard rig built with a person's measures, shapes and movement (people_measure.Measure)."""

from __future__ import annotations

import bpy
from mathutils import Matrix, Vector
import numpy as np

from . import geometry
from .fcurves import curves
from .geometry import frame
from .people_limits import NEAR
from .rig_names import BONE_OF, BONE_PARENT, CHAINS, HEAD, KEYED, LIMBS, PARENT, PARTS, TORSO, is_leg


def _middle(vectors):
    return Vector(np.median(np.array([tuple(v) for v in vectors]), axis=0))


UP, FRONT, DOWN = Vector((0, 0, 1)), Vector((0, -1, 0)), Vector((0, 0, -1))
BEND = 0.035  # elbows and knees a little bent, so that they know which way to fold


def _layout(f):
    """The person of a Measure standing upright, for the rig at rest: ({part: length}, {part: where it begins, seen from the hips},
    {part: (its beginning, the way it runs, its front)})"""
    n = len(f.frames)
    length = {
        part: float(np.median([(f.tails[i][part] - f.heads[i][part]).length for i in range(n)])) for part in PARTS
    }
    # where the limbs and the head begin, seen from the hips: x to the person's left is the side the rig calls L
    offset = {
        part: _middle([f.turns[i][TORSO].inverted() @ (f.heads[i][part] - f.heads[i][TORSO]) for i in range(n)])
        for part in PARTS
        if not part.endswith(('小臂', '小腿'))
    }
    torso = frame(UP, FRONT)
    leg = max(length[s + '大腿'] + length[s + '小腿'] for s in '左右')
    sole = max([0, *(p.y - length[s + '小腿'] for s in '左右' for points, *_ in f.shapes[s + '小腿'] for p in points)])
    hips = Vector((0, 0, leg + sole - min(offset['左大腿'].y, offset['右大腿'].y)))
    rest = {TORSO: (hips, UP, FRONT), HEAD: (hips + torso @ offset[HEAD], UP, FRONT)}
    for upper, lower, _ in CHAINS:
        lean = FRONT * (BEND if is_leg(upper) else -BEND)
        a = hips + torso @ offset[upper]
        d1, d2 = (DOWN + lean).normalized(), (DOWN - lean).normalized()
        rest[upper], rest[lower] = (a, d1, FRONT), (a + d1 * length[upper], d2, FRONT)
    return length, offset, rest


def _standard_rig(scene, name, ends):
    """(root, rig) of the standard rig at rest. ends: {part: (begin, end)}"""
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.2
    arm = bpy.data.armatures.new(name + '_骨架')
    rig = bpy.data.objects.new(name + '_骨架', arm)
    rig.parent = root
    for o in (root, rig):
        scene.collection.objects.link(o)
    layer = bpy.context.view_layer
    for o in layer.objects:
        o.select_set(False)
    layer.objects.active = rig
    with bpy.context.temp_override(
        active_object=rig, object=rig, selected_objects=[rig], selected_editable_objects=[rig]
    ):
        bpy.ops.object.mode_set(mode='EDIT')
        waist = ends[TORSO][0].lerp(ends[TORSO][1], 0.3)
        spans = {
            'pelvis': (ends[TORSO][0], waist),
            'chest': (waist, ends[TORSO][1]),
            'head': ends[HEAD],
            **{bone: ends[part] for part, bone in LIMBS.items()},
            'master': (Vector(), FRONT * 0.3),
            **{ik: (ends[lower][1], ends[lower][1] + FRONT * 0.1) for _, lower, ik in CHAINS},
        }
        for bone, (a, b) in spans.items():
            e = arm.edit_bones.new(bone)
            e.head, e.tail, e.use_deform = a, b, bone in KEYED or bone == 'chest'
            e.align_roll(FRONT if e.use_deform else UP)
        for bone in spans:
            if bone != 'master':
                arm.edit_bones[bone].parent = arm.edit_bones[BONE_PARENT.get(bone, 'master')]
        bpy.ops.object.mode_set(mode='OBJECT')
    for _, lower, ik in CHAINS:
        c = rig.pose.bones[LIMBS[lower]].constraints.new('IK')
        c.target, c.subtarget, c.chain_count = rig, ik, 2
    return root, rig


def build(f, scene, name):
    """The standard rig with the measures, shapes and movement of a person (a Measure). Returns (root, rig, [meshes], poses)"""
    length, offset, rest = _layout(f)
    root, rig = _standard_rig(scene, name, {part: (a, a + d * length[part]) for part, (a, d, _) in rest.items()})
    root.location = Vector((f.heads[0][TORSO].x, f.heads[0][TORSO].y, f.low[0] if f.low[0] is not None else 0.0))
    meshes = _body(f, scene, name, rig, root, rest, length)
    poses = _move(f, rig, root, rest, offset)
    return root, rig, meshes, poses


def _body(f, scene, name, rig, root, rest, length):
    """The body's own shapes as one mesh a part, each carried by its bone"""
    made = []
    for part in PARTS:
        points, faces, materials, slots, smooth = [], [], [], [], []
        for pts, fcs, mats, which, soft in f.shapes[part]:
            start, at = len(points), []
            for m in mats:
                if m not in materials:
                    materials.append(m)
                at.append(materials.index(m))
            points += pts
            faces += [[i + start for i in x] for x in fcs]
            smooth += soft
            slots += [at[k] if k < len(at) else 0 for k in which]
        if not points:
            continue
        a, along, ahead = rest[part]
        place = Matrix.LocRotScale(a, frame(along, ahead).to_quaternion(), None)
        mesh = bpy.data.meshes.new(f'{name}_{part}')
        mesh.from_pydata([place @ p for p in points], [], faces)
        for m in materials:
            mesh.materials.append(m)
        mesh.polygons.foreach_set('material_index', slots)
        mesh.polygons.foreach_set('use_smooth', smooth)
        o = bpy.data.objects.new(f'{name}_{part}', mesh)
        o.parent = root
        scene.collection.objects.link(o)
        if part == TORSO:
            # the waist bends softly: hips below, chest above
            low, high = o.vertex_groups.new(name='pelvis'), o.vertex_groups.new(name='chest')
            for i, p in enumerate(points):
                w = min(1, max(0, (p.y / length[TORSO] - 0.2) / 0.2))
                if w < 1:
                    low.add([i], 1 - w, 'REPLACE')
                if w > 0:
                    high.add([i], w, 'REPLACE')
        else:
            o.vertex_groups.new(name='head' if part == HEAD else LIMBS[part]).add(range(len(points)), 1, 'REPLACE')
        mod = o.modifiers.new('rig', 'ARMATURE')
        mod.object = rig
        made.append(o)
    return made


def _move(f, rig, root, rest, offset):
    """Copy the movement: what each control holds on every frame, then keys only on the poses that are needed"""
    neck = offset[HEAD]
    n = len(f.frames)
    inverse = root.matrix_basis.inverted()
    turn = inverse.to_quaternion()
    rest_turn = {part: frame(along, ahead).to_quaternion() for part, (_, along, ahead) in rest.items()}
    local = {b.name: b.matrix_local.copy() for b in rig.data.bones}
    # world turn of a part -> turn of its bone in the rig's space
    bone_turn = {part: [turn @ f.turns[i][part] @ rest_turn[part].inverted() for i in range(n)] for part in PARTS}
    values = {}
    for part in PARTS:
        bone, parent = BONE_OF[part], PARENT.get(part)
        r = local[bone].to_quaternion()
        rows, last = [], None
        for i in range(n):
            q = bone_turn[part][i] if parent is None else bone_turn[parent][i].inverted() @ bone_turn[part][i]
            q = r.inverted() @ q @ r
            if last is not None and q.dot(last) < 0:
                q = -q
            rows.append(tuple(q))
            last = q
        values[bone, 'rotation_quaternion'] = np.array(rows)

    def to_local(bone, points):
        return np.array([tuple(local[bone].inverted() @ (inverse @ p)) for p in points])

    values['pelvis', 'location'] = to_local('pelvis', [f.heads[i][TORSO] for i in range(n)])
    # a head that turns about its middle, not about the neck, also needs its place
    shift = [f.turns[i][TORSO].inverted() @ (f.heads[i][HEAD] - f.heads[i][TORSO]) - neck for i in range(n)]
    if max(d.length for d in shift) > NEAR / 2:
        to = local['head'].to_quaternion().inverted() @ rest_turn[TORSO]
        values['head', 'location'] = np.array([tuple(to @ d) for d in shift])
    # a shoulder that moves on the chest (a shrug, a reach) needs its place too, as the head does
    shrug = {}
    for s in '左右':
        part = s + '大臂'
        d = [f.turns[i][TORSO].inverted() @ (f.heads[i][part] - f.heads[i][TORSO]) - offset[part] for i in range(n)]
        if max(x.length for x in d) > NEAR / 2:
            shrug[part] = d
            to = local[LIMBS[part]].to_quaternion().inverted() @ rest_turn[TORSO]
            values[LIMBS[part], 'location'] = np.array([tuple(to @ x) for x in d])
    # hands and feet aim at where the new rig's own limb ends, so that its fixed lengths never pull a limb straight
    tips = _tips(f, rest, inverse, bone_turn, n, shrug)
    for _, lower, ik in CHAINS:
        values[ik, 'location'] = np.array([tuple(local[ik].inverted() @ p) for p in tips[lower]])
    poses = Poses(rig, f.frames, values)
    poses.add(_choose(values))
    return poses


class Poses:
    """The saved poses of a copy; more can be added where it strays from the original"""

    def __init__(self, rig, frames, values):
        self.rig, self.frames, self.values, self.saved = rig, frames, values, set()

    def add(self, rows):
        for (bone, path), all_rows in self.values.items():
            pb = self.rig.pose.bones[bone]
            for k in set(rows) - self.saved:
                setattr(pb, path, all_rows[k])
                pb.keyframe_insert(path, frame=self.frames[k], group=bone)
        self.saved |= set(rows)
        for curve in curves(self.rig):
            for k in curve.keyframe_points:
                k.interpolation = 'LINEAR'
            curve.update()


def _tips(f, rest, inverse, bone_turn, n, shrug=None):
    """{part: [tail on each frame]} of the new rig, in its own space"""
    out = {}
    hips = rest[TORSO][0]
    torso = frame(rest[TORSO][1], rest[TORSO][2])
    for upper, lower, _ in CHAINS:
        rows = []
        moved = (shrug or {}).get(upper)
        for i in range(n):
            base = inverse @ f.heads[i][TORSO]
            a = base + bone_turn[TORSO][i] @ (rest[upper][0] - hips + (torso @ moved[i] if moved else Vector()))
            b = a + bone_turn[upper][i] @ (rest[lower][0] - rest[upper][0])
            size = (f.tails[i][lower] - f.heads[i][lower]).length
            rows.append(b + bone_turn[lower][i] @ (rest[lower][1] * size))
        out[lower] = rows
    return out


def _choose(values):
    """The fewest poses with straight movement between them that stay near the original"""
    keys = sorted({0, len(values['pelvis', 'location']) - 1})
    # How far a change moves the body. The turns of arms and legs only tell elbows and knees which way to fold: the hands and feet lead
    place = {'pelvis': 1, 'foot_ik.L': 1, 'foot_ik.R': 1, 'head': 0.6}
    reach = {
        (b, p): place.get(b, 0.5) if p == 'location' else {'pelvis': 0.5, 'head': 0.25}.get(b, 0.12) for b, p in values
    }
    while True:
        worst = []
        for a, b in zip(keys, keys[1:]):
            if b - a < 2:
                continue
            t = (np.arange(a + 1, b) - a)[:, None] / (b - a)
            off = np.zeros(b - a - 1)
            for key, rows in values.items():
                between = rows[a] * (1 - t) + rows[b] * t
                if key[1] == 'rotation_quaternion':
                    # halfway between a turn and its opposite the straight line passes through nothing: that gap counts as the largest
                    between /= np.maximum(np.linalg.norm(between, axis=1, keepdims=True), 1e-12)
                    gap = 2 * np.arccos(np.clip(np.abs(np.sum(between * rows[a + 1 : b], axis=1)), 0, 1)) * reach[key]
                else:
                    gap = np.linalg.norm(between - rows[a + 1 : b], axis=1)
                off = np.maximum(off, gap)
            if off.max() > NEAR:
                worst.append(a + 1 + int(off.argmax()))
        if not worst:
            return keys
        keys = sorted({*keys, *worst})


def difference(measure, i, rig, meshes, depsgraph):
    """(furthest joint, difference of the lowest point) in metres between the copy and the original on a frame"""
    r = rig.evaluated_get(depsgraph)

    def at(bone, end):
        return r.matrix_world @ getattr(r.pose.bones[bone], end)

    pairs = [
        (at('pelvis', 'head'), measure.heads[i][TORSO]),
        (at('head', 'head'), measure.heads[i][HEAD]),
        (at('head', 'tail'), measure.tails[i][HEAD]),
    ]
    for part, bone in LIMBS.items():
        pairs += [(at(bone, 'head'), measure.heads[i][part]), (at(bone, 'tail'), measure.tails[i][part])]
    if (
        measure.low[i] is None or not meshes
    ):  # no lowest point to compare (not measured, or no body): only the joints are compared
        return max((a - b).length for a, b in pairs), 0.0
    return max((a - b).length for a, b in pairs), abs(geometry.lowest_of(meshes, depsgraph) - measure.low[i])
