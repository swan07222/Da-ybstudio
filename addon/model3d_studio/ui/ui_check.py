"""ui.py's step 2, Prepare, and the check: its result, the problem cards, Help and the progress of a check."""

from __future__ import annotations

import os
import time

from .. import cards, flow, look, texts
from ..icons import sign
from ..texts import pick, t
from .. import ui


def prepare(layout, context, m):
    wm = context.window_manager
    unnamed = [i for i, p in enumerate(m.people) if not p.name]
    ui.heading(layout, t('prepare'))
    from . import ui_work
    from ..work import desk

    ui_work.said(layout, context)  # the final check sends the tasker here, and says why

    box = layout.box()
    for key, state in m.ready.items():  # what is wrong; all of them in Advanced tools
        if state == 'good' and not wm.m3ds_id_advanced:
            continue
        ui.status_row(box, t(key), t({'good': 'ok', 'warn': 'look', 'bad': 'missing'}[state]), state)
    if m.people:
        good = m.all_named()
        ui.status_row(
            box,
            t('names'),
            t('ok') if good else t('to_answer', n=len(unnamed)) if unnamed else t('look'),
            'good' if good else 'warn',
        )
    for key in m.lacks:
        ui.paragraph(layout, context, lack(m, key))
    unknown = m.unknown_people
    for found in unknown:  # what a person needs and what was found, not only that the tool cannot read it
        ui.paragraph(
            layout,
            context,
            t('unknown_person', name=found['name'], n=found['found'], missing=desk.part_words(found['missing'])),
        )
    if unknown or any(key in m.lacks for key in ('kept', 'no_people')):
        ui.do(
            layout, 'help_for_coordinator', 'help_file_blend', icon='HELP'
        )  # one action when the tool cannot go on by itself
        helped(layout, context, m)
    ui.notes_fold(layout, context, m)
    if m.people:
        layout.separator()
        ui.heading(layout, t('who'))
        if len(m.people) > 1:
            ui.paragraph(layout, context, t('person_n', n=m.asked + 1, of=len(m.people)))
            ui.people_row(layout, m, lambda i, p: str(i + 1))
        ui.paragraph(layout, context, t('describe'))
        if m.people[min(m.asked, len(m.people) - 1)].object in m.guessed:
            ui.paragraph(layout, context, t('name_guessed'))
        row = layout.row()
        row.scale_y = ui.BIG
        row.prop(wm, 'm3ds_who', text='', icon='FORWARD' if ui.coach_target() == 'name' else 'NONE', translate=False)
    desk.identify(layout, context)
    ui.button(layout, 'play_video', 'm3ds.play', icon='PLAY')
    if not ui._coaching():  # the first practice shows only what it needs. Side by side is in the top bar
        ui.people_tools(layout, context, m)
        checks = ui.folded(
            layout, wm, 'm3ds_id_advanced', t('adv')
        )  # the shot checks: camera, floor, people, the original rigs
        if checks is not None:
            desk.inventory(checks, context)
    layout.separator()
    if m.same_names():
        ui.blocked(layout, 'names_same')
    elif not unnamed:
        ui.do(layout, 'start_work' if m.people else 'open_work', 'begin_work', main=True)
    elif m.people[m.asked].name:
        ui.button(layout, 'next_person', 'm3ds.ask', main=True, n=next((i for i in unnamed if i > m.asked), unnamed[0]))
    else:
        ui.blocked(layout, 'name_first')


_seen = {}


def _cached(name, key, make):
    """What is read from the disk for a screen is read once per change, not once per redraw (a job's state file is read afresh each time)"""
    if _seen.get(name, (object(), None))[0] != key:
        try:
            value = make()
        except OSError:
            value = None
        _seen[name] = (key, value)
    return _seen[name][1]


