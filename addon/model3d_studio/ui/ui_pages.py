"""The pages of the Work step: one for every tool. The step and its tabs are in ui_work.py; what the buttons do is in work.py."""

from __future__ import annotations

import time

from .. import cards, flow, versions, work
from ..scene import models, pose_tools, scene_tools
from ..scene.camera_numbers import CAMERA
from ..texts import pick, t
from ..ui import ACTION, BIG, _cached, button, paragraph
from ..work import desk
from ..work.editing import handle_name
from .ui_parts import act, between, choice, grid, pages, tick
from .work_buttons import ready_icon


def page_copy(layout, context, m, wm):
    act(layout, 'copy_now', 'copy_pose', main=not m.copied)
    if m.copied:
        paragraph(layout, context, t('copied_from', n=m.copied[1]))
        act(layout, 'paste_pose', 'paste_pose', main=True)


def page_feet(layout, context, m, wm):
    paragraph(layout, context, t('feet_about'))
    act(layout, 'this_frame', 'feet_here', main=True)
    act(layout, 'sit_on', 'sit_here')
    layout.separator()
    between(layout, wm)
    act(layout, 'these_frames', 'feet_range')


def page_pin(layout, context, m, wm):
    paragraph(layout, context, t('pin_about'))
    between(layout, wm)
    g = grid(layout)
    for key, bone in (
        ('foot_left', 'foot_ik.L'),
        ('foot_right', 'foot_ik.R'),
        ('hand_left', 'hand_ik.L'),
        ('hand_right', 'hand_ik.R'),
    ):
        act(g, key, 'pin', bone)


def page_ready(layout, context, m, wm, part=''):
    paragraph(layout, context, t('ready_about'))
    g = grid(layout, 3)  # a picture over each name
    for name in pose_tools.READY:
        cell = g.column(align=True)
        if icon := ready_icon(name):
            cell.template_icon(icon_value=icon, scale=3.6)
        act(cell, 'pose_' + name, 'ready_pose', name + part)


PART_NAMES = {
    'all': 'adv_whole',
    'upper': 'adv_upper',
    'lower': 'adv_lower',
    'R': 'adv_arm_r',
    'L': 'adv_arm_l',
    'legR': 'adv_leg_r',
    'legL': 'adv_leg_l',
}


def page_ready_part(layout, context, m, wm):
    """The same poses for the part of the body chosen in the precise tools: which one is said first"""
    paragraph(layout, context, t('part_only', part=t(PART_NAMES[wm.studio_proportion])))
    page_ready(layout, context, m, wm, ':part')


def page_walk(layout, context, m, wm):
    paragraph(layout, context, t('walk_about'))
    between(layout, wm)
    button(layout, 'walk_to', 'm3ds.place', main=True, kind='walk')


def page_smooth(layout, context, m, wm):
    paragraph(layout, context, t('jitter_about'))
    between(layout, wm)
    act(layout, 'jitter', 'smooth_jitter', main=True)
    layout.separator()
    paragraph(layout, context, t('smooth_about'))
    act(layout, 'smooth_even', 'smooth_range')


def page_more_poses(layout, context, m, wm):
    pages(layout, ('hold',))
    paragraph(layout, context, t('shift_about'))
    g = grid(layout)
    desk.op(g, 'single', 'frame_earlier', arg=-1)
    desk.op(g, 'single', 'frame_later', arg=1)
    act(layout, 'drop_pose', 'drop_pose')
    layout.separator()
    paragraph(layout, context, t('reach_about'))
    choice(layout, wm, 'm3ds_reach')
    tick(layout, wm, 'm3ds_ghosts', 'ghosts')


def page_hold(layout, context, m, wm):
    paragraph(layout, context, t('hold_about', n=context.scene.frame_current))
    between(layout, wm)
    act(layout, 'hold', 'hold_pose', main=True)


