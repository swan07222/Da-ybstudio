"""Run inside Blender by test_measured.py: -- PRACTICE. The faults the review of 2026-12-26 found in the tools that move people and cameras, each
made again and measured. Prints one CASE line of JSON per case"""

import math
import sys
import traceback
from unittest.mock import MagicMock, patch

import bpy
from mathutils import Matrix, Quaternion, Vector

from blender_side import load, scene, tell
from model3d_studio import model, texts, work
from model3d_studio.scene import (
    contact_fixes as CF,
    fcurves,
    fixes,
    guard,
    inside,
    people,
    pose_tools as P,
    scene_tools as S,
)
from model3d_studio.scene.geometry import lowest_point, world_points
from model3d_studio.ui import ui_pages
from model3d_studio.work import work_room

practice = sys.argv[sys.argv.index('--') + 1]
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def shot():
    return range(scene().frame_start, scene().frame_end + 1)


def update():
    bpy.context.view_layer.update()


def run(work, owners, key='x', size=0, keep=True):
    """(facts, None) of a fix that was kept, or (None, why) of one that could not be made"""
    p = fixes.Preview(key, owners, work, size)
    try:
        list(guard.run(p))
    except fixes.Stuck as exc:
        p.finish(False)
        return None, str(exc)
    p.finish(keep)
    return {**p.facts, 'size': p.size}, None