def _history_line(m):
    """'Your checks: 2 -> 4 -> 4.5 (+0.5)': the scores of this shot's checks so far, from two on"""
    job = flow.job
    if not (job and m.result):
        return ''
    from .. import checks

    scores = (
        _cached(
            'history', (str(job.folder), m.result.get('started'), m.result.get('score')), lambda: checks.history(job)
        )
        or []
    )
    if len(scores) < 2:
        return ''
    line = ' → '.join(f'{s:g}' for s in scores)
    return t('history', list=line + (f'  ({scores[-1] - scores[-2]:+g})' if scores[-1] != scores[-2] else ''))


# of m.lacks: what still matters after Identify, which may be skipped
VIDEO_WARNINGS = ('video_sideways', 'other_length')


def lack(m, key):
    return t(key, **({'a': m.length[0], 'b': m.length[1]} if key == 'other_length' else {}))


def video_warnings(layout, context, m):
    """On Fix and Finish: what is wrong with the video"""
    found = [key for key in VIDEO_WARNINGS if key in m.lacks]
    if not found:
        return
    box = layout.box()
    ui.heading(box, t('video_note'), sign('warn'))
    for key in found:
        ui.paragraph(box, context, lack(m, key), inset=20)


def recovered_box(layout, context, m):
    """The work file was gone and an earlier save took its place: stays until it is closed"""
    box = layout.box()
    ui.heading(box, t('recovered_title'), sign('warn'))
    ui.paragraph(box, context, t('work_recovered'), inset=20)
    ui.do(box, 'close_trouble', 'close_recovered')


def helped(layout, context, m, inset=0):
    """Where the help file just made is"""
    if m.helped:
        ui.paragraph(layout, context, t('help_made', file=m.help_path or m.helped), inset=inset)
        ui.do(layout, 'show_folder', 'help_folder')


def trouble_box(layout, context, m):
    """Why the last thing did not work: what happened and what to do (the words of the message), then the ways out: try again, a help
    file for the coordinator, or close it. For the strip's panel to draw in place of its own box"""
    box = layout.box()
    ui.heading(box, t('trouble'), sign('bad'))
    ui.paragraph(box, context, pick(m.trouble['text']), inset=20)
    if m.trouble.get('retry') == 'save':
        ui.do(box, 'try_again', 'retry_save', main=True)
    if not m.help:
        ui.paragraph(box, context, t('trouble_help'), inset=20)
        ui.do(box, 'fix_help_file', 'help_file')
        helped(box, context, m, inset=20)
    if m.trouble['details']:
        ui.details(box, context, m, m.card, m.trouble['details'], 'error_details')
    ui.do(box, 'close_trouble', 'close_trouble')


def passed_block(layout, context, m, result):
    """The check passed and the ZIP is made: what it is, then the one thing to do next"""
    if m.practice:  # the line at the top says what comes next
        ui.heading(layout, t('practice_done'), sign('good'))
        ui.button(layout, 'choose_real', 'm3ds.step', main=True, n=1)
        return
    job = flow.job
    ui.heading(layout, t('zip_ready'), sign('good'))
    score = result.get('score')
    line = t(
        'zip_line',
        zip=result.get('zip') or (job.package + '.zip' if job else ''),
        size=f"{result.get('zip_bytes', 0) / 1e6:.1f}",
    )
    ui.paragraph(
        layout,
        context,
        line + (f"  ·  {t('score_of', n=f'{score:g}')}" if isinstance(score, (int, float)) else ''),
        inset=12,
    )
    if not job:
        return
    task = submit_part(layout, context, m, 'submit_about')
    app = flow.of_app(job)  # uploaded there, as the line at the top says: the folder is not what comes next
    if not task:
        ui.paragraph(layout, context, t('now_passed_app' if app else 'zip_where'))
    ui.do(layout, 'show_zip', 'folder', main=not (task or app), icon='FILE_FOLDER')
    box = ui.folded(layout, context.window_manager, 'm3ds_fold_export', t('export_fold'))
    if box is not None:
        ui.button(box, 'export_blend', 'm3ds.export', icon='EXPORT', kind='.blend')
        ui.button(box, 'export_fbx', 'm3ds.export', kind='.fbx')
    ui.button(layout, 'open_next', 'm3ds.step', n=1)


