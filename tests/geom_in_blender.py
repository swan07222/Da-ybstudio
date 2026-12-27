"""Run inside Blender by test_geom.py: -- PRACTICE
Pose, room and camera changes measured before and after on small scenes made for one fault each: how far things went that should not have, and
what the change says it left alone. Prints one CASE line of JSON per case"""

import math
import sys
import traceback

import bpy
from mathutils import Euler, Vector

import blender_side
from blender_side import scene, tell
from model3d_studio import model, picture
from model3d_studio.scene import contact_fixes as CF, fixes, geometry, guard, people, pose_tools as P, scene_tools as S

practice = sys.argv[sys.argv.index('--') + 1]
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def shot():
    return range(scene().frame_start, scene().frame_end + 1)


def update():
    bpy.context.view_layer.update()


def load():
    return blender_side.load(practice)


def run(work, owners, key='x'):
    """(facts, None) of a fix that was kept, or (None, why) of one that could not"""
    p = fixes.Preview(key, owners, work)
    try:
        list(guard.run(p))
        p.finish(True)
        return p.facts, None
    except fixes.Stuck as exc:
        p.finish(False)
        return None, str(exc)


def box(name, lo, hi):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.name = name
    o.location, o.scale = (Vector(lo) + Vector(hi)) / 2, Vector(hi) - Vector(lo)
    update()
    return o


def hips(rig):
    return (rig.matrix_world @ rig.pose.bones['pelvis'].head).copy()


def at(frame, what):
    scene().frame_set(frame)
    return what()


def gap(root, frame):
    return at(frame, lambda: P.gap(scene(), root, S.people_names()))


def still_poses(rig, frames, by=(0, 0, 0)):
    """The first pose on every frame named, moved by a vector with the hips and the hands and feet, not with the body control"""
    pose = P._all_at(rig, scene().frame_start)
    for b in ('pelvis', 'hand_ik.L', 'hand_ik.R', 'foot_ik.L', 'foot_ik.R'):
        pose[b, 'location'] = pose[b, 'location'] + P._rest(rig, b).to_3x3().inverted() @ Vector(by)
    rig.animation_data_clear()
    P.write(rig, {f: {k: v.copy() for k, v in pose.items()} for f in frames}, 'LINEAR')


@case
def turn():
    """Turned from a frame on, the hips 3 m from the body control: they stay on their spot also while the turn comes"""
    _, rig = load()
    still_poses(rig, (1, 48), (3, 0, 0))
    was = at(30, lambda: hips(rig))
    P.turn_person(rig, math.radians(90), 30)
    return {'drift': max((at(f, lambda: hips(rig)) - was).to_2d().length for f in shot())}


@case
def nudge():
    """A step of 5 cm made while looking at a frame of a jump"""
    root, rig = load()
    fixes.move_person(root, rig, {f: Vector((0, 0, 0.4)) for f in range(10, 21)}, 0.001)
    before = gap(root, 15), gap(root, 40)
    scene().frame_set(15)
    list(CF.person_to(root, rig, Vector((0.05, 0, 0)))(None))
    return {'before': before, 'after': (gap(root, 15), gap(root, 40))}


@case
def step_up():
    """Moved onto a platform the person goes up with the floor, also asked for on a frame of a jump"""
    root, rig = load()
    still_poses(rig, (1, 48))
    fixes.move_person(root, rig, {f: Vector((0, 0, 0.4)) for f in range(10, 21)}, 0.001)
    before = gap(root, 40)
    box('platform', (3, -3, 0), (9, 3, 0.2))
    foot = at(40, lambda: CF.feet_at(rig))
    scene().frame_set(15)
    list(CF.person_to(root, rig, Vector((6 - foot.x, -foot.y, 0)))(None))
    return {'before': before, 'after': gap(root, 40), 'up': at(40, lambda: CF.feet_at(rig)).z - foot.z}