def box(name, lo, hi):
    """A solid block between two corners, its faces to the outside"""
    mesh = bpy.data.meshes.new(name)
    corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    mesh.from_pydata(corners, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    return _added(name, mesh)


def sheet(name, z, down=False, size=4):
    mesh = bpy.data.meshes.new(name)
    around = [(-size, -size, z), (size, -size, z), (size, size, z), (-size, size, z)]
    mesh.from_pydata(around, [], [(3, 2, 1, 0) if down else (0, 1, 2, 3)])
    return _added(name, mesh)


def _added(name, mesh):
    o = bpy.data.objects.new(name, mesh)
    scene().collection.objects.link(o)
    update()
    return o


def low(root, frame):
    """The height of the lowest point of the body"""
    scene().frame_set(frame)
    return lowest_point(P.body_meshes(root), bpy.context.evaluated_depsgraph_get()).z


def shifted(rig, change):
    """The body control moved by a vector on the frames named; just outside them nothing changes"""
    m = rig.data.bones['master'].matrix_local.to_3x3().inverted()
    ends = {f: (0, 0, 0) for f in (min(change) - 1, max(change) + 1) if f in shot()}
    was = {f: P._all_at(rig, f)['master', 'location'] for f in {**ends, **change}}
    table = {f: {('master', 'location'): was[f] + m @ Vector(v)} for f, v in {**ends, **change}.items()}
    P.write(rig, table, 'LINEAR')


def along(rig, place):
    """The body control on every frame at place(frame), metres: no other movement"""
    pose = P._all_at(rig, scene().frame_start)
    m = rig.data.bones['master'].matrix_local.to_3x3().inverted()
    rig.animation_data_clear()
    P.write(rig, {f: {**pose, ('master', 'location'): m @ Vector(place(f))} for f in shot()}, 'LINEAR')


def keyed(rig, bone, path, poses, way='LINEAR'):
    """One property of a bone moved by these keys and by nothing else: {frame: value}"""
    name = f'pose.bones["{bone}"].{path}'
    fcurves.drop_curves(rig, {name})
    for f, v in poses.items():
        setattr(rig.pose.bones[bone], path, v)
        rig.pose.bones[bone].keyframe_insert(path, frame=f)
    fcurves.set_way(rig, way, poses, name.__eq__)
    return [c for c in fcurves.curves(rig) if c.data_path == name]


def aside(rig, x):
    """The body control x metres to the side"""
    return rig.data.bones['master'].matrix_local.to_3x3().inverted() @ Vector((x, 0, 0))


def facing(rig, degrees):
    """The body control turned about the upright line; goes on past half a round, and past a whole one"""
    rest, half = rig.data.bones['master'].matrix_local.to_quaternion(), math.radians(degrees) / 2
    return rest.inverted() @ Quaternion((math.cos(half), 0, 0, math.sin(half))) @ rest


WATCHED = ('pelvis', 'chest', 'head', 'foot_ik.L', 'foot_ik.R', 'hand_ik.R')


def body(rig):
    """{frame: both ends of the parts named}, in the world"""
    out = {}
    for f in shot():
        scene().frame_set(f)
        out[f] = [rig.matrix_world @ p for b in WATCHED for p in (rig.pose.bones[b].head, rig.pose.bones[b].tail)]
    return out


def apart(was, now):
    """The furthest that anything is from where it was, metres, and the frame"""
    return max(((a - b).length, f) for f in was for a, b in zip(was[f], now[f]))


def cut_at(frame):
    scene().timeline_markers.new('cut', frame=frame).camera = scene().camera


def xs(rig):
    """{frame: how far along x the body control is}"""
    out = {}
    for f in shot():
        scene().frame_set(f)
        out[f] = (rig.matrix_world @ rig.pose.bones['master'].head).x
    return out


def standing():
    """The practice shot with its person put on the floor (a slab of 10 cm, its top at 0)"""
    root, rig = load(practice)
    run(fixes.feet_on_floor(root, rig), [rig])
    return root, rig


@case
def carried():
    """What carries a point, over floors made in the ways people make them"""
    out = {}

    def on(name, z, above=0.5):
        everything = list(P.surface_bounds(scene().objects, bpy.context.evaluated_depsgraph_get()))
        out[name] = P.surface_hit(everything, Vector((0.1, 0.1, z)), above)[0]

    for floor in ('slab', 'slab on the ground', 'turned over', 'car', 'box on a floor', 'mat on a slab'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if floor.startswith('slab'):
            box('floor', (-4, -4, -0.1), (4, 4, 0))
            if floor != 'slab':
                sheet('ground', -0.1, size=50)
            for cm in (4, 7.5, 13.5, 30):
                on(f'{floor} {cm}', -cm / 100)
        elif floor == 'turned over':
            sheet('floor', 0, down=True)
            sheet('valley', -3, size=50)
            on(floor, -0.02)
        elif floor == 'car':
            box('body', (-1, -2, 0.2), (1, 2, 1.4))
            sheet('road', 0, size=50)
            on(floor, 0.3)
            on(floor + ' from high up', 0.3, 2)
        elif floor == 'mat on a slab':
            box('floor', (-4, -4, -0.1), (4, 4, 0))
            box('mat', (-1, -1, 0), (1, 1, 0.05))
            on(floor, -0.08)
        else:
            sheet('floor', 0)
            box('small', (0, 0, 0), (0.3, 0.3, 0.15))
            on(floor, 0.05)
            box('low', (-2, -2, 0), (2, 2, 0.12))
            on('in a platform', 0.05)
            on('on the floor', 0.01)
    return out


@case
def sunk():
    """The person 6 to 20 cm in the floor for a part of the shot: all of it put right, a range the tasker chose, and one frame"""
    out = {}
    for cm in (7, 13, 20):
        for chosen in (False, True):
            root, rig = standing()
            shifted(rig, {f: (0, 0, -cm / 100) for f in range(10, 31)})
            facts, why = run(fixes.feet_on_floor(root, rig, *((10, 30) if chosen else ())), [rig])
            out[f'{cm} {chosen}'] = {
                'why': why,
                'low': [low(root, f) for f in (10, 20, 30)],
                'cm': facts and facts['cm'],
            }
        root, rig = standing()
        low(root, 5)
        P.lift(root, rig, -cm / 100)
        update()
        P.lift(root, rig, -P.gap(scene(), root, S.people_names()))
        update()
        here = lowest_point(P.body_meshes(root), bpy.context.evaluated_depsgraph_get())
        out[f'{cm} here'] = {'why': None, 'low': [here.z], 'cm': cm}
    return out


def heights(root):
    return [low(root, f) for f in shot()]


def another(x):
    """A copy of the person, x metres to the side, with a movement of their own -> (root, rig)"""
    root = bpy.data.objects['人物_A']
    copies = {o: o.copy() for o in (root, *root.children_recursive)}
    for o, new in copies.items():
        scene().collection.objects.link(new)
        new.name = o.name.replace('人物_A', '人物_B')
        new.parent = copies.get(o.parent)
        if o.animation_data and o.animation_data.action:
            new.animation_data.action = o.animation_data.action.copy()
        for m in new.modifiers:
            if m.type == 'ARMATURE':
                m.object = copies.get(m.object)
    copies[root].location.x += x
    model.now.people.append(model.Person('人物_B'))
    update()
    return copies[root], next(new for o, new in copies.items() if o.type == 'ARMATURE')


@case
def several():
    """Two people put on the floor at once: one jumps on purpose, or stands well, while the other floats 20 cm; and nobody to put right"""
    out = {}
    jump = {
        10 + i: (0, 0, 0.4 * (1 - ((i - 6.5) / 7.5) ** 2)) for i in range(14)
    }  # 14 frames in the air like a thrown body
    float_ = {f: (0, 0, 0.2) for f in range(1, 49)}
    for name, a, b in (
        ('jumps and floats', jump, float_),
        ('floats and stands', float_, {}),
        ('jumps and stands', jump, {}),
        ('stands', {}, {}),
    ):
        root, rig = standing()
        other = another(0.8)
        for who, change in ((rig, a), (other[1], b)):
            if change:
                shifted(who, change)
        was = [heights(r) for r in (root, other[0])]
        facts, why = run(fixes.floor_batch([(root, rig), other]), [rig, other[1]], 'batch_feet')
        out[name] = {
            'why': why,
            'left_out': facts and list(facts['left_out'].values()),
            'frames': facts and [len(f) for f in facts['per_actor'].values()],
            'low': [max(abs(z) for z in heights(r)) for r in (root, other[0])],
            'moved': [max(abs(x - y) for x, y in zip(w, heights(r))) for w, r in zip(was, (root, other[0]))],
        }
    return out


@case
def edge_of_the_floor():
    """Somebody carried from x 0 to x 3, 44 cm too high, over floors that end, begin, or lie apart"""
    out = {}
    ground = ((-4, 1.5, 0),)
    for name, floors, chosen in (
        ('ends', ground, ()),
        ('begins', ((1.5, 6, 0),), ()),
        ('goes on higher', ((-4, 1, 0), (2, 6, 0.2)), ()),
        ('goes on where they are', ((-4, 1, 0), (2, 6, 0.44)), ()),
        ('ends before a cut', ground, ()),
        ('ends, a range chosen', ground, (20, 40)),
    ):
        root, rig = load(practice)
        bpy.data.objects.remove(bpy.data.objects['floor'])
        along(rig, lambda f: (3 * (f - 1) / 47, 0, 0))
        up = 0.44 - low(root, 1)
        along(rig, lambda f: (3 * (f - 1) / 47, 0, up))
        for i, (x0, x1, top) in enumerate(floors):
            box(f'floor {i}', (x0, -4, top - 0.1), (x1, 4, top))
        if 'cut' in name:
            cut_at(41)
        facts, why = run(fixes.feet_on_floor(root, rig, *chosen), [rig], 'feet_on_floor')
        out[name] = {'why': why, 'low': heights(root), 'notes': facts and dict(facts['notes'])}
    return out


@case
def camera_jumps():
    """A camera that jumps, turns or zooms at frame 24, and one that jumps while it goes fast all the time: the most in one frame after the fix"""
    out = {}
    for name, metres, degrees, zoom, always in (
        ('a zoom to the double', 0, 0, 2, 0),
        ('a zoom to the half', 0, 0, 0.5, 0),
        ('a zoom to the half, orthographic', 0, 0, 0.5, 0),
        ('3 m', 3, 0, 1, 0),
        ('4.5 m', 4.5, 0, 1, 0),
        ('8 m and 100 degrees', 8, 100, 1, 0),
        ('3 m, always fast', 3, 0, 1, 0.7),
        ('smoother still', 3, 0, 1, 0),
    ):
        _, rig = load(practice)
        c = scene().camera
        if name.endswith('orthographic'):
            c.data.type = 'ORTHO'
        lens = 'ortho_scale' if c.data.type == 'ORTHO' else 'lens'
        size, at, turn = getattr(c.data, lens), c.location.copy(), c.rotation_euler.copy()
        c.animation_data_clear()
        c.data.animation_data_clear()
        for f in shot():
            after = f >= 24
            c.location = at + Vector((always * f + metres * after, 0, 0))
            c.rotation_euler = (turn.x, turn.y, turn.z + math.radians(degrees) * after)
            setattr(c.data, lens, size * (zoom if after else 1))
            c.keyframe_insert('location', frame=f)
            c.keyframe_insert('rotation_euler', frame=f)
            c.data.keyframe_insert(lens, frame=f)
        facts, why = run(fixes.smooth_camera(c, 24), [c, c.data], 'smooth_camera', 9 if name == 'smoother still' else 0)
        seen = []
        for f in shot():
            scene().frame_set(f)
            seen.append((c.matrix_world.copy(), getattr(c.data, lens)))
        steps = [
            (
                (n.translation - m.translation).length,
                m.to_quaternion().rotation_difference(n.to_quaternion()),
                y / x - 1,
            )
            for (m, x), (n, y) in zip(seen, seen[1:])
        ]
        out[name] = {
            'why': why,
            'size': facts and facts['size'],
            'metres': max(m for m, _, _ in steps),
            'degrees': max(math.degrees(min(q.angle, math.tau - q.angle)) for _, q, _ in steps),
            'zoom': max(abs(z) for _, _, z in steps),
        }
    return out


@case
def shaking():
    """3 mm of shaking; the person stands on one place, and after a cut walks on another: flattened on both sides of the cut and over it"""
    out = {}
    _, rig = load(practice)
    cut_at(25)
    along(rig, lambda f: ((0 if f < 25 else 2 + 0.05 * (f - 25)) + 0.003 * (-1) ** f, 0, 0))
    was = xs(rig)
    ideal = {f: v - 0.003 * (-1) ** f for f, v in was.items()}
    for a, b, size in ((25, 48, 0), (1, 24, 0), (25, 48, 6), (3, 46, 0)):
        p = fixes.Preview('jitter', [rig], fixes.smooth_jitter(rig, a, b), size)
        list(guard.run(p))
        now = xs(rig)
        p.finish(False)
        out[f'{a}-{b} {p.size}'] = {
            'off': max(abs(now[f] - ideal[f]) for f in now),
            # further from the ends and from the cut than the change takes to come and go
            'inside': max(
                abs(now[f] - ideal[f]) for f in range(a + p.size, b - p.size + 1) if not 24 - p.size < f < 25 + p.size
            ),
            'outside': max((abs(now[f] - was[f]) for f in now if not a < f < b), default=0),
        }
    return out


@case
def out_of_a_cabinet():
    """The person goes into the same cabinet twice, a few frames apart: how far they are said to be moved, and how far they are"""
    out = {}
    for name, first, second, cut in (
        ('a pause', (10, 14), (24, 28), None),
        ('a short pause', (10, 12), (18, 20), None),
        ('a long pause', (6, 7), (42, 43), None),
        ('a cut', (10, 14), (16, 20), 15),
    ):
        root, rig = load(practice)
        cabinet = box('cabinet', (0.45, -0.6, 0), (1.05, 0.6, 1.2))
        place = {1: 0, 48: 0}
        for a, b in (first, second):
            place |= {a - 3: 0, b + 3: 0, a: 0.5, b: 0.5} if cut is None else {a: 0.5, b: 0.5}
        keyed(rig, 'master', 'location', {f: aside(rig, x) for f, x in place.items()})
        if cut:
            cut_at(cut)
        was = body(rig)
        inside = sorted(CF.measure(P.body_meshes(root), [cabinet]))
        facts, why = run(CF.person_out(root, rig, [cabinet]), [rig], 'clip_person')
        now = body(rig)
        moved = {f: (now[f][0] - was[f][0]).length * 100 for f in was}
        out[name] = {
            'why': why,
            'says': facts and facts['cm'],
            'moved': moved,
            'inside': inside,
            'left': sorted(CF.measure(P.body_meshes(root), [cabinet])),
        }
    return out


def even(rig):
    """Carried 3 m by two even keys, while everything else moves softly: as a shot may come"""
    keyed(rig, 'master', 'location', {1: aside(rig, -1.5), 48: aside(rig, 1.5)})


def soft(rig):
    keyed(rig, 'master', 'location', {1: aside(rig, -1.5), 48: aside(rig, 1.5)}, 'BEZIER')


def swinging(rig):
    keyed(rig, 'master', 'location', {1: aside(rig, -1.5), 48: aside(rig, 1.5)}, 'SINE')


def old_handles(rig):
    """Soft keys as older versions of Blender draw them"""
    poses = {1: aside(rig, -1.5), 21: aside(rig, 0.5), 41: aside(rig, 1), 48: aside(rig, 1.5)}
    for c in keyed(rig, 'master', 'location', poses, 'BEZIER'):
        c.auto_smoothing = 'NONE'
        c.update()


def turning(rig):
    even(rig)
    keyed(rig, 'master', 'rotation_quaternion', {1: facing(rig, 0), 48: facing(rig, 150)})


def spinning(rig):
    """10 degrees a frame, saved every 9 frames"""
    keyed(rig, 'master', 'rotation_quaternion', {f: facing(rig, 10 * (f - 1)) for f in range(1, 47, 9)})


def by_angles(rig):
    """The hips, the chest and the head turned by Euler angles, as in a rig made by hand"""
    for name in ('pelvis', 'chest', 'head'):
        rig.pose.bones[name].rotation_mode = 'XYZ'
        keyed(rig, name, 'rotation_euler', {1: (0, 0, 0), 24: (0.5, 0, 0.25), 48: (0.2, 0, 0.1)}, 'BEZIER')


WAYS = (even, soft, turning, spinning, by_angles, swinging, old_handles)


def turns(rig):
    """How far the body control turns from the first frame to the last, degrees, and the most in one frame"""
    ways = []
    for f in shot():
        scene().frame_set(f)
        x, y, _ = (rig.matrix_world @ rig.pose.bones['master'].matrix).to_3x3() @ aside(rig, 1)
        ways.append(math.degrees(math.atan2(y, x)))
    steps = [(b - a + 180) % 360 - 180 for a, b in zip(ways, ways[1:])]
    return round(sum(steps), 1), round(max(steps, key=abs), 1)


@case
def among():
    """A hand moved 5 cm on one frame, saved, and how far anything else moved then, over the whole shot"""
    out = {}
    for moves in WAYS:
        for reach in ('one', 'near'):
            _, rig = load(practice)
            moves(rig)
            was = body(rig)
            scene().frame_set(23)
            before = P.values(rig)
            rig.pose.bones['hand_ik.L'].location.x += 0.05
            P.commit(rig, 23, before, reach)
            off, at = apart(was, body(rig))
            out[f'{moves.__name__} {reach}'] = {'off': off, 'at': at, 'turns': turns(rig)}
    return out


@case
def turned():
    """Turn left: the whole person, and from one frame on. Beside the same movement with each frame turned by itself"""
    out = {}
    for moves in WAYS:
        for first in (None, 20):
            if first and moves in (swinging, old_handles):  # the rest of such a way cannot be had with one key
                continue
            _, rig = load(practice)
            moves(rig)
            was = body(rig)
            scene().frame_set(20)
            hips = rig.matrix_world @ rig.pose.bones['pelvis'].head
            P.turn_person(rig, math.radians(15), first)
            turn = Matrix.Translation(hips) @ Matrix.Rotation(math.radians(15), 4, 'Z') @ Matrix.Translation(-hips)
            should = {f: [turn @ p for p in ends] for f, ends in was.items() if first is None or f >= first}
            off, at = apart(should, body(rig))
            out[f'{moves.__name__} from {first}'] = {'off': off, 'at': at}
    return out


@case
def more_than_half_a_round():
    """Somebody who spins, 90 degrees from pose to pose, with a pose of a hand between two of them: turned 5 degrees more on one frame, their pose kept
    for a while, a pose moved by a frame, and turned round altogether"""
    out = {}

    def on(name, change):
        _, rig = load(practice)
        rig.animation_data_clear()
        spinning(rig)
        rig.pose.bones['hand_ik.L'].keyframe_insert('location', frame=5)
        was = turns(rig)
        change(rig)
        out[name] = {'was': was, 'now': turns(rig)}

    def more(rig):
        scene().frame_set(28)
        before = P.values(rig)
        rig.pose.bones['master'].rotation_quaternion = facing(rig, 275)
        P.commit(rig, 28, before)

    on('more', more)
    on('kept', lambda rig: P.hold(rig, 28, 20, 32))
    on('moved', lambda rig: P.shift_pose(rig, 28, 1))
    on('round', lambda rig: P.turn_person(rig, math.pi))
    on('round from 30', lambda rig: (scene().frame_set(30), P.turn_person(rig, math.pi, 30)))
    return out


@case
def angles():
    """A person whose rig turns by Euler angles, made ready when the shot is opened: moves as before, and every tool can work on them"""
    root, rig = load(practice)
    by_angles(rig)
    rig.pose.bones['upper_arm.R'].rotation_mode = 'AXIS_ANGLE'
    for f, a in ((1, 0.0), (48, 0.6)):
        rig.pose.bones['upper_arm.R'].rotation_axis_angle = (a, 1, 0, 0)
        rig.pose.bones['upper_arm.R'].keyframe_insert('rotation_axis_angle', frame=f)
    rig.pose.bones['shin.R'].rotation_mode = 'ZXY'  # turned, and not moved by keys
    rig.pose.bones['shin.R'].rotation_euler = (0.1, 0.2, 0.3)
    update()
    was = body(rig)
    first, second = people.quaternions([root.name]), people.quaternions([root.name, 'nobody'])
    off, at = apart(was, body(rig))
    facts, why = run(fixes.hold(rig, 23, 15, 30), [rig], keep=False)
    return {
        'ready': [first, second],
        'off': off,
        'at': at,
        'modes': sorted({b.rotation_mode for b in rig.pose.bones}),
        'left': [c.data_path for c in fcurves.curves(rig) if 'euler' in c.data_path or 'axis' in c.data_path],
        'hold': why or 'made',
    }


@case
def evened():
    """Smooth at a jump, and even between two frames, for the same person: refused when anything else would move"""
    root, rig = load(practice)
    by_angles(rig)
    people.quaternions([root.name])
    out = {}
    for f in range(6, 43, 4):
        out[f'at {f}'] = run(fixes.smooth(rig, f), [rig], keep=False)[1]
        out[f'around {f}'] = run(fixes.smooth_range(rig, f - 4, f + 5), [rig], keep=False)[1]
    return out


def posed_once(rig):
    """One pose for the whole shot"""
    pose = P._all_at(rig, 10)
    rig.animation_data_clear()
    P.write(rig, {10: pose}, 'LINEAR')


@case
def walked():
    """A walk from frame 10 to 22, with no cut after it, a late one, and one right behind it: how far they are from where they should be, before the
    walk, when they have gone over into what comes after it (moved along to the new place), and after the cut"""
    out = {}
    for moves in (posed_once, even, soft, turning, spinning, swinging, old_handles):
        for cut in (None, 40, 24):
            _, rig = load(practice)
            moves(rig)
            if cut:
                cut_at(cut)
                model.now.local['protected'] = [45]
            was = body(rig)
            to = was[10][0] + Vector((-1, -1.2, 0))
            facts, why = run(fixes.walk(rig, 10, 22, to, S.people_names()), [rig], 'walk')
            model.now.local['protected'] = []
            now = body(rig)
            end = cut - 1 if cut else 48
            by = now[end][0] - was[end][0]

            def off(frames, by=Vector()):
                return max(((a + by - b).length for f in frames for a, b in zip(was[f], now[f])), default=0)

            out[f'{moves.__name__} {cut}'] = {
                'why': why,
                'frames': facts and [min(facts['frames']), max(facts['frames'])],
                'before': off(range(1, 10)),
                'there': (now[22][0] - to).xy.length,
                'later': off(range(min(34, end), end + 1), by) if moves is not posed_once else 0,
                'stays': max((now[f][0] - now[22][0]).length for f in range(22, end + 1)) if moves is posed_once else 0,
                'after': off(range(end + 1, 49)),
            }
    return out


def hung_on(o, rig, bone=None):
    """A thing goes along with a rig: as a body does, by its weights, or held by a bone"""
    o.parent = rig
    if bone:
        o.parent_type, o.parent_bone = 'BONE', bone
        update()
        o.matrix_world = Matrix()
    else:
        o.vertex_groups.new(name='Hips').add(range(len(o.data.vertices)), 1, 'REPLACE')
        o.modifiers.new('rig', 'ARMATURE').object = rig
    update()


def guest():
    """Somebody from another program, kept as they came: their rig stands at 0 and the bone of the hips carries them about, more than a metre away
    from it. The staff they hold stands on the floor beside them -> (root, their legs)"""
    root = bpy.data.objects.new('guest', None)
    rig = bpy.data.objects.new('guest rig', bpy.data.armatures.new('guest rig'))
    for o in (root, rig):
        scene().collection.objects.link(o)
    rig.parent = root
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    hips = rig.data.edit_bones.new('Hips')
    hips.head, hips.tail = (0, 0, 0.9), (0, 0, 1.2)
    bpy.ops.object.mode_set(mode='OBJECT')
    legs = [box(f'guest leg {x}', (x - 0.05, -0.1, 0), (x + 0.05, 0.1, 0.9)) for x in (-0.12, 0.12)]
    for o in (*legs, box('guest body', (-0.2, -0.12, 0.9), (0.2, 0.12, 1.7))):
        hung_on(o, rig)
    hung_on(box('staff', (0.6, -0.02, 0), (0.64, 0.02, 1.5)), rig, 'Hips')
    back = rig.data.bones['Hips'].matrix_local.to_3x3().inverted()
    for f, x in ((1, 1.0), (48, 2.0)):
        rig.pose.bones['Hips'].location = back @ Vector((x, 0.8, 0))
        rig.pose.bones['Hips'].keyframe_insert('location', frame=f)
    fcurves.set_way(rig, 'LINEAR', (1, 48))
    model.now.people = [model.Person('guest')]
    update()
    return root, legs


def between(things):
    """The middle between some things, from above, on the frame of now"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ends = [p[:, :2] for p in (world_points(o, depsgraph) for o in things)]
    return Vector((*(sum(p.min(axis=0) + p.max(axis=0) for p in ends) / 2 / len(ends)), 0))


@case
def feet_clicked():
    """ "Click the feet in the video" for somebody kept as they came: how far from the click their feet are then"""
    out, click = {}, Vector((-1, 0.3, 0))
    bpy.types.WindowManager.m3ds_place = bpy.props.StringProperty()
    for which in ('whole', 'here'):
        load(practice)
        _, legs = guest()
        scene().frame_set(20)
        was, whys = between(legs), []
        bpy.context.window_manager.m3ds_place = which
        with patch.object(work, 'preview', lambda key, owners, change, *_: whys.append(run(change, owners, key)[1])):
            work_room.place_at('person', click)
        scene().frame_set(20)
        out[which] = {'whys': whys, 'was': (was - click).length, 'off': (between(legs) - click).length}
    del bpy.types.WindowManager.m3ds_place
    return out


@case
def not_closed():
    """The person in a crate, beside it, and in the same crate without its lid, which has no inside: what the clipping page says, and Move the person out"""
    out = {}
    texts.choose('en')
    for name, x, lid in (('closed', 0, True), ('beside', 2, True), ('open', 0, False)):
        root, rig = load(practice)
        crate = box('crate', (x - 0.4, -0.4, 0), (x + 0.4, 0.4, 0.8))
        if not lid:
            sides = [tuple(p.vertices) for p in crate.data.polygons if p.normal.z < 0.5]
            corners, crate.data = [tuple(v.co) for v in crate.data.vertices], bpy.data.meshes.new('crate')
            crate.data.from_pydata(corners, [], sides)
            update()
        model.now.clip = CF.describe(root, crate)
        with patch.object(ui_pages, 'paragraph') as words, patch.object(ui_pages, 'act'):
            ui_pages.page_clip(MagicMock(), bpy.context, model.now, bpy.context.window_manager)
        out[name] = {
            'says': words.call_args_list[0].args[2],
            'out': run(CF.person_out(root, rig, [crate]), [rig], 'clip_person')[1],
        }
    texts.choose('zh')
    return out


def drawn_anew(rig, step):
    """The same movement by keys a step apart, which need not lie on whole frames: a file whose speed was changed has such keys"""
    for c in fcurves.curves(rig):
        times = [*(1 + i * step for i in range(math.ceil(47 / step))), 48]
        values = [c.evaluate(x) for x in times]
        c.keyframe_points.clear()
        c.keyframe_points.add(len(times))
        for k, x, v in zip(c.keyframe_points, times, values):
            k.co, k.interpolation = (x, v), 'LINEAR'
        c.update()


@case
def keys_between_frames():
    """Somebody whose keys lie between the frames, put on the floor and moved from a frame on: how far they are from the same person with a key on
    every frame, to whom the same was done"""
    out = {}
    for name, change in (
        ('nothing', None),
        ('feet', fixes.feet_on_floor),
        ('feet, a range', lambda root, rig: fixes.feet_on_floor(root, rig, 12, 30)),
        ('moved', lambda root, rig: CF.person_to(root, rig, Vector((1, 0, 0)), 30)),
    ):
        seen, whys = [], []
        for step in (1, 0.8):
            root, rig = load(practice)
            even(rig)
            shifted(rig, {f: (0, 0, 0.06) for f in shot()})
            drawn_anew(rig, step)
            if change:
                whys.append(run(change(root, rig), [rig])[1])
            seen.append(body(rig))
        off, at = apart(*seen)
        out[name] = {'whys': whys, 'off': off, 'at': at}
    return out


@case
def faces_kept():
    """A ball of 5,000 faces moved aside for somebody who goes through it: how often its faces are worked on, and where it is then; and the same
    when they are worked on anew each time, as for a thing that moves"""
    out, cross, pieces = {}, inside._cross, CF._pieces
    for name, made in (('kept', pieces), ('anew', lambda objects, depsgraph, still=False: pieces(objects, depsgraph))):
        root, rig = load(practice)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=72, ring_count=36, radius=0.3, location=(0.2, 0.1, 0.9))
        ball, worked = bpy.context.object, []
        faces = 72 * 34 * 2 + 72 * 2  # as triangles

        def counted(a, b):
            worked.append(max(a.size, b.size) // 3)
            return cross(a, b)

        with patch.object(inside, '_cross', counted), patch.object(CF, '_pieces', made):
            facts, why = run(CF.thing_out(ball, [root]), [ball], 'clip_thing')
        out[name] = {'why': why, 'cm': facts and facts['cm'], 'at': list(ball.location), 'worked': worked.count(faces)}
    return out


for made in CASES:
    try:
        said = made()
    except Exception as exc:  # noqa: BLE001 - told as the case's result
        traceback.print_exc()
        said = {'error': f'{type(exc).__name__}: {exc}'}
    tell(made.__name__, **said)
