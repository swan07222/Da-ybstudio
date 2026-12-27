"""The camera matched to the video by points and lines, and the ways to look at the two together."""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector
import numpy as np

from .. import flow, look, model, work
from ..packcheck import Stop
from ..scene import fixes, scene_tools as S
from ..scene.geometry import inverse
from .limbs import point


def camera_work(camera, method):
    def apply(p):
        s, f = bpy.context.scene, work.frame()
        before, lens = camera.matrix_world.copy(), camera.data.lens
        result = method()
        if result is not True:
            raise fixes.Stuck(result)
        bpy.context.view_layer.update()
        S.move_camera(camera, before, lens, f, bpy.context.window_manager.m3ds_span)
        yield 1, 1
        return dict(frames=list(range(s.frame_start, s.frame_end + 1)), issue=f)

    if camera.parent or camera.constraints or bpy.context.window_manager.studio_lock:
        raise Stop('相机已锁定或受约束。', 'Unlock the camera or resolve camera constraints first.')
    if bpy.context.window_manager.m3ds_span != 'whole' and work.outside(camera):
        return
    work.preview('framing', [camera, camera.data], apply)


def landmark_fit(camera, pairs):
    """Fit camera-local translation and focal length to manually matched world points."""
    if len(pairs) < 4 or camera.data.type != 'PERSP':
        return 'need_landmarks'
    s = bpy.context.scene
    f, aspect = S.rays(s, camera)
    xyz = np.array([tuple(inverse(camera.matrix_world.normalized()) @ Vector(p)) for p, _ in pairs])
    uv = np.array([tuple(q) for _, q in pairs]) - S.optical_center(camera, aspect)
    uv[:, 1] *= aspect
    if not (np.isfinite(xyz).all() and np.isfinite(uv).all()):
        return 'landmarks_disagree'
    a, b = [], []
    for (x, y, z), (u, v) in zip(xyz, uv):
        a.extend([[x, -1, 0, -u], [y, 0, -1, -v]])
        b.extend([-u * z, -v * z])
    try:
        sol, _, rank, singular = np.linalg.lstsq(a, b, rcond=None)
    except np.linalg.LinAlgError:
        return 'need_landmarks'
    scale, tx, ty, tz = sol
    if rank < 4 or singular[-1] < 1e-5 or scale <= 0 or not 8 <= camera.data.lens * scale / f <= 300:
        return 'need_landmarks'
    delta = Vector((float(tx / scale), float(ty / scale), float(tz)))
    depth = tz - xyz[:, 2]
    if min(depth) < 0.05 or np.max(np.abs((xyz[:, :2] - np.array(delta[:2])) * scale / depth[:, None] - uv)) > 0.018:
        return 'landmarks_disagree'
    return delta, scale / f


def suspect_point(camera, pairs):
    """Suggest a point only when removing exactly one makes the remaining fit consistent."""
    if not camera or not 5 <= len(pairs) <= 32 or not isinstance(landmark_fit(camera, pairs), str):
        return None
    suspects = [i for i in range(len(pairs)) if not isinstance(landmark_fit(camera, pairs[:i] + pairs[i + 1 :]), str)]
    return suspects[0] if len(suspects) == 1 else None


def solve(camera, pairs):
    result = landmark_fit(camera, pairs)
    if isinstance(result, str):
        return result
    delta, ratio = result
    camera.matrix_world.translation += camera.matrix_world.to_3x3().normalized() @ delta
    camera.data.lens *= ratio
    return True


def _with_camera(call):
    def wrapped(context, arg):
        camera = context.scene.camera
        return call(camera, context, arg) if camera else work.unmet()

    return wrapped


@_with_camera
def _solve(camera, context, arg):
    camera_work(camera, lambda: solve(camera, model.now.landmarks))


@_with_camera
def _match(camera, context, arg):
    m, s = model.now, context.scene
    lines = m.lines
    if not lines:
        return work.unmet()
    ends = work._person_ends()
    if not ends:
        return work.tell('lines_person')
    m.invalid_line = next((i for i, (v, w) in enumerate(lines['lines']) if (v - w).length < 0.025), None)
    if m.invalid_line is not None:
        n = m.invalid_line + 1
        raise Stop(f'请拉长第 {n} 条线。', f'Extend line {n}. Its endpoints are too close.')
    camera_work(camera, lambda: S.match(s, camera, lines['lines'], *lines['dots'], *ends))


def _landmark(context, arg):
    wm, m = context.window_manager, model.now
    pair = tuple(wm.studio_world), tuple(wm.studio_uv)
    if pair not in m.landmarks:
        m.landmarks.append(pair)


def _remove_point(context, arg):
    m = model.now
    if 0 <= int(arg) < len(m.landmarks):
        m.landmarks.pop(int(arg))


def _reset_points(context, arg):
    model.now.landmarks = []


# ---------- Ways to look ----------


def _side(context, arg):
    context.window_manager.m3ds_view = 'free'
    view = look.areas()['view'].spaces.active.region_3d
    view.view_rotation = (
        Matrix.Rotation(math.pi / 2, 4, 'Z').to_quaternion() @ Matrix.Rotation(math.pi / 2, 4, 'X').to_quaternion()
    )
    _, rig = work.who()
    if rig:
        view.view_location = point(rig, 'pelvis')
        view.view_distance = 3


def _video(context, arg):
    """Only the video, or the strength it had again"""
    m, wm = model.now, context.window_manager
    alone = m.last_view is not None
    flow.plain_view()  # the split and the video alone each keep the strength to go back to: one at a time
    if not alone:
        m.last_view, wm.m3ds_video = wm.m3ds_video, 100


def _view(context, arg):
    wm = context.window_manager
    work.looking(arg)
    if arg == 'lines' and model.now.looking == 'lines':
        # through look.change, so that Blender's own colour comes back when Studio closes (work.looking puts it back on
        # leaving the lines view)
        look.change(bpy.context.preferences.themes[0].view_3d, 'wire', (wm.studio_contrast, 1 - wm.studio_contrast, 1))


ACTIONS = {
    'solve': _solve,
    'match': _match,
    'landmark': _landmark,
    'remove_point': _remove_point,
    'reset_points': _reset_points,
    'side': _side,
    'video': _video,
    'view': _view,
}