def finish_details(layout, context, m, result):
    """The checker's own words about this check and the version of the work that was checked, folded away"""
    from .. import storage

    text = ''
    if m.open == 'zipdetails':
        text = f"{flow.job.package} · {result.get('outcome')} · {storage.revision(m.checked_stamp)}"
    ui.details(layout, context, m, m.card, text, 'zipdetails')


def compare_video_button(layout, context, m):
    """Make the comparison video at any time, checked or not"""
    if not flow.job:
        return
    ui.do(layout, 'make_compare_video', 'compare_video', icon='FILE_MOVIE')
    if m.compare_video:
        name = 'compare/' + os.path.basename(m.compare_video)
        ui.paragraph(layout, context, t('compare_video_made', file=name), inset=20)


def submit_part(layout, context, m, about):
    """Finish and submit, for a task of a workspace → drawn. What the Studio window says about sending it is shown, never a guess"""
    sending, task = flow.submit_state(), flow.is_task(flow.job)
    if not task and not sending:
        return False
    if not sending:
        ui.paragraph(layout, context, t(about))
        ui.do(layout, 'submit', 'submit', main=True, icon='EXPORT')
        return True
    state = sending['state']
    ui.heading(
        layout, t('submit_' + state), sign({'sent': 'good', 'changed': 'warn', 'failed': 'bad'}.get(state, 'none'))
    )
    # what was sent can be sent again only while the shot is this person's task
    words = 'submit_changed_ask' if state == 'changed' and not task else f'submit_{state}_about'
    ui.paragraph(layout, context, pick([sending['zh'], sending['en']]) or t(words))
    if task and state in ('sent', 'changed', 'failed'):
        ui.do(layout, 'submit_again', 'submit', main=state != 'sent', icon='EXPORT')
    return True


def check(layout, context, m):
    from . import ui_work

    unchecked = m.step == 4 and flow.job and flow.job.video is None
    if (
        unchecked or not m.to_fix
    ):  # else they stand after the problems (card_list): the highlighted button of the first one stays on screen
        ui.notes_box(layout, context, m)
    if m.quick and m.step != 4:
        ui_work.quick(layout, context, m)
    elif unchecked:
        ui.no_video(layout, context)
        ui_work.act(layout, 'quick_check', 'quick_check', main=not flow.is_task(flow.job))
        submit_part(layout, context, m, 'submit_unchecked')
    elif m.quick:
        before_final(layout, context, m)
    else:
        final(layout, context, m)


def before_final(layout, context, m):
    """Finish, while the problems on screen are those of Find problems: the final check is still to be made"""
    from . import ui_work

    ui.heading(layout, t('finish_title'))
    ui.paragraph(layout, context, t('quick_about'))
    if m.to_fix:
        ui.do(layout, 'to_problems', 'issues', text=t('to_problems', n=sum(ui.left(m))), main=True)
    ui_work.check_button(layout, context, m, main=not m.to_fix)
    compare_video_button(layout, context, m)


def final(layout, context, m):
    """The final check: what happened to the last one, its result, the problems and the score"""
    from . import ui_work

    ui_work.said(layout, context)
    result = m.result or {}
    outcome, old = result.get('outcome'), flow.changed()
    before_result(layout, context, m, outcome)
    if not outcome:
        ui.heading(layout, t('not_checked'))
        ui.paragraph(layout, context, t('not_checked_about'))
        ui_work.check_button(layout, context, m)
        compare_video_button(layout, context, m)
        return
    again = old or outcome == 'unfinished'  # the result does not count for the work as it is now
    if old:
        ui.paragraph(layout, context, t('stale', b=t('check_again')))
    if outcome == 'unfinished':
        unfinished(layout, context, m, result)
    elif outcome == 'passed' and not old:
        passed_block(layout, context, m, result)
    if again:
        ui.do(layout, 'check_again', 'check', main=True)
        ui_work.poses_line(layout, context)
    card_list(layout, context, m, '' if outcome == 'unfinished' else t('quick_notes' if m.cards else 'count_0'))
    score_box(layout, context, m)
    if outcome == 'passed':
        ui.paragraph(layout, context, t('no_proof'))
    if flow.job:
        marks(layout, context, m)
    if not again:
        ui.do(layout, 'check_again', 'check')
    if outcome == 'problems':
        ui.paragraph(layout, context, t('zip_blocked'))  # a plain line, not a button: it has nothing to press
    compare_video_button(layout, context, m)
    if flow.job and outcome != 'unfinished' and not m.practice:
        finish_details(layout, context, m, result)