@case
def put_down():
    """A crate 3 cm inside a slab of 4 cm, one 10 cm above it, one inside out below: all on its top"""
    out = {}
    for name, start in (('sunk', 0.01), ('above', 0.14)):
        load()
        box('slab', (5, 5, 0), (8, 8, 0.04))
        crate = box('crate', (6, 6, start), (6.5, 6.5, start + 0.5))
        run(CF.thing_down(crate), [crate])
        out[name] = S.bottom(crate)
    return out


def camera_shot(places, turns=None):
    """The camera with a Bezier key on each frame named"""
    c = scene().camera
    c.parent = None
    c.animation_data_clear()
    c.data.animation_data_clear()
    c.constraints.clear()
    for f, place in places.items():
        c.location, c.rotation_euler = place, (math.radians(80), 0, (turns or {}).get(f, 0))
        for path in ('location', 'rotation_euler'):
            c.keyframe_insert(path, frame=f)
    for curve in people.curves(c):
        for k in curve.keyframe_points:
            k.interpolation = 'BEZIER'
    return c


def way(c):
    return {f: at(f, lambda: c.matrix_world.copy()) for f in shot()}


KEYS = {1: (0, -6, 1.7), 24: (1, -6, 1.7), 48: (3, -6, 1.7)}


@case
def camera_spans():
    """30 cm up on frame 12: how far every frame moves, and how the old keys move on"""
    out = {}
    for span in ('here', 'near', 'whole'):
        load()
        c = camera_shot(KEYS, {24: 0.1, 48: 0.3})
        first = way(c)
        scene().frame_set(12)
        before, lens = c.matrix_world.copy(), c.data.lens
        c.location.z += 0.3
        update()
        S.move_camera(c, before, lens, 12, span)
        kept = scene().frame_current
        out[span] = {
            'moved': {f: (m.translation - first[f].translation).length for f, m in way(c).items()},
            'kinds': sorted({k.interpolation for x in people.curves(c) for k in x.keyframe_points if k.co.x in KEYS}),
            'playhead': kept,
        }
    return out


@case
def camera_later():
    """An edit made on frame 10 and saved when the playhead is on 40: it is 10 that changes, by what was done there"""
    load()
    c = camera_shot({1: (0, -6, 1.7), 48: (2.35, -6, 1.7)})
    first = way(c)
    scene().frame_set(10)
    before, lens = c.matrix_world.copy(), c.data.lens
    c.location.z += 0.2
    update()
    after = c.matrix_world.copy()
    out = {}
    for span in ('whole', 'here'):
        scene().frame_set(40)
        S.move_camera(c, before, lens, 10, span, now=after, lens=lens, each=True)
        out[span] = {
            'playhead': scene().frame_current,
            'here': [round(x, 5) for x in at(10, lambda: c.matrix_world.translation - first[10].translation)],
            'far': (at(47, lambda: c.matrix_world.translation.copy()) - first[47].translation).length,
        }
        c = camera_shot({1: (0, -6, 1.7), 48: (2.35, -6, 1.7)})
    return out


@case
def camera_tilt():
    """Tilted by 5 degrees with a slider over a dolly of 5 m: every frame tilts where it stands"""
    load()
    c = camera_shot({1: (0, -8, 1.5), 48: (0, -3, 1.5)})
    first = way(c)
    scene().frame_set(1)
    before, lens = c.matrix_world.copy(), c.data.lens
    c.rotation_euler.x += math.radians(5)
    update()
    S.move_camera(c, before, lens, 1, 'whole', each=True)
    now = way(c)
    return {
        'moved': max((now[f].translation - first[f].translation).length for f in now),
        'tilts': [round(math.degrees(now[f].to_euler().x - first[f].to_euler().x), 3) for f in (1, 24, 48)],
    }


