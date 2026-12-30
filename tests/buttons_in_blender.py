"""In Blender, from test_buttons.py: every button of Work pressed, with a stand-in for what it does. Says what each press called."""

from blender_side import tell

import bpy

from model3d_studio import work

NAMES = [
    'add_camera', 'camera_back', 'clip_measure', 'clip_person', 'clip_thing', 'compare_back', 'compare_fix', 'compare_go_on',
    'compare_next', 'compare_stop', 'copy_pose', 'copy_thing', 'drop_pose', 'drop_thing', 'feet_here', 'feet_range', 'fix',
    'full_result', 'go_back', 'goto', 'hold_pose', 'looking', 'make_room', 'mirror_pose', 'next_thing', 'nudge_person', 'page',
    'paste_pose', 'pin', 'preview_drop', 'preview_frame', 'preview_keep', 'preview_swap', 'preview_wider', 'quick_check',
    'ready_pose', 'remove_person', 'save_camera', 'save_pose', 'shift', 'sit_here', 'smooth_jitter', 'smooth_range',
    'start_lines', 'thing_down', 'turn_person', 'turn_thing', 'unpin', 'use_camera', 'use_lines',
]  # fmt: skip
OTHERS = [
    'step',
    'window',
    'tell',
    'preview',
    'no_such_button',
    '',
]  # functions of work that no button may call, and none

called = []
for name in NAMES + OTHERS[:4]:
    assert callable(getattr(work, name)), name
    setattr(work, name, lambda *args, name=name: called.append([name, *args]))

import model3d_studio  # noqa: E402 - the buttons are made only now, from the stand-ins

model3d_studio.register()
try:
    for name in NAMES + OTHERS:
        called.clear()
        done = bpy.ops.m3ds.work(what=name, arg='3')
        tell('press ' + name, done=sorted(done), called=[list(c) for c in called])
finally:
    model3d_studio.unregister()
