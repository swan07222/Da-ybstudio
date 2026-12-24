"""The ready poses (stand, sit, walk ...), sized for a person, and the picture of each for its button."""

from __future__ import annotations

import math

from mathutils import Quaternion, Vector
import numpy as np

from .geometry import two_bone
from .pose_body import FRONT, UP, Body, capture, limb_length, rest_point, tilt
from .rig_names import CHAINS, LIMBS, limb_of_side


# Ready poses. hips: height in leg lengths, tilt forward in degrees. chest and head: tilt forward against the upright. feet and hands:
# (outward, forward, up) from the point on the floor under the hips; feet in leg lengths, hands from the shoulder in arm lengths.
READY = {
    'stand': {
        'hips': (1, 0),
        'chest': 0,
        'head': 0,
        'feet': ((0, 0, 0), (0, 0, 0)),
        'hands': ((0.05, 0.06, -0.97), (0.05, 0.06, -0.97)),
    },
    'sit': {
        'hips': (0.52, 0),
        'chest': 4,
        'head': 0,
        'feet': ((0.02, 0.5, 0), (0.02, 0.5, 0)),
        'hands': ((0, 0.72, -0.62), (0, 0.72, -0.62)),
    },
    'kneel': {
        'hips': (0.56, 0),
        'chest': 3,
        'head': 6,
        'feet': ((0, -0.47, 0.06), (0, -0.47, 0.06)),
        'hands': ((0.05, 0.3, -0.9), (0.05, 0.3, -0.9)),
    },
    'lie': {
        'hips': (0.14, -90),
        'chest': -90,
        'head': -88,
        'feet': ((0.03, 0.99, 0.06), (0.03, 0.99, 0.06)),
        'hands': ((0.12, 0.95, -0.05), (0.12, 0.95, -0.05)),
    },
    'walking': {
        'hips': (0.97, 2),
        'chest': 4,
        'head': 0,
        'feet': ((0, 0.33, 0.01), (0, -0.33, 0.09)),
        'hands': ((0.06, -0.35, -0.86), (0.06, 0.42, -0.82)),
    },
    'run': {
        'hips': (0.9, 8),
        'chest': 16,
        'head': 4,
        'feet': ((0, 0.42, 0.22), (0, -0.62, 0.34)),
        'hands': ((0.1, -0.45, -0.45), (0.05, 0.6, -0.25)),
    },
    'reach': {
        'hips': (0.98, 4),
        'chest': 12,
        'head': 0,
        'feet': ((0.02, 0.12, 0), (0.02, -0.14, 0.02)),
        'hands': ((0.08, 0.05, -0.95), (0, 0.95, 0.12)),
    },
    'hold': {
        'hips': (0.99, 0),
        'chest': 2,
        'head': 8,
        'feet': ((0.02, 0.03, 0), (0.02, 0, 0)),
        'hands': ((-0.15, 0.62, -0.45), (-0.15, 0.62, -0.45)),
    },
    'fall': {
        'hips': (0.55, -35),
        'chest': -42,
        'head': -15,
        'feet': ((0.1, 0.62, 0.12), (0.14, 0.45, 0.3)),
        'hands': ((0.5, 0.45, 0.1), (0.55, -0.2, -0.5)),
    },
}


def ready(rig, name):
    """Put a ready pose on, sized for this person, where and which way the person stands"""
    pose, now = READY[name], capture(rig)
    turn, at = Quaternion(UP, now['angle']), now['at']

    legs, arms = CHAINS[1::2], CHAINS[0::2]
    leg, arm = (limb_length(rig, *chains[0][:2]) for chains in (legs, arms))
    ankle = min(rest_point(rig, ik).z for *_, ik in legs)
    floor = rig.pose.bones['master'].matrix.translation.z
    body = Body(rig)
    height, lean = pose['hips']
    below = (
        rest_point(rig, LIMBS[limb_of_side('L', 'thigh')]).z - rest_point(rig, 'pelvis').z
    )  # the leg joints may lie under the hips' own point
    body.set('pelvis', turn @ tilt(lean), at + Vector((0, 0, floor + ankle + leg * height - below)))
    body.set('chest', turn @ tilt(pose['chest']))
    body.set('head', turn @ tilt(pose['head']))
    for chains, spots, size in ((legs, pose['feet'], leg), (arms, pose['hands'], arm)):
        for (upper, lower, ik), (out, ahead, up) in zip(chains, spots):
            joint = body.home(LIMBS[upper]).translation
            sign = 1 if ik.endswith('L') else -1
            base = Vector((joint.x, joint.y, floor + ankle if chains is legs else joint.z))
            # lying down the limbs go along the body, away from the head
            spot = base + turn @ Vector((sign * out, -ahead, up)) * size
            front = turn @ (UP if name == 'lie' else FRONT)
            body.limb(upper, lower, ik, spot, front)


