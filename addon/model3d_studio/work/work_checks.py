"""work.py's checks: the quick check, looking at every pose before the final check, earlier saves, and what cannot be packed."""

from __future__ import annotations

import contextlib
import functools
import hashlib
import threading

import bpy
import numpy as np

from .. import cards, checks, flow, look, model, quick, versions
from ..scene import guard, pose_tools as P, scene_tools as S
from ..packcheck import Stop
from .. import work
from .record import keep_typed, local, outcome


# ---------- Quick check ----------


def _same_or_next(was, at, now):
    """Where to stand among the cards now: on the problem open before, or, when that is gone, on the one that came after it"""
    for c in [*was[at:], *reversed(was[:at])]:
        same = cards.same_problem(c, now)
        if same:
            return next(i for i, x in enumerate(now) if x is same)
    return 0


def _fix_again(kind, card):
    """Timer, once the check has ended: the fix that was pressed on the changed work, when its problem is still there"""
    if flow.working():
        return 0.05
    m = model.now
    if m.showing_cards and m.open_card and cards.same_problem(card, [m.open_card]):
        work.fix(kind)
    return None


def _after_fix(card, was):
    """The problem a fix was made for: is it still there, and what is new since. was: the cards before"""
    m = model.now
    same = cards.same_problem(card, m.cards)
    added = cards.new_findings(was, m.cards)
    m.quick.update(card=card, left=same, before=len(was), after=len(m.cards), added=added)
    outcome('persists' if same else 'cleared', len(added))
    if same:
        m.card = m.cards.index(same)


def _show_open_card():
    """The whole picture on the worst frame of the open problem, with rings where it is: who it is about is seen first. Show me goes
    closer"""
    from .. import ui

    m = model.now
    m.progress = None
    if m.zoomed:
        ui.through_camera(True)
    ui.show_card()
    if m.open_card and m.open_card.frame is not None and not m.practice and not m.stale:
        bpy.ops.m3ds.show(near=False)


def quick_check(card=None, then_fix=''):
    """card: the problem a fix was just made for, so that before and after can be told. then_fix: the fix to go on with, when the open
    problem is still there"""
    m = model.now
    if not flow.can_change() or not flow.job:
        return
    m.said = None
    flow.confirm_names()
    if not flow.save():  # the check reads the work file: what is on the screen is saved first, or there is no check
        return
    j, report = flow.job, m.full or m.report
    was, at, asked = m.cards, m.card, m.open_card
    stamp, saved = j.stamp(), m.saved
    if card and m.restore_fix:
        m.restore_fix = m.restore_fix[0], stamp
    size = [flow.facts.get('width'), flow.facts.get('height')]

    def then(raw):
        m.full = report if not (report or {}).get('quick') else m.full
        # saved: the time of the save it looked at
        m.report, m.quick = raw, {'before': None, 'after': None, 'saved': saved}
        m.cards = cards.cards(raw, m.names(), called=work.thing_names)
        m.card, m.step, m.reached, m.open, m.page, m.shown = _same_or_next(was, at, m.cards), 3, 4, '', '', False
        m.quick_stamp, m.issues = stamp, True
        focus = m.resume_at
        if focus:
            m.card = next(
                (i for i, c in enumerate(m.cards) if list(cards.identity(c)) == focus.get('identity')), m.card
            )
            m.resume_at = None
        flow._update_stale()
        if card:
            _after_fix(card, was)
        _show_open_card()
        if then_fix and asked:
            if m.open_card and cards.same_problem(asked, [m.open_card]):
                bpy.app.timers.register(functools.partial(_fix_again, then_fix, asked), first_interval=0.05)
            else:
                work.tell('problem_gone')

    def failed(stop):
        if card:
            work.tell('fix_kept')
        flow.say(stop)

    flow.begin(
        'quick',
        lambda tell_, cancelled: quick.quick_check(flow.bundle, j, report, size, tell_, cancelled),
        then,
        failed,
    )


def full_result():
    """Back from the quick check to the last full one"""
    from .. import ui

    model.now.step = 4
    flow.last_result()
    ui.show_card()


# ---------- Looking at every pose before the full check ----------


DENSE_STEP = 12  # frames: how far apart a densely keyed camera is looked at


def thinned(frames, gap=DENSE_STEP):
    """Keys on (nearly) every frame, as a followed camera has them: the ends of each run and one every gap frames between"""
    frames, out = sorted(frames), []
    for i, f in enumerate(frames):
        inside = 0 < i < len(frames) - 1 and f - frames[i - 1] <= 2 and frames[i + 1] - f <= 2
        if not inside or f - out[-1] >= gap:
            out.append(f)
    return out


