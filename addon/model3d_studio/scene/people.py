"""People in a starter file: find them, and rebuild older ones on the standard rig so that the checker can read them and the tasker can pose them.

A rebuild keeps the body's own shapes and colours. The movement is copied at as few poses as describe it, then compared with the original on
every frame; when the difference is too large the original stays. People are recognised by Studio's own names (bodies.py); the checker
is not asked."""

from __future__ import annotations

from dataclasses import dataclass, field
import re

import bpy

from . import bodies, pose_keys
from .fcurves import curves as curves, own_action as own_action
from .people_build import build, difference
from .people_limits import KEEP, NEAR
from .people_measure import Measure
from .rig_names import BONES, CHAINS as CHAINS, ENGLISH, HEAD as HEAD, LIMBS as LIMBS, PARTS, TORSO

NAME = re.compile(r'^人物_[A-Z]+$')
COPY = re.compile(r'\.\d{3,}$')  # what Blender adds to the name of a copy: '.001'
REFINE = 3  # how many times poses are added where the copy is still off; the limit KEEP does not change


def rig_of(root):
    """The armature of a person's root object, or None"""
    return next((o for o in root.children_recursive if o.type == 'ARMATURE'), None) if root else None


def root_of(o, names=None):
    """The person (root object) an object belongs to, or None. names: the people's root names; model.now's when not given"""
    if names is None:
        from .. import model

        names = {p.object for p in model.now.people}
    while o is not None:
        if o.name in names:
            return o
        o = o.parent
    return None


@dataclass
class Found:
    kind: str  # standard, skinned, parts, unknown
    name: str  # the object that stands for the person, or the common beginning of the parts' names
    root: object = None
    rig: object = None
    bones: dict = field(default_factory=dict)  # part -> (first bone, last bone)
    parts: dict = field(default_factory=dict)  # part -> object, for loose parts
    meshes: list = field(default_factory=list)
    objects: list = field(default_factory=list)  # everything that belongs to the person


def scenedoc(bundle=None):
    """Studio's own list of names (bodies.py). `bundle` is only kept so that the callers stay as they were"""
    return bodies


# ---------- Find ----------


def _top(o):
    while o.parent:
        o = o.parent
    return o


HAND = re.compile(
    r'hand(?!bag|le)|glove|finger|palm|thumb|手(?!机|提|杖|枪|袋)', re.I
)  # a mesh of this name on an arm is the hand itself


def _bound(doc, rig, meshes):
    """The meshes that are the body on this rig: those its armature bends, and those that hang on one of its bones. What hangs on a
    forearm or hand that has its own body part already is held (a cup): no part of the body (see holds)"""
    skinned = [m for m in meshes if any(x.type == 'ARMATURE' and x.object == rig for x in m.modifiers)]
    hung = [m for m in meshes if m.parent == rig and m.parent_type == 'BONE' and m not in skinned]
    if not hung:
        return skinned
    named = [m for m in hung if _part(doc, m.name)]
    arms = {k: v for k, v in _bones(doc, rig).items() if k in FOREARMS}

    def arm_of(m):
        bone = rig.data.bones.get(m.parent_bone)
        while bone is not None:
            for part, ends in arms.items():
                if bone.name in ends:
                    return part
            bone = bone.parent
        return None

    has = {arm_of(m) for m in named}  # arms whose own part hangs on them too
    return skinned + [
        m
        for m in hung
        if m in named or HAND.search(m.name) or (arm := arm_of(m)) is None or not (skinned or arm in has)
    ]


FOREARMS = ('左小臂', '右小臂')


def _bones(doc, rig):
    names = [b.name for b in rig.pose.bones]
    fake = {'objects': {rig.name: {'pose': {'bones': [{'name': n} for n in names]}}}, 'armatures': {}}
    try:
        got = dict(doc.resolve_bones(fake, rig.name))
    except (KeyError, TypeError, AttributeError):
        got = {}
    if TORSO not in got and 'DEF-spine' in names:
        got[TORSO] = ('DEF-spine', 'DEF-spine')  # the rigid copy in generated files has one bone for the whole torso
    return got


