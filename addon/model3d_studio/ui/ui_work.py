"""The Work step: its three tabs, the preview of a change, the look at every pose and what Find problems found. Its pages are in
ui_pages.py. Draws model.now; work.py does."""

from __future__ import annotations

import time

from .. import cards, flow, model, work
from ..scene import models, scene_tools
from ..work import editing, desk
from ..icons import sign
from ..texts import pick, t
from ..ui import (
    ACTION,
    BIG,
    MAIN,
    _cached,
    button,
    card_list,
    count,
    do,
    folded,
    heading,
    notes_fold,
    paragraph,
    people_row,
)
from . import editing_ui
from .ui_ops import has_original
from .ui_pages import PAGES
from .ui_parts import (
    PAGE_OF,
    act,
    between,
    big_menu,
    fact_notes,
    grid,
    menu_act,
    pages,
    radio,
    said,
    tell_or,
    tick,
)


# ---------- Instead of the step ----------


def deciding(layout, context, m):
    """A change is shown: keep it or not"""
    p = m.preview
    facts = p.facts
    heading(layout, t('preview'))
    box = layout.box()
    if facts.get('per_actor'):
        for rig, frames in facts['per_actor'].items():
            paragraph(box, context, f'{rig} · {cards.frames_text(sorted(frames))}', inset=20)
    elif p.card and p.card.who:
        box.label(text=m.names().get(p.card.who, p.card.who), icon='USER', translate=False)
    paragraph(
        box,
        context,
        t(
            'did_' + p.key,
            frames=cards.frames_text(facts.get('shown') or facts.get('frames') or []),
            cm=f"{facts.get('cm', 0):.1f}",
            wide=f"{facts.get('wide', 0):.1f}",
            deep=f"{facts.get('deep', 0):.1f}",
        ),
        inset=20,
    )
    if facts.get('label'):
        paragraph(box, context, facts['label'], inset=20)
    if facts.get('limb'):
        paragraph(box, context, editing.handle_name(facts['limb']), inset=20)
    fact_notes(box, context, facts)
    paragraph(box, context, t('only_this'), inset=20)
    targets = work.preview_frames(p)
    if len(set(targets.values())) > 1:
        row = layout.row(align=True)
        for key, frame in targets.items():
            act(row, '', 'preview_frame', key, text=f"{t('preview_' + key)} {frame}")
    radio(
        layout,
        [
            (t('shown_before'), p.shown == 'before', 'preview_swap', ''),
            (t('shown_after'), p.shown == 'after', 'preview_swap', ''),
        ],
    )
    if p.size:
        act(layout, 'wider', 'preview_wider')
    if p.shown == 'after':
        act(layout, 'keep', 'preview_keep', main=True, text=t('keep_recheck' if p.card else 'keep'))
    else:
        act(layout, 'show_after', 'preview_swap', main=True)
    act(layout, 'drop', 'preview_drop')
    editing_ui.speed_controls(layout)
    if p.key in ('feet_on_floor', 'smooth', 'pin_foot', 'jitter'):
        between(layout, context.window_manager)
        desk.op(layout, 'range', *desk.pair('redo_range'))
    if p.key == 'contact':
        desk.op(layout, 'side', *desk.pair('side_view'))


