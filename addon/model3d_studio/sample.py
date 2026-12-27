"""Sample data for looking at the screens before their tools are connected. Started with MODEL3D_SAMPLE=<folder>, which holds start.blend,
original.mp4 and practice.qc.json: the practice shot and the real report the client's checker gave of it."""

import json
from pathlib import Path

import bpy

from . import cards, model


def load(folder):
    folder = Path(folder)
    bpy.ops.wm.open_mainfile(filepath=str(folder / 'start.blend'), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    camera = scene.camera.data
    video = bpy.data.images.load(str(folder / 'original.mp4'))
    back = camera.background_images.new()
    back.image, back.display_depth, back.frame_method = video, 'FRONT', 'FIT'
    back.image_user.frame_duration, back.image_user.use_auto_refresh = scene.frame_end, True
    m = model.now = model.Model()
    m.shots = [
        model.Shot(
            '001',
            'working',
            True,
            [
                '人物在接近结尾时离开了地面。\n第 12 到 20 帧，左手要放在桌子上面。\n0:01.2 时头要看向桌子。',
                'The person is above the floor near the end.\nFrames 12 to 20: the left hand belongs on top of the table.\n'
                'At 0:01.2 the head looks at the table.',
            ],
            1,
        ),
        model.Shot('002', 'new'),
        model.Shot('003', 'problems'),
        model.Shot('004', 'ready'),
    ]
    m.saved = '10:42'
    m.ready = {k: 'good' for k in ('size_speed', 'original', 'camera_there', 'floor_there', 'people_there')}
    m.people = [model.Person('人物_A')]
    m.report = json.loads((folder / 'practice.qc.json').read_text('utf-8'))
    m.result = {'outcome': 'problems'}
    renew()
    scene.frame_set(1)


def renew():
    m = model.now
    m.cards = cards.cards(m.report, m.names())
