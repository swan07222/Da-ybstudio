"""Run inside Blender without a window by test_flow_in_blender.py: -- TOOL FOLDER. A shot opened, checked, changed and closed as the
buttons do it, with the timers turned by hand (Blender runs none without a window). One CASE line of JSON per case."""

import math
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback
from types import SimpleNamespace

import bpy
from mathutils import Vector

from blender_side import tell
import model3d_studio
from model3d_studio import files, flow, model, notes, quick, texts, work
from model3d_studio.scene import people as people_module, scene_tools as S
from model3d_studio.work import desk
from model3d_studio.bundle import Bundle

tool, folder = map(Path, sys.argv[sys.argv.index('--') + 1 :])
SHOT = 'pcase01_t001-1'
checks_run = []


def turn(seconds=90):
    """What the timers do, until nothing is on its way any more"""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        flow._go()
        flow._tick_once()
        if flow.going is None and not flow.working() and not flow._names_at:
            return
        time.sleep(0.01)
    raise TimeoutError(f'{flow.going} {model.now.progress} {model.now.trouble}')


def job():
    return next(s.job for s in model.now.shots if s.name == SHOT)


def key_all(rig):
    """A pose of this frame that is not in the file yet"""
    from model3d_studio.scene import pose_tools as P

    before = P.values(rig)
    rig.pose.bones['master'].location.x += 0.05
    bpy.context.view_layer.update()
    return work._changed(rig, before, 'Test')


