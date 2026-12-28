"""flow.py's part for the Ybtianke desktop app (nowfile.py): what the tasker does now, and the app's "Open in Studio"."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
import time
import traceback

import bpy

from .. import jobs, model, nowfile, status, taskbar, texts
from ..packcheck import Stop
from .. import flow


# ---------- What the tasker is doing now, for the Ybtianke app (nowfile.py) ----------


def tell_now():
    """The open shot and step, as the app may show them (a practice shot is no shot)"""
    tracker = nowfile.tracker
    if tracker is None:
        return
    m = model.now
    package = flow.job.package if flow.job and not m.practice else None
    changes = {'package': package, 'step': m.step}
    if package != tracker.state['package']:
        changes['check'] = nowfile.check_of(m.result) if package else None
    tracker.set(**changes)


WANTED, LISTED, OPENING, LANDING, CHECKING = 'wanted', 'listed', 'opening', 'landing', 'checking'
PATIENCE = 120  # seconds a request waits for what runs or is shown now


@dataclass
class Going:
    """The way to a shot, one step after another: wanted (until nothing else runs), listed (the shots are read again), opening, landing
    (its problems are shown, as Continue does), checking (the quick check for them runs). flow.going is None when nobody is on the way"""

    package: str
    state: str = WANTED
    card: str | None = None  # the problem and the frame the app asked for
    frame: int | None = None
    look: bool = False  # only to look at: a read-only copy of its saved work
    asked: bool = False  # by the app, whose window is in front: the taskbar button blinks once the shot is here
    since: float = field(default_factory=time.monotonic)

    @property
    def placed(self):
        return bool(self.card) or self.frame is not None


def go(going):
    """Set off for a shot; whatever was on the way before is dropped"""
    flow.going = going
    if not bpy.app.timers.is_registered(_go):
        bpy.app.timers.register(_go, first_interval=0.1, persistent=True)  # opening a file drops every other timer


def want(package, card=None, frame=None, look=False):
    """The app asks for this shot: open it as soon as nothing else runs. look: read only"""
    go(Going(package, card=card, frame=frame, look=look, asked=True))


def _take_open_request():
    """app/settings/open.json: the app's "Open in Studio" for a shot, also while Studio is open already"""
    asked = nowfile.read_request(flow.bundle.settings)
    if asked:
        want(**asked)


def _go():
    going = flow.going
    try:
        _go_once()
    except Exception as exc:  # noqa: BLE001 - a timer that raises is dropped, and going would never end
        traceback.print_exc()
        flow.going = None
        flow.say(Stop(*flow.WRONG, f'{type(exc).__name__}: {exc}{flow.where(exc)}'))
    if going and going.asked and (flow.going is None or going.state in (LANDING, CHECKING)):
        going.asked = False
        taskbar.flash()  # the shot is here, or the reason why not
    return 0.3 if flow.going else None


def _go_once():
    """One step of the way, unless something else runs or is shown"""
    going, m = flow.going, model.now
    if going is None:
        return
    if m.peek and not (flow.working() or m.unfit or m.restart):
        from ..work import desk  # a copy only to look at makes way: nothing in it is kept

        desk.dispatch('back', '', bpy.context)
    if going.state == WANTED and time.monotonic() - going.since > PATIENCE:
        flow.going = None
        return flow.say(_why_not(going.package))
    if flow.working() or not flow.can_change() or m.unfit:
        if going.state != WANTED and not flow.working():
            flow.going = None  # the tasker began something else meanwhile
        return
    STEPS[going.state](going, m)
    flow.redraw()


def _why_not(package):
    """A Stop for a request that waited too long: what stood in its way"""
    m = model.now
    if m.unfit:  # the start-up test says itself what is wrong, and what to do
        bad = m.unfit[0]
        words = [' '.join(filter(None, both)) for both in zip(bad['text'], bad.get('do') or ('', ''), strict=True)]
        return Stop(*words, bad.get('details') or package)
    if m.restart:
        key = 'open_waited_restart'
    elif m.inspecting:
        key = 'open_waited_copy'
    else:
        key = 'open_waited_preview' if m.preview or m.placing else 'open_waited_busy'
    return Stop(*texts.TEXTS[key], package)


def _wanted(going, m):
    if going.package == 'practice':  # the app's "Practice": a fresh practice shot, as the button in Studio does
        flow.going, m.first = None, False
        return flow.practise()
    going.state = LISTED  # the list as it is now: a file just taken in, or a task returned with notes
    flow.look_again()