def _part(doc, name):
    """(beginning of the name, part) of a loose part, else None. A copy made in Blender ('..._躯干.001') is a part too; the ending
    goes on its beginning ('..._.001'), so that a copied person is a person of its own"""
    copy = COPY.search(name)
    if copy:
        found = _part(doc, name[: copy.start()])
        return (found[0] + copy.group(), found[1]) if found else None
    for english, part in ENGLISH.items():
        if name.endswith(('_' + english, '__' + english)):
            head = name[: -len(english)]
            if english in ('upper_arm', 'forearm') or not head.endswith(('left_', 'right_')):
                return head, part
    part = doc.part_of(name)
    if not part:
        return None
    alias = next(a for a in doc.PART_ALIASES[part] if doc._ends_with(name, a))
    return name[: -len(alias)], part


def _apart(doc, top, rigs, meshes):
    """[(root object, rigs)] of one tree: people put together under one object are people of their own. Several rigs of one person (the one
    that is posed and the one that is generated) stay together: only one of them has a body"""
    bodies_ = [r for r in rigs if len(_bones(doc, r)) >= 6 and _bound(doc, r, meshes)]
    if len(bodies_) < 2 or any(a in b.children_recursive for a in bodies_ for b in bodies_):
        return [(top, rigs)]
    out = []
    for rig in bodies_:
        root = rig
        while root.parent and not any(r != rig and r in root.parent.children_recursive for r in bodies_):
            root = root.parent
        inside = {root, *root.children_recursive}
        out.append((root, [r for r in rigs if r in inside]))
    return out


def find(doc, scene):
    """Every person in the scene"""
    found, used = [], set()
    meshes = [o for o in scene.objects if o.type == 'MESH']
    trees = {}
    for rig in (o for o in scene.objects if o.type == 'ARMATURE'):
        trees.setdefault(_top(rig), []).append(rig)
    trees = [part for top, rigs in trees.items() for part in _apart(doc, top, rigs, meshes)]
    for top, rigs in trees:
        best = max(rigs, key=lambda r: (bool(_bound(doc, r, meshes)), len(_bones(doc, r)), -len(r.pose.bones)))
        bones = _bones(doc, best)
        if len(bones) < 6:
            continue  # a door or a prop, not a person
        body = _bound(doc, best, meshes)
        family = list(dict.fromkeys([top, *top.children_recursive, *body]))
        if all(b in best.pose.bones for b in BONES) and NAME.match(top.name):
            kind = 'standard'
        else:
            kind = 'skinned' if set(bones) == set(PARTS) and body else 'unknown'
        found.append(Found(kind, top.name, top, best, bones, {}, body, family))
        used |= set(family)
    groups = {}
    for o in meshes:
        if o in used:
            continue
        named = _part(doc, o.name)
        if named:
            groups.setdefault((named[0], _top(o) if o.parent else None), {}).setdefault(named[1], o)
    for (prefix, top), parts in groups.items():
        if TORSO not in parts or len(parts) < 6:
            continue
        # a part's own marks are named after it; anything else that hangs on it is held, not body (see holds)
        family = list(
            dict.fromkeys(
                x for o in parts.values() for x in (o, *(c for c in o.children_recursive if c.name.startswith(o.name)))
            )
        )
        root = top if top is not None and NAME.match(top.name) else None
        copy = COPY.search(prefix)
        base, copy = (prefix[: copy.start()], copy.group()) if copy else (prefix, '')
        found.append(
            Found(
                'parts' if set(parts) == set(PARTS) else 'unknown',
                (base.strip('_') or 'person') + copy,
                root,
                None,
                {},
                parts,
                [o for o in family if o.type == 'MESH'],
                ([root] if root else []) + family,
            )
        )
    return sorted(found, key=lambda f: f.name)


# ---------- Rebuild ----------


def free_name(scene, avoid=()):
    """人物_A, 人物_B, ... whichever is not taken (nor kept for another person)"""
    n = 0
    while True:
        k, letters = n, ''
        while True:
            letters = chr(65 + k % 26) + letters
            k = k // 26 - 1
            if k < 0:
                break
        if f'人物_{letters}' not in bpy.data.objects and f'人物_{letters}' not in avoid:
            return f'人物_{letters}'
        n += 1


