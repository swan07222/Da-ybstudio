"""Single pictures of the original: a frame shown in the panel, the reviewer's marked pictures, and the split view over the model."""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import subprocess
import threading
import time

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from .. import checks, flow, model, work
from ..packcheck import NO_WINDOW, Stop
from ..texts import TEXTS

_images = None  # the preview shown in the panel


def register():
    global _images
    import bpy.utils.previews

    _images = bpy.utils.previews.new()


def unregister():
    global _images
    import bpy.utils.previews

    if _images is not None:
        bpy.utils.previews.remove(_images)
        _images = None


def image_at(path, frame):
    """Show a picture in the panel; the one before it is let go"""
    for key in list(_images):
        del _images[key]  # frees the preview
    model.now.reference = _images.load(f'reference|{time.monotonic_ns()}', str(path), 'IMAGE').icon_id, frame


def show_frame(frame, crop=False):
    from ..picture import person

    j, s = flow.job, bpy.context.scene
    if j.video is None:
        raise Stop(*checks.NO_VIDEO)
    at = (frame - s.frame_start) / float(flow.facts['rate'])
    vf = 'scale=512:-2'
    root, _ = person()
    if crop and s.camera and root:
        pts = [
            world_to_camera_view(s, s.camera, o.matrix_world @ Vector(c))
            for o in root.children_recursive
            if o.type == 'MESH'
            for c in o.bound_box
        ]
        if pts:
            x, y = (max(0, min(0.6, sum(v[k] for v in pts) / len(pts) - 0.2)) for k in range(2))
            vf = f'crop=iw*0.4:ih*0.4:iw*{x}:ih*{0.6 - y},' + vf

    def task(tell, cancelled):
        return extract(j, at, vf)

    flow.begin('frame', task, lambda path: image_at(path, frame))


def extract(j, seconds, vf):
    b = flow.bundle
    key = hashlib.sha256(str((j.video, j.stamp()['video'], seconds, vf)).encode()).hexdigest()
    b.scratch.mkdir(parents=True, exist_ok=True)
    dest = b.scratch / ('ref-' + key + '.jpg')
    if dest.is_file():
        with contextlib.suppress(OSError):
            os.utime(dest)  # used now: pruned last
    else:
        prune_refs(b.scratch)
        tmp = dest.with_suffix(
            f'.{os.getpid()}-{threading.get_ident()}.jpg'
        )  # the still and a frame may be made at once
        try:
            subprocess.run(
                [
                    b.ffmpeg,
                    '-v',
                    'error',
                    '-y',
                    '-ss',
                    str(max(seconds, 0)),
                    '-i',
                    j.video,
                    '-frames:v',
                    '1',
                    '-vf',
                    vf,
                    tmp,
                ],
                creationflags=NO_WINDOW,
                timeout=20,
                capture_output=True,
                check=True,
            )
            tmp.replace(dest)
        except (OSError, subprocess.SubprocessError) as exc:
            said = getattr(exc, 'stderr', None) or b''
            raise Stop(*TEXTS['no_frame'], f'{exc} {said.decode("utf-8", "replace")[-500:]}') from None
        finally:
            tmp.unlink(missing_ok=True)
    return dest


REFS_KEPT = 60  # pictures of video frames kept in temp; the oldest go


def prune_refs(folder, keep=REFS_KEPT):
    """Only the newest pictures of frames stay: every shot and every frame looked at made one more"""
    found = []
    for path in folder.glob('ref-*.jpg'):
        with contextlib.suppress(OSError):
            found.append((path.stat().st_mtime, path))
    for _, path in sorted(found, reverse=True)[keep:]:
        with contextlib.suppress(OSError):
            path.unlink()


def show_wipe():
    """The video's picture of this frame, for the split view. FFmpeg makes it in a thread: it can take many seconds"""
    m, s, j, f = model.now, bpy.context.scene, flow.job, work.frame()
    if j.video is None:
        raise Stop(*checks.NO_VIDEO)
    at = (f - s.frame_start) / float(flow.facts['rate'])

    def ready(path):
        wm = bpy.context.window_manager
        flow.plain_view()
        old = bpy.data.images.get(m.wipe_image or '')
        if old:
            bpy.data.images.remove(old)
        # by name: an undo gives every image a new address
        m.wipe_image = bpy.data.images.load(str(path)).name
        m.wipe_frame, m.wipe, m.old_opacity = f, True, wm.m3ds_video
        wm.m3ds_video = 0
        flow.redraw()

    flow.begin('frame', lambda tell, cancelled: extract(j, at, 'scale=1280:-2'), ready)


def _other_frame(context, arg):
    m = model.now
    p = m.people[m.asked]
    p.frame = flow.seen_best(bpy.data.objects.get(p.object), omit=work.frame())
    context.scene.frame_set(p.frame)
    show_frame(p.frame, True)


def _sample(context, arg):
    """The first, the middle or the last frame: '0', '1' or '2'"""
    s = context.scene
    f = s.frame_start + round(int(arg) * (s.frame_end - s.frame_start) / 2)
    s.frame_set(f)
    show_frame(f)


def _clear_image(context, arg):
    model.now.reference = None


def _mark(context, arg):
    """A picture of the reviewer, with the playhead on the frame its name tells"""
    path, s = flow.job.marks[int(arg)], context.scene
    n = re.search(r'(?:frame|帧)[-_ ]*(\d+)', path.stem, re.I)
    f = int(n[1]) if n else None
    if f is not None and s.frame_start <= f <= s.frame_end:
        s.frame_set(f)
    image_at(path, f if f is not None else path.name)


def _wipe(context, arg):
    if model.now.wipe:
        flow.plain_view()
    else:
        show_wipe()


ACTIONS = {
    'other_frame': _other_frame,
    'crop': lambda context, arg: show_frame(work.frame(), True),
    'sample': _sample,
    'clear_image': _clear_image,
    'mark': _mark,
    'wipe': _wipe,
}