def story():
    m = model.now
    real = quick.quick_check
    quick.quick_check = lambda *a, **k: (checks_run.append(1), real(*a, **k))[1]
    made = flow.bundle.jobs / SHOT
    (made / 'target').mkdir(parents=True)
    shutil.copyfile(tool / 'app/sample/start.blend', made / 'start.blend')
    shutil.copyfile(tool / 'app/sample/original.mp4', made / 'target/original.mp4')

    # the app asks for a shot; opening a file must not lose the way to it
    flow.want(SHOT)
    bpy.ops.wm.read_homefile(use_empty=True)
    tell('timer', kept=bpy.app.timers.is_registered(flow._go))
    turn()
    tell(
        'cold_open',
        shot=flow.job and flow.job.package,
        step=m.step,
        names=m.names(),
        guessed=sorted(m.guessed),
        quick=bool(m.quick),
        checks=len(checks_run),
        trouble=m.trouble,
    )

    # names nobody gave ("person 1") are asked about, also the next time
    flow.close_file()
    j = job()
    people = [p['object'] for p in j.state['people']]
    j.save_state(links={o: f'person {i}' for i, o in enumerate(people, 1)}, guessed=people)
    checks_run.clear()
    flow.refresh()
    goes = flow.goes_on(next(s for s in m.shots if s.name == SHOT))
    flow.want(SHOT)
    turn()
    tell('guessed', goes_on=goes, step=m.step, checks=len(checks_run))
    work.quick_check()  # Start was pressed: the names are an answer now
    turn()
    tell('confirmed', guessed=job().state['guessed'], step=m.step)

    # Recent: one quick check, and the problem open before
    m.card = len(m.cards) - 1
    from model3d_studio import ui

    ui.show_card()
    was = m.open_card and m.open_card.id
    flow.close_file()
    tell('closed', job=flow.job, step=m.step, people=len(m.people), objects=len(bpy.data.objects))
    checks_run.clear()
    desk.resume(SHOT)
    turn()
    tell('recent', checks=len(checks_run), step=m.step, card=m.open_card and m.open_card.id, was=was)

    # the card stays open over a check
    m.card = len(m.cards) - 1
    was = m.open_card.id
    work.quick_check()
    turn()
    tell('same_card', card=m.open_card.id, was=was)

    # a shot that is open already is shown, not checked again
    m.step = 1
    checks_run.clear()
    flow.want(SHOT)
    turn()
    tell('already_open', step=m.step, checks=len(checks_run))
    flow.want('pnot_there-1')
    turn()
    tell('not_there', said=m.trouble and m.trouble['text'][1], want=texts.TEXTS['shot_gone'][1])
    m.trouble = None

    # a protected pose is not changed, and nothing says that it was
    m.step = 3
    root, rig = work.who()
    here = work.frame()
    work.copy_pose()
    desk.local(protected=[here])
    work.paste_pose()
    refused = m.said
    work.drop_pose()
    tell('protected', paste=refused, drop=m.said)
    desk.local(protected=[])

    # the camera of the original file: nothing of that file stays
    before = {k: len(getattr(bpy.data, k)) for k in ('objects', 'cameras', 'actions', 'meshes', 'libraries')}
    work.camera_back('all')
    after = {k: len(getattr(bpy.data, k)) for k in before}
    tell('camera_back', said=m.said, before=before, after=after, outside=S.outside(flow.bundle))

    # a move of the camera belongs to the frame it was made on, wherever the playhead went since
    c = bpy.context.scene.camera
    work._to_work('camera', '')
    S._camera_keys(c, {1: c.matrix_world.copy(), 10: c.matrix_world.copy(), 20: c.matrix_world.copy()}, {})
    bpy.context.window_manager.m3ds_span = 'here'
    bpy.context.scene.frame_set(10)
    x = c.matrix_world.translation.x
    work.camera_before()
    c.location.x += 0.3
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(20)
    work.camera_rest(True)
    at = {}
    for f in (1, 10, 20):
        bpy.context.scene.frame_set(f)
        at[f] = round(c.matrix_world.translation.x - x, 4)
    tell('camera_frame', moved=at)

    # Save As in full Blender: going to another shot still writes the work file
    key_all(rig)
    flow.save()
    copy = folder / 'elsewhere.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(copy))
    time.sleep(0.05)
    stamp = flow.job.blend.stat().st_mtime_ns
    ok = flow.before_switch()
    tell('save_as', ok=ok, written=flow.job.blend.stat().st_mtime_ns > stamp, file=Path(bpy.data.filepath).name)

    # a later save that works takes the "could not be saved" box away
    from model3d_studio.packcheck import Stop

    m.unsaved = True
    flow.say(Stop('坏', 'bad'), 'save')
    flow.retry_save()
    tell('retry', trouble=m.trouble, unsaved=m.unsaved)

    # a person kept as they were stays so when an earlier save comes back
    state = flow.job.state['people']
    flow.job.save_state(people=[{**p, 'retained': True, 'kind': 'kept'} for p in state])
    for p in m.people:
        p.kind = 'kept'
    find = people_module.find
    people_module.find = lambda *a: [
        SimpleNamespace(name=p.name, kind='unknown', objects=p.objects, bones=p.bones, parts=p.parts) for p in find(*a)
    ]
    flow.reopen()
    people_module.find = find
    tell('reopen', people=flow.job.state['people'])

    # looking at the original and back: the same step, problem and frame
    flow.job.save_state(people=state)
    work.quick_check()
    turn()
    m.card = len(m.cards) - 1
    where = m.step, m.issues, m.card, len(m.cards)
    bpy.context.scene.frame_set(7)
    if (flow.job.work_dir / 'before-preparation.blend').is_file():
        desk.dispatch('original', '', bpy.context)
        looking = m.inspecting
        desk.dispatch('return', '', bpy.context)
        turn()
        tell(
            'original',
            looking=looking,
            before=where,
            after=(m.step, m.issues, m.card, len(m.cards)),
            frame=work.frame(),
        )

    # the lens shift
    c = bpy.context.scene.camera
    c.data.shift_x = 0.1
    p = work.no_shift(c)
    from model3d_studio.scene import fixes, guard

    c.data.keyframe_insert('shift_y', frame=1)
    c.data.shift_y = 0.2
    c.data.keyframe_insert('shift_y', frame=20)
    preview = fixes.Preview('camera_shift', [c, c.data], p)
    for _ in guard.run(preview):
        pass
    preview.finish(True)
    seen = []
    for f in (1, 10, 20):
        bpy.context.scene.frame_set(f)
        seen += [c.data.shift_x, c.data.shift_y]
    tell('shift', values=seen)
    tell('left', count=work.poses_to_compare(), frames=work.look_frames())

    # a comparison stopped half way: the frame and the strength of the video as before
    wm = bpy.context.window_manager
    m.step, wm.m3ds_video = 3, 10
    bpy.context.scene.frame_set(9)
    work.compare(False)
    turn()
    during = bool(m.compare), wm.m3ds_video
    work.compare_next()
    work.compare_stop()
    tell(
        'compare_stop',
        during=during,
        after=[bool(m.compare), wm.m3ds_video, work.frame()],
        left=work.poses_to_compare(),
    )

    # the walks over many frames
    wm.m3ds_room, wm.m3ds_door, wm.m3ds_window = (6, 6, 3), False, False
    work.make_room()
    room = m.said
    m.cards, m.quick = [], None
    work._to_work('people', 'clip')
    tell('walks', room=room, thing=m.thing, clip=m.clip, trouble=m.trouble)

    workflow()
    by_angles()

    # closing Blender while a thing hangs on the pointer: it is not saved with the shot
    o = bpy.data.objects.new('hanging', bpy.data.meshes.new('hanging'))
    bpy.context.scene.collection.objects.link(o)
    m.placing, m.footprint, m.unsaved = 'thing', o.name, True
    file = flow.job.blend
    flow.leave()
    shutil.copyfile(file, folder / 'left.blend')  # Blender does not read the open file as a library
    with bpy.data.libraries.load(str(folder / 'left.blend')) as (there, _):
        names = list(there.objects)
    tell('leave', hanging='hanging' in names, objects=len(names))