@case
def camera_two_signs():
    """A jump of 17 degrees between keys that write the same turns as q and as -q"""
    load()
    c = scene().camera
    c.parent = None
    c.animation_data_clear()
    c.rotation_mode = 'QUATERNION'
    for f in shot():
        q = Euler((math.radians(80), 0, 0.002 * f + (0.3 if f >= 24 else 0))).to_quaternion()
        c.rotation_quaternion = q if f < 24 else -q
        c.keyframe_insert('rotation_quaternion', frame=f)
    _, why = run(fixes.smooth_camera(c, 24), [c, c.data], 'smooth_camera')
    turns = [m.to_quaternion() for m in way(c).values()]
    return {
        'why': why,
        'most': max(math.degrees(a.rotation_difference(b).angle) for a, b in zip(turns, turns[1:])),
    }


@case
def camera_first_span():
    """Keys on every frame: the correction begins with the frames near it. A few keys: with the frame alone"""
    load()
    few = S.camera_span(camera_shot(KEYS))
    dense = S.camera_span(camera_shot({f: (f / 48, -6, 1.7) for f in shot()}))
    return {'few': few, 'dense': dense}


@case
def match_check():
    """A head dot a tenth of the picture beside the lines' answer is not a match, and changes nothing"""
    load()
    c = camera_shot({1: (1.2, -6, 1.7)}, {1: math.radians(-12)})
    c.animation_data_clear()
    c.data.lens = 35
    update()

    def pic(p):
        return tuple(S.to_picture(scene(), c, Vector(p)))

    lines = [
        (pic((-1, -1, 0)), pic((-1, 2, 0))),
        (pic((1, -1, 0)), pic((1, 2, 0))),
        (pic((-1, 0, 0)), pic((1, 0, 0))),
        (pic((-1, 1.5, 0)), pic((1, 1.5, 0))),
    ]
    feet, head, was = pic((0, 0, 0)), pic((0, 0, 1.7)), c.matrix_world.copy()
    wrong = S.match(scene(), c, lines, feet, (head[0] + 0.1, head[1]), (0, 0, 0), (0, 0, 1.7))
    moved = (c.matrix_world.translation - was.translation).length
    return {'wrong': wrong, 'moved': moved, 'right': S.match(scene(), c, lines, feet, head, (0, 0, 0), (0, 0, 1.7))}


@case
def two_with_one_action():
    """Two cameras moved by one action: a change of one leaves the other where it is"""
    load()
    lens = bpy.data.cameras.new('lens')
    a, b = (bpy.data.objects.new(n, lens) for n in ('one', 'two'))
    for o in (a, b):
        scene().collection.objects.link(o)
    for f in (1, 20):
        a.keyframe_insert('location', frame=f)
    ad = b.animation_data_create()
    ad.action, ad.action_slot = a.animation_data.action, a.animation_data.action_slot
    scene().frame_set(5)
    was, before = b.matrix_world.translation.copy(), a.matrix_world.copy()
    a.location.x += 1
    update()
    S.move_camera(a, before, lens.lens, 5, 'whole')
    return {
        'one': at(5, lambda: a.matrix_world.translation.x) - before.translation.x,
        'two': (at(5, lambda: b.matrix_world.translation.copy()) - was).length,
    }


@case
def protected_pose():
    """The whole shot 6 cm up with one pose protected: that one stays, the others come down, and it is said"""
    root, rig = load()
    still_poses(rig, (1, 48))
    fixes.move_person(root, rig, {f: Vector((0, 0, 0.06)) for f in shot()}, 0.001)
    model.now.local['protected'] = [20]
    before = gap(root, 20)
    facts, why = run(fixes.feet_on_floor(root, rig), [rig], 'feet_on_floor')
    return {
        'why': why,
        'kept': gap(root, 20) - before,
        'far': gap(root, 40),
        'steps': max(abs(gap(root, f) - gap(root, f + 1)) for f in range(12, 28)),
        'notes': facts and facts['notes'],
    }