def page_add_remove(layout, context, m, wm):
    paragraph(layout, context, t('add_about'))
    button(layout, 'add_person', 'm3ds.place', main=True, kind='person')
    if m.people:
        layout.separator()
        name = m.people[min(m.asked, len(m.people) - 1)].name
        paragraph(layout, context, t('remove_about', who=name))
        act(layout, 'remove_person', 'remove_person', text=t('remove_person', who=name))


def page_make_room(layout, context, m, wm):
    paragraph(layout, context, t('make_room_about'))
    col = layout.column(align=True)
    col.scale_y = BIG
    for i, key in enumerate(('room_width', 'room_depth', 'room_height')):
        col.prop(wm, 'm3ds_room', index=i, text=t(key), translate=False)
    tick(layout, wm, 'm3ds_door', 'door')
    tick(layout, wm, 'm3ds_window', 'window')
    act(layout, 'make_room', 'make_room', main=True)


def page_models(layout, context, m, wm):
    """Ready-made models with their pictures: a press, then a click on the floor puts one there"""
    paragraph(layout, context, t('models_about'))
    shelves = layout.grid_flow(
        row_major=True, columns=3, even_columns=True, align=True
    )  # twelve shelves: four rows of three
    shelves.scale_y = BIG
    shelves.prop(wm, 'm3ds_models', expand=True, translate=False)
    search = layout.row()
    search.scale_y = ACTION
    search.prop(wm, 'studio_model_search', icon='VIEWZOOM', text=t('model_search'), translate=False)
    row = layout.row(align=True)
    for key in ('all', 'favorites', 'recent'):
        desk.op(row, 'catalog', 'catalog_' + key, arg=key, main=wm.studio_sort == key)
    own, query = wm.m3ds_models == 'own', wm.studio_model_search.strip().casefold()
    found = _found_models(m, wm, query)
    if own:
        row = layout.row(align=True)
        for unit in ('m', 'cm', 'mm'):
            desk.op(row, 'unit', unit, unit, unit, main=wm.studio_unit == unit)
    if m.staged:
        dims = ' × '.join(f'{n:.3g}' for n in m.staged[1]['size']) + ' m'
        desk.words(layout, dims, dims)
        row = layout.row(align=True)
        desk.op(row, 'approve_model', 'accept_scale', main=True)
        desk.op(row, 'discard_model', 'discard_model')
    if found and not own:
        paragraph(layout, context, t('models_count', n=len(found)))
    g = grid(layout, 3)
    for x in found:
        _model_cell(g.column(align=True), m, x)
    if not found and (query or not own):
        paragraph(layout, context, t('no_model_matches'))
    if own:
        if not found and not query:
            paragraph(layout, context, t('no_own_models'))
        if models.removed:
            text = t('undo_remove_model', name=models.removed[1])
            layout.operator('m3ds.undo_remove_model', text=text, icon='LOOP_BACK', translate=False)
        layout.operator('m3ds.add_model', text=t('add_model'), icon='IMPORT', translate=False)
        paragraph(layout, context, t('add_model_about'))


def _model_cell(cell, m, x):
    """One model: its picture, its name to put it down with, its size, and what else can be done with it"""
    if x['thumb']:
        cell.template_icon(icon_value=models.icon(x), scale=4.2)
    row = cell.row(align=True)
    row.scale_y = ACTION
    row.operator('m3ds.place', text=pick(x['name']), translate=False).kind = 'model:' + x['id']
    if x.get('size'):
        cell.label(text='×'.join(f'{v:.1f}' for v in x['size']) + ' m', translate=False)  # width × depth × height
    sub = cell.row(align=True)
    desk.op(sub, 'favorite', '', '', x['id'], 'SOLO_ON' if x['id'] in m.favorites else 'SOLO_OFF')
    if work.chosen():
        desk.op(sub, 'replace', 'replace_model', arg=x['id'])
    if x['where'] == 'own':
        row.operator('m3ds.remove_model', text='', icon='X', translate=False).id = x['id']


