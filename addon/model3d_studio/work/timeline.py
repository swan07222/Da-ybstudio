"""Frames and time: poses moved in time, a part of the shot played again and again, the way of a limb, the timeline zoomed."""

from __future__ import annotations

import bpy

from .. import flow, look, model, work
from ..packcheck import Stop
from ..scene import fixes, frames as F, pose_tools as P
from ..scene.geometry import inverse
from ..texts import pick
from .limbs import check_span, point
from .record import local


def shift_work(rig, keys, by):
    def run(p):
        table = {f + by: P._all_at(rig, f) for f in keys}
        for f in keys:
            P.clear(rig, f, f)
        P.write(rig, table)
        yield 1, 1
        s = bpy.context.scene
        outside = set(P.pose_frames(rig)) - {k + by for k in keys}
        first, last = min(keys) + min(0, by), max(keys) + max(0, by)
        low = max((k for k in outside if k < first), default=s.frame_start)
        high = min((k for k in outside if k > last), default=s.frame_end)
        check_span(low, high)
        return dict(
            frames=list(range(low, high + 1)),
            label=', '.join(f'{f}→{f + by}' for f in keys[:8])
            + f' · {len(keys)} '
            + pick(('个关键姿势', 'key poses'))
            + f'  {by:+d}',
        )

    return run


def shift_range(rig, keys, by):
    s = bpy.context.scene
    if not by or not keys or min(keys) + by < s.frame_start or max(keys) + by > s.frame_end:
        raise Stop('选择关键姿势和有效的移动范围。', 'Select keys and an offset inside this shot.')
    check_span(min(keys) + min(0, by), max(keys) + max(0, by))
    occupied = set(P.pose_frames(rig)) - set(keys)
    while any(f + by in occupied for f in keys):
        if not bpy.context.window_manager.studio_skip_keys:
            raise Stop(
                '目标帧已占用，请改变偏移量或勾选跳过。',
                'A pose occupies the target. Change the offset or enable Skip collisions.',
            )
        skipped = {f for f in keys if f + by in occupied}
        keys = [f for f in keys if f not in skipped]
        occupied.update(skipped)
        if not keys:
            raise Stop('没有空余位置。', 'No free targets. Try another offset.')
    work.preview('timing', [rig], shift_work(rig, keys, by))


def trail(rig, bone, a, b, obj=None):
    """The way of a limb or the camera over the frames, step by step so that it can be stopped"""
    s, m = bpy.context.scene, model.now

    def walk(_):
        here, sub, result = s.frame_current, s.frame_subframe, []
        try:
            for f in range(a, b + 1):
                s.frame_set(f)
                p = s.camera.matrix_world.translation.copy() if bone == 'camera' else point(rig, bone)
                result.append((f, p, inverse(obj.matrix_world) @ p if obj else p))
                flow.tell_progress(f - a + 1, b - a + 1, 'look')
                yield
        finally:
            s.frame_set(here, subframe=sub)
        if obj:
            result = [(f, obj.matrix_world @ relative, relative) for f, _, relative in result]
        m.trail = result
        flow.redraw()

    flow.begin('look', lambda tell, cancelled: None, walk)


def run_loop(speed):
    s, m = bpy.context.scene, model.now
    m.play_range = None
    if not speed:
        return
    if bpy.context.screen.is_animation_playing:
        bpy.ops.screen.animation_cancel(restore_frame=False)
    frames = work.preview_frames(m.preview) if m.preview else {}
    a, b = (frames['first'], frames['last']) if frames else work.span()
    low, high = F.bounds(min(b, max(a, work.frame())))
    a, b = max(low, a - 3), min(high, b + 3)
    if a > b:
        return
    token = object()
    m.play_range = token
    loop = bpy.context.window_manager.studio_loop
    tick = s.render.fps_base / (s.render.fps * speed)
    s.frame_set(a)

    def advance():
        if m.play_range is not token or m.progress or bpy.context.scene != s or m.step < 3:
            return None
        if not loop and s.frame_current >= b:
            m.play_range = None
            return None
        s.frame_set(a if s.frame_current >= b else s.frame_current + 1)
        flow.redraw()
        return tick

    bpy.app.timers.register(advance, first_interval=tick)


