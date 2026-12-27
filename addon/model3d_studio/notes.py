"""What the reviewer asked for on a shot that was sent back, as requests: one for each line, when it is about, and whether it is done.
Pure Python (no bpy): Blender's panels and the Studio window's list count the same way.

What the tasker marked is kept in work/state.json: notes = {key of the line: {'status': 0 open, 1 done, 'range': [first, last]}}."""

from __future__ import annotations

from fractions import Fraction
import hashlib
import math
import re

DONE = 1  # any other status is still open: an older Studio also had 2, "ask"


def note_key(line):
    """What a note's status is kept under: its words, so that a status never passes to another note when the reviewer writes new ones"""
    words = ' '.join(line.split()).casefold()
    return 'n' + hashlib.sha1(words.encode('utf-8', 'surrogatepass')).hexdigest()[:12]


_TO = r'\s*(?:-|–|—|~|～|至|到|to\b|through\b|until\b)\s*'
_FRAMES = re.compile(
    # frame 4, frames 30 to 40
    rf'\bframes?\s*[:：#]?\s*(\d+)(?:{_TO}(\d+))?'
    # 45 帧, 第 12 到 20 帧, 第12帧到第20帧: a number alone (第2个人, 第3点) is not a frame
    rf'|(?<![\d.])(\d+)\s*(?:帧\s*)?(?:{_TO}(?:第\s*)?(\d+)\s*)?帧'
    # 帧 12, 帧 12-20
    rf'|帧\s*[:：#]?\s*(\d+)(?:{_TO}(\d+))?(?!\d|\s*[个点人秒])',
    re.I,
)
_CLOCK = r'(?<![\d.:：])(?:\d{1,2}[:：])?\d{1,2}[:：][0-5]\d(?:[.,]\d{1,3})?(?![\d:：])'  # 0:01.5, 00:00:01: what a video player shows
_SECOND = r'\s*(?:seconds?\b|secs?\b|s\b|秒)'
_NUMBER = r'(?<![\d.:：])\d{1,4}(?:\.\d{1,3})?'
_TIMES = re.compile(
    rf'({_CLOCK})(?:{_TO}({_CLOCK}))?'
    # 1.5 s, 2 to 3 seconds, 第 1.5 秒, 第2秒到第3秒
    rf'|({_NUMBER})(?:{_SECOND})?{_TO}(?:第\s*)?({_NUMBER}){_SECOND}'
    rf'|({_NUMBER}){_SECOND}'
    # second 2, seconds 2 to 3
    rf'|\bseconds?\s+({_NUMBER})(?:{_TO}({_NUMBER}))?',
    re.I,
)
# "hold it for 2 seconds" says how long, not when
_HOW_LONG = re.compile(
    r'(?:\bfor|\bwithin|\bevery|\blasts?|\bby|\bafter another|持续|停留|保持|等待|停|每隔|每)\s*(?:about\s*|only\s*|约\s*|大约\s*)?$',
    re.I,
)


def _seconds(text):
    """(the time in seconds, it was given in whole seconds only)"""
    total = Fraction(0)
    for part in re.split('[:：]', text.replace(',', '.')):
        total = total * 60 + Fraction(part)
    return total, '.' not in text and ',' not in text


def _frames_of(start, end, first, last, fps):
    """The frames from one time to another, or None when that is not in the shot. A whole second is all of it: a player that shows 0:01
    has shown so since the second began"""
    (a, whole), rate = _seconds(start), Fraction(fps)
    b = _seconds(end)[0] if end else a + 1 - 1 / rate if whole else a
    if b < a or a > Fraction(last - first + 1) / rate + Fraction(1, 2):
        return None
    begin, finish = (first + math.floor(x * rate + Fraction(1, 100)) for x in (a, b))
    return min(begin, last), min(finish, last)


def note_range(line, first, last, fps=0):
    """(first, last) frame a note is about, or None. fps: with it, times count as well (0:01.5, 1.5 s, 第 2 秒)"""
    for match in _FRAMES.finditer(line):
        a, b = next((x, y or x) for x, y in zip(match.groups()[::2], match.groups()[1::2]) if x)
        if first <= int(a) <= int(b) <= last:
            return int(a), int(b)
    for match in _TIMES.finditer(line) if fps else ():
        clock, clock_end, a, b, one, word, word_end = match.groups()
        start, end = clock or a or one or word, clock_end or b or word_end
        if not clock and _HOW_LONG.search(line[: match.start()]):
            continue
        frames = _frames_of(start, end, first, last, fps)
        if frames:
            return frames
    return None


def requests(text, marks=None):
    """[{'key', 'text', 'done', 'range'}]: every line of the reviewer's words that asks for something. A line that ends in a colon only
    introduces the ones below it. marks: what the tasker marked; range: the frames they linked to it, or None"""
    out = []
    for line in (text or '').splitlines():
        words = line.strip()
        if not words or words.endswith((':', '：')) or not re.search(r'\w', words):
            continue
        entry = (marks or {}).get(note_key(words))
        entry = entry if isinstance(entry, dict) else {}
        span = entry.get('range')
        good = isinstance(span, (list, tuple)) and len(span) == 2 and all(type(n) is int for n in span)
        out.append(
            {
                'key': note_key(words),
                'text': words,
                'done': entry.get('status') == DONE,
                'range': tuple(span) if good else None,
            }
        )
    return out


def of_shot(job):
    """The requests of a shot that was sent back (jobs.Job); none for another one, whose notes are only said"""
    return requests(job.notes, job.state.get('notes')) if job.fix else []


def left(found):
    """How many of them are still open"""
    return sum(not r['done'] for r in found)


def asked_again(marks, text):
    """What was marked, for new words of the reviewer: a request that comes again was not met, so it is open again"""
    again = {r['key'] for r in requests(text)}
    return {
        key: {k: v for k, v in entry.items() if k != 'status'} if key in again and isinstance(entry, dict) else entry
        for key, entry in (marks or {}).items()
    }