def _found_models(m, wm, query):
    """The models of the page, filtered once per change of the choices, not on every redraw"""
    group, sort = wm.m3ds_models, wm.studio_sort
    ids = tuple(getattr(m, sort, ())) if sort != 'all' else ()
    every = models.found(flow.bundle)
    key = (id(every), len(every), group, sort, ids, query)
    return _cached('models', key, lambda: _models(every, group, sort, ids, query)) or []


def _models(every, group, sort, ids, query):
    """The models of the page: of the shelf (all, favourites or recent), or, when a name is looked for, of every shelf"""
    if sort != 'all':
        found = sorted((x for x in every if x['id'] in ids), key=lambda x: ids.index(x['id']))
    else:
        found = [
            x
            for x in every
            if (x['where'] == 'own') == (group == 'own') and (group == 'own' or query or x['group'] == group)
        ]
    return [x for x in found if query in ' '.join([x['id'], *x['name']]).casefold()]


def page_clip(layout, context, m, wm):
    """A body inside a thing (or inside another person): how deep, on which frames, and the ways out"""
    info = m.clip
    if not info:
        paragraph(layout, context, t('clip_none'))
        act(layout, 'clip_again', 'clip_measure', icon='VIEWZOOM')
        return
    names = m.names()
    who = names.get(info['mover']) or info['mover']
    other = names.get(info['other']) or info['other'] or work.thing_name(info['thing'])
    box = layout.box()
    if not info['frames']:
        paragraph(
            box,
            context,
            t('clip_open' if info['open'] else 'clip_clear', who=who, thing=other or info['thing']),
            inset=20,
        )
    else:
        paragraph(
            box,
            context,
            t(
                'clip_found',
                who=who,
                thing=other or info['thing'],
                frames=cards.frames_text(info['frames']),
                worst=info['worst'],
                cm=f"{info['cm']:.1f}",
            ),
            inset=20,
        )
        act(box, '', 'goto', info['worst'], text=t('clip_worst', n=info['worst']), icon='VIEWZOOM')
    if info['frames']:
        if info['other']:
            act(layout, '', 'clip_person', 'other', main=True, text=t('clip_person', who=other))
            act(layout, '', 'clip_person', 'mover', text=t('clip_person', who=who))
        else:
            if info['still']:
                act(layout, 'clip_thing', 'clip_thing', main=True)
            act(layout, '', 'clip_person', 'mover', main=not info['still'], text=t('clip_person', who=who))
            if info['limb']:
                act(layout, '', 'clip_person', 'limb', text=t('clip_limb', limb=handle_name(info['limb'])))
        paragraph(layout, context, t('clip_about'))
    act(layout, 'clip_again', 'clip_measure', icon='FILE_REFRESH')


def page_place(layout, context, m, wm):
    """A person in another place than in the video: drag, arrows, or a click on the feet in the video"""
    paragraph(layout, context, t('place_about'))
    if work.looking_now() != 'over' or wm.m3ds_view != 'camera':
        act(layout, 'view_over', 'looking', 'over', icon='IMAGE_BACKGROUND')
    card = m.open_card if m.open_card and m.open_card.id in ('alignment_iou', 'alignment_unverified') else None
    # the key poses are looked for in every person's keys: once a second at most, not on every redraw
    frames = (
        card.frames
        if card and card.frames
        else _cached('look_frames', (str(flow.job and flow.job.folder), int(time.monotonic())), work.look_frames) or []
    )[:12]
    if frames:
        paragraph(layout, context, t('place_frames'))
        g = layout.grid_flow(row_major=True, columns=6, even_columns=True, align=True)
        for f in frames:
            act(g, '', 'goto', f, text=('● ' if f == context.scene.frame_current else '') + str(f))
    choice(layout, wm, 'm3ds_place')
    button(layout, 'place_click', 'm3ds.place', main=True, kind='spot:person', icon='RESTRICT_SELECT_OFF')
    g = grid(layout)
    for way, icon in (('left', 'TRIA_LEFT'), ('right', 'TRIA_RIGHT'), ('near', 'TRIA_DOWN'), ('far', 'TRIA_UP')):
        act(g, 'nudge_' + way, 'nudge_person', way, icon=icon)
    paragraph(layout, context, t('turn_about'))
    g = grid(layout)
    for way, icon in (('left', 'LOOP_BACK'), ('right', 'LOOP_FORWARDS')):
        act(g, 'person_' + way, 'turn_person', way, icon=icon)
    layout.separator()
    paragraph(layout, context, t('place_drag'))
    g = grid(layout)
    pages(g, ('copy_pose',))
    act(g, 'fix_compare', 'fix', 'compare')


