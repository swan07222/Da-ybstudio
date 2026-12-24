"""The buttons of the desk (one operator, m3ds.desk): what each does is in the ACTIONS of the files beside this one; here are the ones
about the open shot as a whole. Blender data stays on the main thread."""

from __future__ import annotations

from fractions import Fraction
import subprocess

import bpy
from bpy.props import FloatVectorProperty, BoolProperty, FloatProperty, IntProperty, StringProperty

from .. import flow, model, storage, work
from ..packcheck import Stop
from ..scene import models, people, review_tools, scene_tools
from ..texts import TEXTS, pick
from . import copies, framing, limbs, props, record, stills, timeline

# also reached here: the panels and the other modules know them as the desk's
from .copies import peek as peek
from .desk_panels import (
    M3DS_MT_frames,
    M3DS_MT_swap,
    bookmarks as bookmarks,
    effort_panel as effort_panel,
    identify as identify,
    inventory as inventory,
    op as op,
    pair as pair,
    part_words as part_words,
    prop as prop,
    read_only as read_only,
    recover as recover,
    review_notes as review_notes,
    review_status as review_status,
    words as words,
)
from .record import activity as activity, local as local
from .stills import prune_refs as prune_refs


def lacking(found):
    """A person the tool does not know how to read: how many of the ten body parts there are, and which are missing"""
    have = set(found.bones or found.parts) & set(people.PARTS)
    return {'name': found.name, 'found': len(have), 'missing': [p for p in people.PARTS if p not in have]}


def audit():
    """What the open scene has and lacks: its people, camera and floor, what cannot be packed, and what the shot's facts say otherwise"""
    m, j, s = model.now, flow.job, bpy.context.scene
    if not j:
        return
    found = people.find(people.scenedoc(flow.bundle), s)
    m.unknown_people = [lacking(f) for f in found if f.kind == 'unknown']
    actual = {**flow.facts, 'characters': len(found), 'fps': flow.facts.get('rate')}
    m.inventory = []
    for key in ('fps', 'frames', 'width', 'height', 'characters'):
        if key in j.facts and actual.get(key) is not None and Fraction(str(j.facts[key])) != Fraction(str(actual[key])):
            m.inventory.append(f'{key}   {j.facts[key]} → {actual[key]}')
    m.ready.update(
        camera_there='good' if s.camera else 'bad',
        floor_there='good' if all(flow.floor_below(s, p.objects) for p in found) else 'bad',
        people_there='good' if found and len(found) == len(m.people) else 'warn',
    )
    m.lacks = [k for k in m.lacks if k not in ('no_camera', 'no_floor', 'no_people')]
    m.lacks.extend(
        k
        for k, missing in [
            ('no_camera', not s.camera),
            ('no_floor', m.ready['floor_there'] == 'bad'),
            ('no_people', not found),
        ]
        if missing
    )
    m.unsupported = scene_tools.outside(flow.bundle)


# what the tools remember about the scene as it was: also gone when an earlier version of the same shot comes back
TOOLS = (
    'resume_at',
    'inspecting',
    'edit_clock',
    'drawer',
    'restore_fix',
    'last_offset',
    'anchor',
    'invalid_line',
    'wipe',
    'wipe_image',
    'reference',
    'trail',
    'pins',
    'landmarks',
    'measure',
    'motion_review',
    'last_view',
    'play_range',
    'neighbors',
)


def opened(known):
    """A shot was opened, or an earlier version of it: the tools start afresh. known: its people, as in the shot's state"""
    m = model.now
    m.reset(TOOLS)
    m.local, m.actors = flow.job.state, known
    m.favorites, m.recent = (flow.settings().get(k, []) for k in ('favorites', 'recent'))
    wm = bpy.context.window_manager
    wm.studio_note, wm.studio_handle, wm.studio_proportion = '', 'hand_ik.L', 'all'
    wm.studio_event, wm.studio_offset = -1, 0  # -1: no frame marked yet
    wm.studio_bend = False
    wm.studio_support_l = wm.studio_support_r = wm.studio_target = ''
    wm.m3ds_from, wm.m3ds_to = bpy.context.scene.frame_start, bpy.context.scene.frame_end
    audit()


_steady = [None]  # (frame, part) the last tick saw: the poses next to it are looked at once it stays for a tick


def tick():
    m = model.now
    wm = bpy.context.window_manager
    if m.step == 3 and flow.job and wm.m3ds_ghosts and not (m.preview or m.holding or m.compare or m.issues):
        # it changes the frame twice: never while the tasker plays, drags or moves through the frames (only when they stopped)
        here = bpy.context.scene.frame_current, wm.studio_handle
        if here == _steady[0] and not flow._busy():
            from ..picture import sample_neighbors

            sample_neighbors()
        _steady[0] = here


def resume(id):
    m = model.now
    index = next((i for i, s in enumerate(m.shots) if s.name == id), None)
    if index is None:  # the shot remembered is not in jobs any more
        m.resume = ''
        flow.look_again()
        raise Stop(*TEXTS['shot_gone'], id)
    m.shot = index
    flow.go(flow.Going(id, flow.OPENING))  # first: opening looks whether somebody is on the way
    flow.open_shot()


# ---------- What the buttons do ----------


def _tools(context, arg):
    m = model.now
    m.reached = max(3, m.reached)
    work._to_work(arg, '')


def _swap(context, arg):
    m = model.now
    a, b = m.people[m.asked], m.people[int(arg)]
    a.name, b.name = b.name, a.name
    context.window_manager.m3ds_who = a.name
    m.guessed -= {a.object, b.object}  # the tasker looked and said who is who
    local(links=m.names(), guessed=sorted(m.guessed))
    storage.reconcile(flow.bundle, flow.job)


