"""A fresh Blender that reads or writes one file for conversion.py: blender -b --python convert.py -- open|whole|save SOURCE TARGET
open: SOURCE (.blend or .fbx) as a .blend of this Blender at TARGET. whole: the same of a .blend that goes to other PCs: its pictures
and sounds are packed in it, and one that links to other .blend files is refused. save: SOURCE (.blend) as TARGET (.blend or .fbx).
Answers with one line: STUDIO {...}. Scripts in the file never run (--disable-autoexec)."""

import json
from pathlib import Path
import sys

import bpy


def say(**answer):
    print('STUDIO ' + json.dumps(answer), flush=True)


def open_blend(path):
    bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)


def moving_range(scene):
    """An FBX says no length: from the first to the last key"""
    ends = [a.frame_range for a in bpy.data.actions if a.frame_range[1] > a.frame_range[0]]
    if ends:
        scene.frame_start = round(min(e[0] for e in ends))
        scene.frame_end = max(scene.frame_start + 1, round(max(e[1] for e in ends)))


def relative_files():
    """The file names others by a path relative to itself, so it cannot simply be copied elsewhere"""
    named = [*bpy.data.libraries, *bpy.data.images, *bpy.data.movieclips, *bpy.data.sounds, *bpy.data.cache_files]
    return any(x.filepath.startswith('//') and not getattr(x, 'packed_file', None) for x in named)


def pack():
    """Pictures and sounds the file only names, into it. True when there were any; one that is missing stays missing"""
    outside = [
        x
        for x in (*bpy.data.images, *bpy.data.sounds, *bpy.data.fonts)
        if x.filepath and x.filepath != '<builtin>' and not x.packed_file and getattr(x, 'source', 'FILE') == 'FILE'
    ]
    for x in outside:
        try:
            x.pack()
        except RuntimeError as exc:
            print(f'not packed: {x.filepath}: {exc}')
    return bool(outside)


mode, source, target = sys.argv[sys.argv.index('--') + 1 :]
if mode == 'open' and source.lower().endswith('.fbx'):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=source)
    scene = bpy.context.scene
    moving_range(scene)
    cameras = [o for o in scene.objects if o.type == 'CAMERA']
    if scene.camera is None and cameras:
        scene.camera = cameras[0]
    bpy.ops.wm.save_as_mainfile(filepath=target)
    say(objects=len(scene.objects))
elif mode in ('open', 'whole'):
    open_blend(source)
    made = tuple(bpy.data.version)
    if made[:2] > bpy.app.version[:2]:
        say(error='newer', version='.'.join(map(str, made[:2])))
    elif mode == 'whole' and len(bpy.data.libraries):
        say(error='linked', files=[Path(x.filepath).name for x in bpy.data.libraries])
    elif mode == 'whole' and pack():
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=target, relative_remap=True)
        say(packed=True)
    elif made[:2] == bpy.app.version[:2] and not relative_files():
        say(as_is=True)
    else:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=target, relative_remap=True)
        say(converted='.'.join(map(str, made[:2])))
else:
    open_blend(source)
    if target.lower().endswith('.fbx'):
        bpy.ops.export_scene.fbx(
            filepath=target,
            bake_anim=True,
            bake_anim_use_all_actions=False,
            bake_anim_use_nla_strips=False,
            bake_anim_simplify_factor=0,
            add_leaf_bones=False,
        )
    else:
        bpy.ops.wm.save_as_mainfile(filepath=target, copy=True, relative_remap=True)
    say(saved=True)
