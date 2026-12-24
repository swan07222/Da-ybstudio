"""The rows and buttons the Work step and its pages are made of, and the answer to the last press."""

from __future__ import annotations

from .. import flow, model
from ..texts import t
from ..ui import BIG, button, paragraph
from ..work import desk
from ..work.editing import handle_name

# a button that opens a page -> the page
PAGE_OF = {
    'feet_on_floor': 'feet',
    'pin_foot': 'pin',
    'ready_poses': 'ready',
    'ready_part': 'ready_part',
    'copy_pose': 'copy',
    'match_lines': 'lines',
    'clip_fix': 'clip',
    'move_on_floor': 'place',
}


def big(layout, align=False):
    """A row as high as a tab"""
    row = layout.row(align=align)
    row.scale_y = BIG
    return row


def big_menu(layout, name, key, icon):
    big(layout).menu(name, text=t(key), icon=icon, translate=False)


def act(layout, key, what, arg='', **options):
    button(layout, key, 'm3ds.work', what=what, arg=str(arg), **options)


def menu_act(layout, key, what, arg=''):
    """The same press as a line of a menu"""
    op = layout.operator('m3ds.work', text=t(key), translate=False)
    op.what, op.arg = what, arg


def grid(layout, columns=2):
    return layout.grid_flow(row_major=True, columns=columns, even_columns=True, even_rows=True, align=False)


def pages(layout, keys):
    for key in keys:
        act(layout, key, 'page', PAGE_OF.get(key, key))


def choice(layout, wm, key):
    big(layout, True).prop(wm, key, expand=True, translate=False)


def tick(layout, wm, key, text):
    big(layout).prop(wm, key, text=t(text), translate=False)


def between(layout, wm):
    """From frame, to frame"""
    row = big(layout, True)
    row.prop(wm, 'm3ds_from', text=t('from_frame'), translate=False)
    row.prop(wm, 'm3ds_to', text=t('to_frame'), translate=False)


def radio(layout, options):
    """[(text, chosen, what, arg)]"""
    row = big(layout, True)
    for text, chosen, what, arg in options:
        op = row.operator('m3ds.work', text=text, icon='RADIOBUT_ON' if chosen else 'RADIOBUT_OFF', translate=False)
        op.what, op.arg = '' if chosen else what, arg


# an answer that says something could not be done -> the button to where it can: (the word on it, the tab)
WAY_OUT = {
    **dict.fromkeys(('nothing_under', 'no_seat'), ('pick_support', 'room')),
    **dict.fromkeys(('nothing_off', 'protected_motion', 'cannot_pose', 'range_short'), ('adjust_by_hand', 'people')),
    **dict.fromkeys(
        ('camera_still', 'camera_locked', 'need_landmarks', 'landmarks_disagree'), ('inspect_camera', 'camera')
    ),
}


def said(layout, context):
    """The answer to the last press"""
    if model.now.said:
        key, values = model.now.said
        box = layout.box()
        if key == 'pin_holds':  # the limb by its name, and the way out: the pin itself
            limb = handle_name(values['limb'])
            paragraph(box, context, t(key, limb=limb), inset=20)
            return act(box, '', 'unpin', values['limb'], text=t('unpin', limb=limb), icon='UNPINNED')
        paragraph(box, context, t(key, **values), inset=20)
        fact_notes(box, context, values)
        if flow.job and key in WAY_OUT:
            word, tab = WAY_OUT[key]
            desk.op(layout, 'tools', word, arg=tab)


def fact_notes(layout, context, facts):
    """What a change left alone or could not do: one line each"""
    for key, values in facts.get('notes') or []:
        paragraph(layout, context, '•  ' + t(key, **values), inset=20)


def tell_or(layout, context, key):
    """The answer to the last press, or else what to do here"""
    if model.now.said:
        said(layout, context)
    else:
        paragraph(layout, context, t(key))