def _bend(start, end, a, b, front, sign):
    """The same two-bone bend as Body.limb, on a flat picture: the middle joint of a limb with bones a and b that reaches from start to end;
    front: the way a knee points. Returns (middle, end)"""
    way = end - start
    long = float(np.hypot(*way))
    d, x, h = two_bone(a, b, long)
    way = way / long if long > 1e-6 else np.array((0.0, -1.0))
    side = front - way * float(front @ way)
    side = side / np.hypot(*side) if np.hypot(*side) > 1e-4 else np.array((-way[1], way[0]))
    return start + way * x + side * (h * sign), start + way * d


def ready_picture(name, size=64):
    """A ready pose seen from the side, for the picture on its button: size x size pixels of red, green, blue, opacity (the colours already
    times the opacity, the bottom row first), as Blender wants a preview. Worked out from the READY table, in leg lengths; the person looks right"""
    pose = READY[name]
    height, _ = pose['hips']
    leg, arm = 0.5, 0.41  # two bones of a leg make 1, two of an arm about .82

    def way(deg):
        return np.array((math.sin(math.radians(deg)), math.cos(math.radians(deg))))

    hips = np.array((0.0, height))
    shoulder = hips + way(pose['chest']) * 0.68
    head = shoulder + way(pose['head']) * 0.3
    front = np.array((0.0, 1.0)) if name == 'lie' else np.array((1.0, 0.0))
    legs, arms = [], []  # (start, middle, end) of the far limb, then of the near one
    for k in (1, 0):
        out, ahead, rise = pose['feet'][k]
        legs.append((hips, *_bend(hips, np.array((ahead, rise)), leg, leg, front, 1)))
        out, ahead, rise = pose['hands'][k]
        arms.append((shoulder, *_bend(shoulder, shoulder + np.array((ahead, rise)) * arm * 2, arm, arm, front, -1)))
    points = np.array(
        [p for limb in (*legs, *arms) for p in limb] + [shoulder, head + (0.13, 0.13), head - (0.13, 0.13), (0, 0)]
    )
    low, high = points.min(axis=0), points.max(axis=0)
    scale = size * 0.8 / max(high[0] - low[0], high[1] - low[1], 1e-6)

    def to_pixels(p):
        return (np.asarray(p) - (low + high) / 2) * scale + size / 2

    y, x = np.mgrid[0:size, 0:size] + 0.5
    out = np.zeros((size, size, 4))

    def paint(cover, colour, opacity=1.0):
        a = np.clip(cover, 0, 1) * opacity
        out[..., :3] = out[..., :3] * (1 - a[..., None]) + np.array(colour) * a[..., None]
        out[..., 3] = out[..., 3] * (1 - a) + a

    def line(p, q, width):
        p, q = to_pixels(p), to_pixels(q)
        d = q - p
        along = np.clip(((x - p[0]) * d[0] + (y - p[1]) * d[1]) / max(float(d @ d), 1e-6), 0, 1)
        return width / 2 + 0.5 - np.hypot(x - (p[0] + along * d[0]), y - (p[1] + along * d[1]))

    def limb(joints, colour):
        for a, b in zip(joints, joints[1:]):
            paint(line(a, b, thick), colour)

    corner = size * 0.14
    inside = (
        np.hypot(
            np.maximum(np.abs(x - size / 2) - (size / 2 - corner), 0),
            np.maximum(np.abs(y - size / 2) - (size / 2 - corner), 0),
        )
        - corner
    )
    paint(0.5 - inside, (0.1, 0.11, 0.14), 0.7)  # a dark tile, so that it shows on any panel
    thick = max(2.0, scale * 0.075)
    paint(line((low[0] - 0.2, 0), (high[0] + 0.2, 0), max(1.5, scale * 0.03)), (0.45, 0.5, 0.58))  # the floor
    far, near = (0.55, 0.62, 0.72), (0.88, 0.92, 0.97)
    limb(legs[0], far)  # the limbs of the far side first, then the body, then the near limbs
    limb(arms[0], far)
    paint(line(hips, shoulder, thick * 1.6), near)
    paint(line(shoulder, head, thick * 0.7), near)
    centre = to_pixels(head)
    paint(scale * 0.13 + 0.5 - np.hypot(x - centre[0], y - centre[1]), near)
    limb(legs[1], near)
    limb(arms[1], near)
    return out.reshape(-1).tolist()
