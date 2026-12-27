"""work.py's camera: moves by hand kept as keys, the camera of the original file, and matching it to lines in the video."""

from __future__ import annotations

import time

import bpy
from mathutils import Vector

from .. import flow, look, model
from ..scene import pose_tools as P, scene_tools as S
from ..scene.fcurves import has_keys
from .. import work


# ---------- Camera ----------

_camera = None  # (matrix, lens, frame) before a change by hand
_camera_after = (
    None  # (matrix, lens) the change led to, kept when the playhead leaves that frame before it became a step
)
_camera_at = 0.0


def _forget_camera():
    global _camera, _camera_after, _camera_at
    _camera, _camera_after, _camera_at = None, None, 0.0


def camera_before():
    """Called before a change by hand"""
    global _camera, _camera_at

    if _camera_after is not None:
        _keep_camera()  # the change on the frame before; no Undo step from here: a slider may be setting its value
    c = bpy.context.scene.camera
    if c and _camera is None:
        _camera = (c.matrix_world.copy(), c.data.lens, work.frame())
    _camera_at = time.monotonic()


def camera_hold():
    """Before the frame changes: the camera still stands where the hand put it, and a moment later its keys take it back"""
    global _camera_after

    c = bpy.context.scene.camera
    if c and _camera is not None and _camera_after is None:
        _camera_after = (c.matrix_world.copy(), c.data.lens)


def _keep_camera():
    """The change by hand into the camera's keys, on the frame it was made on. True when there was one"""
    global _camera, _camera_after

    (before, lens, at), after = _camera, _camera_after
    _camera = _camera_after = None  # first: this goes through the frames
    c = bpy.context.scene.camera
    if c is None:
        return False
    place, zoom = after or (c.matrix_world.copy(), c.data.lens)
    if (
        (place.translation - before.translation).length <= 1e-5
        and place.to_quaternion().rotation_difference(before.to_quaternion()).angle <= 1e-5
        and zoom == lens
    ):
        return False
    S.move_camera(c, before, lens, at, bpy.context.window_manager.m3ds_span, now=place, lens=zoom, each=True)
    return True


def camera_rest(force=False):
    """A moment after the last change by hand: save it as one step"""
    if _camera is None or not force and time.monotonic() - _camera_at < 0.6:
        return
    if _keep_camera():
        work.step('Move camera')


def _kinds():
    """The names of Blender's lists of data"""
    return [p.identifier for p in bpy.data.bl_rna.properties if p.type == 'COLLECTION']


def _take_away(had):
    """Everything a load brought is removed again, its library too: a file that still names one cannot be packed"""
    new = [x for kind, there in had.items() for x in getattr(bpy.data, kind) if x not in there]
    libraries = [x for x in new if isinstance(x, bpy.types.Library)]
    bpy.data.batch_remove([x for x in new if not isinstance(x, bpy.types.Library)])
    bpy.data.batch_remove(libraries)


def original_camera(frames):
    """Generator → {frame: (world matrix, focal length)} of the camera in the shot as it came (before-preparation.blend, else the
    starter file), and its lens settings; None when there is none. Read beside the scene: the copy is taken away again"""
    c, j = bpy.context.scene.camera, flow.job
    if c is None or j is None:
        return None
    source = j.work_dir / 'before-preparation.blend'
    source = source if source.is_file() else j.start
    if not source or not source.is_file():
        return None
    had = {k: set(getattr(bpy.data, k)) for k in _kinds()}
    scene, was = bpy.context.scene, bpy.context.scene.frame_current
    out = None
    try:
        with bpy.data.libraries.load(str(source), link=False) as (there, here):
            name = c.name if c.name in there.objects else 'shot_camera' if 'shot_camera' in there.objects else None
            here.objects = [name] if name else []
        o = here.objects[0] if name and here.objects else None
        if o is not None and o.type == 'CAMERA':
            chain = [o]
            while chain[-1].parent is not None:
                chain.append(chain[-1].parent)
            linked = [x for x in chain if x.name not in scene.collection.objects]
            for x in linked:
                scene.collection.objects.link(x)
            out = {}
            for i, f in enumerate(frames, 1):
                scene.frame_set(f)
                out[f] = (o.matrix_world.copy(), o.data.lens)
                yield i, len(frames)
            d = o.data
            out['lens'] = dict(
                type=d.type,
                sensor_fit=d.sensor_fit,
                sensor_width=d.sensor_width,
                sensor_height=d.sensor_height,
                shift_x=d.shift_x,
                shift_y=d.shift_y,
            )
    finally:
        _take_away(had)
        scene.frame_set(was)
    return out


def camera_back(which):
    """The camera as it was in the shot that came: on this frame ('here') or on every frame ('all'). One step for Ctrl+Z"""
    c, scene = bpy.context.scene.camera, bpy.context.scene
    if c is None:
        return work.tell('no_camera_yet')
    if not flow.can_change():
        return
    camera_rest(True)
    if which == 'here' and work.outside(c):
        return
    frames = [work.frame()] if which == 'here' else list(range(scene.frame_start, scene.frame_end + 1))
    work.slow(original_camera(frames), lambda found: _camera_back(which, found))


