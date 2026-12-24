"""What the desk draws: its buttons and words, copies waiting for a decision, Identify, the reviewer's notes, bookmarks."""

from __future__ import annotations

from statistics import median
import time

import bpy

from .. import flow, model
from ..scene import people
from ..texts import TEXTS, pick


def op(layout, action, zh, en=None, arg='', icon='NONE', main=False, emboss=True):
    """A button of the desk. zh, en: the two words, or zh alone: a key of the texts tables"""
    if en is None:
        zh, en = pair(zh)
    from ..ui import ACTION, MAIN

    if emboss:
        layout = layout.row(align=True)
        layout.scale_y = MAIN if main else ACTION
    item = layout.operator('m3ds.desk', text=pick([zh, en]), icon=icon, translate=False, depress=main, emboss=emboss)
    item.action, item.arg = action, str(arg)


def pair(key, **values):
    """(Chinese, English) of a key of the texts tables, for op, words and prop"""
    zh, en = TEXTS[key]
    return (zh.format(**values), en.format(**values)) if values else (zh, en)


def words(layout, zh, en):
    from ..ui import paragraph

    paragraph(layout, bpy.context, pick([zh, en]), inset=12)


def prop(layout, key, zh, en):
    layout.prop(bpy.context.window_manager, 'studio_' + key, text=pick([zh, en]), translate=False)


def recover(layout, context, m):
    """What waits for a decision: a check that was cut off, the copies kept of shots replaced by another version, and those versions"""
    backups = m.backups
    if m.cut or backups:
        box = layout.box()
        words(box, *pair('recover'))
        for name in m.cut:
            op(box, 'resume', *pair('reopen', shot=name), name)
        for stamp, path in backups[:3]:
            when = time.strftime('%Y-%m-%d %H:%M', time.localtime(stamp))
            op(box, 'restore_revision', *pair('restore_copy', shot=path.name, time=when), path.parent.name)
        if len(backups) > 3:
            op(box, 'backups', *pair('all_copies'))
    for j in m.incoming:
        box = layout.box()
        words(box, *pair('incoming', name=j.package))
        words(box, j.notes, j.notes)
        if not j.problem:
            key = j.folder.parent.name + '/' + j.package
            op(box, 'incoming', *pair('incoming_look'), key)
            if not (flow.bundle.jobs / j.package / 'work' / 'site.json').exists():
                op(box, 'revision', *pair('use_revision'), key)


def read_only(layout, context):
    words(layout, *pair('read_only_copy', name=model.now.peek))
    op(layout, 'back', 'back_to_shots', icon='BACK', main=True)


LIMBS = {'大臂': 'upper arm', '小臂': 'forearm', '大腿': 'thigh', '小腿': 'shin'}


def part_words(parts):
    """Body parts in the words of the language (people.PARTS are Chinese)"""
    english = [
        'torso'
        if p == people.TORSO
        else 'head'
        if p == people.HEAD
        else f"{'left' if p[0] == '左' else 'right'} {LIMBS.get(p[1:], p[1:])}"
        for p in parts
    ]
    return pick(['、'.join(parts), ', '.join(english)])


def inventory(layout, context):
    m = model.now
    if m.inventory:  # what the shot declared and what was measured: for those who look
        words(layout, *pair('declared_observed'))
        for msg in m.inventory:
            words(layout, msg, msg)
    for a in m.actors:
        text = f'{a["from"]} → {a["object"]} · {a["kind"]}'
        if 'off' in a:
            text += f' · {max(a["off"], a["low"]) * 100:.1f} cm'
        words(layout, text, text)
        if 'peak' in a:
            op(layout, 'jump', *pair('adv_biggest'), a['peak'])
    row = layout.row(align=True)
    op(row, 'tools', *pair('camera'), 'camera')
    op(row, 'tools', *pair('floor'), 'room')
    op(row, 'tools', *pair('people'), 'people')
    op(layout, 'audit', *pair('adv_refresh'))
    if flow.job and (flow.job.work_dir / 'before-preparation.blend').is_file():
        op(layout, 'original', *pair('adv_original'))
        op(layout, 'retain', *pair('adv_restore'))


