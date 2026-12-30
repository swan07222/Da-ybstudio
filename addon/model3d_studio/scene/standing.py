"""What stands on what in the room: things on a table, a table on a floor."""

from __future__ import annotations

from mathutils import Vector

from . import scene_tools as S
from .geometry import footprint, inverse, world_box

ON_TOP = 0.035  # metres: a thing whose foot is this close to the top of another stands on it (and a foot on a support)
ON_TOP_EDGE = 0.01  # metres: and may stand out this far over its edge


class _Top:
    """The top side of a mesh's box, however the mesh lies now"""

    def __init__(self, x):
        size = [max(x.matrix_world.col[i].to_3d().length, 1e-6) for i in range(3)]
        up = max(range(3), key=lambda i: abs(x.matrix_world.col[i].z) / size[i])  # the axis that points up
        self.sides, self.edge = [i for i in range(3) if i != up], [ON_TOP_EDGE / s for s in size]
        self.inverse, (self.lo, self.hi) = inverse(x.matrix_world), S.box_of(x, [x])
        self.z = world_box(x, [x])[1].z

    def below(self, p):
        """Is a point of the room right over it, at any height"""
        q = self.inverse @ Vector((p.x, p.y, self.z))
        return all(self.lo[i] - self.edge[i] <= q[i] <= self.hi[i] + self.edge[i] for i in self.sides)


class Standing:
    """What stands on what in the room now. Each thing is measured once, however many are asked about: a floor may carry hundreds"""

    def __init__(self, people=None):
        self.things = S.things(people)
        self.feet = {o: footprint(o, meshes=meshes) for o, meshes in self.things.items()}
        self.low = {}

    def bottom(self, o):
        if o not in self.low:
            self.low[o] = S.bottom(o, meshes=self.things[o])
        return self.low[o]

    def on(self, o):
        """The things standing on the thing o, on any of its parts"""
        tops, out = [_Top(x) for x in self.things.get(o) or S.parts(o)], []
        for other, foot in self.feet.items():
            heights = [top.z for top in tops if other != o and top.below(foot)]
            if heights and any(abs(self.bottom(other) - z) < ON_TOP for z in heights):
                out.append(other)
        return out


def dependents(o, people=None):
    """The things standing on the thing o. people: scene_tools.people_names(), when the caller has it"""
    return Standing(people).on(o)
