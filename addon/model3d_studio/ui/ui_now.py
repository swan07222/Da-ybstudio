"""ui.py's line of what to do now, the guided first practice, and small rows the screens share."""

from __future__ import annotations

import bpy

from .. import flow, look, model, notes
from ..icons import sign
from ..texts import t
from .. import ui


# ---------- What to do now: one line at the top of the side strip, in bigger letters (picture.py draws it) ----------

NOW_SIZE = 17


def submit_now():
    """What to do with a task of a workspace; None for a shot that is none"""
    sending = flow.submit_state()
    if sending:
        changed = 'now_submit_changed' if flow.is_task(flow.job) else 'now_submit_changed_ask'
        said = {'sent': 'now_submitted', 'changed': changed, 'failed': 'now_submit_failed'}
        return said.get(sending['state'], 'now_submitting')
    if flow.is_task(flow.job):
        return 'now_submit' if flow.job.video is not None else 'now_submit_unchecked'
    return None


def now_text():
    """The one next thing to do, in a few words; in the first practice, with the step of the guide"""
    m = model.now
    if m.progress is not None or m.help or m.trouble or m.unfit:
        return ''
    return coach_text(m) if coach_step() else next_thing(m)


def left(m):
    """What is left to do on the open shot: (problems that must be fixed, requests of the reviewer that are not ticked)"""
    return len(m.to_fix), notes.left(ui.requests(m))


def words_of(key, n):
    """'1 problem', '3 problems': n of something, with its own words for one"""
    return t(key + ('_1' if n == 1 else ''), n=n)


def fix_n(key, problems, asked, **values):
    """Words about what is left ({what}: '2 problems', '1 problem and 3 reviewer requests'), with their own wording for one"""
    found = [words_of(k, n) for k, n in (('n_problems', problems), ('n_requests', asked)) if n]
    what = t('n_both', a=found[0], b=found[1]) if len(found) > 1 else found[0]
    return t(key + ('_1' if problems + asked == 1 else ''), what=what, **values)


def next_thing(m):
    """What to do now, by the step and what is on screen"""
    from . import ui_work

    n, asked = left(m)
    no_video = flow.job is not None and flow.job.video is None
    if m.asks_video:
        return t('now_video')
    if m.asks_same:
        return t('now_same')
    if m.peek:
        return t('now_look')
    if m.step == 1:
        return t('now_open' if m.shots else 'now_open_first')
    if m.step == 2:
        return t('now_name') if not m.all_named() else t('now_find', b=t('start_work'))
    if m.preview:
        if m.preview.shown == 'before':
            return t('now_before', b=t('show_after'))
        return t('now_keep', b=t('keep_recheck' if m.preview.card else 'keep'), c=t('drop'))
    if m.compare:
        return t('now_compare')
    check = t(ui_work.check_key(m))  # the check button the screen draws
    if m.step == 3 and not m.issues:
        if m.page in ui_work.PAGES:
            return ui_work.page_title(m.page)
        if n or asked:
            return fix_n('now_fix_n' if n else 'now_asked', n, asked, b=check)
        return t('now_work_no_video' if no_video else 'now_work', b=check)
    if no_video and not (m.issues and (n or flow.changed())):
        if asked and not flow.submit_state():
            return fix_n('now_asked', 0, asked, b=t('submit' if flow.is_task(flow.job) else 'quick_check'))
        return t(submit_now() or 'now_no_video')
    return after_check(m, n, asked, check)


def after_check(m, n, asked, check):
    """What to do with what Find problems or the final check found; check: the words on the check button"""

    def then(b):
        return fix_n('now_asked', 0, asked, b=b) if asked else t('now_final', b=b)

    if m.quick and m.issues:
        if flow.changed():
            return t('now_changed', b=check)
        return fix_n('now_quick_fix', n, asked) if n else then(check)
    if m.quick and n:
        return t('now_final', b=t('to_problems', n=n + asked))
    if m.quick or not m.result:
        return then(check)
    if flow.changed():
        return t('now_changed', b=t('check_again'))
    if m.result.get('outcome') == 'passed':
        if asked and not flow.submit_state():
            return fix_n('now_passed_asked', 0, asked)
        if m.practice:
            return t('practice_next')
        return t(submit_now() or ('now_passed_app' if flow.of_app(flow.job) else 'now_passed'), b=t('show_zip'))
    return fix_n('now_fix_n', n, asked, b=t('check_again')) if n else then(t('check_again'))