def _camera_back(which, found):
    c, scene, here = bpy.context.scene.camera, bpy.context.scene, work.frame()
    if not found:
        return work.tell('camera_no_original')
    lens = found.pop('lens')
    free_camera()
    if which == 'all':
        for k, v in lens.items():
            setattr(c.data, k, v)
        S.clear_camera_keys(c)
    places = {f: m for f, (m, _) in found.items()}
    lenses = {f: v for f, (_, v) in found.items()}
    still = (
        len(
            {
                (tuple(round(x, 6) for x in m.translation), tuple(round(x, 6) for x in m.to_quaternion()))
                for m in places.values()
            }
        )
        == 1
    )
    zooms = lenses if has_keys(c.data) or len({round(x, 4) for x in lenses.values()}) > 1 else {}
    if which == 'all' and still or which == 'here' and not S.is_moving(c):
        c.matrix_world = places[here]
        places = {}
    if places or zooms:
        S._camera_keys(c, places, zooms)
    if not has_keys(c.data):
        c.data.lens = lenses[here]
    scene.frame_set(here)
    work.step('Camera back')
    work.tell('camera_back_done' if which == 'all' else 'camera_back_frame', n=here)


def free_camera():
    c = bpy.context.scene.camera
    if c and (c.parent or c.constraints):
        S.free_camera(c)


def save_camera():
    c = bpy.context.scene.camera
    if c is None:
        return work.tell('no_camera_yet')
    camera_rest(True)
    if work.outside(c):
        return
    if S.is_moving(c):
        S._camera_keys(
            c, {work.frame(): c.matrix_world.copy()}, {work.frame(): c.data.lens} if has_keys(c.data) else {}
        )
        work.step('Save camera')
    work.tell('camera_saved')


def _use(c):
    """The camera of the picture from now on. With camera cuts (markers that name a camera) it is that of the stretch between two cuts the
    playhead is in: on the next frame Blender would go back to the one its marker names -> the answer to give"""
    s = bpy.context.scene
    s.camera = c
    cuts = {}
    for marker in s.timeline_markers:
        if marker.camera and not marker.camera.hide_render:  # as Blender asks them: the first one on a frame counts
            cuts.setdefault(marker.frame, marker)
    if not cuts:
        return 'camera_chosen', {}
    first = min(cuts)  # its camera is used on the frames before it too
    at = max((f for f in cuts if f <= s.frame_current), default=first)
    cuts[at].camera, c.hide_render = c, False
    after = min((f for f in cuts if f > at), default=s.frame_end + 1)
    a, b = s.frame_start if at == first else at, min(after - 1, s.frame_end)
    return 'camera_chosen_cut', {'a': a, 'b': b}


def use_camera(name):
    c = bpy.data.objects.get(name)
    if c:
        camera_rest(True)
        flow.hide_video()
        key, values = _use(c)
        flow.show_video()
        bpy.context.window_manager.m3ds_span = S.camera_span(c)
        _through()
        work.step('Choose camera')
        _has_camera()
        work.tell(key, **values)


def add_camera():
    """A camera where the tasker is looking from now"""
    area = look.areas().get('view')
    view = area.spaces.active.region_3d if area else None
    at = view.view_matrix.inverted() if view and view.view_perspective == 'PERSP' else None
    camera_rest(True)
    flow.hide_video()
    c = S.new_camera(at)
    key, values = _use(c)
    if at is not None:
        c.data.lens = area.spaces.active.lens / 2
    flow.show_video()
    _through()
    work.step('Add camera')
    _has_camera()
    work.tell(key, **values)


def _has_camera():
    m = model.now
    m.ready['camera_there'] = 'good'
    m.lacks = [k for k in m.lacks if k != 'no_camera']


def _through():
    from .. import ui

    bpy.context.window_manager.m3ds_view = 'camera'
    ui.through_camera(True)


def start_lines():
    m, scene = model.now, bpy.context.scene
    camera = scene.camera
    if camera is None:
        m.page = 'cameras'
        return work.tell('no_camera_yet')
    middle, floor = work._middle()
    lines = S.start_lines(scene, camera, middle, floor)
    ends = _person_ends()
    dots = [S.to_picture(scene, camera, p) for p in ends] if ends else [None, None]
    spare = [Vector((0.5, 0.2)), Vector((0.5, 0.7))]
    m.lines = {
        'lines': lines,
        'dots': [
            Vector((min(0.97, max(0.03, d.x)), min(0.97, max(0.03, d.y)))) if d else s for d, s in zip(dots, spare)
        ],
    }
    _through()


def _person_ends():
    """(lowest point, top of the head) of the person being worked on"""
    root, rig = work.who()
    if root is None:
        return None
    depsgraph = bpy.context.evaluated_depsgraph_get()
    best = {}
    for o in P.body_meshes(root):
        for p in P._points(o, depsgraph):
            if 'low' not in best or p[2] < best['low'][2]:
                best['low'] = p
            if 'top' not in best or p[2] > best['top'][2]:
                best['top'] = p
    return (Vector(map(float, best['low'])), Vector(map(float, best['top']))) if best else None


def use_lines():
    m, scene = model.now, bpy.context.scene
    camera, ends = scene.camera, _person_ends()
    if not (m.lines and camera) or bpy.context.window_manager.studio_lock:
        return
    if ends is None:
        return work.tell('lines_person')
    if bpy.context.window_manager.m3ds_span != 'whole' and work.outside(camera):
        return
    free_camera()
    before, lens = camera.matrix_world.copy(), camera.data.lens
    shift = camera.data.shift_x, camera.data.shift_y
    said = S.match(scene, camera, m.lines['lines'], *m.lines['dots'], *ends)
    if said is not True:
        camera.matrix_world, camera.data.lens = before, lens
        camera.data.shift_x, camera.data.shift_y = shift
        return work.tell(said)
    S.move_camera(camera, before, lens, work.frame(), bpy.context.window_manager.m3ds_span)
    work.step('Match camera')
    m.page, m.lines = '', None
    work.tell('camera_matched')