def holds(person, scene):
    """Something that is no part of the body hangs on this person, or follows them: a cup in the hand, a camera. A rebuild would lose it"""
    mine = set(person.objects)
    if person.kind == 'skinned' and any(o.type not in ('EMPTY', 'ARMATURE') and o not in person.meshes for o in mine):
        return True
    return any(
        o not in mine and (o.parent in mine or any(getattr(c, 'target', None) in mine for c in o.constraints))
        for o in scene.objects
    )


def remove(objects):
    """Take objects out of the working copy; start.blend still holds them. Their own meshes, armatures and actions go too when nothing
    else uses them; other data of the file stays (a preview's copy of an action is not theirs)"""
    own = []
    for o in objects:
        ad = o.animation_data
        own += [x for x in (o.data, ad.action if ad else None) if x is not None]
        bpy.data.objects.remove(o, do_unlink=True)
    _drop_unused(own)


def _drop_unused(blocks):
    """Remove the meshes, armatures and actions among blocks that nothing uses any more"""
    for block in dict.fromkeys(blocks):
        try:
            if block.users:
                continue
        except ReferenceError:  # already gone
            continue
        if isinstance(block, bpy.types.Mesh):
            bpy.data.meshes.remove(block)
        elif isinstance(block, bpy.types.Armature):
            bpy.data.armatures.remove(block)
        elif isinstance(block, bpy.types.Action):
            bpy.data.actions.remove(block)


def keep_original(person, scene):
    """A person that stays as it is gets a root and part names the checker knows; nothing moves. Returns the root's name"""
    if NAME.match(person.name):
        return person.name
    tops = list(dict.fromkeys(_top(o) for o in person.objects))
    mine = {*person.objects, *tops}
    if any(
        o not in mine and o.parent in tops and o.parent not in person.objects
        for top in tops
        for o in top.children_recursive
    ):
        return person.name  # it hangs under something that also holds other things
    name = free_name(scene)
    if len(tops) == 1 and tops[0].type == 'EMPTY':
        tops[0].name = name
    else:
        root = bpy.data.objects.new(name, None)  # it stands at zero, so no part moves
        scene.collection.objects.link(root)
        for o in tops:
            o.parent = root
    for part, o in person.parts.items():
        o.name = f'{name}_{part}'
    return name


def _undo(kinds, there, renamed):
    """Remove what was made since `there` was taken, and give renamed objects their names back"""
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except RuntimeError:
        pass
    for o in [o for o in bpy.data.objects if o not in there[0]]:
        bpy.data.objects.remove(o, do_unlink=True)
    for kind, was in zip(kinds[1:], there[1:]):
        for block in [b for b in kind if b not in was and not b.users]:
            kind.remove(block)
    for o, name in reversed(renamed):
        o.name = name


def _sort(doc, scene, only):
    """(the people to rebuild, the answer for those that stay as they are)"""
    todo, answer = [], []
    for p in find(doc, scene):
        kind = 'standard' if p.kind == 'standard' else 'kept'
        if only is not None and p.name not in only:
            answer.append({'object': p.name, 'kind': kind, 'from': p.name})
        elif p.kind in ('skinned', 'parts') and not holds(p, scene):
            todo.append(p)
        else:
            name = p.name if kind == 'standard' else keep_original(p, scene)
            answer.append({'object': name, 'kind': kind, 'from': p.name})
    return todo, answer


def _set_aside(people, renamed):
    """A person kept by an earlier version already has its 人物_X name, which its description is linked to: the copy takes that name, and
    the original steps aside until it is removed (renamed: [(object, its name)] is added to). Returns the name each copy takes, or None"""
    wanted = []
    for p in people:
        if p.root is not None and NAME.match(p.root.name) and p.root.name == p.name:
            for o in {p.root, *p.objects}:
                if o.name.startswith(p.name):
                    renamed.append((o, o.name))
                    o.name = o.name + ' (original)'
            wanted.append(p.name)
        else:
            wanted.append(None)
    return wanted