def by_angles():
    """A rig that turns by Euler angles, in a shot that an earlier version prepared: made ready when it is opened, and when an earlier save comes
    back"""
    flow.save()
    flow.close_file()
    file, other = job().blend, folder / 'angles.blend'
    flow._load(file)
    for rig in (o for o in bpy.data.objects if o.type == 'ARMATURE'):
        head = rig.pose.bones['head']
        head.rotation_mode = 'XYZ'
        for f, angle in ((1, 0.0), (12, 0.4)):
            head.rotation_euler = (angle, 0, 0)
            head.keyframe_insert('rotation_euler', frame=f)

    def seen():
        _, rig = work.who()
        bpy.context.scene.frame_set(12)
        head = rig.pose.bones['head']
        return [head.rotation_mode, round(math.degrees(head.matrix_basis.to_quaternion().angle), 1)]

    bpy.ops.wm.save_mainfile(filepath=str(file))
    shutil.copyfile(file, other)
    flow._load(None)
    flow.refresh()
    flow.want(SHOT)
    turn()
    opened = seen()
    shutil.copyfile(other, flow.job.blend)
    flow.reopen()
    tell('by_angles', opened=opened, back=seen(), unsaved=flow.unsaved())
    flow.save()


def sideways():
    """A phone's video, stored sideways with a mark: said on Prepare. In a shot that brings it, it stays as it is; of a file, an upright copy"""
    phone, made = folder / 'phone.mp4', flow.bundle.jobs / 'pcase01_t002-1'
    ffmpeg = [
        str(flow.bundle.ffmpeg),
        '-v',
        'error',
        '-display_rotation',
        '90',
        '-i',
        str(tool / 'app/sample/original.mp4'),
    ]
    subprocess.run([*ffmpeg, '-map', '0:v:0', '-c', 'copy', str(phone)], check=True)
    (made / 'target').mkdir(parents=True)
    shutil.copyfile(tool / 'app/sample/start.blend', made / 'start.blend')
    shutil.copyfile(phone, made / 'target/original.mp4')
    shutil.copyfile(tool / 'app/sample/start.blend', folder / 'from my phone.blend')
    taken = files.open_file(flow.bundle, folder / 'from my phone.blend', video=phone)
    said, shape = [], []
    for name in (made.name, taken['package']):
        flow.close_file()
        flow.refresh()
        flow.want(name)
        turn()
        render = bpy.context.scene.render
        said.append(model.now.lacks[:1])
        shape.append(render.resolution_x > render.resolution_y)
    tell(
        'sideways',
        said=said,
        wide=shape,
        of_the_video=[flow.facts['width'], flow.facts['height']],
        trouble=model.now.trouble,
    )