def selection(scope):
    s = bpy.context.scene
    if scope == 'all':
        return s.frame_start, s.frame_end
    m = model.now
    frames = m.preview.facts['frames'] if m.preview else m.in_hand.frames if m.in_hand else []
    return (min(frames), max(frames)) if frames else work.span()


def timeline_zoom(scope):
    area = look.areas().get('time')
    if not area:
        return
    a, b = selection(scope)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=work.window(), area=area, region=region):
        bpy.ops.action.view_all()
        if scope != 'all':
            x1 = region.view2d.view_to_region(a - 3, 0, clip=False)[0]
            x2 = region.view2d.view_to_region(b + 3, 0, clip=False)[0]
            if x2 > x1:
                bpy.ops.view2d.zoom_border('EXEC_DEFAULT', xmin=x1, xmax=x2, ymin=0, ymax=region.height)


def _jump(context, arg):
    context.scene.frame_set(int(arg))


def _review_range(context, arg):
    """'a,b': the range of Work, and the playhead on its first frame"""
    if not flow.job:
        return work.unmet()
    s, wm = context.scene, context.window_manager
    a, b = map(int, arg.split(','))
    if s.frame_start <= a <= b <= s.frame_end:
        wm.m3ds_from, wm.m3ds_to = a, b
        s.frame_set(a)


def _use_frame(context, arg):
    """arg 'from' or 'to': that end of the range is the frame in the picture; the first or last one when it is outside the shot"""
    s = context.scene
    setattr(context.window_manager, 'm3ds_' + arg, min(max(work.frame(), s.frame_start), s.frame_end))


def _protect(context, arg):
    """The pose of this frame may not be changed, or may be again"""
    local(protected=sorted(set(model.now.local.get('protected', [])) ^ {work.frame()}))


# fixes that can be made again on the frames chosen by hand: how, from the person, the range and the preview shown
ON_RANGE = {
    'feet_on_floor': lambda root, rig, a, b, p: fixes.feet_on_floor(root, rig, a, b),
    'smooth': lambda root, rig, a, b, p: fixes.smooth_range(rig, a, b),
    'jitter': lambda root, rig, a, b, p: fixes.smooth_jitter(rig, a, b),
    'pin_foot': lambda root, rig, a, b, p: fixes.keep_still(rig, p.facts['limb'], a, b),
}


def _range(context, arg):
    m, p, (root, rig), (a, b) = model.now, model.now.preview, work.who(), work.span()
    check_span(a, b)
    if not p or p.key not in ON_RANGE:
        return
    work._drop_before(p)
    p.finish(False)
    m.preview, m.play_range = None, None
    work.preview(p.key, p.owners, ON_RANGE[p.key](root, rig, a, b, p), p.card, asked=(a, b), was=p.was)


def _mark_scene(context, arg):
    context.window_manager.studio_event = work.frame()


def _mark_video(context, arg):
    wm = context.window_manager
    if wm.studio_event < 0:
        raise Stop('请先标记场景事件。', 'Mark the scene event first.')
    wm.studio_offset = work.frame() - wm.studio_event


@work.needs_rig
def _shift(root, rig, context, arg):
    a, b = work.span()
    shift_range(rig, [k for k in P.pose_frames(rig) if a <= k <= b], context.window_manager.studio_offset)


@work.needs_rig
def _single(root, rig, context, arg):
    f = work.frame()
    if f not in P.pose_frames(rig):
        return work.tell('no_pose_here')
    shift_range(rig, [f], int(arg))


@work.needs_rig
def _trail(root, rig, context, arg):
    wm = context.window_manager
    trail(rig, wm.studio_handle, *work.span(), context.scene.objects.get(wm.studio_target))


def _trail_camera(context, arg):
    if not context.scene.camera:
        return work.unmet()
    trail(None, 'camera', *work.span())


def _clear_trail(context, arg):
    model.now.trail = []


ACTIONS = {
    'jump': _jump,
    'review_range': _review_range,
    'use_frame': _use_frame,
    'protect': _protect,
    'zoom': lambda context, arg: timeline_zoom(arg),
    'speed': lambda context, arg: run_loop(float(arg)),
    'range': _range,
    'mark_scene': _mark_scene,
    'mark_video': _mark_video,
    'shift': _shift,
    'single': _single,
    'trail': _trail,
    'trail_camera': _trail_camera,
    'clear_trail': _clear_trail,
}
