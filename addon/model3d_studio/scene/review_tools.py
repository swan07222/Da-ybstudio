"""Non-destructive navigation of check findings."""

from .motion_review import MotionRanges as MotionRanges, drift as drift, inside_target as inside_target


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


def floor_actors(m):
    known = {p.object for p in m.people}
    return list(dict.fromkeys(c.who for c in m.cards if c.fix == 'feet_on_floor' and c.who in known))