def in_the_air():
    """A jump (8 to 18, 40 cm) and a stretch that hangs (30 to 38, 6 cm)"""
    root, rig = load()
    still_poses(rig, (1, 48))
    floor = gap(root, 1)
    fixes.move_person(root, rig, {f: Vector((0, 0, -floor)) for f in shot()}, 0.0005)
    leap = {f: Vector((0, 0, 0.4 * (1 - ((f - 13) / 6) ** 2))) for f in range(8, 19)}
    fixes.move_person(root, rig, leap, 0.0005)
    fixes.move_person(root, rig, {f: Vector((0, 0, 0.06)) for f in range(30, 39)}, 0.0005)
    return root, rig


@case
def jump_or_fault():
    """The floor fix over the shot leaves the jump and says so; for the problem on frame 34 it takes that stretch only; asked on a frame
    of the jump, it does put it down"""
    out = {}
    for name, near in (('shot', None), ('near', [34]), ('asked', [12])):
        root, rig = in_the_air()
        facts, why = run(fixes.feet_on_floor(root, rig, near=near), [rig], 'feet_on_floor')
        out[name] = {'why': why, 'jump': gap(root, 13), 'hang': gap(root, 34), 'notes': facts and facts['notes']}
    return out


@case
def walk():
    """Out of the pose they stood in and into what comes after: no limb end goes further in a frame than in the walk's own steps"""
    root, rig = load()
    start = at(1, lambda: hips(rig))
    _, why = run(fixes.walk(rig, 1, 30, Vector((start.x + 1.5, start.y, 0)), S.people_names()), [rig], 'walk')
    ends = [
        at(f, lambda: [(rig.matrix_world @ rig.pose.bones[b].tail).copy() for b in P.LIMBS.values()]) for f in shot()
    ]
    steps = {f: max((x - y).length for x, y in zip(a, b)) for f, a, b in zip(range(2, 99), ends, ends[1:])}
    return {'why': why, 'start': max(steps[f] for f in range(2, 8)), 'end': max(steps[f] for f in range(29, 33))}


@case
def head_alone():
    """Only the head jumps: only the head is smoothed"""
    _, rig = load()
    still_poses(rig, (1, 48))
    pose = {f: P._all_at(rig, f) for f in shot()}
    for f in range(20, 49):
        pose[f]['head', 'rotation_quaternion'] = (
            Euler((math.radians(70), 0, 0)).to_quaternion() @ pose[f]['head', 'rotation_quaternion']
        )
    P.write(rig, pose, 'LINEAR')

    def seen(bone):
        return [at(f, lambda: (rig.matrix_world @ rig.pose.bones[bone].tail).copy()) for f in shot()]

    def most(spots):
        return max((a - b).length for a, b in zip(spots, spots[1:]))

    head, hand = seen('head'), seen('forearm.L')
    _, why = run(fixes.smooth(rig, 20, people.HEAD), [rig], 'smooth')
    return {
        'why': why,
        'before': most(head),
        'after': most(seen('head')),
        'hand': max((a - b).length for a, b in zip(hand, seen('forearm.L'))),
    }


@case
def pin_reach():
    """A foot pinned while the body walks away: the frames where the leg is too short are named"""
    _, rig = load()
    still_poses(rig, (1, 48))
    for f, x in ((10, 0.0), (20, 1.5)):
        scene().frame_set(f)
        rig.pose.bones['pelvis'].location += P._rest(rig, 'pelvis').to_3x3().inverted() @ Vector((x, 0, 0))
        rig.pose.bones['pelvis'].keyframe_insert('location', frame=f)
    facts, why = run(fixes.keep_still(rig, 'foot_ik.L', 5, 20), [rig], 'pin_foot')
    return {'why': why, 'notes': facts and facts['notes']}