def before_result(layout, context, m, outcome):
    """What is said over the result: notes still open, a check that was cancelled or could not run"""
    if flow.job and outcome:
        v = sum(1 for x in m.local.get('bookmarks', []) if not x.get('done') and x.get('kind') != 'intent')
        if v:
            ui.paragraph(layout, context, t('flags_open', n=v), inset=12)
    if m.cancelled:
        ui.paragraph(layout, context, t('was_cancelled'))
    if m.failed:  # a later check could not run: the result below is the one before it, and still counts
        box = layout.box()
        ui.heading(box, t('later_failed'), sign('warn'))
        ui.paragraph(box, context, pick([m.failed['zh'], m.failed['en']]), inset=20)
        if outcome:
            ui.paragraph(box, context, t('later_failed_about'), inset=20)


def unfinished(layout, context, m, result):
    """The check could not look at everything: why, in its own words"""
    ui.heading(layout, t('unfinished'), sign('bad'))
    ui.paragraph(layout, context, pick([result['zh'], result['en']]) if result.get('zh') else t('left_out'))
    more = result.get('details') or '  '.join(result.get('left_out') or [])
    if more:
        ui.details(layout, context, m, m.card, more, 'error_details')


def score_box(layout, context, m):
    """The score of the check and its parts"""
    points, total = cards.score(m.report or {})
    if total is None:
        return
    box = layout.box()
    ui.heading(box, t('score', n=f'{total:g}'))
    history = _history_line(m)
    if history:
        ui.paragraph(box, context, history, inset=20)
    columns = (
        2 if context.region.width >= look.px(430) else 1
    )  # "Scene and camera" has no room in half of a narrower strip
    grid = box.grid_flow(row_major=True, columns=columns, even_columns=True, align=False)
    for part, got in points:
        if got is not None:
            ui.status_row(grid, t(part), f'{got:g}', 'good' if got >= 5 else 'warn' if got >= 4 else 'bad')
    ui.paragraph(box, context, t('score_legend'), inset=20)


def marks(layout, context, m):
    """The tasker's own notes on frames, and looking at every pose again: one fold, closed until opened"""
    from ..work import desk

    n = sum(1 for x in m.local.get('bookmarks', []) if not x.get('done'))
    box = ui.folded(layout, context.window_manager, 'm3ds_marks', t('marks_fold', n=n) if n else t('marks_fold_0'))
    if box is None:
        return
    desk.bookmarks(box)
    desk.op(box, 'revisit', 'revisit')


def related(cards_):
    """{i of a must-fix card: [j of warnings about the same person with the same fix]}: shown inside it, never left out"""
    found = {}
    for j, c in enumerate(cards_):
        if c.level != 'warn' or not c.fix or not c.who:
            continue
        i = next(
            (
                i
                for i, f in enumerate(cards_)
                if f.level == 'fail'
                and f.who == c.who
                and f.fix == c.fix
                and f.part == c.part
                and set(f.frames).intersection(c.frames)
            ),
            None,
        )
        if i is not None:
            found.setdefault(i, []).append(j)
    return found