def coach_text(m):
    """The guide of the first practice says exactly which button, the light one"""
    target = coach_target()
    if target.startswith('fix_'):
        text = t('coach_fix', b=t(target))
    elif target == 'name':
        text = t('coach_name')
    else:
        text = t('coach_' + target, b=t('keep_recheck' if target == 'keep' and m.preview.card else target))
    return t('coach', i=coach_step(), of=COACH_STEPS) + text


def now_lines(context):
    text = now_text()
    return ui.wrap(text, context.region.width - look.px(48), NOW_SIZE) if text else []


def room_for_now(layout, context):
    """Space at the top of the strip, as tall as the line will be"""
    lines = now_lines(context)
    if lines:
        col = layout.column()
        col.scale_y = (len(lines) * NOW_SIZE * 1.45 + 18) / 24
        col.label(text='')


# ---------- The guided first practice: the button to press next is light, with an arrow ----------

COACH_STEPS = 7


def _coaching():
    m = model.now
    return m.practice and not flow.settings().get('coached')


def coach_target():
    """The key of the button the practice guide points at, or ''"""
    m = model.now
    if not _coaching() or m.progress is not None or m.help:
        return ''
    if m.step == 2:
        return 'start_work' if m.all_named() else 'name'
    if m.preview:
        return 'keep' if m.preview.shown == 'after' else ''
    if m.compare:
        return 'matches'
    if m.issues and m.quick and m.to_fix:
        card = m.open_card
        if card is None:
            return ''
        return 'fix_' + card.fix if m.shown and card.fix else 'show_me'
    if m.step in (3, 4) and not m.to_fix and m.quick:
        return 'check_work'
    return ''


def coach_step():
    target = coach_target()
    return {'name': 1, 'start_work': 2, 'show_me': 3, 'keep': 5, 'check_work': 6, 'matches': 7}.get(
        target, 4 if target.startswith('fix_') else 0
    )


def end_practice():
    """Leave the guided practice for the list of real shots; the guide does not come back by itself"""
    if model.now.preview:
        from .. import work

        work.preview_drop()
    if 'FINISHED' in bpy.ops.m3ds.step(n=1):
        coach_done()


def coach_done():
    if _coaching():
        flow.keep(coached=True)


def status_row(layout, text, status, icon):
    """Words on the left, the status with its sign on the right"""
    row = layout.row()
    row.label(text=text, translate=False)
    right = row.row()
    right.alignment = 'RIGHT'
    right.label(text=status, icon_value=sign(icon), translate=False)


def do(layout, key, what, **options):
    ui.button(layout, key, 'm3ds.do', what=what, **options)


def fold_row(layout, text, shown):
    """The line that opens or closes a part of the cards' page; gives the operator, for what it opens to be set"""
    row = layout.row()
    row.alignment = 'LEFT'
    icon = 'TRIA_DOWN' if shown else 'TRIA_RIGHT'
    return row.operator('m3ds.card', text=text, icon=icon, emboss=False, translate=False)


def details(layout, context, m, n, text, fold='details'):
    """The technical words, folded away. fold: 'details' for a card's, 'error_details' for an error's, so that opening one does
    not open the other"""
    shown = m.open == fold
    op = fold_row(layout, t('details'), shown)
    op.n, op.open = n, fold
    if shown:
        ui.paragraph(layout, context, text[-1200:], inset=20)


def people_row(layout, m, words):
    """One button per person"""
    # Avoid squeezing every name into one line on ensemble shots.
    labels = [words(i, p) for i, p in enumerate(m.people)]
    columns = 4 if all(label.isdecimal() for label in labels) else 2
    row = layout.grid_flow(row_major=True, columns=min(columns, len(labels)), even_columns=True, align=True)
    row.scale_y = ui.MAIN
    for i, label in enumerate(labels):
        row.operator(
            'm3ds.ask',
            text=label,
            depress=i == m.asked,
            icon='RADIOBUT_ON' if i == m.asked else 'RADIOBUT_OFF',
            translate=False,
        ).n = i
