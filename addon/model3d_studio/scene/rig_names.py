"""The standard rig in names: the parts of a body, the bones that carry them, and which limb hangs on what."""

from .bodies import HEAD, TORSO

SIDES = (
    ('左', 'L', 'left'),
    ('右', 'R', 'right'),
)  # a side: its word in part names, its letter in bone names, in English
SEGMENTS = (
    ('大臂', 'upper_arm'),
    ('小臂', 'forearm'),
    ('大腿', 'thigh'),
    ('小腿', 'shin'),
)  # a limb's pieces: part name, bone name
REACHES = (('大臂', '小臂', 'hand_ik'), ('大腿', '小腿', 'foot_ik'))  # upper piece, lower piece, the handle at its end
LIMBS = {f'{zh}{part}': f'{bone}.{s}' for zh, s, _ in SIDES for part, bone in SEGMENTS}
PARTS = (TORSO, HEAD, *LIMBS)
CHAINS = [(f'{zh}{a}', f'{zh}{b}', f'{ik}.{s}') for zh, s, _ in SIDES for a, b, ik in REACHES]
# the part each part hangs on: the head and the upper pieces on the torso, the lower pieces on their upper one
PARENT = {HEAD: TORSO, **{upper: TORSO for upper, _, _ in CHAINS}, **{lower: upper for upper, lower, _ in CHAINS}}
LOWER_OF = {upper: lower for upper, lower, _ in CHAINS}  # the part that hangs on an upper piece of a limb
BONE_OF = {TORSO: 'pelvis', HEAD: 'head', **LIMBS}  # the bone of the standard rig that carries a part
# the bone each bone of the standard rig hangs on ('master' for those not named)
BONE_PARENT = {
    'chest': 'pelvis',
    'head': 'chest',
    **{LIMBS[upper]: 'chest' if upper.endswith('臂') else 'pelvis' for upper, _, _ in CHAINS},
    **{LIMBS[lower]: LIMBS[upper] for upper, lower, _ in CHAINS},
}
BONES = ('pelvis', 'chest', 'head', *LIMBS.values(), 'master', 'hand_ik.L', 'hand_ik.R', 'foot_ik.L', 'foot_ik.R')
KEYED = ('pelvis', 'head', *LIMBS.values())
ENGLISH = {
    'torso': TORSO,
    'head': HEAD,
    **{f'{en}_{bone}': f'{zh}{part}' for zh, _, en in SIDES for part, bone in SEGMENTS},
}


def is_leg(part):
    return part.endswith(('大腿', '小腿'))


def limb_of_side(side, bone):
    """The part name of a piece of a limb: ('L', 'thigh') -> '左大腿'"""
    zh = next(z for z, s, _ in SIDES if s == side)
    return zh + next(p for p, b in SEGMENTS if b == bone)
