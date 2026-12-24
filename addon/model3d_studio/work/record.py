"""What is kept about the open shot beside its scene: notes, bookmarks, repairs, and how long edits took (when agreed to)."""

from __future__ import annotations

import contextlib
import time

from .. import flow, jobs, model, work


def local(**values):
    flow.job.save_state(**values)
    model.now.local.update(values)


def add_note(text, kind='visual'):
    m = model.now
    person = m.people[m.asked] if m.people and m.asked < len(m.people) else None
    item = dict(frame=work.frame(), who=person.object if person else '', note=text or kind, kind=kind, done=False)
    local(bookmarks=[*m.local.get('bookmarks', []), item])


def keep_typed(wm, kind):
    """The note typed so far, kept on this frame"""
    add_note(wm.studio_note, kind)
    wm.studio_note = ''


def _resolve(context, arg):
    notes = [dict(item) for item in model.now.local['bookmarks']]
    item = notes[int(arg)]
    item['done'] = not item['done']
    local(bookmarks=notes)


def _to_bookmark(context, arg):
    m = model.now
    item = m.local['bookmarks'][int(arg)]
    m.asked = next((i for i, p in enumerate(m.people) if p.object == item['who']), 0)
    work._to_work('people', '')
    context.scene.frame_set(item['frame'])


def _review_note(key, **changes):
    """One of the reviewer's notes, by its key (review_tools.note_key)"""
    notes = dict(model.now.local.get('notes', {}))
    notes[key] = {**notes.get(key, {}), **changes}
    local(notes=notes)


def _note_status(context, arg):
    entry = model.now.local.get('notes', {}).get(arg, {})
    _review_note(arg, status=(entry.get('status', 0) + 1) % 3)


def _link_note(context, arg):
    _review_note(arg, range=list(work.span()))


# ---------- Repairs and the time they took ----------


def accepted(p):
    m = model.now
    row = dict(
        issue=p.card.id,
        actor=p.card.who or '',
        frame=p.card.frame,
        frames=p.facts.get('frames', []),
        cm=p.facts.get('cm'),
        action=p.key,
    )
    row['result'] = 'pending'
    activity(accepted=True)
    with contextlib.suppress(OSError):
        local(repairs=[*m.local.get('repairs', []), row][-100:])


def outcome(result, added=0):
    rows = model.now.local.get('repairs', [])
    if rows:
        with contextlib.suppress(OSError):
            local(repairs=[*rows[:-1], dict(rows[-1], result=result, added=added)])


def activity(accepted=False):
    """Session opt-in. Count only gaps between consecutive interactions, not asynchronous checks."""
    m = model.now
    if not m.record_effort or m.practice or not flow.job or not m.cards:
        return
    card = m.open_card
    if card is None:
        return
    # Use the same category across people, but count repeats only within this issue.
    key = card.id, card.who, card.frame
    now = time.monotonic()
    old = m.edit_clock
    seconds, count = (old[2], old[3]) if old and old[0] == key else (0, 0)
    if old and old[0] == key and old[1] and now - old[1] <= 30:
        seconds += now - old[1]
    if accepted:
        samples = m.effort.setdefault(card.id, [])
        samples.append([round(seconds, 1), int(count > 0)])
        del samples[:-500]
        count += 1
        seconds = 0
        with contextlib.suppress(OSError):
            jobs.write_json(flow.bundle.settings / 'effort.json', m.effort)
    m.edit_clock = key, now, seconds, count


def _effort(context, arg):
    m = model.now
    m.record_effort = not m.record_effort
    m.edit_clock = None
    if m.record_effort:
        m.effort = jobs.read_json(flow.bundle.settings / 'effort.json', {})


ACTIONS = {
    'effort': _effort,
    'note_status': _note_status,
    'link_note': _link_note,
    'bookmark': lambda context, arg: keep_typed(context.window_manager, 'bookmark'),
    'intent': lambda context, arg: keep_typed(context.window_manager, 'intent'),
    'resolve': _resolve,
    'bookmark_jump': _to_bookmark,
}
