"""Run inside Blender without a window by test_room_by_hand.py: -- TOOL FOLDER. What a tasker does on Room: things of one mesh and things of
many parts are chosen, turned, moved, put down, copied and removed, and Undo takes each back. One CASE line of JSON per story."""

import math
from types import SimpleNamespace
from unittest.mock import MagicMock

import bpy
from mathutils import Matrix, Vector

from job_side import View, card, click, desk, drag, fix_by_hand, play, press, said, turn, undo
from model3d_studio import look, picture, texts, work
from model3d_studio.scene import contact_fixes as CF, geometry, pose_tools as P, scene_tools as S
from model3d_studio.picture import picture_gizmos
from model3d_studio.ui import editing_ui, ui_work, work_buttons


def cube(name, at, size=(1, 1, 1), parent=None, mesh_at=(0, 0, 0)):
    """A box. mesh_at: where its middle is, seen from its own zero point"""
    mesh = bpy.data.meshes.new(name)
    v = [[mesh_at[i] + size[i] * (k - 0.5) for i, k in enumerate(p)] for p in SPOTS]
    mesh.from_pydata(v, [], SIDES)
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    o.parent, o.location = parent, at
    bpy.context.view_layer.update()
    return o


SPOTS = [(x, y, z) for z in (0, 1) for y in (0, 1) for x in (0, 1)]
SIDES = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)]


def middle(*meshes):
    """The middle of the box in the room that holds these"""
    bpy.context.view_layer.update()
    spots = [o.matrix_world @ Vector(p) for o in meshes for p in o.bound_box]
    return [(min(p[i] for p in spots) + max(p[i] for p in spots)) / 2 for i in range(3)]