def coordinator_text(m, card, also=()):
    """One problem in words for the coordinator, in both languages, with the tool's own words: pasted into a message, nothing is typed by hand"""
    v = flow.bundle.version
    lines = [f"Ybtianke Studio {v.get('tool', '')} / checker {v.get('qc', '')}"]
    if flow.job:
        lines.append(f'Shot: {flow.job.package}')
    lines += [f'Problem: {card.id}', f'EN: {card.title[1]} - {card.text[1]}', f'ZH: {card.title[0]} - {card.text[0]}']
    if card.who:
        lines.append(f"Person: {m.names().get(card.who) or card.who}")
    if card.frames:
        lines.append(f'Frames: {cards.frames_text(card.frames)}')
    lines += [f'Checker: {c.id}: {c.message}' for c in (card, *also)]
    return '\n'.join(lines)


TO_COMPARE = 'alignment_unverified'  # the card that asks to compare with the video: the poses are answered one by one (work.compare)


def compared():
    """How many poses of the open shot were compared with the video, once that is done; until then 0. Read once a second"""
    from .. import work

    return _cached('compared', (str(flow.job and flow.job.folder), int(time.monotonic())), work.poses_compared) or 0


def answered(card):
    """The card asks for something that is done: it is not open any more"""
    return card.id == TO_COMPARE and card.level != 'fail' and bool(compared())


def listing(m):
    """How the problems are listed: ({i: [the notes shown inside card i]}, {section: [i]}, is the section 'other' open, [i of the cards
    the arrows go through])"""
    inside = related(m.cards)
    folded = {j for js in inside.values() for j in js}
    folded.update(i for i, c in enumerate(m.cards) if answered(c))
    part = {s: [i for i, c in enumerate(m.cards) if i not in folded and cards.section(c) == s] for s in cards.SECTIONS}
    opened = bool(m.show_others) or (not m.quick and (m.result or {}).get('outcome') == 'unfinished')
    return inside, part, opened, part['fix'] + part['look'] + (part['other'] if opened else [])


def which_line(layout, m, must, visible, none):
    """The one line over the cards: which problem is open, "Problem 1 of 3", or how many there are while another card is open, and the
    arrows to the cards before and after it. Only what must be fixed (must) counts as a problem. none: the words when nothing must"""
    row = layout.row(align=True)
    row.scale_y = ui.ACTION
    if m.card in must:
        text = t('finding_n', n=must.index(m.card) + 1, of=len(must))
    else:
        text = ui.words_of('n_problems', len(must)) if must else none
    row.label(text=text, icon_value=sign('bad' if must else 'good') if text else 0, translate=False)
    if len(visible) > 1:
        at, arrows = visible.index(m.card), row.row(align=True)
        arrows.scale_x = 1.4
        arrows.operator('m3ds.card', text='', icon='TRIA_LEFT').n = visible[at - 1]
        arrows.operator('m3ds.card', text='', icon='TRIA_RIGHT').n = visible[(at + 1) % len(visible)]


def card_list(layout, context, m, none=''):
    """The problems in three groups: to fix (everything that stops the ZIP is here, and after it what the reviewer asked for), to look at
    yourself, and what the work did not cause (closed: one line, until it is opened). One card is open; the arrows go through the
    groups that are shown. none: what the line over them says when nothing must be fixed"""
    inside, part, opened, visible = listing(m)
    m.card = next((i for i, js in inside.items() if m.card in js), m.card)
    if visible and m.card not in visible:
        m.card = visible[0]
    must = [i for i in part['fix'] if m.cards[i].level == 'fail']
    if none or visible:
        which_line(layout, m, must, visible, none)

    def draw(shown):
        for i in shown:
            if i == m.card:
                draw_card(layout, context, m, i, [m.cards[j] for j in inside.get(i, [])])
            else:
                closed_card(layout, i, m.cards[i])

    draw(must)
    if must:  # with no problem left they stand at the top (check)
        ui.notes_box(layout, context, m)
    draw(part['fix'][len(must) :])
    if part['look']:
        layout.label(text=t('group_look', n=len(part['look'])), icon='HIDE_OFF', translate=False)
        draw(part['look'])
    if any(map(answered, m.cards)):
        ui.heading(layout, t('compared_n', n=compared()), sign('good'))
    if part['other']:
        ui.fold_row(layout, t('group_other', n=len(part['other'])), opened).open = 'others'
        if opened:
            ui.paragraph(layout, context, t('group_other_about'), inset=20)
            draw(part['other'])


