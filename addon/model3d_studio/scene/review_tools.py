"""Non-destructive navigation of check findings."""

from .motion_review import MotionRanges as MotionRanges, draw_motion as draw_motion, drift as drift
from .motion_review import inside_target as inside_target, inspect_motion as inspect_motion


def timeline(cards, first, last):
    """Keep every distinct frame, giving failures priority on a shared frame."""
    points = {}
    for index, card in enumerate(cards):
        for frame in [card.frame, *(card.frames or ())]:
            if isinstance(frame, int) and first <= frame <= last:
                if frame not in points or (card.level == 'fail' and cards[points[frame]].level != 'fail'):
                    points[frame] = index
    return sorted(points.items())


def next_point(points, current, step):
    if not points:
        return None
    if step > 0:
        return next((p for p in points if p[0] > current), points[0])
    return next((p for p in reversed(points) if p[0] < current), points[-1])


def jump_issue(context, frame=None, step=1):
    from .. import flow, model, ui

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
    from ..texts import t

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
    from .. import flow
    from ..work import desk

    actors = floor_actors(m)
    if len(actors) > 1 and not flow.changed():
        desk.op(layout, 'batch_feet', *desk.pair('batch_feet', n=len(actors)))


def floor_actors(m):
    known = {p.object for p in m.people}
    return list(dict.fromkeys(c.who for c in m.cards if c.fix == 'feet_on_floor' and c.who in known))