def workflow():
    """What the review of 2026-12-24 asked of the workflow"""
    from model3d_studio.scene import pose_tools as P
    from model3d_studio.ui import ui_ops, ui_work

    m, wm, s = model.now, bpy.context.window_manager, bpy.context.scene
    _, rig = work.who()

    def moved(before):
        now = P.values(rig)
        return sorted(
            k
            for k in ('hand_ik.L', 'hand_ik.R', 'foot_ik.L', 'foot_ik.R', 'head')
            if any(abs(x - y) > 1e-4 for key, v in now.items() if key[0] == k for x, y in zip(v, before[key]))
        )

    m.step, m.compare, m.page = 3, None, ''
    flow.save()
    s.frame_set(12)
    rig.pose.bones['foot_ik.L'].location.x += 0.2
    bpy.context.view_layer.update()
    work._changed(rig, P.values(rig), 'Test')
    # a part chosen in the precise tools long ago does not change what the everyday button does
    wm.studio_proportion = 'upper'
    before = P.values(rig)
    work.mirror_pose()
    everyday = moved(before)
    P.put(rig, before)
    work.mirror_pose('part')
    tell('mirror', everyday=everyday, part=moved(before))
    P.put(rig, before)
    # the pinned limb that says no is named, and can be let go there
    P.put(rig, before)
    pos = rig.matrix_world @ rig.pose.bones['hand_ik.L'].head
    m.pins[rig.name] = {'hand_ik.L': pos + Vector((9, 0, 0))}
    work.mirror_pose()
    said = m.said
    work.unpin('hand_ik.L')
    m.said = None
    work.mirror_pose()
    tell('pin', said=said, after=(m.said or [''])[0], pins=len(m.pins[rig.name]))
    # of many poses the final check asks about a few, the same ones each time
    many = list(range(s.frame_start, s.frame_end + 1))
    tell(
        'asked',
        few=work.asked_frames(many[:9]) == many[:9],
        many=work.asked_frames(many),
        again=work.asked_frames(many) == work.asked_frames(many),
        first=many[0],
        last=many[-1],
    )
    # leaving a comparison to change something, then going on with it
    flow.save()
    flow.job.save_state(looked={})
    work.compare(True)
    turn()
    todo = list(m.compare['frames'])
    work.compare_next()
    work.compare_fix('room')
    left = dict(m.compare_left), wm.m3ds_tab, m.step
    work.compare_go_on()
    turn()
    on = m.compare and list(m.compare['frames'])
    work.compare_stop()
    tell('go_on', todo=todo, left=left, on=on, over=m.compare_left)
    # one side by side: the picture is not over the camera view as well
    wm.m3ds_video = 60
    wm.m3ds_side = True
    beside = work.looking_now(), wm.m3ds_video
    work.looking('lines')
    lines = work.looking_now(), wm.m3ds_side
    work.looking('over')
    tell('views', beside=beside, lines=lines, over=[work.looking_now(), wm.m3ds_video])
    # a problem is left: no final check that cannot pass
    m.cards = [SimpleNamespace(level='fail', fix='', id='x', frames=[], who='', frame=1, title=['', ''], message='')]
    real, flow.changed = flow.changed, lambda: False
    key = ui_work.check_key(m)
    m.cards = []
    tell('check_key', left=key, none=ui_work.check_key(m))
    flow.changed = real
    m.step, m.reached = 3, 3
    tell('locked', why=ui_ops.step_tip(4), names=texts.t('step_wait_names'))
    # the reviewer's notes come while the shot is open; one that comes again was not met, so it is open again
    key = notes.note_key('Hand clips')
    desk.local(notes={key: {'status': notes.DONE, 'range': [1, 2]}})
    flow._new_notes()
    (flow.job.folder / 'review').mkdir()
    (flow.job.folder / 'review/notes.txt').write_text('Hand clips', 'utf-8')
    shot = next(x for x in m.shots if x.name == SHOT)
    first, m.said = shot.notes[0], None
    news = flow._new_notes(), flow._new_notes()
    shot = next(x for x in m.shots if x.name == SHOT)
    said = (m.said or [''])[0]
    tell('notes', first=first, then=shot.notes[0], news=news, said=said, mark=m.local['notes'][key])
    # an export is told of until the work is another one
    m.exported = 'x.blend'
    m.unsaved = True
    flow._idle()
    tell('exported', now=m.exported)
    # a name the tool made up is never checked as if it were said
    m.guessed, m.compare = {m.people[0].object}, None
    flow.check()
    turn()
    tell('made_up', step=m.step, said=(m.said or [''])[0], compare=bool(m.compare))
    m.guessed = set()
    sideways()


model3d_studio.register()
b = flow.bundle = Bundle(tool)
for name in ('settings', 'jobs', 'finished', 'temp', 'scratch'):
    setattr(b, name, folder / name)
    (folder / name).mkdir()
model.now.unfit = []
code = 0
try:
    story()
except Exception:
    traceback.print_exc()
    code = 3
sys.stdout.flush()
sys.exit(code)