def closed_card(layout, i, card):
    """The title of a card, to open it"""
    row = layout.row()
    row.scale_y = ui.BIG
    if cards.section(card) == 'look':
        icon = {'icon': 'HIDE_OFF'}
    else:
        icon = {'icon_value': sign('bad' if card.level == 'fail' else 'warn')}
    row.operator('m3ds.card', text=pick(card.title), translate=False, **icon).n = i


LABEL = {'you': 'improve', 'tool': 'by_tool', 'eyes': 'by_eye', 'video': 'from_video'}


def draw_card(layout, context, m, i, also):
    """The open card. also: the notes shown inside it"""
    from ..work import review

    card = m.cards[i]
    box = layout.box()
    must = card.level == 'fail' and card.group in ('you', 'tool')
    if cards.section(card) == 'look':
        box.label(text=pick(card.title), icon='HIDE_OFF', translate=False)
    else:
        ui.heading(box, pick(card.title), sign('bad' if card.level == 'fail' else 'warn'))
    ui.paragraph(box, context, pick(card.text), inset=20)
    note = t('must_fix' if must else LABEL[card.group]) + ('。' if texts.language == 'zh' else '. ')
    ui.paragraph(box, context, note + cost(m, card), inset=20)
    fix_button(box, context, m, card, must)
    if also:
        box.label(text=t('related_notes', n=len(also)), icon='INFO', translate=False)
    row = box.row()
    if card.frame is not None:  # one button: Show me, or the whole picture again once zoomed in
        if m.zoomed and ui.coach_target() != 'show_me':
            ui.button(row, 'whole_picture', 'm3ds.whole')
        else:
            ui.button(row, 'show_me', 'm3ds.show', icon='VIEWZOOM')
    ui.button(row, 'how_to', 'm3ds.card', n=i, open='how', icon='HELP')
    if m.open == 'how':
        how_to(box, context, m, card)
    review.draw_frames(box, context, card)
    ui.details(box, context, m, i, '\n'.join(f'{c.id}: {c.message}' for c in (card, *also)))
    if m.open == 'details':
        copied = m.copied_card == card.id
        op = box.operator(
            'm3ds.card',
            text=t('copied_for_coordinator' if copied else 'copy_for_coordinator'),
            icon='CHECKMARK' if copied else 'COPYDOWN',
            translate=False,
        )
        op.n, op.open = i, 'copy'


def cost(m, card):
    """What the problem takes off the score, in words; '' when nothing is lost (5 of 5) or it is not known"""
    part = ((m.report or {}).get('dimensions') or {}).get(card.score_part) if card.score_part else None
    if not part or part.get('score') is None or part['score'] >= 5:
        return ''
    return t('costs', part=t(card.score_part), n=f"{part['score']:g}")


def fix_button(box, context, m, card, must):
    """The one button that mends the problem, when there is one"""
    from ..work import review

    # floating, clipping and a person out of place have a fix of one click: it is the highlighted button even on a warning
    first = (
        (must or card.fix in ('feet_on_floor', 'object_down', 'clip', 'place'))
        and not flow.changed()
        and ui.coach_target() != 'show_me'
    )
    if card.fix in ('name_people', 'prepare'):
        ui.button(box, 'fix_' + card.fix, 'm3ds.step', main=first, n=2)
    elif card.fix == 'check_again':
        ui.do(box, 'fix_check_again', 'check', main=first)
    elif card.fix == 'help_file':
        ui.do(box, 'fix_help_file', 'help_file', main=first)
        helped(box, context, m, inset=20)
    elif card.fix:
        ui.button(box, 'fix_' + card.fix, 'm3ds.work', main=first, what='fix', arg=card.fix)
        if card.fix == 'feet_on_floor':  # the button above: only the stretch of this problem
            ui.button(box, 'fix_feet_everywhere', 'm3ds.work', what='fix', arg='feet_everywhere')
            review.batch_button(box, m)