def _compare(measures, copies, frames, scene):
    """Generator of (done, total): each copy beside its original on every frame, with poses added where it strays. Returns for each
    ((furthest joint, difference of the lowest point), the frame it is furthest off on)"""
    count = len(frames)
    # a pose added changes only the frames between the poses on either side of it, so only those are measured again
    gaps = [{} for _ in copies]
    dirty = [set(range(count)) for _ in copies]
    for again in range(REFINE):
        for i, frame in enumerate(frames):
            who = [k for k in range(len(copies)) if i in dirty[k]]
            if who:
                scene.frame_set(frame)
                depsgraph = bpy.context.evaluated_depsgraph_get()
                for k in who:
                    _, rig, meshes, _ = copies[k]
                    gaps[k][i] = difference(measures[k], i, rig, meshes, depsgraph)
            yield count + i, count * 2
        more = [
            {i for i in range(count) if max(g[i]) > NEAR * 1.5} - poses.saved
            for g, (_, _, _, poses) in zip(gaps, copies)
        ]
        if again == REFINE - 1 or not any(more):
            break
        for k, (rows, (_, _, _, poses)) in enumerate(zip(more, copies)):
            keys = sorted(poses.saved)
            dirty[k] = set()
            for row in rows:
                before = max((x for x in keys if x < row), default=0)
                after = min((x for x in keys if x > row), default=count - 1)
                dirty[k] |= set(range(before + 1, after))
            poses.add(rows)
    out = []
    for g in gaps:
        off = [max([0, *(g[i][n] for i in range(count))]) for n in (0, 1)]
        _, peak = max((0, frames[0]), *((max(g[i]), frames[i]) for i in range(count)))
        out.append((off, peak))
    return out


def quaternions(names):
    """The people of these names who are on the standard rig turn by quaternions from now on: so the tools read and save their poses. True
    when somebody did not, and the file is another one now"""
    rigs = [rig_of(bpy.data.objects.get(name)) for name in names]
    return any([pose_keys.by_quaternions(rig) for rig in rigs if pose_keys.is_standard(rig)])


def prepare_people(doc, scene, only=None):
    """Generator: yields (done, total) while it works; its value is [{'object', 'kind', 'poses', 'off', 'low', 'from'}].
    only: the names of the people to rebuild (the others are left exactly as they are); None: everyone"""
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    todo, answer = _sort(doc, scene, only)
    if not todo:
        return answer
    measures = [Measure(p) for p in todo]
    for i, frame in enumerate(frames):
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for m in measures:
            m.take(frame, depsgraph)
        yield i, len(frames) * 2
    # a person whose body gives nothing to copy (its meshes hidden, empty or bound to nothing) would come back as bones alone, and the
    # original is removed: such a person stays as it is
    for m in [m for m in measures if not m.has_body()]:
        answer.append({'object': keep_original(m.person, scene), 'kind': 'kept', 'from': m.person.name})
        measures.remove(m)
    if not measures:
        scene.frame_set(frames[0])
        return answer
    # when the work stops half-way (an error, or Cancel), the names come back and the half-made copies go: the file is as it was
    kinds = (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.actions)
    there = [set(kind) for kind in kinds]
    renamed = []
    try:
        wanted = _set_aside([m.person for m in measures], renamed)
        copies = []
        for m, name in zip(measures, wanted):
            m.finish()
            copies.append(build(m, scene, name or free_name(scene, avoid={n for n in wanted if n})))
        found = yield from _compare(measures, copies, frames, scene)
    except BaseException:
        _undo(kinds, there, renamed)
        scene.frame_set(frames[0])
        raise
    for m, (root, _, _, poses), ((far, low), peak) in zip(measures, copies, found):
        # always the copy, so that every person can be posed; one that strays more than KEEP from the original says so
        # ('far' in the state): the original stays in before-preparation.blend
        entry = {
            'from': m.person.name,
            'peak': peak,
            'off': round(far, 4),
            'low': round(low, 4),
            'poses': len(poses.saved),
            'object': root.name,
            'kind': 'rebuilt',
            'far': max(far, low) > KEEP,
        }
        remove(m.person.objects)
        answer.append(entry)
    scene.frame_set(frames[0])
    return answer
