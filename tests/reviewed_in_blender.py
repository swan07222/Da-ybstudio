"""Run inside Blender by test_reviewed_scene.py: -- PRACTICE. The faults the review of 2026-12-24 found in the scene tools, each made again.
Prints one CASE line of JSON per case"""

import math
import sys
import traceback

import bpy
from mathutils import Matrix, Quaternion, Vector
import numpy as np

from blender_side import load, scene, tell
from model3d_studio import model
from model3d_studio.scene import bodies, contact_fixes as CF, fixes, guard, people, pose_tools as P, scene_tools as S
from model3d_studio.scene.fcurves import curves

practice = sys.argv[sys.argv.index('--') + 1]


def bones(rig, names=None):
    out = {}
    for f in range(scene().frame_start, scene().frame_end + 1):
        scene().frame_set(f)
        out[f] = {b.name: np.array(rig.matrix_world @ b.matrix) for b in rig.pose.bones if not names or b.name in names}
    return out


def off(a, b, frames=None, names=None):
    """The furthest any bone went, metres (or an entry of its matrix)"""
    return max(
        float(np.abs(a[f][n] - b[f][n]).max()) for f in (frames or a) for n in a[f] if names is None or n in names
    )


def looks():
    """{frame: camera matrix and zoom}"""
    out = {}
    for f in range(scene().frame_start, scene().frame_end + 1):
        scene().frame_set(f)
        c = scene().camera
        out[f] = np.append(np.array(c.matrix_world).ravel(), c.data.lens / 100)
    return out