def _look(going, m):
    """Only to look at: the saved work of a shot, also of the open one, or a copy sent for review (jobs/.incoming/<folder>/<shot>)"""
    from ..work import desk

    flow.going = None
    if '/' in going.package:
        found = next((j for j in m.incoming if j.folder.parent.name + '/' + j.package == going.package), None)
    else:
        found = next((s.job for s in m.shots if s.name == going.package), None)
    if found is None or found.problem:
        return flow.say(found.problem if found else Stop(*texts.TEXTS['shot_gone'], going.package))
    m.help = m.first = False
    bpy.context.window_manager.m3ds_side = False  # beside it stood the video of the shot that was open
    desk.peek(found)


def _listed(going, m):
    if going.look or '/' in going.package:  # the app's "Review" names a copy, never a working shot
        return _look(going, m)
    if flow.job and flow.job.package == going.package:
        m.help = m.first = False
        if going.placed:
            going.state = LANDING
            return
        flow.going = None
        if m.step < 3:
            m.step = min(3, m.reached)
        return
    index = next((i for i, s in enumerate(m.shots) if s.name == going.package), None)
    if index is None:
        flow.going = None
        return flow.say(Stop(*texts.TEXTS['shot_gone'], going.package))
    m.shot, m.help, m.first = index, False, False
    going.state = OPENING
    flow.open_shot()


def _opening(going, m):
    """The shot is open (or it was not possible): its problems next, unless Identify has something to ask first"""
    if not flow.job or flow.job.package != going.package or m.practice or not named(m):
        flow.going = None
    elif going.placed or not blocked(m):
        going.state = LANDING
    else:
        flow.going = None


def _landing(going, m):
    from .. import ui

    going.state = CHECKING
    m.help = m.first = False
    if not going.placed:
        m.resume_at = m.local.get('focus')
    ui.begin_work()  # the first problem: from the last full check while it holds, else a quick check


def _checking(going, m):
    """The problems are there: stand on the card the app named, when Studio has it, and on the frame asked for"""
    from .. import ui

    flow.going = None
    index = next((i for i, c in enumerate(m.cards) if c.id == going.card), None) if going.card else None
    if index is not None and m.showing_cards and index != m.card:
        m.card = index
        ui.show_card()
    if going.frame is not None:
        scene = bpy.context.scene
        scene.frame_set(min(max(going.frame, scene.frame_start), scene.frame_end))


STEPS = {WANTED: _wanted, LISTED: _listed, OPENING: _opening, LANDING: _landing, CHECKING: _checking}


def named(m):
    """Every person has a name that somebody, or the colour of the character, gave them ("person 1" is only a guess)"""
    return bool(m.people) and m.all_named() and not m.guessed


def blocked(m):
    """Something is missing that Identify shows: people, a camera or a floor, or a person the tool cannot read"""
    return bool({'no_people', 'no_camera', 'no_floor', 'kept'} & set(m.lacks) or m.unknown_people)


def goes_on(shot):
    """A shot that was begun and whose people all have different names: opening it goes on at its problems (the names are kept in its state)"""
    j = shot.job
    if not j or j.problem or shot.status not in (jobs.WORKING, jobs.PROBLEMS, jobs.READY):
        return False
    state = j.state
    links = state.get('links') or {}
    names = [
        str(links.get(p.get('object'), '')).strip().casefold() for p in state.get('people') or [] if isinstance(p, dict)
    ]
    return bool(names) and all(names) and len(set(names)) == len(names) and not state.get('guessed')


def _now_tick():
    """Every two seconds: a request to open a shot, input in Studio, and now.json. It must never stop"""
    try:
        _take_open_request()
        tracker = nowfile.tracker
        if tracker is not None:
            if nowfile.input_seen() or _operator_ran():
                tracker.touch()
            tell_now()
            tracker.beat()
    except Exception:  # noqa: BLE001 - the timer has to live on
        traceback.print_exc()
    return 2.0


def _operator_ran():
    """Did the tasker run a Blender operator since the last call? A playing animation runs none, so it is not input"""
    with contextlib.suppress(Exception):
        done = bpy.context.window_manager.operators
        last = done[-1].as_pointer() if len(done) else None
        ran = last is not None and last != flow._operator and flow._operator is not None
        flow._operator = last
        return ran
    return False


def _status_tick():
    """Every few seconds: tmp/studio-status.json, Studio's heartbeat for the desktop app (status.py). It must never stop"""
    with contextlib.suppress(Exception):  # status.write never raises; this is for reading model.now while it changes
        m = model.now
        shot = flow.job.package if flow.job and not m.practice else None
        status.write(flow.bundle.temp, status.value(m, shot, flow.bundle.version.get('tool'), unsaved=flow.unsaved()))
    return status.EVERY