def how_to(box, context, m, card):
    """Why it is a problem and what to do, step by step"""
    if card.why != card.text:
        ui.paragraph(box, context, pick(card.why), inset=20)
    for k, step in enumerate(card.do, 1):
        ui.paragraph(box, context, f'{k}. {pick(step)}', inset=20)
    if card.level == 'fail':
        ui.paragraph(box, context, t('cant_fix_about'), inset=20)
        ui.do(box, 'cant_fix', 'help_file')
        helped(box, context, m, inset=20)


def restart_box(layout, context, m):
    """After an update is installed: the code running is not the code on the disk any more, so the one thing left is to start again"""
    box = layout.box()
    ui.heading(box, t('restart', version=m.restart), sign('good'))
    here = (
        flow.bundle.starter is not None
    )  # the installed app has no file that starts it: its window opens the shot again
    ui.paragraph(box, context, t('restart_about' if here else 'restart_about_app'), inset=20)
    ui.do(box, 'restart_now' if here else 'close_now', 'restart_now', main=True)


def help_page(layout, context, m):
    """Help: the guide, the practice again, a help file for the coordinator, offline updates, the versions"""
    wm = context.window_manager
    ui.heading(layout, t('help'))
    if m.restart:
        return restart_box(layout, context, m)
    row = layout.row(align=True)
    row.scale_y = ui.BIG
    row.operator('m3ds.do', text=t('open_guide'), icon='HELP', translate=False).what = 'guide'
    if m.preview:
        ui.do(layout, 'back', 'close_help', main=True)
        return
    row.operator('m3ds.do', text=t('practice_again'), icon='PLAY', translate=False).what = 'practise'
    help_file_box(layout, context, m, wm)
    settings_box(layout, wm)
    updates_box(layout, context, m, wm)
    about_box(layout, context, wm)


def help_file_box(layout, context, m, wm):
    """A help file for the coordinator: the one thing to do when stuck. What goes in it is folded inside"""
    box = layout.box()
    ui.heading(box, t('help_file'))
    ui.paragraph(box, context, t('help_file_about'), inset=20)
    ui.do(box, 'make_help_file', 'help_file', icon='FILE_ARCHIVE')
    helped(box, context, m, inset=20)
    inside = ui.folded(box, wm, 'm3ds_fold_helpfile', t('help_inside'))
    if inside is None:
        return
    if flow.job:
        inside.prop(wm, 'm3ds_help_video', text=t('help_video'), translate=False)
        inside.prop(wm, 'm3ds_help_blend', text=t('help_blend'), translate=False)
    for item in m.help_contents:
        ui.paragraph(inside, context, item, inset=20)


def settings_box(layout, wm):
    """The keys of the problem list, text size and language, set once"""
    box = ui.folded(layout, wm, 'm3ds_fold_settings', t('settings'))
    if box is None:
        return
    box.label(text=t('qc_keys'), translate=False)
    row = box.row(align=True)
    for mode, label in [('off', t('qc_off')), ('arrows', 'Alt Shift ← →'), ('letters', 'Alt Shift J K')]:
        item = row.operator(
            'm3ds.desk', text=label, depress=flow.settings().get('issue_keys', 'off') == mode, translate=False
        )
        item.action, item.arg = 'shortcuts', mode
    box.label(text=t('expert'), translate=False)
    row = box.row(align=True)
    for mode in ('off', 'on'):
        shown = (mode == 'on') == bool(flow.settings().get('expert'))
        item = row.operator('m3ds.desk', text=t('expert_' + mode), depress=shown, translate=False)
        item.action, item.arg = 'expert', mode
    box.label(text=t('text_size'), icon='SMALL_CAPS', translate=False)
    row = box.row(align=True)
    for n in look.SIZES:
        row.operator('m3ds.size', text=f'{n}%', depress=round(look.SIZE * 100) == n, translate=False).n = n
    box.label(text=t('appearance'), icon='LIGHT_SUN', translate=False)
    row = box.row(align=True)
    for name in flow.APPEARANCES:
        shown = flow.appearance() == name
        row.operator('m3ds.appearance', text=t('appearance_' + name), depress=shown, translate=False).name = name
    box.label(text=t('language'), icon='WORLD', translate=False)
    row = box.row(align=True)
    for code, name in texts.LANGUAGES.items():
        row.operator('m3ds.language', text=name, depress=code == texts.language, translate=False).code = code