def poses_to_compare():
    """How many poses were never compared with the video: Final check asks about these, and about those changed since"""
    if not flow.job:
        return 0
    seen = flow.job.state.get('looked') or {}
    return sum(str(f) not in seen for f in asked_frames(look_frames()))


def poses_compared():
    """How many poses were compared with the video, once none is left that Final check would ask about; until then 0"""
    seen = (flow.job.state.get('looked') or {}) if flow.job else {}
    asked = asked_frames(look_frames()) if seen else []
    return len(asked) if all(str(f) in seen for f in asked) else 0


ASKED = 12  # poses the final check asks about: more are not looked at with care


def asked_frames(frames):
    """The poses the final check asks about: all of a few. Of many: both ends, each cut, and the poses nearest to even steps between them.
    By their place in the shot alone, so that the same shot always asks the same"""
    if len(frames) <= ASKED:
        return list(frames)
    first, last = frames[0], frames[-1]
    chosen = {first, last, *guard.cuts()}.intersection(frames)
    for k in range(1, ASKED - 1):
        if len(chosen) >= ASKED:
            break
        want = first + (last - first) * k / (ASKED - 1)
        chosen.add(min((f for f in frames if f not in chosen), key=lambda f: (abs(f - want), f)))
    return sorted(chosen)


def look_frames():
    """Every distinct key pose and both boundaries, including adjacent keys; of a camera with a key on every frame only some"""
    from ..scene.people import rig_of

    s = bpy.context.scene
    found = {s.frame_start, s.frame_end}
    for p in model.now.people:
        root = bpy.data.objects.get(p.object)
        rig = rig_of(root)
        if root:
            found.update(P.pose_frames(root))
            found.update(P.pose_frames(rig))
            if not rig or p.kind == 'kept':
                for child in root.children_recursive:
                    found.update(P.pose_frames(child))
    c = s.camera
    for camera in [c] + [marker.camera for marker in s.timeline_markers if marker.camera]:
        if camera:
            found.update(thinned(S.camera_frames(camera)))
    found.update(guard.cuts())
    return sorted(f for f in found if s.frame_start <= f <= s.frame_end)


# Mesh changes that only move points: the evaluated mesh keeps the original's corners, so they need not be read on every frame
DEFORM_ONLY = {
    'ARMATURE',
    'LATTICE',
    'CURVE',
    'HOOK',
    'SIMPLE_DEFORM',
    'CAST',
    'SMOOTH',
    'LAPLACIANSMOOTH',
    'CORRECTIVE_SMOOTH',
    'DISPLACE',
    'WARP',
    'WAVE',
    'MESH_DEFORM',
    'SURFACE_DEFORM',
    'SHRINKWRAP',
}


def _still(o):
    """Nothing can bend this mesh from frame to frame: no modifier, no shape keys, no parent that deforms it. Only its place moves,
    and that is in its matrix"""
    return (
        not o.modifiers
        and o.data.shape_keys is None
        and o.data.animation_data is None
        and o.parent_type not in ('ARMATURE', 'LATTICE', 'CURVE')
    )


def _camera_sign(o):
    d = o.data
    lens = d.type, d.lens, d.shift_x, d.shift_y, d.ortho_scale, d.sensor_width, d.sensor_height
    return str((o == bpy.context.scene.camera, *lens)).encode()


def _mesh_sign(o, meshes):
    """(where its points are, which corners make its faces), as bytes; see _sight for meshes"""
    still, deform = _still(o), all(x.type in DEFORM_ONLY for x in o.modifiers)
    points = meshes.get(('co', o.name)) if still else None
    corners = meshes.get(('loops', o.name)) if deform else None
    if points is None or corners is None:
        mesh = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    if points is None:
        coords = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get('co', coords)
        points = coords.round(5).tobytes()
        if still:
            meshes['co', o.name] = points
    if corners is None:
        indices = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get('vertex_index', indices)
        corners = indices.tobytes()
        if deform:
            meshes['loops', o.name] = corners
    return points, corners


def _sight(meshes=None):
    """What is to be seen on this frame, as a short sign; it is kept with the shot, so the same scene must give the same one in every
    version. meshes: {(what, object name): bytes} shared by the frames of one look; a mesh nothing can bend is read once there, and the
    corners of one only bent by deforming modifiers too"""
    h = hashlib.sha1()
    meshes = {} if meshes is None else meshes
    if flow.job:
        h.update(str(flow.facts.get('stamp')).encode())
        h.update(model.now.video_identity.encode())
    for o in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if o.type not in ('MESH', 'CAMERA', 'ARMATURE') or o.hide_render:
            continue
        h.update(o.name.encode())
        h.update((np.array(o.matrix_world).round(3) + 0.0).tobytes())
        if o.type == 'CAMERA':
            h.update(_camera_sign(o))
        elif o.type == 'MESH':
            for part in _mesh_sign(o, meshes):
                h.update(part)
        else:
            for b in o.pose.bones:
                h.update((np.array(b.matrix).round(3) + 0.0).tobytes())
    return h.hexdigest()[:16]