def comparing(layout, context, m):
    """The poses one by one over the video"""
    c = m.compare
    heading(layout, t('compare'))
    paragraph(layout, context, t('compare_n', n=c['i'] + 1, of=len(c['frames']), frame=c['frames'][c['i']]))
    box = layout.box()
    for key in ('look_place', 'look_pose', 'look_camera'):
        paragraph(box, context, '•  ' + t(key), inset=20)
    radio(
        layout, [(t('view_' + how), work.looking_now() == how, 'looking', how) for how in ('over', 'beside', 'lines')]
    )
    act(layout, 'matches', 'compare_next', main=True)
    paragraph(layout, context, t('matches_not'))
    row = layout.row(align=True)
    for tab in ('people', 'room', 'camera'):
        act(row, 'differs_' + tab, 'compare_fix', tab)
    desk.prop(layout, 'note', *desk.pair('note'))
    desk.op(layout, 'unclear', 'cannot_tell')
    if len(c['frames']) > work.ASKED:
        layout.label(text=t('compare_set', n=c['i'] // 10 + 1, of=(len(c['frames']) + 9) // 10), translate=False)
    if c['i']:
        act(layout, 'one_back', 'compare_back')
    act(layout, 'compare_stop', 'compare_stop', icon='X')


# ---------- The step ----------


def page_title(page):
    key = next((key for key, target in PAGE_OF.items() if target == page), page)
    return t(_word(key))


def _word(key):
    """The text of a tool's name"""
    return 'hold_shift' if key == 'more_poses' else key


def step(layout, context, m):
    wm = context.window_manager
    if m.page not in PAGES:  # a page that is not there would leave the strip blank
        m.page = ''
    if m.page:
        act(layout, 'back', 'page', m.page, icon='BACK')
        if m.open_card:
            editing_ui.issue_link(layout, m.open_card)
        PAGES[m.page](layout, context, m, wm)
        said(layout, context)
        return
    top = layout.row()
    top.label(text=t('work'), translate=False)
    if m.quick:
        label = t('to_problems', n=len(m.to_fix)) if m.to_fix else t('quick_title')
        top.operator('m3ds.do', text=label, icon='ERROR' if m.to_fix else 'INFO', translate=False).what = 'issues'
    elif m.to_fix:
        top.operator('m3ds.step', text=t('to_problems', n=len(m.to_fix)), icon='ERROR', translate=False).n = 4
    notes_fold(layout, context, m)
    tabs = layout.row(align=True)
    tabs.scale_y = BIG
    tabs.prop(wm, 'm3ds_tab', expand=True, translate=False)
    if m.compare_left:
        c = m.compare_left
        act(layout, '', 'compare_go_on', text=t('compare_go_on', n=c['at'], of=c['of']), icon='LOOP_FORWARDS')
    editing_ui.tools(layout, context, m)
    {'people': tab_people, 'room': tab_room, 'camera': tab_camera}[wm.m3ds_tab](layout, context, m, wm)
    layout.separator()
    check_button(layout, context, m)
    advanced(layout, context, m, wm)


# ---------- One check button ----------


def quick_first(m):
    """Find problems comes first while the work changed since it was last checked or a problem is left: the final check is long and would
    not pass. Else the final check. The practice guide's button always wins"""
    from ..ui import coach_target

    return coach_target() != 'check_work' and (flow.changed() or bool(m.to_fix))


def check_key(m):
    """The words on the one check button: also what the line at the top names (ui_now)"""
    return 'quick_check' if quick_first(m) or not has_original() else 'check_work'


def poses_line(layout, context):
    """How many poses the final check asks about first, said before it is pressed"""
    if not flow.job or flow.job.video is None:
        return
    n = _cached('poses', (str(flow.job.folder), int(time.monotonic())), work.poses_to_compare)
    if n:
        paragraph(layout, context, t('poses_first', n=n))


def check_button(layout, context, m, main=True):
    """The one check button of a screen, with the other check and the last final check in the small menu beside it"""
    row = layout.row(align=True)
    left = row.column(align=True)
    key = check_key(m)
    if key == 'quick_check':
        act(left, 'quick_check', 'quick_check', main=main, icon='VIEWZOOM')
    else:
        main = main and not m.to_fix
        do(left, 'check_work', 'check', main=main, icon='CHECKMARK')
    arrow = row.column(align=True)
    arrow.scale_y = MAIN if main else ACTION
    arrow.menu('M3DS_MT_check', text='', icon='DOWNARROW_HLT')
    if key == 'check_work':
        poses_line(layout, context)


def check_menu(layout, context):
    m = model.now
    if not has_original():
        op = layout.operator('m3ds.original', text=t('add_video'), icon='FILE_MOVIE', translate=False)
        op.target = 'shot'
    elif quick_first(m):
        layout.operator('m3ds.do', text=t('check_work'), translate=False).what = 'check'
    else:
        menu_act(layout, 'quick_check', 'quick_check')
    if m.quick and m.result:
        menu_act(layout, 'full_result', 'full_result')


def advanced(layout, context, m, wm):
    """Advanced tools, last on the screen and folded until opened (it stays open or closed while Blender runs): adding or removing a
    person, the poses before and after, and the earlier saves. The drawers for exact work are added by a setting, and where is said"""
    box = folded(layout, wm, 'm3ds_advanced', t('adv'))
    if box is None:
        return
    if wm.m3ds_tab == 'people':
        pages(box, ('add_remove',))
        tick(box, wm, 'm3ds_ghosts', 'ghosts')
    act(box, 'earlier_short', 'page', 'earlier')
    if not flow.settings().get('expert'):
        return paragraph(box, context, t('expert_where', a=t('help'), b=t('settings')), inset=20)
    editing_ui.advanced(box, context, m)
    if wm.m3ds_tab == 'people':
        from ..scene import review_tools

        review_tools.draw_motion(box, context, m)


def tab_people(layout, context, m, wm):
    if len(m.people) > 1:
        people_row(layout, m, lambda i, p: p.name)
    elif m.people:
        paragraph(layout, context, m.people[0].name)
    else:
        tell_or(layout, context, 'nobody')
    rig = work.who()[1] if m.people else None
    if m.people:
        tell_or(layout, context, 'drag')
        if rig is None:  # the tools stay on screen, switched off, and the reason is there before anything is pressed
            paragraph(layout.box(), context, t('cannot_pose'), inset=20)
        else:  # what a tool can change: only this person
            row = layout.row()
            row.label(text='', icon='LOCKED')
            paragraph(row, context, t('only_one', who=m.people[min(m.asked, len(m.people) - 1)].name), inset=30)
    body = layout.column()
    body.enabled = rig is not None
    paragraph(body, context, t('drag_keys'))
    act(body, 'save_pose', 'save_pose', icon='KEYFRAME_HLT')
    g = grid(body)
    for key in shown_tools(m):  # the tools for the problems left; with none left, the four most used. The menu has all
        act(g, key, 'mirror_pose') if key == 'mirror_pose' else pages(g, (key,))
    big_menu(body, 'M3DS_MT_more_tools', 'more_tools', 'TOOL_SETTINGS')


# the menu of all tools of a person: by the problem they solve
TOOL_GROUPS = (
    ('grp_floor', ('feet_on_floor',)),
    ('grp_slide', ('pin_foot', 'smooth', 'walk')),
    ('grp_clip', ('clip_fix',)),
    ('grp_place', ('move_on_floor',)),
    ('grp_poses', ('copy_pose', 'mirror_pose', 'ready_poses', 'more_poses')),
)


def more_tools(layout, context):
    """The menu More tools. A tool that cannot be used now stays in it, switched off, and the reason is on top"""
    m = model.now
    rig = work.who()[1] if m.people else None
    if rig is None:
        layout.label(text=t('why_menu'), translate=False)
        layout.label(text=t('cannot_pose' if m.people else 'nobody'), translate=False)
    for i, (title, keys) in enumerate(TOOL_GROUPS):
        if i:
            layout.separator()
        layout.label(text=t(title), translate=False)
        col = layout.column()
        col.enabled = rig is not None
        for key in keys:
            if key == 'mirror_pose':  # done at once: it has no page
                menu_act(col, key, key)
            else:
                menu_act(col, _word(key), 'page', PAGE_OF.get(key, key))


# what each problem is fixed with, by hand
TOOL_FOR = {
    'feet_on_floor': 'feet_on_floor',
    'add_floor': 'feet_on_floor',
    'pin_foot': 'pin_foot',
    'smooth': 'smooth',
    'clip': 'clip_fix',
    'place': 'move_on_floor',
}
TOOL_FOR_ID = {
    'foot_slide': 'pin_foot',
    'contact': 'feet_on_floor',
    'floating': 'feet_on_floor',
    'floating_severe': 'feet_on_floor',
    'no_ground': 'feet_on_floor',
    'limb_snap': 'smooth',
    'limb_turn': 'smooth',
    'person_jump': 'smooth',
    'teleport': 'smooth',
    'alignment_iou': 'move_on_floor',
    'penetration': 'clip_fix',
    'penetration_implausible': 'clip_fix',
}


def shown_tools(m):
    """The tiles over More tools: only the tools that solve the problems still to fix (two at most), or the four most used"""
    fitting, solving = fitting_tools(m), {tool_for(c) for c in m.to_fix}
    return [k for k in fitting if k in solving][:2] or fitting[:4]


def tool_for(card):
    return TOOL_FOR.get(card.fix) or TOOL_FOR_ID.get(card.id)


def fitting_tools(m):
    found = [key for key in dict.fromkeys(map(tool_for, m.to_fix or m.cards)) if key]
    return found + [k for k in ('copy_pose', 'mirror_pose', 'ready_poses', 'feet_on_floor') if k not in found]


def tab_room(layout, context, m, wm):
    o = work.chosen()
    gone = work.removable() if not o else None
    if gone:  # a thing that is not moved by these tools (a model of parts, one that moves): it can still go
        box = layout.box()
        heading(box, gone.name)
        act(box, 'drop_thing', 'drop_thing', icon='TRASH')
        tell_or(layout, context, 'thing_about')
        return
    if o:
        box = layout.box()
        kind, named = o.get(scene_tools.KIND), models.name_of(flow.bundle, o) if o.get(models.MODEL) else None
        heading(box, pick(named) if named else t(kind) if kind else o.name)
        size = scene_tools.size_of(o)
        paragraph(box, context, t('thing_size', w=f'{size[0]:.2f}', d=f'{size[1]:.2f}', h=f'{size[2]:.2f}'), inset=20)
        g = grid(box)  # the everyday four; copy, place at the video and clip fix are in More
        act(g, 'turn_left', 'turn_thing', 15)
        act(g, 'turn_right', 'turn_thing', -15)
        act(g, 'thing_down', 'thing_down', icon='TRIA_DOWN_BAR')
        act(g, 'drop_thing', 'drop_thing', icon='TRASH')
        big_menu(box, 'M3DS_MT_thing', 'more', 'TRIA_DOWN')
        tell_or(layout, context, 'thing_about')
        act(layout, 'next_thing', 'next_thing')
        return
    tell_or(layout, context, 'room_about')
    act(
        layout,
        'ready_models',
        'page',
        'models',
        icon='ASSET_MANAGER',
        main=not any(o.get(models.MODEL) for o in context.scene.objects),
    )
    act(layout, 'make_room', 'page', 'make_room', icon='HOME')
    big_menu(layout, 'M3DS_MT_add_object', 'add_object', 'ADD')


PLACE_KINDS = ('floor', 'wall', 'box', 'stairs', 'table', 'chair', 'bed')


def add_object_menu(layout, context):
    for kind in PLACE_KINDS:
        layout.operator('m3ds.place', text=t(kind), translate=False).kind = kind
    layout.separator()
    menu_act(layout, 'more', 'page', 'more')


def thing_menu(layout, context):
    menu_act(layout, 'copy_thing', 'copy_thing')
    layout.operator('m3ds.place', text=t('thing_at_video'), translate=False).kind = 'spot:thing'
    menu_act(layout, 'clip_fix', 'page', PAGE_OF['clip_fix'])
    menu_act(layout, 'ready_models', 'page', 'models')


def tab_camera(layout, context, m, wm):
    tell_or(layout, context, 'camera_about')
    none = context.scene.camera is None
    locked = not none and bool(wm.studio_lock)
    if none:
        act(layout, 'cameras', 'page', 'cameras', main=True)
    if none or locked:  # the tools stay on screen, switched off, with the reason
        paragraph(layout.box(), context, t('why_camera_none' if none else 'why_camera_locked'), inset=20)
    tools = layout.column()
    tools.enabled = not (none or locked)
    pages(tools, ('match_lines',))
    pages(grid(tools), ('move_camera',) if none else ('move_camera', 'cameras'))
    act(tools, 'save_camera', 'save_camera')


# ---------- Find problems in Fix ----------


def quick(layout, context, m):
    """What Find problems found; after a fix, the problem before and after"""
    q, n = m.quick, len(m.to_fix)
    heading(layout, t('quick_title'))
    if q.get('saved'):
        paragraph(layout, context, t('quick_as_of', time=q['saved']))
    stale = flow.changed()
    if stale:
        paragraph(layout, context, t('stale', b=t('quick_check')))
    if q.get('card'):
        box, left = layout.box(), q['left']

        def level(c):
            return 'bad' if c.level == 'fail' else 'warn'

        heading(box, t('before') + pick(q['card'].title), sign(level(q['card'])))
        paragraph(box, context, pick(q['card'].text), inset=20)
        heading(box, t('after') + (pick(left.title) if left else t('gone')), sign(level(left) if left else 'good'))
        if left:
            paragraph(box, context, pick(left.text), inset=20)
        if q.get('added'):
            heading(box, t('new_findings', n=len(q['added'])), sign('warn'))
            for finding in q['added']:
                paragraph(box, context, pick(finding.title), inset=20)
        if m.restore_fix and m.restore_fix[1] == m.quick_stamp and not stale:  # a link in the box it undoes
            row = box.row()
            row.alignment = 'LEFT'
            desk.op(row, 'undo_fix', *desk.pair('undo_fix'), icon='LOOP_BACK', emboss=False)
    said(layout, context)
    heading(
        layout,
        count(n) if n else t('quick_notes' if m.cards else 'quick_0'),
        sign('bad' if n else 'good'),
    )
    card_list(layout, context, m)
    button(layout, 'manual_edit', 'm3ds.step', n=3)
    paragraph(layout, context, t('quick_about'))
    check_button(layout, context, m, main=stale or not n)
