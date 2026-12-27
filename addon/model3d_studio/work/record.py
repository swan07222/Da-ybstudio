"""What is kept about the open shot beside its scene: notes, bookmarks, repairs, and how long edits took (when agreed to)."""

from __future__ import annotations

import contextlib
import time

import bpy

from .. import flow, jobs, model, work
from ..notes import DONE, note_range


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
    """One of the reviewer's notes, by its key (notes.note_key)"""
    notes = dict(model.now.local.get('notes', {}))
    notes[key] = {**notes.get(key, {}), **changes}
    local(notes=notes)


def _note_status(context, arg):
    """Done, or open again. An older Studio also had 2, "ask": that one is open"""
    entry = model.now.local.get('notes', {}).get(arg, {})
    _review_note(arg, status=0 if entry.get('status') == DONE else DONE)


def when(request):
    """(first, last) frame a request (notes.requests) is about: the frames linked to it, else those its words name, else None"""
    s = bpy.context.scene
    linked = request['range']
    if linked and s.frame_start <= linked[0] <= linked[1] <= s.frame_end:
        return linked
    return note_range(request['text'], s.frame_start, s.frame_end, s.render.fps / s.render.fps_base)


def _link_note(context, arg):
    """From and To under this request, on its frames or on the one shown; pressed again they are put away"""
    from .. import ui

    m, wm = model.now, context.window_manager
    m.linking = '' if m.linking == arg else arg
    request = next((r for r in ui.requests(m) if r['key'] == m.linking), None)
    if request:
        wm.m3ds_from, wm.m3ds_to = when(request) or (work.frame(),) * 2


def _link_frames(context, arg):
    _review_note(arg, range=list(work.span()))
    model.now.linking = ''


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
    'link_frames': _link_frames,
    'bookmark': lambda context, arg: keep_typed(context.window_manager, 'bookmark'),
    'intent': lambda context, arg: keep_typed(context.window_manager, 'intent'),
    'resolve': _resolve,
    'bookmark_jump': _to_bookmark,
}