def cube(name, at, size=(0.4, 0.4, 0.4), parent=None):
    x, y, z = (s / 2 for s in size)
    mesh = bpy.data.meshes.new(name)
    corners = [(i, j, k) for i in (-x, x) for j in (-y, y) for k in (-z, z)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh.from_pydata(corners, [], faces)
    o = bpy.data.objects.new(name, mesh)
    scene().collection.objects.link(o)
    o.location = at
    o.parent = parent
    bpy.context.view_layer.update()
    return o


def pin_leaves_the_others():
    _, rig = load(practice)
    for c in curves(rig):  # a soft movement, as a person of a starter file has
        for k in c.keyframe_points:
            k.interpolation = 'BEZIER'
        c.update()
    before = bones(rig)
    P.pin(rig, 'foot_ik.L', 14, 22)
    leg = {'foot_ik.L', 'thigh.L', 'shin.L'}
    others = set(before[1]) - {n for n in before[1] if n in leg or 'foot' in n or 'leg' in n.lower()}
    tell('pin_others', off=off(before, bones(rig), names=others))


def pin_at_a_cut():
    root, rig = load(practice)
    scene().timeline_markers.new('cut', frame=20).camera = scene().camera
    p = fixes.Preview('pin_foot', [rig], fixes.keep_still(rig, 'foot_ik.L', 21, 26))
    try:
        list(guard.run(p))
        out = 'ok'
    except fixes.Stuck as exc:
        out = str(exc)
    p.finish(False)
    tell('pin_cut', cuts=sorted(guard.cuts()), result=out)


def nonstandard_person_goes_back():
    root, rig = load(practice)
    rig.pose.bones['master'].name = 'root'  # no standard rig any more
    was = root.matrix_world.copy()
    rows = len(curves(root))
    owner = CF.mover_of(root, rig) if hasattr(CF, 'mover_of') else rig or root
    p = fixes.Preview('place_person', [owner], CF.person_to(root, rig, Vector((0.5, 0, 0))))
    list(p.run())
    scene().frame_set(10)
    moved = (root.matrix_world.translation - was.translation).length
    p.finish(False)
    scene().frame_set(10)
    tell(
        'back',
        moved=moved,
        left=(root.matrix_world.translation - was.translation).length,
        keys=len(curves(root)) - rows,
    )


def _camera(keys, path='rotation_euler'):
    c = scene().camera
    c.animation_data_clear()
    c.data.animation_data_clear()
    c.parent = None
    while c.constraints:
        c.constraints.remove(c.constraints[0])
    c.rotation_mode = 'XYZ'
    for f, v in keys.items():
        setattr(c, path, v)
        c.keyframe_insert(path, frame=f)
    for k in (k for x in curves(c) for k in x.keyframe_points):
        k.interpolation = 'LINEAR'
    return c


def smooth_camera_does_not_spin():
    load(practice)
    x = math.pi / 2
    c = _camera({1: (x, 0, 3.0), 24: (x, 0, 3.1), 25: (x, 0, -3.1), 48: (x, 0, -3.0)})
    before = looks()
    p = fixes.Preview('smooth_camera', [c, c.data], fixes.smooth_camera(c, 25))
    result = 'ok'
    try:
        list(guard.run(p))
    except fixes.Stuck as exc:
        result = str(exc)
    after = looks()
    frames = set(p.facts.get('frames', []))
    outside = max(float(np.abs(before[f] - after[f]).max()) for f in before if f not in frames)
    step = max(float(np.abs(after[f + 1] - after[f]).max()) for f in range(20, 30))
    p.finish(False)
    tell('spin', result=result, outside=outside, step=step)


def camera_back_keeps_the_zoom():
    from model3d_studio import work
    from model3d_studio.work import work_camera

    load(practice)
    c = _camera({})
    m = c.matrix_world.copy()
    lens = dict(type='PERSP', sensor_fit='AUTO', sensor_width=36, sensor_height=24, shift_x=0, shift_y=0)
    found = {f: (m, 30.0 + f) for f in range(1, 49)}
    work.step = work.tell = lambda *a, **k: None
    work_camera._camera_back('all', {**found, 'lens': lens})
    seen = []
    for f in (1, 24, 48):
        scene().frame_set(f)
        seen.append(round(c.data.lens, 2))
    tell('zoom', seen=seen)


def emptied_curves_go():
    load(practice)
    c = _camera({1: (0, -5, 1), 48: (1, -5, 1)}, 'location')
    S.clear_camera_keys(c)
    tell('emptied', curves=len(curves(c)), moving=S.is_moving(c))
    for k in list(curves(_camera({1: (0, -5, 1)}, 'location'))):
        k.keyframe_points.clear()
    tell('emptied_before', moving=S.is_moving(c))


def turn_at_a_cut_and_a_soft_key():
    _, rig = load(practice)
    scene().timeline_markers.new('cut', frame=30).camera = scene().camera
    for c in curves(rig):
        for k in c.keyframe_points:
            k.interpolation = 'BEZIER'
        c.update()
    before = bones(rig)
    try:
        from model3d_studio.scene.preview import directly
    except ImportError:  # before the review: straight on the rig
        scene().frame_set(20)
        P.turn_person(rig, 0.3, 20)
        after = bones(rig)
    else:

        def change(preview):
            frames = P.turn_person(rig, 0.3, 20)
            yield 1, 1
            return {'frames': frames}

        scene().frame_set(20)
        directly([rig], change)
        after = bones(rig)
    early = off(before, after, range(1, 13))
    tell(
        'turn',
        cuts=sorted(guard.cuts()),
        early=early,
        later=off(before, after, range(30, 49)),
        here=off(before, after, [25]),
    )


def protected_pose_stays():
    from model3d_studio.scene.preview import directly

    root, rig = load(practice)
    before = bones(rig)
    try:
        directly([rig], CF.person_to(root, rig, Vector((0.3, 0, 0)), 20), [40])
        said = 'ok'
    except fixes.Stuck as exc:
        said = str(exc)
    tell('protected', said=said, off=off(before, bones(rig)))


def quaternion_written_late():
    """A channel first saved in the middle of a table is compared with what it was there"""
    _, rig = load(practice)
    key = ('head', 'rotation_quaternion')
    turns = {1: 0, 16: 120, 32: 240, 48: 340}
    P.write(rig, {f: {key: Quaternion((0, 0, 1), math.radians(a))} for f, a in turns.items()}, 'LINEAR')
    now = P.poses_at(rig, [10, 40])
    before = bones(rig, {'head'})
    P.write(rig, {10: {('master', 'location'): now[10]['master', 'location']}, 40: {key: now[40][key]}}, 'LINEAR')
    tell('late', off=off(before, bones(rig, {'head'})))


def a_cup_is_no_body():
    root, rig = load(practice)
    rig.pose.bones['master'].name = 'root'  # a rig of another make: Studio would rebuild this person
    cup = cube('cup', (0, 0, 1))
    cup.parent, cup.parent_type, cup.parent_bone = rig, 'BONE', 'forearm.L'
    hat = cube('hat', (0, 0, 2))
    hat.parent, hat.parent_type, hat.parent_bone = rig, 'BONE', 'head'
    bpy.context.view_layer.update()
    found = people.find(bodies, scene())[0]
    names = {o.name for o in found.meshes}
    tell('cup', cup='cup' in names, hat='hat' in names, body=len(names), holds=people.holds(found, scene()))


def two_under_one():
    root, _ = load(practice)
    copies = {}
    for o in (root, *root.children_recursive):
        n = copies[o] = o.copy()
        if o.type in ('ARMATURE', 'MESH'):
            n.data = o.data.copy()
        scene().collection.objects.link(n)
    for o, n in copies.items():
        n.parent = copies.get(o.parent)
        for m in n.modifiers:
            if m.type == 'ARMATURE':
                m.object = copies.get(m.object, m.object)
    copies[root].name = '人物_B'
    group = bpy.data.objects.new('Characters', None)
    scene().collection.objects.link(group)
    root.parent = copies[root].parent = group
    bpy.context.view_layer.update()
    found = people.find(bodies, scene())
    tell('two', names=[f.name for f in found], kinds=[f.kind for f in found], meshes=[len(f.meshes) for f in found])


def children_stay():
    from model3d_studio import flow, work
    from model3d_studio.scene import models
    from model3d_studio.work import props, work_room

    load(practice)
    table = cube('table', (3, 3, 0.4), (1, 1, 0.8))
    cup = cube('cup', (0, 0, 0.5), (0.1, 0.1, 0.2), table)
    was = cup.matrix_world.translation.copy()
    work.step = work.tell = work.choose_thing = work_room.choose_thing = lambda *a, **k: None
    flow.bundle = None
    models.make = lambda b, key, at, turn: cube('new', at + Vector((0.5, 0, 0)), (2, 1, 1))
    model.now.thing = 'table'
    work_room.chosen = lambda: bpy.data.objects['table']
    count = len(scene().objects)
    work_room.copy_thing()
    copied = len(scene().objects) - count
    props.replace_thing(table, 'x')
    bpy.context.view_layer.update()
    tell(
        'children',
        off=(cup.matrix_world.translation - was).length,
        parent=cup.parent.name if cup.parent else '',
        copied=copied,
    )


def lying_things():
    from model3d_studio.work import props

    load(practice)
    lying = cube('lying', (4, 4, 1), (0.2, 0.2, 1.0))
    lying.data.transform(Matrix.Translation((0, 0, 0.5)))  # its origin is at its foot
    lying.rotation_euler = (math.pi / 2, 0, 0)
    bpy.context.view_layer.update()
    CF.thing_to(lying, Vector((5, 5, 0)))
    lo, hi = S.world_box(lying) if hasattr(S, 'world_box') else CF.world_box(lying)
    middle = (lo + hi) / 2
    table = cube('table', (8, 8, 0.5), (1, 1, 1))
    table.scale = (2, 2, 0.5)
    vase = cube('vase', (0, 0, 0), (0.2, 0.2, 0.2))
    vase.data.transform(Matrix.Translation((3, 0, 0)))  # its origin is far beside it
    vase.location = (5, 8, 0.5 + 0.25 + 0.1)
    bpy.context.view_layer.update()
    tell('lying', at=[middle.x, middle.y, lo.z], on=[o.name for o in props.dependents(table, set())])


def walk_on_a_moving_root():
    root, rig = load(practice)
    for f, x in ((1, 0), (48, 2)):
        root.location.x = x
        root.keyframe_insert('location', frame=f)
    try:
        said = P.walk(rig, 5, 40, Vector((1, -2, 0)))
    except fixes.Stuck as exc:
        said = str(exc)
    tell('walk', said=said)


for case in (
    pin_leaves_the_others,
    pin_at_a_cut,
    nonstandard_person_goes_back,
    smooth_camera_does_not_spin,
    camera_back_keeps_the_zoom,
    emptied_curves_go,
    turn_at_a_cut_and_a_soft_key,
    protected_pose_stays,
    quaternion_written_late,
    a_cup_is_no_body,
    two_under_one,
    lying_things,
    walk_on_a_moving_root,
    children_stay,
):
    try:
        case()
    except Exception:
        tell('ERROR ' + case.__name__, where=traceback.format_exc()[-1500:])
