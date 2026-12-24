"""Non-destructive navigation of check findings and reviewer notes."""

import hashlib
import re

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


def note_key(line):
    """What a note's status is kept under: its words, so that a status never passes to another note when the reviewer writes new ones"""
    words = ' '.join(line.split()).casefold()
    return 'n' + hashlib.sha1(words.encode('utf-8', 'surrogatepass')).hexdigest()[:12]


_TO = r'\s*(?:-|–|—|~|～|至|到|to\b|through\b)\s*'
_FRAMES = re.compile(
    # frame 4, frames 30 to 40
    rf'\bframes?\s*[:：#]?\s*(\d+)(?:{_TO}(\d+))?'
    # 45 帧, 第 12 到 20 帧, 第12帧到第20帧: a number alone (第2个人, 第3点) is not a frame
    rf'|(?<![\d.])(\d+)\s*(?:帧\s*)?(?:{_TO}(?:第\s*)?(\d+)\s*)?帧'
    # 帧 12, 帧 12-20
    rf'|帧\s*[:：#]?\s*(\d+)(?:{_TO}(\d+))?(?!\d|\s*[个点人秒])',
    re.I,
)


def note_range(line, first, last):
    """(first, last) frame a reviewer's note is about, or None"""
    for match in _FRAMES.finditer(line):
        a, b = next((x, y or x) for x, y in zip(match.groups()[::2], match.groups()[1::2]) if x)
        if first <= int(a) <= int(b) <= last:
            return int(a), int(b)
    return None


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
    target, m.card = point
    m.open, m.shown, m.show_others = '', False, True
    if m.zoomed:
        ui.through_camera(True)
    ui.show_card()
    scene.frame_set(target)
    flow.redraw()
    return True


def draw_timeline(layout, context, m):
    from .. import flow, ui
    from ..work import desk
    from ..texts import t

    scene = context.scene
    from ..ui.ui_check import _cached

    points = _cached(
        'timeline',
        (m.cards, scene.frame_start, scene.frame_end),
        lambda: timeline(m.cards, scene.frame_start, scene.frame_end),
    )
    if not points:
        return
    actors = floor_actors(m)
    if len(actors) > 1 and not flow.changed():
        desk.op(layout, 'batch_feet', *desk.pair('batch_feet', n=len(actors)))
    box = ui.folded(layout, context.window_manager, 'm3ds_fold_frames', t('qc_frames', n=len(points)))
    if box is None:  # every problem frame is reached from its card too
        return
    row = box.row(align=True)
    desk.op(row, 'issue_step', '‹', '‹', -1)
    desk.op(row, 'issue_step', '›', '›', 1)
    center = next((i for i, (f, _) in enumerate(points) if f >= scene.frame_current), len(points))
    start = max(0, min(len(points) - 8, center - 3))
    grid = box.grid_flow(row_major=True, columns=4, even_columns=True, align=True)
    for f, index in points[start : start + 8]:
        label = ('! ' if m.cards[index].level == 'fail' else '') + str(f)
        button = grid.operator('m3ds.desk', text=label, depress=f == scene.frame_current, translate=False)
        button.action, button.arg = 'issue_frame', str(f)


def floor_actors(m):
    known = {p.object for p in m.people}
    return list(dict.fromkeys(c.who for c in m.cards if c.fix == 'feet_on_floor' and c.who in known))