def _drawer(context, arg):
    model.now.drawer = '' if model.now.drawer == arg else arg


def _unclear(context, arg):
    """Looking at the poses: this one cannot be told"""
    record.keep_typed(context.window_manager, 'uncertain')
    work.compare_next(False)


def _revisit(context, arg):
    local(looked={})
    work.compare(False, every=True)


def _issue(context, arg):
    """The problem open now (0), or the next or last one that is not listed under another"""
    from ..ui import related, show_card

    m = model.now
    under = {v for group in related(m.cards).values() for v in group}
    ids = [i for i in range(len(m.cards)) if i not in under]
    if ids:
        m.card = ids[((ids.index(m.card) if m.card in ids else 0) + int(arg)) % len(ids)]
        m.step, m.issues, m.page = (3 if m.quick else 4), bool(m.quick), ''
        show_card()


def _shortcuts(context, arg):
    from ..ui import work_buttons

    work_buttons.issue_keys(arg)
    flow.keep(issue_keys=arg)


ACTIONS = {
    'resume': lambda context, arg: resume(arg),
    'audit': lambda context, arg: audit(),
    'tools': _tools,
    'swap': _swap,
    'drawer': _drawer,
    'unclear': _unclear,
    'expert': lambda context, arg: flow.keep(expert=arg == 'on'),
    'revisit': _revisit,
    'issue': _issue,
    'issue_step': lambda context, arg: review_tools.jump_issue(context, step=int(arg)),
    'issue_frame': lambda context, arg: review_tools.jump_issue(context, frame=int(arg)),
    'scan_motion': lambda context, arg: review_tools.inspect_motion(),
    'batch_feet': lambda context, arg: work.batch_feet(),
    'shortcuts': _shortcuts,
}
for _part in (copies, record, stills, limbs, timeline, props, framing):
    ACTIONS.update(_part.ACTIONS)


def dispatch(action, arg, context):
    ACTIONS[action](context, arg)


class M3DS_OT_desk(bpy.types.Operator):
    bl_idname, bl_label, bl_options = 'm3ds.desk', 'Studio', {'INTERNAL'}
    action: StringProperty()
    arg: StringProperty()

    @classmethod
    def description(cls, context, properties):
        key = 'tip_desk_' + properties.action
        return pick(TEXTS[key]) if key in TEXTS else ' '

    def invoke(self, context, event):
        if self.action in ('retain', 'revision', 'restore_revision'):
            title, message, go = (pick(TEXTS[f'ask_{self.action}{part}']) for part in ('', '_about', '_go'))
            return context.window_manager.invoke_confirm(
                self, event, title=title, message=message, confirm_text=go, translate=False
            )
        return self.execute(context)

    def execute(self, context):
        m = model.now
        if flow.working() or (
            m.preview and self.action not in ('range', 'loop', 'speed', 'stop', 'side', 'frame', 'zoom')
        ):
            return {'CANCELLED'}
        if (m.peek and self.action != 'back') or (m.inspecting and self.action != 'return'):
            return {'CANCELLED'}
        try:
            activity()
            dispatch(self.action, self.arg, context)
        except Stop as exc:
            flow.say(exc)
            return {'CANCELLED'}
        except (
            ValueError,
            OSError,
            RuntimeError,
            LookupError,
            TypeError,
            AttributeError,
            StopIteration,
            subprocess.SubprocessError,
        ) as exc:
            flow.say(
                Stop(
                    '操作没有完成，请检查详情。',
                    'Action could not be completed. See Details.',
                    f'{type(exc).__name__}: {exc}{flow.where(exc)}',
                )
            )
            return {'CANCELLED'}
        flow.redraw()
        return {'FINISHED'}


_props = []


def register():
    stills.register()
    for c in (M3DS_OT_desk, M3DS_MT_frames, M3DS_MT_swap):
        bpy.utils.register_class(c)
    skip = {'SKIP_SAVE'}
    properties = {
        k: StringProperty(options=skip, default=d)
        for k, d in {
            'note': '',
            'model_search': '',
            'handle': 'hand_ik.L',
            'proportion': 'all',
            'unit': 'm',
            'target': '',
            'support_l': '',
            'support_r': '',
            'anchor': '',
            'axis': 'z',
            'sort': 'all',
        }.items()
    }
    properties.update(
        world=FloatVectorProperty(size=3, options=skip, precision=3),
        uv=FloatVectorProperty(size=2, default=(0.5, 0.5), min=0, max=1, options=skip, precision=4),
        cm=FloatProperty(default=1, min=0.01, max=500, options=skip),
        angle=FloatProperty(default=5, min=0.1, max=90, options=skip),
        wipe=FloatProperty(default=0.5, min=0, max=1, options=skip),
        contrast=FloatProperty(default=0.8, min=0.05, max=1, options=skip),
        event=IntProperty(default=-1, min=-1, options=skip),
        offset=IntProperty(options=skip),
        lock=BoolProperty(options=skip),
        loop=BoolProperty(default=True, options=skip),
        bend=BoolProperty(default=False, options=skip),
        skip_keys=BoolProperty(default=False, options=skip),
    )
    for key, p in properties.items():
        setattr(bpy.types.WindowManager, 'studio_' + key, p)
        _props.append('studio_' + key)
    models.refresh(flow.bundle)


def unregister():
    stills.unregister()
    while _props:
        delattr(bpy.types.WindowManager, _props.pop())
    for c in (M3DS_MT_swap, M3DS_MT_frames, M3DS_OT_desk):
        bpy.utils.unregister_class(c)
