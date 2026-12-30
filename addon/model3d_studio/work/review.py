"""Going through what a check found, frame by frame, and reading the movement of the selected person: the buttons and what they show."""

from __future__ import annotations

import time

import bpy

from .. import flow, model, work
from ..scene import frames, scene_tools
from ..scene.motion_review import Scan
from ..scene.review_tools import floor_actors, next_point, timeline
from ..texts import t
from .desk_panels import op, pair, words


def jump_issue(context, frame=None, step=1):
    from .. import ui

    m, scene = model.now, context.scene
    if not flow.job or not m.showing_cards or not flow.can_change() or m.help:
        return False
    points = timeline(m.cards, scene.frame_start, scene.frame_end)
    point = (
        next_point(points, scene.frame_current, step)
        if frame is None
        else next((p for p in points if p[0] == frame), None)
    )
    if not point:
        return False
    target, index = point
    here = m.open_card if frame is not None else None
    if here is None or frame not in here.frames:  # a frame picked in the open card's own list: that card stays open
        m.card = index
    m.open, m.shown, m.show_others = '', False, True
    if m.zoomed:
        ui.through_camera(True)
    ui.show_card()
    scene.frame_set(target)
    flow.redraw()
    return True


def draw_frames(layout, context, card):
    """In the open card: the frames its problem is on, closed until opened; eight of them, around the one on screen"""
    scene, wm = context.scene, context.window_manager
    frames = [f for f in card.frames if scene.frame_start <= f <= scene.frame_end]
    if len(frames) < 2:  # Show me goes to the only one
        return
    shown, row = wm.m3ds_fold_frames, layout.row()
    row.alignment = 'LEFT'
    icon = 'TRIA_DOWN' if shown else 'TRIA_RIGHT'
    row.prop(wm, 'm3ds_fold_frames', text=t('qc_frames', n=len(frames)), icon=icon, emboss=False, translate=False)
    if not shown:
        return
    center = next((i for i, f in enumerate(frames) if f >= scene.frame_current), len(frames))
    start = max(0, min(len(frames) - 8, center - 3))
    grid = layout.grid_flow(row_major=True, columns=4, even_columns=True, align=True)
    for f in frames[start : start + 8]:
        button = grid.operator('m3ds.desk', text=str(f), depress=f == scene.frame_current, translate=False)
        button.action, button.arg = 'issue_frame', str(f)


def batch_button(layout, m):
    """One press for everybody who is off the floor, when that is more than one person"""
    actors = floor_actors(m)
    if len(actors) > 1 and not flow.changed():
        op(layout, 'batch_feet', *pair('batch_feet', n=len(actors)))


def inspect_motion():
    """Read the selected person's motion without modifying the scene or its QC report."""
    m, scene, wm = model.now, bpy.context.scene, bpy.context.window_manager
    root, rig = work.who()
    if not flow.can_change() or not flow.job or not root or not rig:
        return
    first, last = work.span()
    if first > last:
        return
    target = scene.objects.get(wm.studio_target)
    if target and target.type != 'MESH':
        target = None
    fps = scene.render.fps / scene.render.fps_base
    cuts = frames.cuts()
    who = m.names().get(root.name, root.name)

    def scan(_):
        here, subframe = scene.frame_current, scene.frame_subframe
        started_scan = time.perf_counter()
        supports = {side: getattr(wm, 'studio_support_' + side.lower()) for side in 'LR'}
        people = scene_tools.people_names()
        objects = [
            o
            for o in scene.objects
            if o.type == 'MESH' and (o.name in supports.values() or ('' in supports.values() and o.name not in people))
        ]
        found = Scan(root, rig, target, supports, people, cuts, objects)
        slow = (0, first)
        try:
            for f in range(first, last + 1):
                started = time.perf_counter()
                scene.frame_set(f)
                slow = max(slow, ((time.perf_counter() - started) * 1000, f))
                found.look(f, bpy.context.evaluated_depsgraph_get(), fps)
                flow.tell_progress(f - first + 1, last - first + 1, 'look')
                yield
        finally:
            scene.frame_set(here, subframe=subframe)
        found.peaks['slow'] = slow
        found.ranges.boundary()
        m.motion_review = dict(
            who=who,
            actor=root.name,
            first=first,
            last=last,
            target=target.name if target else '',
            peaks=found.peaks,
            ranges=sorted(found.ranges.best, key=lambda row: row[1]),
            missing=found.missing,
            seconds=time.perf_counter() - started_scan,
        )

    flow.begin('look', lambda tell, cancelled: None, scan)


def draw_motion(layout, context, m):
    if not m.people or not work.who()[1]:
        return
    box = layout.box()
    a, b = work.span()
    op(box, 'scan_motion', *pair('scan_motion', a=a, b=b))
    report = m.motion_review
    if not report or report['actor'] != work.who()[0].name:
        return
    words(box, *pair('scan_last', name=report['who'], a=report['first'], b=report['last']))
    if report['target']:
        box.label(text=report['target'], translate=False)
    box.label(text=t('scan_elapsed', seconds=f"{report['seconds']:.2f}"), translate=False)
    if report['missing']:
        words(box, *pair('scan_support_missing'))
    if report['ranges']:
        words(box, *pair('scan_hint'))
        for cm, start, end, kind, side in report['ranges']:
            part = t('scan_' + side)
            label = t('scan_' + kind, part=part, cm=f'{cm:.1f}')
            span = str(start) if start == end else f'{start}–{end}'
            text = f'{span}  ·  {label}'
            op(box, 'review_range', text, text, f'{start},{end}')
    for key, (value, frame) in report['peaks'].items():
        label = t('peak_' + key, value=f'{value:.2f}')
        op(box, 'jump', f'{frame}  ·  {label}', f'{frame}  ·  {label}', frame)