@case
def thing_out():
    """A cabinet in the person, with a wall on the side it would leave by: it goes another way"""
    out = {}
    for name in ('free', 'wall', 'closed'):
        root, rig = load()
        still_poses(rig, (1, 48))
        foot = at(1, lambda: CF.feet_at(rig))
        cabinet = box('cabinet', (foot.x + 0.02, foot.y - 0.3, 0), (foot.x + 0.62, foot.y + 0.3, 1.2))
        x, y = foot.x + 0.7, foot.y
        if name != 'free':
            box('wall', (x, y - 2.5, 0), (x + 0.1, y + 2.5, 2.4))
        if name == 'closed':
            box('north', (x - 3, y + 0.35, 0), (x, y + 0.45, 2.4))
            box('south', (x - 3, y - 0.45, 0), (x, y - 0.35, 2.4))
            box('west', (x - 1.6, y - 0.4, 0), (x - 1.5, y + 0.4, 2.4))
        was = cabinet.location.copy()
        facts, why = run(CF.thing_out(cabinet, [root]), [cabinet], 'clip_thing')
        by = cabinet.location - was
        out[name] = {
            'why': why,
            'by': [round(v, 3) for v in by],
            'notes': facts and facts['notes'],
            'inside': len(CF.measure(P.body_meshes(root), [cabinet])),
        }
    return out


@case
def clip_steps():
    """The clipping search as steps: one for every frame, stopped at any of them the playhead is back; the same answer in one go"""
    root, rig = load()
    foot = at(1, lambda: CF.feet_at(rig))
    cabinet = box('cabinet', (foot.x, foot.y - 0.3, 0), (foot.x + 0.6, foot.y + 0.3, 1.2))
    scene().frame_set(7)
    steps = CF.describe_steps(root, cabinet)
    seen = [next(steps) for _ in range(5)]
    steps.close()
    stopped, whole = scene().frame_current, CF.describe(root, cabinet)
    one = CF.describe(root, cabinet, frames=[1])
    return {'seen': seen, 'stopped': stopped, 'frames': len(whole['frames']), 'one': one['frames']}


class Mouse:
    """A drag without a window: the mouse is a number of metres, or two of them"""

    def _along(self, xy):
        return float(xy[0] if hasattr(xy, '__len__') else xy)


class Arrow(Mouse, picture.AxisDrag):
    pass


class Face(Mouse, picture.ThingDrag):
    def _floor(self, xy, z):
        return Vector((*xy, z)) if hasattr(xy, '__len__') else Vector((0, 0, z))

    def _ray(self, xy):
        return Vector((*xy, 50)), Vector((0, 0, -1))


def windowless(span):
    """What the drags ask of the window, and no Undo step"""
    from model3d_studio import work

    bpy.types.WindowManager.m3ds_span = bpy.props.StringProperty()
    bpy.context.window_manager.m3ds_span = span
    work.step = lambda name: None


@case
def arrow_spans():
    """The X arrow of a camera with keys, on each span; and put back by cancelling"""
    out = {}
    for span in ('here', 'near', 'whole'):
        load()
        c = camera_shot(KEYS)
        first = way(c)
        windowless(span)
        had = len(bpy.data.actions)
        scene().frame_set(12)
        d = Arrow(c, 'x', None, None, 0)
        d.move(0.7)
        d.move(0.3)
        d.done()
        moved = {f: (m.translation - first[f].translation).length for f, m in way(c).items()}
        c = camera_shot(KEYS)
        had += 1  # camera_shot's own
        scene().frame_set(12)
        d = Arrow(c, 'x', None, None, 0)
        d.move(0.5)
        d.cancel()
        out[span] = {
            'moved': moved,
            'left': max((m.translation - first[f].translation).length for f, m in way(c).items()),
            'actions': len(bpy.data.actions) - had,
        }
    return out