_warming = None  # (job folder, thread) reading the open shot's video digest


def video_identity():
    """The open shot's video, as a digest read once per file (jobs.Job.video_digest). When warm() is still reading it, wait for that
    rather than read the file a second time"""
    if not flow.job:
        return ''
    if _warming and _warming[0] == flow.job.folder:
        _warming[1].join(30)  # not for ever: a stuck read of the video must not hang the window; then it is read here
    return flow.job.video_digest()


def warm(job):
    """Read the video's digest in a thread when a shot opens, so that Check does not wait for it. Never touches Blender's data"""
    global _warming

    def run():
        with contextlib.suppress(Exception):
            job.video_digest()

    _warming = job.folder, threading.Thread(target=run, daemon=True)
    _warming[1].start()


def compare(check, every=False, go_on=False):
    """Show the poses over the video one by one. check: go on to the full check when all were seen; poses already seen are not asked again.
    every: all poses, not only those the final check asks about. go_on: after a change, with what is left of a comparison
    A task: the video's digest is read beside the window, the poses are looked at a few at a time, with progress and Cancel"""

    if flow.job and flow.job.video is None:
        return flow.say(Stop(*checks.NO_VIDEO))

    def ready(identity):
        model.now.video_identity = identity
        return _compare(check, every, go_on)

    flow.begin('look', lambda tell, cancelled: video_identity(), ready)


def _compare(check, every=False, go_on=False):
    m, s = model.now, bpy.context.scene
    here, seen = work.frame(), (flow.job.state.get('looked') or {}) if flow.job else {}
    todo, signs, meshes = [], {}, {}
    frames, done = look_frames(), False
    asked = set(frames if every else asked_frames(frames))
    try:
        for i, f in enumerate(frames, 1):
            s.frame_set(f)
            signs[f] = _sight(meshes)
            was = seen.get(str(f))
            if f not in asked and was is None:  # one answered before and changed since is asked again, wherever it is
                continue
            if was != signs[f] or f in asked and not (check or go_on):
                todo.append(f)
            flow.tell_progress(i, len(frames), 'look')
            yield
        done = True
    finally:
        if not done:  # cancelled: back on the frame the tasker was on
            s.frame_set(here)
    m.compare_left = None
    if not todo:
        _notes_done()
        s.frame_set(here)
        if not check:
            return work.tell('all_seen')
        bpy.app.timers.register(_full_check_later, first_interval=0.05)  # once this task has ended: one task at a time
        return
    m.compare = {'frames': todo, 'signs': signs, 'i': 0, 'check': check, 'every': every, 'here': here}
    m.page, m.said = '', None
    s.frame_set(todo[0])
    work._through()
    wm = bpy.context.window_manager
    m.compare['beside'], m.compare['video'] = wm.m3ds_side, wm.m3ds_video
    if wm.m3ds_video < 30 and not wm.m3ds_side:
        wm.m3ds_video = 50


def _full_check_later():
    flow.full_check()
    return None


def _leave_compare():
    """The view as it was before the comparison"""
    m = model.now
    c, m.compare = m.compare, None
    if c:
        looking('beside' if c['beside'] else 'over')
        bpy.context.window_manager.m3ds_video = c['video']


def compare_stop():
    """Back to where the tasker was; the poses confirmed so far stay confirmed"""
    c = model.now.compare
    if c:
        _leave_compare()
        work.goto(c['here'])


def _notes_done(frame=None):
    """What was noted while comparing is done once the pose of its frame matches; None: every pose does"""
    notes = model.now.local.get('bookmarks', [])
    done = [
        {**n, 'done': True} if n.get('kind') in ('adjust', 'uncertain') and frame in (None, n['frame']) else n
        for n in notes
    ]
    if flow.job and done != notes:
        local(bookmarks=done)


