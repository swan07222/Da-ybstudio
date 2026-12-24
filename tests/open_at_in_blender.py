"""Run inside Blender by use.py --stop open-at: the app's "Open at the problem". The app writes app/settings/open.json with the shot and,
optionally, a problem (a finding id of the last check) and a frame; Studio, open on that shot, goes to Fix, stands on that card and frame.
Three requests are made, as the app makes them: card and frame while Studio shows the shot list, a card alone, and a card on a shot whose
last check no longer holds (a quick check runs first, then the card, if it is there, and the frame)."""

import json
import shutil

import bpy

from blender_side import expect, picture, play, press, say, settled
from model3d_studio import cards as C, flow, model, ui


def ask(**request):
    """What the app does: open.json, written whole"""
    flow.bundle.settings.mkdir(parents=True, exist_ok=True)
    (flow.bundle.settings / 'open.json').write_text(
        json.dumps({'package': flow.job.package, 'at': '2026-12-17T10:00:00Z', **request}), 'utf-8'
    )


def landed(m, seconds=30):
    """Wait until the request has been taken and acted on"""
    for _ in range(int(seconds / 0.5)):
        if not (flow.bundle.settings / 'open.json').exists() and flow.going is None and not flow.working():
            return True
        yield 0.5
    return False


def story():
    wm = bpy.context.window_manager
    m = model.now
    yield 1
    yield from settled()
    expect('start-up test', not m.unfit, m.unfit)
    press('m3ds.shot', n=next(i for i, s in enumerate(m.shots) if s.name.startswith('ppractice')))
    yield 0.4
    yield from settled()
    yield 0.8
    expect('shot open', m.step in (2, 3) and flow.job is not None, m.trouble)
    if flow.job is None:
        return
    for i, p in enumerate(m.people):
        press('m3ds.ask', n=i)
        wm.m3ds_who = f'Person {i + 1}'
        yield 0.5
    yield 1.5
    yield from settled()
    flow.keep_names()
    expect('people named', m.all_named(), m.names())
    # the last check of this shot, as Studio keeps it: the practice shot's real report, its result.json and state.last
    job = flow.job
    flow.save()
    folder = job.work_dir / 'checks' / '0001'
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(flow.bundle.app / 'sample/practice.qc.json', folder / 'checker-raw.qc.json')
    raw = json.loads((folder / 'checker-raw.qc.json').read_text('utf-8'))
    found = [{'id': f['id'], 'level': f['level'], 'msg': f['msg']} for f in raw['findings'] if f['level'] != 'info']
    (folder / 'result.json').write_text(
        json.dumps({'package': job.package, 'outcome': 'problems', 'score': 3.0, 'findings': found}), 'utf-8'
    )

    def keep_check(stamp):
        job.save_state(last={'check': '0001', 'outcome': 'problems', 'score': 3.0, 'stamp': stamp})
        flow.last_result()

    keep_check(job.stamp())
    say('cards', [(c.level, c.id, c.frame, C.section(c)) for c in m.cards])
    expect(
        'the last check holds',
        bool(m.cards) and not flow.changed(),
        flow.changed(),
        m.stale,
        bpy.data.is_dirty,
        m.unsaved,
    )
    # the cards the list shows on their own (a warning about the same thing is shown inside its failure; the video's own are closed)
    inside = ui.related(m.cards)
    folded = {j for js in inside.values() for j in js}
    shown = [c for i, c in enumerate(m.cards) if i not in folded and C.section(c) in ('fix', 'look')]
    if len(shown) < 2:
        expect('two cards the list shows, to ask for the second', False, [c.id for c in shown])
        return
    first, other = shown[0], shown[1]

    # 1. card and frame, while Studio shows the shot list
    press('m3ds.step', n=1)
    yield 0.5
    expect('on the shot list', m.step == 1, m.step)
    ask(card=other.id, frame=7)
    done = yield from landed(m)
    expect('request taken and done', done, flow.going)
    expect(
        'on Fix with the card asked for',
        m.step in (3, 4) and m.showing_cards and m.cards[m.card].id == other.id,
        m.step,
        m.card,
        [c.id for c in m.cards],
    )
    expect('on the frame asked for', bpy.context.scene.frame_current == 7, bpy.context.scene.frame_current)
    picture('open-at-1-card-and-frame')

    # 2. a card alone: its own frame
    press('m3ds.step', n=1)
    yield 0.5
    ask(card=first.id)
    done = yield from landed(m)
    expect('request taken and done', done, flow.going)
    at = m.cards[m.card]
    expect(
        'on the first card, at its frame',
        at.id == first.id and (at.frame is None or bpy.context.scene.frame_current == at.frame),
        at.id,
        at.frame,
        bpy.context.scene.frame_current,
    )

    # 3. the work changed since the check: a quick check first, then the frame (the card only if the quick check has it)
    press('m3ds.step', n=1)
    yield 0.5
    keep_check({})
    expect('the last check does not hold any more', flow.changed())
    ask(card='no_such_card', frame=9)
    done = yield from landed(m, 120)
    yield from settled()
    expect('request taken and done after a quick check', done, flow.going)
    expect('on Fix with problems shown', m.step in (3, 4) and m.showing_cards, m.step, m.quick is not None)
    expect('on the frame asked for', bpy.context.scene.frame_current == 9, bpy.context.scene.frame_current)
    picture('open-at-3-after-quick-check')

    # 4. nothing asked for a place: the shot is shown where its work is, and nothing is checked again
    press('m3ds.step', n=1)
    yield 0.5
    ask()
    yield from landed(m)
    expect('a plain open shows the shot', m.step == 3 and flow.going is None and not flow.working(), m.step)
    expect('request taken', not (flow.bundle.settings / 'open.json').exists())


play(story())