@case
def carry():
    """A table with a lamp and a book on the lamp: dragged, turned and made higher together; Alt leaves them; cancelling puts all back"""
    from model3d_studio import work

    windowless('here')
    out = {}
    for what, xy in (
        ('move', (1.0, 0.5)),
        ('turn', (900, 0)),
        ('+z', (0.2, 0.0)),
        ('alone', (1.0, 0.5)),
        ('cancel', (1.0, 0.5)),
    ):
        load()
        table = box('table', (5, 5, 0), (6, 6, 0.7))
        table.rotation_mode = 'QUATERNION'
        lamp = box('lamp', (5.6, 5.6, 0.7), (5.8, 5.8, 1.1))
        book = box('book', (5.65, 5.65, 1.1), (5.75, 5.75, 1.13))
        work.chosen = lambda table=table: table
        kind = 'move' if what in ('alone', 'cancel') else what
        d = Face(kind, None, None, (0.0, 0.0), carry=what != 'alone')
        before = [o.matrix_world.copy() for o in (table, lamp, book)]
        d.move(xy)
        if what == 'cancel':
            d.cancel()
        update()
        rel = [before[0].inverted() @ m for m in before[1:]]
        now = [table.matrix_world.inverted() @ o.matrix_world for o in (lamp, book)]
        out[what] = {
            'table': [round(v, 4) for v in table.matrix_world.translation - before[0].translation],
            'turned': round(
                math.degrees(before[0].to_quaternion().rotation_difference(table.matrix_world.to_quaternion()).angle), 2
            ),
            'lamp': [round(v, 4) for v in lamp.matrix_world.translation - before[1].translation],
            'apart': max((a.translation - b.translation).length for a, b in zip(rel, now)),
            'gap': S.bottom(lamp) - geometry.world_box(table)[1].z,
        }
    return out


@case
def scrub_after_edit():
    """The camera changed on frame 10 and the playhead moved to 40 before the change was saved, through the tool's own functions"""
    from model3d_studio import flow, work

    bpy.app.handlers.frame_change_pre[:] = [flow.HANDLERS['frame_change_pre']]
    out = {}
    for span in ('here', 'near', 'whole'):
        load()
        windowless(span)
        c = camera_shot({1: (0, -6, 1.7), 48: (2.35, -6, 1.7)})
        first = way(c)
        scene().frame_set(10)
        work.camera_before()
        c.location.z += 0.2
        update()
        scene().frame_set(40)
        work.camera_rest(True)
        playhead = scene().frame_current
        moved = {f: (m.translation - first[f].translation) for f, m in way(c).items()}
        out[span] = {
            'playhead': playhead,
            'here': [round(x, 4) for x in moved[10]],
            'at_playhead': moved[40].length,
        }
    bpy.app.handlers.frame_change_pre.clear()
    return out


class Held(P.Drag):
    def _under(self, xy):
        return self.point + Vector((xy[0] / 1000, 0, xy[1] / 1000))

    def _depth(self, xy):
        return Vector((0, (xy.y - self.xy.y) / 1000, 0))


@case
def fine_drag():
    """Shift pressed in the middle of a drag: the hand goes on from where it is. And depth on the elbow, the head and the chest"""
    _, rig = load()
    scene().frame_set(30)

    def spot(bone, end='head'):
        update()
        return (rig.matrix_world @ getattr(rig.pose.bones[bone], end)).copy()

    d = Held(rig, 'hand_ik.L', 'move', None, None, (0, 0))
    d.move((100, 0))
    before = spot('hand_ik.L')
    d.move((100, 0), True)
    jump = (spot('hand_ik.L') - before).length
    d.move((150, 0), True)
    on = (spot('hand_ik.L') - before).length
    d.cancel()
    deep = {}
    for bone in ('head', 'chest', 'forearm.L', 'shin.R'):
        end = 'tail' if bone in ('head', 'chest') else 'head'
        was = spot(bone, end)
        d = Held(rig, bone, 'depth', None, None, (0, 0))
        d.move((0, 60))
        deep[bone] = (spot(bone, end) - was).y
        d.cancel()
    return {'jump': jump, 'on': on, 'deep': deep}


for made in CASES:
    try:
        out = made()
    except Exception as exc:  # noqa: BLE001 - told as the case's result
        traceback.print_exc()
        out = {'error': f'{type(exc).__name__}: {exc}'}
    tell(made.__name__, **out)