def compare_next(confirmed=True):
    """This pose matches"""
    m, s = model.now, bpy.context.scene
    c = m.compare
    if not c or c['i'] >= len(c['frames']):
        return
    f = c['frames'][c['i']]
    if flow.job:
        seen = {k: v for k, v in (flow.job.state.get('looked') or {}).items() if k.isdigit() and int(k) in c['signs']}
        if confirmed:
            seen[str(f)] = c['signs'][f]
        else:
            seen.pop(str(f), None)
        flow.job.save_state(looked=seen)
        if all(seen.get(str(x)) == c['signs'][x] for x in c['frames']):
            _notes_done()
        elif confirmed:
            _notes_done(f)
    c['i'] += 1
    if c['i'] < len(c['frames']):
        s.frame_set(c['frames'][c['i']])
        return
    _leave_compare()
    if c['check']:
        flow.full_check()
    else:
        work.tell('all_seen')


def compare_back():
    m = model.now
    if m.compare and m.compare['i']:
        m.compare['i'] -= 1
        bpy.context.scene.frame_set(m.compare['frames'][m.compare['i']])


def compare_fix(tab='people'):
    """This one does not match: to the tools for what is wrong (people, room or camera), on this frame. The rest is kept to go on with"""
    m = model.now
    if not m.compare or tab not in ('people', 'room', 'camera'):
        return
    keep_typed(bpy.context.window_manager, 'adjust')
    c = m.compare
    _leave_compare()
    m.compare_left = {'at': c['i'] + 1, 'of': len(c['frames']), 'check': c['check'], 'every': c['every']}
    work._to_work(tab, '')


def compare_go_on():
    """Back to the comparison left to change a pose: from the first pose without an answer, or changed since"""
    left = model.now.compare_left
    if left and flow.can_change():
        compare(left['check'], left['every'], go_on=True)


def looking_now():
    """over, beside or lines. Beside is Side by side of the top bar: there is one such view"""
    return 'beside' if bpy.context.window_manager.m3ds_side else model.now.looking


def looking(how):
    """over: the video over the model; beside: next to it, as Side by side of the top bar; lines: only the lines of the model on the video"""
    m, wm = model.now, bpy.context.window_manager
    m.looking = 'lines' if how == 'lines' else 'over'
    if wm.m3ds_side != (how == 'beside'):
        wm.m3ds_side = how == 'beside'
    area = look.areas().get('view')
    camera = bpy.context.scene.camera
    if not area or not camera:
        return
    space = area.spaces.active
    space.shading.type = 'WIREFRAME' if how == 'lines' else 'SOLID'
    space.shading.show_xray_wireframe = False
    space.shading.xray_alpha_wireframe = 1
    _bright_lines(how == 'lines')
    for b in (b for c in flow.video_cameras() for b in c.background_images):
        b.offset = (0, 0)
        b.alpha = 1 if how == 'lines' else bpy.context.window_manager.m3ds_video / 100
        b.display_depth = 'BACK' if how == 'lines' else 'FRONT'
    from .. import ui

    ui.through_camera(True)


_wire = None


def _bright_lines(on):
    """Lines of the model that stand out on any video; Blender's own colour again afterwards (look.restore_look also puts it back when
    Studio closes in the lines view). The theme is not saved"""
    global _wire
    theme = bpy.context.preferences.themes[0].view_3d
    if on and _wire is None:
        _wire = tuple(theme.wire)
        look.change(theme, 'wire', (0.2, 0.95, 1))
    elif not on and _wire is not None:
        theme.wire, _wire = _wire, None


# ---------- Earlier versions ----------


def go_back(name):
    """name: the file name of the version, as the button showed it (the list may have changed since it was drawn)"""
    m = model.now
    found = versions.all_of(flow.job) if flow.job else []
    version = next((v for v in found if v.name == name), None)
    if version is None or flow.working():
        return work.tell('version_gone') if version is None else None
    # bring_back stages the chosen version before rotating the history.
    if not flow.save(snapshot=False):
        return
    try:
        versions.bring_back(flow.job, version)
    except OSError as exc:
        return flow.say(
            Stop(
                '没有回到更早的保存。你的工作没有变。',
                'Studio did not go back to the earlier save. Your work is unchanged.',
                str(exc),
            )
        )
    if not flow.reopen():
        return
    m.page = ''
    work.tell('went_back', time=versions.when(version).strftime('%m-%d %H:%M'))


# ---------- From the Advanced view ----------


def look_outside():
    """Say what came in that the packer cannot rebuild. True when there is nothing"""
    if not flow.job:
        return True
    bad = S.outside(flow.bundle)
    if bad:
        flow.say(
            Stop(
                '场景里有不能打包的内容。请打开“帮助 > 关于 > 完整 Blender”，把它们删掉或换成普通模型。',
                'The scene holds things that cannot be packed. Open Help > About > Full Blender and remove them, or use plain models instead.',
                '\n'.join(bad[:12]),
            )
        )
    return not bad