def identify(layout, context):
    """Identify: the frame pickers and the swap, each in one menu; what the shot declared and what was found is in Advanced tools"""
    m = model.now
    if not flow.job:
        return
    for e in m.unsupported[:3]:
        words(layout, *pair('resolve_first', e=e))
    if m.people:
        row = layout.row(align=True)
        row.menu('M3DS_MT_frames', text=pick(pair('look_frames')), icon='IMAGE_DATA', translate=False)
        if len(m.people) > 1:
            row.menu('M3DS_MT_swap', text=pick(pair('swap_menu')), icon='ARROW_LEFTRIGHT', translate=False)
    reference(layout)


def frames_menu(layout):
    m = model.now
    op(layout, 'other_frame', 'other_frame')
    op(layout, 'crop', 'reference_crop')
    if m.length:
        layout.separator()
        for i, key in enumerate(('sample_start', 'sample_middle', 'sample_end')):
            op(layout, 'sample', key, arg=i)


def swap_menu(layout):
    m = model.now
    for i, p in enumerate(m.people):
        if i != m.asked:
            op(layout, 'swap', *pair('swap_with', n=i + 1, name=p.name), i)


class M3DS_MT_frames(bpy.types.Menu):
    bl_idname, bl_label = 'M3DS_MT_frames', 'Frames'

    def draw(self, context):
        frames_menu(self.layout)


class M3DS_MT_swap(bpy.types.Menu):
    bl_idname, bl_label = 'M3DS_MT_swap', 'Swap'

    def draw(self, context):
        swap_menu(self.layout)


def reference(layout):
    m = model.now
    if m.reference:
        icon, frame = m.reference
        layout.template_icon(icon_value=icon, scale=10)
        op(layout, 'clear_image', *pair('close_frame', n=frame))


def review_notes(layout, context, shot):
    """The reviewer's marks (pictures) and the one picture open"""
    for i, path in enumerate(shot.job.marks):
        op(layout, 'mark', path.name, path.name, i, 'IMAGE_DATA')
    reference(layout)


def review_status(layout, context, shot):
    """Each of the reviewer's notes: open / done / ask, and the frames it is about (folded in More)"""
    from ..scene.review_tools import note_key, note_range

    m = model.now
    for i, line in enumerate(x for x in shot.job.notes.splitlines() if x.strip()):
        key = note_key(line)  # by its words: a reviewer who adds a note does not move the marks of the others
        entry = m.local.get('notes', {}).get(key, {})
        words(layout, line, line)
        row = layout.row(align=True)
        zh, en = pair(('note_open', 'note_done', 'note_ask')[entry.get('status', 0)])
        op(row, 'note_status', f'{i + 1} {zh}', f'{i + 1} {en}', key)
        op(row, 'link_note', *pair('note_link'), key)
        frames = entry.get('range') or note_range(line, context.scene.frame_start, context.scene.frame_end)
        if frames:
            a, b = frames
            op(row, 'review_range', f'{a}–{b}', f'{a}–{b}', f'{a},{b}')
    if shot.notes[0]:
        from ..ui.ui_work import between

        between(layout, context.window_manager)


def bookmarks(layout):
    m = model.now
    prop(layout, 'note', *pair('bm_note'))
    row = layout.row(align=True)
    op(row, 'bookmark', *pair('bm_flag'))
    op(row, 'intent', *pair('bm_intent'))
    for i, item in enumerate(m.local.get('bookmarks', [])):
        label = f'{item["frame"]} · {item.get("who", "")} · {item["note"]}'
        row = layout.row(align=True)
        op(row, 'bookmark_jump', label, label, i)
        op(row, 'resolve', '', '', i, 'CHECKMARK' if not item.get('done') else 'LOOP_BACK')


def effort_panel(layout):
    m = model.now
    box = layout.box()
    words(box, *pair('effort_about'))
    if m.record_effort:
        op(box, 'effort', 'effort_stop')
        for key, rows in m.effort.items():
            if rows:
                value = f'{key} · {median(x[0] for x in rows):.1f}s · {sum(x[1] for x in rows)}/{len(rows)}'
                words(box, *pair('effort_median', value=value))
    else:
        op(box, 'effort', 'effort_start')