def page_more(layout, context, m, wm):
    g = grid(layout)
    for kind in ('ground', 'ramp', 'sofa', 'counter', 'car', 'tree'):
        button(g, kind, 'm3ds.place', kind=kind)


def _span(layout, context, wm):
    """A moving camera: is the whole shot corrected, or only what is near"""
    camera = context.scene.camera
    if camera and scene_tools.is_moving(camera):
        choice(layout, wm, 'm3ds_span')


def page_lines(layout, context, m, wm):
    for key in ('lines_1', 'lines_2', 'lines_3'):
        paragraph(layout, context, t(key))
    _span(layout, context, wm)
    desk.op(layout, 'match', 'preview_match', main=True)
    act(layout, 'lines_again', 'start_lines')
    _camera_back(layout, context)


def page_move_camera(layout, context, m, wm):
    paragraph(layout, context, t('move_about'))
    _span(layout, context, wm)
    col = layout.column(align=True)
    col.scale_y = BIG
    for key in CAMERA:
        col.prop(wm, 'm3ds_cam_' + key, text=t('cam_' + key), translate=False)
    _camera_back(layout, context)


def _camera_back(layout, context):
    """The camera of the shot file, on this frame or on all of them"""
    layout.separator()
    paragraph(layout, context, t('camera_back_about'))
    g = layout.column()
    act(g, 'camera_back_here', 'camera_back', 'here', icon='LOOP_BACK')
    act(g, 'camera_back_all', 'camera_back', 'all', icon='FILE_REFRESH')


def page_cameras(layout, context, m, wm):
    paragraph(layout, context, t('cameras_about'))
    for o in context.scene.objects:
        if o.type == 'CAMERA':
            act(
                layout,
                'cameras',
                'use_camera',
                o.name,
                text=o.name,
                icon='RADIOBUT_ON' if o == context.scene.camera else 'RADIOBUT_OFF',
            )
    act(layout, 'add_camera', 'add_camera')


def page_earlier(layout, context, m, wm):
    paragraph(layout, context, t('earlier_about'))
    desk.op(layout, 'snapshot', *desk.pair('backup_now'))
    # the folder of versions is listed every two seconds at most (a version is made beside the window after a save)
    found = (
        _cached(
            'earlier',
            (str(flow.job and flow.job.folder), m.saved, int(time.monotonic() / 2)),
            lambda: [(p.name, versions.title(flow.job, p)) for p in versions.all_of(flow.job)] if flow.job else [],
        )
        or []
    )
    if not found:
        paragraph(layout, context, t('earlier_none'))
    for name, title in found:
        act(layout, 'earlier', 'go_back', name, text=title)


PAGES = {
    'copy': page_copy,
    'feet': page_feet,
    'pin': page_pin,
    'ready': page_ready,
    'ready_part': page_ready_part,
    'walk': page_walk,
    'smooth': page_smooth,
    'more_poses': page_more_poses,
    'hold': page_hold,
    'add_remove': page_add_remove,
    'make_room': page_make_room,
    'more': page_more,
    'models': page_models,
    'lines': page_lines,
    'move_camera': page_move_camera,
    'cameras': page_cameras,
    'earlier': page_earlier,
    'clip': page_clip,
    'place': page_place,
}