def off(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def turning(m):
    """A bench whose own zero point is 12 m away turns where it stands: by the buttons, by the circle, and with every way to keep a rotation"""
    fix_by_hand('room')
    out = {}
    for mode in ('XYZ', 'QUATERNION'):
        bench = cube('bench_' + mode, (0, 0, 0), (1.8, 0.4, 0.45), mesh_at=(1.1, 12.1, 0.225))
        bench.rotation_mode = mode
        work.choose_thing(bench)
        was = middle(bench)
        moved = []
        for _ in range(24):  # once around
            press('turn_thing', 15)
            moved.append(off(middle(bench), was))
        view = View()
        at = view.region.width / 2, view.region.height / 2
        drag = picture.ThingDrag('turn', view.region, view.region_data, at)
        drag.move((at[0] + 80, at[1]))
        drag.done()
        out[mode] = {
            'moved': max(moved),
            'dragged': off(middle(bench), was),
            'turned': math.degrees(bench.matrix_world.to_euler().z),
            'foot': S.bottom(bench),
            'said': said(),
        }
    # a corner sofa: its parts are not even about its middle. The mouse comes in many small steps, there and a little back
    sofa = bpy.data.objects.new('sofa', None)
    bpy.context.scene.collection.objects.link(sofa)
    sofa.location = 5, 5, 0
    cube('sofa_seat', (0, 0, 0.4), (2, 0.8, 0.8), sofa)
    cube('sofa_side', (-0.6, 1.1, 0.4), (0.8, 1.5, 0.8), sofa)
    work.choose_thing(sofa)

    def pivot():
        bpy.context.view_layer.update()
        lo, hi = S.box_of(sofa)
        return sofa.matrix_world @ ((lo + hi) / 2)

    was, view, far = pivot(), View(), []
    at = view.region.width / 2, view.region.height / 2
    drag = picture.ThingDrag('turn', view.region, view.region_data, at)
    for x in (*range(0, 241, 3), *range(240, 230, -1)):
        drag.move((at[0] + x, at[1]))
        far.append(off(pivot(), was))
    drag.done()
    out['parts'] = {'moved': max(far), 'turned': math.degrees(sofa.matrix_world.to_euler().z)}
    return out


def whose_thing(m):
    """The buttons of Room are for the thing chosen there, the button of a problem for the thing of that problem"""
    s, out = bpy.context.scene, {}
    look._watch = True
    fix_by_hand('room')
    feet = picture.person()[1].pose.bones['foot_ik.L'].matrix.translation
    for name, kind, size, at in (
        ('lamp', 'box', (0.3, 0.3, 0.3), (-1.5, 0.5, 1.6)),
        ('chair', 'chair', None, (-0.8, 1.2, 0.3)),
        ('crate', 'box', (0.6, 0.6, 0.5), (feet.x - 0.3, feet.y, 0)),
    ):
        S.make(kind, size, at).name = name
    bpy.context.view_layer.update()
    work.step('Things')

    def heights():
        return [round(bpy.data.objects[n].location.z, 3) for n in ('lamp', 'chair')]

    def tried(what, arg=''):
        """A button pressed -> (what the change is about, and whether the problem is checked after it), or the answer"""
        answer = press(what, arg)
        if not m.preview:
            return answer
        found = [', '.join(o.name for o in m.preview.owners), m.preview.card is not None]
        found.append(heights())
        press('preview_drop')
        return found

    def problem(c, listed=False):
        m.cards, m.card, m.by_hand, m.quick, m.step, m.issues = [c], 0, None, {'saved': ''}, 3, listed
        m.page, m.clip, m.asked = '', None, 0

    # one hangs in the air, another was chosen
    s.frame_set(20)
    air = card('object_floating', [], who=None, fix='object_down', thing='lamp')
    problem(air)
    work.choose_thing(bpy.data.objects['chair'])
    out['the chosen one'] = tried('thing_down')
    problem(air, listed=True)
    out['the problem'] = tried('fix', 'object_down')
    problem(air)
    work.choose_thing(bpy.data.objects['lamp'])
    out['the one of the problem, chosen'] = tried('thing_down')

    # the clipping page
    def measured(tab, thing):
        fix_by_hand(tab)
        work.choose_thing(thing and bpy.data.objects[thing])
        press('page', 'clip')
        return m.clip and [m.clip['thing'], m.clip['part']]

    inside = card('penetration', [20], fix='clip', thing='table_top', part='左小腿')
    problem(inside)
    out['clip'] = {
        'chosen on Room': measured('room', 'crate'),
        'moved aside': tried('clip_thing')[:2],
        'moved out': tried('clip_person', 'mover')[:2],
        'the one of the problem, chosen': measured('room', 'table_top'),
        'nothing chosen': measured('room', None),
        'on People': measured('people', 'crate'),
    }
    problem(inside, listed=True)
    work.choose_thing(bpy.data.objects['crate'])
    press('fix', 'clip')
    out['clip']['the problem'] = m.clip and [m.clip['thing'], m.clip['part']]

    # a person is moved while the problem is about somebody else
    problem(card('alignment_iou', [20], fix='place'))
    bpy.context.window_manager.m3ds_place = 'whole'

    def placed():
        work.place_at('person', Vector((-1.5, 0.3, 0)))
        turn()
        c = m.preview and m.preview.card
        press('preview_drop')
        return c is not None

    out['placed'] = [placed()]
    m.cards[0].who = '人物_B'
    out['placed'].append(placed())
    look._watch = False
    return out


def deleting(m):
    """The Delete key while a new chair hangs on the pointer is for that chair, not for the thing chosen before"""
    fix_by_hand('room')
    look._watch = True
    work.choose_thing(bpy.data.objects['table_top'])
    out = {}
    for key in ('DEL', 'X'):
        o = work_buttons._make('chair', (0, 0, -100), 0)
        m.placing, m.footprint = 'thing', o.name
        ended = []
        hung = SimpleNamespace(o=o, kind='chair', _end=lambda context, p: ended.append(p) or {'FINISHED'})
        event = SimpleNamespace(type=key, value='PRESS', shift=False)
        if work_buttons.M3DS_OT_place.modal(hung, bpy.context, event) == {'PASS_THROUGH'}:
            press('drop_thing')  # what the key does when nothing hangs on the pointer
        S.remove(o)
        m.placing = m.footprint = ''
        out[key] = [ended, 'table_top' in bpy.data.objects, m.thing]
    look._watch = False
    return out


def one_root(m):
    """A file whose people, camera and room all hang on one object, turned and small as other programs write it: that one is no thing, but
    every piece of the room can be worked on"""
    s, out = bpy.context.scene, {}
    look._watch = True
    root, home = bpy.data.objects.new('Scene_root', None), bpy.data.collections.new('Set')
    s.collection.objects.link(root)
    s.collection.children.link(home)
    home.objects.link(bpy.data.objects['table_top'])
    s.collection.objects.unlink(bpy.data.objects['table_top'])
    root.rotation_euler.x, root.scale = math.pi / 2, (0.01,) * 3
    bpy.context.view_layer.update()
    for o in [o for o in s.objects if o.parent is None and o != root]:
        place = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = place
    bpy.context.view_layer.update()
    work.step('One root')

    def names():
        return {o.name for o in bpy.context.scene.objects}

    def table():
        return bpy.data.objects['table_top']

    # an edit, then a click on the table and Remove
    s.frame_set(20)
    press('ready_pose', 'sit')
    posed, every = P.values(picture.person()[1]), names()
    bpy.context.window_manager.m3ds_tab = 'people'
    click(View(), (1.35, 0.9, 0.74))
    out['clicked'] = [
        m.thing,
        bpy.context.window_manager.m3ds_tab,
        sorted(o.name for o in bpy.context.selected_objects),
    ]
    out['removed'] = [press('drop_thing'), sorted(every - names())]
    undo()
    bpy.context.scene.frame_set(20)
    now = P.values(picture.person()[1])
    out['undone'] = [names() == every, max(abs(a - b) for k in posed for a, b in zip(posed[k], now[k])) < 1e-5]

    # the tools of Room on it: what each moves it by, in the room
    def moved(change):
        was, size = middle(table()), S.size_of(table())
        change()
        by = [round(a - b, 3) for a, b in zip(middle(table()), was)]
        same = off(S.size_of(table()), size) < 1e-4
        undo()
        return by, same

    def slid(axis, **more):
        view, at = View(), Vector(middle(table()))
        way = Vector([axis == x for x in 'xyz'])
        drag(view, 'arrow:' + axis, at, view.at(at + way) - view.at(at), **more)

    work.choose_thing(table())
    out['moved'] = {axis: moved(lambda: slid(axis)) for axis in 'xyz'}
    out['moved']['turned'] = moved(lambda: press('turn_thing', 15))
    was, size, foot = middle(table()), S.size_of(table()), S.bottom(table())
    drag(View(), 'thing:scale', was, (80, 0))
    out['scaled'] = [
        [round(b / a, 2) for a, b in zip(size, S.size_of(table()))],
        max(off(middle(table())[:2], was[:2]), abs(S.bottom(table()) - foot)) < 1e-4,
    ]
    undo()
    work.choose_thing(table())
    press('copy_thing')
    copy = work.chosen()
    out['copied'] = [round(b - a, 3) for a, b in zip(middle(table()), middle(copy))], copy.parent.name
    undo()

    # what may not be taken, and why
    every = names()
    work.choose_thing(bpy.data.objects['Scene_root'])
    out['the root'] = [work.chosen(), work.picked(), work.removable(), press('drop_thing')]
    work.choose_thing(None)
    out['nothing chosen'] = press('drop_thing')
    person = bpy.data.objects['人物_A']
    place = person.matrix_world.copy()
    person.parent = bpy.data.objects['floor']
    person.matrix_world = place
    bpy.context.view_layer.update()
    fix_by_hand('people')
    click(View(), (-1.5, -1, 0))
    out['a floor with a person on it'] = [m.thing, said(), bpy.context.window_manager.m3ds_tab]
    camera, place = bpy.context.scene.camera, bpy.context.scene.camera.matrix_world.copy()
    camera.parent = person
    camera.matrix_world = place
    bpy.context.view_layer.update()
    out['a person with the camera'] = [press('remove_person'), len(m.people)]
    out['all still there'] = names() == every
    look._watch = False
    return out


CHAIR = 'obj_08_auto_armchair_0'


def armchair(at):
    """A chair as generated shots have it: an object with nothing of its own, and on it boxes, some of one mesh, one on another object, one
    that is not shown"""
    s = bpy.context.scene
    home = bpy.data.collections.new('Set')
    s.collection.children.link(home)
    root, arms = (bpy.data.objects.new(CHAIR + end, None) for end in ('', '_arms'))
    root.location, root.rotation_euler.z = at, 0.5
    root.scale, arms.parent = (1.25,) * 3, root
    made = [
        cube(CHAIR + '_seat', (0, 0, 0.4), (0.6, 0.6, 0.1), root),
        cube(CHAIR + '_back', (0, 0.25, 0.7), (0.6, 0.1, 0.5), root),
        cube(CHAIR + '_arm', (0.25, 0, 0.55), (0.1, 0.4, 0.2), arms),
        cube(CHAIR + '_leg_0', (-0.25, -0.25, 0.175), (0.06, 0.06, 0.35), root),
        cube(CHAIR + '_cover', (0, 0, 0.5), (3, 3, 3), root),
    ]
    for i, at in enumerate(((0.25, -0.25), (-0.25, 0.25), (0.25, 0.25)), 1):
        leg = bpy.data.objects.new(f'{CHAIR}_leg_{i}', made[3].data)
        leg.parent, leg.location = root, (*at, 0.175)
        made.append(leg)
    made[1].modifiers.new('Mirror', 'MIRROR').mirror_object = root
    for o in (root, arms, *made):
        for c in o.users_collection:
            c.objects.unlink(o)
        home.objects.link(o)
    made[4].hide_set(True)
    bpy.context.view_layer.update()
    return root


def made_of_parts(m):
    """That chair is one thing: it has a name to read, and is turned, put down, moved aside, copied, replaced and removed as a whole, each with
    one step for Ctrl+Z"""
    out, wm = {}, bpy.context.window_manager
    look._watch = True
    bpy.context.scene.frame_set(20)
    root = armchair((-1.6, 1.2, 0.3))
    cup = cube('cup_1', (-1.6, 1.2, 0.3 + 0.45 * 1.25 + 0.075), (0.1, 0.1, 0.15))
    work.step('Chair')

    def chair():
        return bpy.data.objects[CHAIR]

    def shown(o):
        return [x for x in (o, *o.children_recursive) if x.type == 'MESH' and not x.hide_get()]

    def names():
        return {o.name for o in bpy.context.scene.objects}

    def places():
        """Where every object is that is no person"""
        bpy.context.view_layer.update()
        people = S.people_names()
        return {
            o.name: [round(v, 4) for row in o.matrix_world for v in row]
            for o in bpy.context.scene.objects
            if o.name not in people
        }

    def one_step(change):
        """What a change moved, and whether one Ctrl+Z takes all of it back"""
        was = places()
        change()
        now = places()
        undo()
        bpy.context.scene.frame_set(20)
        return sorted(k for k in was.keys() | now.keys() if was.get(k) != now.get(k)), places() == was

    # chosen with a click on its back
    fix_by_hand('people')
    click(View(), middle(bpy.data.objects[CHAIR + '_back']))
    out['clicked'] = [
        m.thing,
        wm.m3ds_tab,
        {o.name for o in bpy.context.selected_objects} >= {x.name for x in shown(root)},
    ]
    out['box'] = [round(v, 3) for v in S.size_of(root)], round(S.bottom(root), 3)
    out['stands on it'] = [o.name for o in work.editing.dependents(root)]

    # the words, and what can be held in the picture
    told = []
    ui_work.heading = lambda layout, text, icon=0: told.append(text)
    ui_work.tell_or = lambda layout, context, key: told.append(key)

    def panel(o):
        work.choose_thing(o)
        told.clear()
        ui_work.tab_room(MagicMock(), View(), m, wm)
        held = [SimpleNamespace(bone='thing:' + k, hide=None) for k in ('move', 'turn', 'scale', '+x', '-y', '+z')]
        if work.chosen():
            picture.M3DS_GGT_thing.draw_prepare(SimpleNamespace(handles=held), View())
        return [*told, sum(g.hide is False for g in held)]

    out['panel'] = {'chair': panel(root), 'cup': panel(cup)}
    cup.keyframe_insert('location', frame=1)
    out['panel']['a cup that moves'] = panel(cup)
    cup.animation_data_clear()
    texts.choose('zh')
    files = (
        CHAIR,
        'cup_1',
        'table_leg_0_82_0_62',
        'floor',
        'obj_3',
        'obj_05_auto_poster_0',
        'obj_7_auto_chest_of_drawers_1',
    )
    out['names'] = [work.thing_name(n) for n in files]
    texts.choose('en')

    # turned, and carried with the big circle
    work.choose_thing(root)
    was, over = middle(*shown(chair())), Vector(middle(chair()))

    def turned():
        press('turn_thing', 15)
        out['turned'] = [
            off(middle(*shown(chair())), was) < 0.05,
            round(math.degrees(chair().rotation_euler.z - 0.5), 1),
        ]

    def carried():
        view, foot = View(), Vector((was[0], was[1], S.bottom(chair())))
        drag(view, 'thing:move', foot, view.at(foot + Vector((0.5, -0.5, 0))) - view.at(foot))

    out['turned step'] = one_step(turned)
    out['carried step'] = one_step(carried)

    def scaled():
        drag(View(), 'thing:scale', over, (80, 0))
        seat = bpy.data.objects[CHAIR + '_seat']
        out['scaled'] = [round(S.size_of(chair())[0] / 0.75, 2), round(S.bottom(chair()), 3)]
        out['scaled'].append(round(S.bottom(bpy.data.objects['cup_1']) - geometry.world_box(seat)[1].z, 3))

    out['scaled step'] = one_step(scaled)

    # put down, also when the problem names one of its parts
    def down():
        press('thing_down')
        out['down'] = [m.preview.facts['label'], round(m.preview.facts['cm'], 1), m.preview.card is not None]
        press('preview_keep')
        out['down'].append(round(S.bottom(chair()), 3))

    work.choose_thing(chair())
    out['down step'] = one_step(down)
    m.cards, m.card = [card('object_floating', [], who=None, fix='object_down', thing=CHAIR + '_back')], 0
    m.issues, m.page = True, ''
    press('fix', 'object_down')
    out['down for the problem'] = m.preview and [[o.name for o in m.preview.owners], m.preview.card is not None]
    press('preview_drop')
    m.cards = []

    # a copy
    fix_by_hand('room')
    work.choose_thing(chair())
    every = names()

    def copied():
        press('copy_thing')
        new = work.chosen()
        parts = {x.name.replace(new.name[:-4], '', 1): x for x in new.children_recursive}
        legs, old = [x for x in new.children_recursive if '_leg_' in x.name], bpy.data.objects[CHAIR + '_leg_0'].data
        back = next(x for x in new.children_recursive if '_back' in x.name)
        out['copy'] = {
            'parts': len(parts),
            'shown': len(shown(new)),
            'one mesh for the legs': len({x.data for x in legs}) == 1 and legs[0].data != old,
            'asks its own': back.modifiers[0].mirror_object == new,
            'where': sorted({c.name for x in (new, *new.children_recursive) for c in x.users_collection}),
            'away': round((Vector(middle(*shown(new))) - Vector(was)).length, 2),
        }

    out['copied step'] = one_step(copied)
    out['copied step'][0][:] = [len(out['copied step'][0])]

    # out of the way of a leg
    feet = picture.person()[1].pose.bones['foot_ik.L'].matrix.translation
    chair().location = feet.x, feet.y + 0.1, 0
    bpy.data.objects['cup_1'].location = feet.x, feet.y + 0.1, 0.45 * 1.25 + 0.075
    bpy.context.view_layer.update()
    work.step('Chair at the person')
    work.choose_thing(chair())
    press('page', 'clip')
    body = P.body_meshes(picture.person()[0])

    def aside():
        out['clip'] = [m.clip['thing'], len(m.clip['colliders']), bool(m.clip['frames']), m.clip['still']]
        press('clip_thing')
        out['aside'] = [m.preview.facts['label'], [o.name for o in m.preview.owners]] if m.preview else said()
        press('preview_keep')
        out['left inside'] = len(CF.measure(body, shown(chair())))

    out['aside step'] = one_step(aside)

    # another model for it, and away with it
    fix_by_hand('room')
    work.choose_thing(chair())
    size = S.size_of(chair())

    def replaced():
        desk('replace', 'library/armchair')
        out['replaced'] = off(S.size_of(work.chosen())[:2], size[:2]) < 0.01, off(middle(work.chosen())[:2], was[:2])

    was = middle(*shown(chair()))
    out['replaced step'] = one_step(replaced)
    work.choose_thing(chair())
    out['removed step'] = one_step(lambda: press('drop_thing'))
    out['all still there'] = names() == every
    look._watch = False
    return out


def crowded(m):
    """A floor with many things on it is taken with the mouse, and the drawer that names them is drawn again and again: each thing is
    measured once, until something changes"""
    fix_by_hand('room')
    floor, boxes = bpy.data.objects['floor'], []
    for i in range(40):
        boxes.append(cube(f'box_{i}', (-2.6 + 0.3 * (i % 8), -2.4 + 0.3 * (i // 8), 0.1), (0.2, 0.2, 0.2)))
    on_top = cube('cup', (*boxes[3].location.xy, 0.25), (0.08, 0.08, 0.1))
    work.choose_thing(floor)
    calls, bottom, dependents = [], S.bottom, editing_ui.dependents
    S.bottom = lambda *of, **more: calls.append(of[0].name) or bottom(*of, **more)
    try:
        held = picture.ThingDrag('move', View().region, View().region_data, (500, 300))
    finally:
        S.bottom = bottom
    out = {
        'carried': {*boxes, on_top} <= {o for o, _ in held.carried},
        'measured more than once': len(calls) - len(set(calls)),
    }
    asked, told = [], []
    editing_ui.dependents = lambda *of: asked.append(of[0].name) or dependents(*of)
    editing_ui.words = lambda layout, zh, en: told.append(en)
    work.choose_thing(boxes[3])
    bpy.context.view_layer.update()
    for _ in range(3):
        editing_ui.surface(MagicMock())
    out['drawn three times'] = [len(asked), told[-1]]
    on_top.location.x += 1
    bpy.context.view_layer.update()
    editing_ui.surface(MagicMock())
    out['and after a change'] = [len(asked), told[-1]]
    editing_ui.dependents = dependents
    return out


def near(m):
    """A near shot: the foot of the cupboard is below the picture. Its circles wait at the edge, and carry it as if they were at its foot"""
    fix_by_hand('room')
    px, look.px = look.px, lambda n: n  # without a window Blender has no size for its circles
    cupboard = cube('cupboard_9', (0, 3, 0), (0.8, 0.5, 1.8), mesh_at=(0, 0, 0.9))
    work.choose_thing(cupboard)
    eye = Matrix.Translation((0, 0, 1.4)) @ Matrix.Rotation(math.pi / 2, 4, 'X')
    view = View(eye)
    where = lambda v: picture_gizmos.thing_places(v.region, v.region_data, cupboard)  # noqa: E731
    places, foot = where(view), Vector((0, 3, 0))
    at, way = places['move']
    held = [SimpleNamespace(bone='thing:' + k, hide=None) for k in ('move', 'turn', 'scale')]
    picture.M3DS_GGT_thing.draw_prepare(SimpleNamespace(handles=held), view)
    out = {
        'the foot': round(view.at(foot).y),
        'its circles': {k: [round(v) for v in places[k][0]] for k in ('move', 'turn', 'scale')},
        'a line to the foot': [bool(g.origin and (g.origin - view.at(foot)).length < 0.01) for g in held],
    }

    def carried(by, *start, **more):
        drag(view, 'thing:move', *start, by, **more)
        moved = [round(v, 3) for v in cupboard.location - foot]
        cupboard.location = foot
        bpy.context.view_layer.update()
        return moved

    out['carried'] = [[carried(by, at, off=way), carried(by, foot)] for by in ((100, 0), (0, 40))]
    crate = cube(
        'crate_4', (0, 1.6, 0), (0.6, 0.6, 0.5), mesh_at=(0, 0, 0.25)
    )  # between the camera and the foot, out of the picture
    out['over a crate nobody sees'] = carried((100, 0), at, off=way)
    crate.location.y = -5
    aside = View(Matrix.Rotation(math.radians(60), 4, 'Z') @ eye)
    away = where(aside)['move'][0]
    out['out of sight'] = 0 < away.x < aside.region.width and 0 < away.y < aside.region.height
    down = View(Matrix.Translation((0, 0, 1.4)) @ Matrix.Rotation(math.radians(65), 4, 'X'))
    cupboard.location.x = 460 / (
        down.at(Vector((1, 3, 0))).x - 500
    )  # its foot is in the picture again, 40 pixels from the right edge
    bpy.context.view_layer.update()
    spots = where(down)
    out['near the right edge'] = [round(spots['move'][0].x), round(spots['turn'][0].x), round(spots['move'][1].length)]
    look.px = px
    return out


play(turning, whose_thing, deleting, one_root, made_of_parts, crowded, near)