def updates_box(layout, context, m, wm):
    """Updates: folded, unless one is waiting to be installed"""
    new = next((u for u in m.updates if u['new']), None)
    if new:
        box = layout.box()
        ui.heading(box, t('updates'))
        ui.paragraph(box, context, t('update_ready', version=new['version']), inset=20)
        ui.do(box, 'install_update', 'install_update', main=True)
    else:
        box = ui.folded(layout, wm, 'm3ds_fold_updates', t('updates'))
        if box is None:
            return
        ui.paragraph(box, context, t('no_update'), inset=20)
    for u in m.updates:
        if u['text']:
            ui.paragraph(box, context, f"{u['name']}: {pick(u['text'])}", inset=20)
    if m.previous:
        ui.do(box, 'go_back_to', 'go_back', text=t('go_back_to', version=m.previous))
    ui.do(box, 'look_again', 'look_updates')


def about_box(layout, context, wm):
    """Versions, keys, why inputs are locked, Full Blender, and the timing tool for the team"""
    from ..work import desk

    box = ui.folded(layout, wm, 'm3ds_fold_about', t('about_fold'))
    if box is None:
        return
    v = flow.bundle.version
    ui.paragraph(
        box,
        context,
        t('versions', tool=v.get('tool'), qc=v.get('qc'), blender=v.get('blender'), ffmpeg=v.get('ffmpeg')),
        inset=20,
    )
    ui.paragraph(box, context, t('keys_about'), inset=20)
    ui.paragraph(box, context, t('locked_inputs'), inset=20)
    box.separator()
    ui.paragraph(box, context, t('advanced_about'), inset=20)
    ui.do(box, 'advanced', 'advanced')
    desk.effort_panel(box)


# the kind of a task -> its heading; any other kind is a check
DOING = {
    'help': 'making_help',
    'update': 'updating',
    'take': 'taking',
    'export': 'exporting',
    'start': 'starting',
    'list': 'listing',
    'open': 'opening',
    'quick': 'quick_running',
    'fix': 'fixing',
    'frame': 'reading_still',
    'import': 'reading_model',
    'look': 'getting_poses',
    'compare_video': 'making_compare',
}
CAN_CANCEL = ('open', 'check', 'quick', 'fix', 'import', 'frame', 'look', 'compare_video', 'take', 'export')


def checking(layout, context, m):
    p = m.progress
    ui.heading(layout, t(DOING.get(p['kind'], 'checking')))
    box = layout.box()
    if p['stage']:
        name = t('stage_' + p['stage'], **({'a': p['done'], 'b': p['total']} if p['stage'] == 'render' else {}))
        ui.paragraph(box, context, t('stage', n=p['n'], of=p['of'], name=name), inset=20)
        row = box.row()
        row.scale_y = 1.2
        fraction = p['done'] / p['total'] if p.get('total') else 0
        row.progress(factor=fraction, text=f'{fraction:.0%}' if p.get('total') else '')
    elif p['kind'] == 'start':
        ui.paragraph(box, context, t('starting_about'), inset=20)
    box.label(text=t('time_passed', time=f"{p['seconds'] // 60}:{p['seconds'] % 60:02d}"), translate=False)
    if p['stage'] == 'render' and p.get('eta'):
        eta = int(p['eta'])
        layout.label(text=t('eta_seconds', n=eta) if eta < 90 else t('eta_minutes', n=round(eta / 60)), translate=False)
    if p['kind'] in CAN_CANCEL:
        ui.paragraph(layout, context, t('cancel_safe'))
        if flow.cancelling():
            ui.blocked(layout, 'cancelling')
        else:
            ui.do(layout, 'cancel', 'cancel', icon='X')
