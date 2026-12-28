"""Make a copy of the work fit its video. Stage 2 only needs the exact speed; the rest of the Prepare step follows."""

from __future__ import annotations

from fractions import Fraction
import json
from pathlib import Path
import struct

from .packcheck import Stop, run

MOST_FPS = 32767  # what Blender takes


def blender_speed(rate):
    """(fps, fps_base) that Blender stores without rounding. It keeps fps_base in single precision, so the usual 24 / 1.001 is never
    exactly 24000/1001, and the packer compares exactly."""
    for k in (1, 2, 4, 8, 16, *range(3, rate.numerator + 1)):
        fps, base = Fraction(rate.numerator, k), rate.denominator / k
        if fps.denominator == 1 and fps <= MOST_FPS and struct.unpack('f', struct.pack('f', base))[0] == base:
            return int(fps), base
    return None


def turned(tools, video, log):
    """The ticks a second of a video's clock when players turn it to show it: a phone stores an upright video sideways, with a mark. 0 when
    it is stored as it is shown, and when that cannot be told: whether it can be opened at all is said later (probe_video)"""
    answer = Path(log).with_suffix('.json')
    asked = ['-select_streams', 'v:0', '-show_entries', 'stream=time_base:stream_side_data=rotation', '-of', 'json']
    try:
        run(tools, [tools.ffprobe, '-v', 'error', *asked, video], log, out=answer, ceiling=5 * 60)
        stream = json.loads(answer.read_text('utf-8', 'replace'))['streams'][0]
        angle = next((round(float(d['rotation'])) for d in stream.get('side_data_list') or () if 'rotation' in d), 0)
        return Fraction(stream['time_base']).denominator if angle % 360 else 0
    except (OSError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        return 0


def is_video(tools, video, log):
    """There is a picture in that file: what any video Studio can use has. Quick, for no frame is counted; only its name was looked at
    before. True when it cannot be told, for FFmpeg did not start: that is said where it matters (probe_video)"""
    answer = Path(log).with_suffix('.json')
    asked = ['-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'json']
    try:
        run(tools, [tools.ffprobe, '-v', 'error', *asked, video], log, out=answer, ceiling=5 * 60)
    except OSError:
        return True
    try:
        stream = json.loads(answer.read_text('utf-8', 'replace'))['streams'][0]
        return int(stream['width']) > 0 and int(stream['height']) > 0
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return False


def probe_video(tools, video, log):
    """{width, height, rate, frames} of a video, its frames counted"""
    # the answer (JSON) is on stdout alone: a decoder warning on stderr must not make a playable video look broken
    answer = Path(log).with_name(Path(log).stem + '.json')
    code, said = run(
        tools,
        [
            tools.ffprobe,
            '-v',
            'error',
            '-select_streams',
            'v:0',
            '-count_frames',
            '-show_entries',
            'stream=width,height,r_frame_rate,nb_read_frames',
            '-of',
            'json',
            video,
        ],
        log,
        out=answer,
        ceiling=30 * 60,
    )
    try:
        text = answer.read_text('utf-8', 'replace')
    except OSError:
        text = ''
    try:
        v = json.loads(text)['streams'][0]
        facts = {
            'width': int(v['width']),
            'height': int(v['height']),
            'rate': Fraction(v['r_frame_rate']),
            'frames': int(v['nb_read_frames']),
        }
    except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        facts = None
    if code or not facts or facts['rate'] <= 0 or facts['frames'] <= 0 or facts['width'] <= 0 or facts['height'] <= 0:
        raise Stop(
            '原片打不开。请向分发人员重新要一份。',
            'The original video cannot be opened. Ask your coordinator for a new copy.',
            (said + text)[-2000:],
        )
    return facts


def exact_speed(tools, blend, rate, log):
    """Write the video's exact speed into blend (a copy), when its speed is the same but for Blender's rounding"""
    speed = blender_speed(rate)
    if not speed:
        return False
    script = Path(__file__).parent / 'in_blender/exact_speed.py'
    code, said = run(
        tools,
        [
            tools.blender,
            '-b',
            '--factory-startup',
            '--disable-autoexec',
            blend,
            '--python-exit-code',
            '3',
            '--python',
            script,
            '--',
            rate.numerator,
            rate.denominator,
            *speed,
        ],
        log,
    )
    if code:
        raise Stop(
            '工程打不开。请回到较早的版本再试。',
            'The work file cannot be opened. Go back to an earlier version and try again.',
            said[-3000:],
        )
    return 'MODEL3D speed set' in said
