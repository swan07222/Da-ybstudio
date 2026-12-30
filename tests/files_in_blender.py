"""Run inside Blender by use.py --stop files: the File menu. A .blend with no video beside it is opened, the panel asks for the video, the
work goes on without it (no final check, no ZIP), is exported as FBX and .blend, and then gets its video and can be checked."""

import shutil

import bpy

from blender_side import expect, picture, play, settled
from model3d_studio import checks, flow, jobs, model, texts, ui, versions


def story():
    m = model.now
    yield 1
    yield from settled()
    expect('start-up test', not m.unfit, m.unfit)
    expect('no file open: says what to do', m.step == 1 and ui.now_text() == texts.t('now_open'), ui.now_text())
    yield 0.5
    picture('files-1-start')
    desk = flow.bundle.temp / 'my desk'
    desk.mkdir(parents=True)
    file = desk / 'Walk scene.blend'
    shutil.copyfile(flow.bundle.app / 'sample/start.blend', file)
    before = file.read_bytes()
    bpy.ops.m3ds.open(filepath=str(file))
    yield 0.4
    yield from settled()
    expect('asks for the video', m.asks_video == str(file), m.asks_video, m.trouble)
    yield 0.4
    picture('files-2-ask-video')
    bpy.ops.m3ds.do(what='without_video')
    yield 0.4
    yield from settled()
    yield 1
    yield from settled()
    expect(
        'open without a video', bool(flow.job) and flow.job.video is None and flow.job.title == 'Walk scene', m.trouble
    )
    if not flow.job:
        return
    for p in m.people:
        p.name = p.name or 'Person'
    m.reached = 4
    flow.name_typed('Man in black')
    yield 1.5
    yield from settled()
    expect('frames of the scene', flow.facts['frames'] == bpy.context.scene.frame_end, flow.facts)
    picture('files-3-open')
    bpy.ops.m3ds.step(n=4)
    yield 0.6
    picture('files-4-not-checked')
    bpy.ops.m3ds.do(what='check')
    expect('no final check', m.trouble and m.trouble['text'][1] == checks.NO_VIDEO[1], m.trouble)
    m.trouble = None
    bpy.context.window_manager.m3ds_side = True
    expect('no side by side', not bpy.context.window_manager.m3ds_side)
    m.trouble = None
    from model3d_studio import work

    work.quick_check()
    yield 0.4
    yield from settled()
    expect('a quick check still finds problems', m.quick is not None and bool(m.cards), m.trouble)
    yield 0.4
    picture('files-5-quick')
    for kind in ('.fbx', '.blend'):
        bpy.ops.m3ds.export(filepath=str(desk / f'fixed{kind}'), kind=kind)
        yield 0.4
        yield from settled()
        expect(f'exported {kind}', (desk / f'fixed{kind}').is_file() and m.exported.endswith(kind), m.trouble)
    yield 0.4
    picture('files-6-exported')
    task = flow.job.folder / 'work/workspace.json'
    task.write_text('{"task": "t1"}', encoding='utf-8')
    yield 0.6
    bpy.ops.m3ds.step(n=4)
    yield 0.6
    picture('files-6b-task')
    bpy.ops.m3ds.do(what='submit')
    yield 0.4
    yield from settled()
    expect('a task of a workspace is submitted', task.with_name('submit-request.json').is_file(), m.trouble)
    yield 1.2
    expect('and said so', ui.now_text() == texts.t('now_submitting'), ui.now_text())
    task.with_name('submit-request.json').unlink()  # as the Studio window does when it was sent
    task.with_name('submit-result.json').write_text('{"state": "sent", "zh": "", "en": ""}', encoding='utf-8')
    task.unlink()
    yield 1.2
    expect('sent, as the window said', ui.now_text() == texts.t('now_submitted'), ui.now_text())
    yield 0.4
    picture('files-6c-submitted')
    task.write_text('{"task": "t1"}', encoding='utf-8')
    jobs.write_json(flow.job.work_dir / jobs.TAKEN, {'work': jobs.work_mark(flow.job)})  # as launcher.submission does
    next(o for o in bpy.context.scene.objects if o.type == 'MESH').location.x += 0.1
    bpy.ops.ed.undo_push(message='moved')
    flow.save()
    yield 1.2
    expect('changed since it was sent', ui.now_text() == texts.t('now_submit_changed'), ui.now_text())
    yield 0.4
    picture('files-6d-changed')
    task.unlink()  # the Studio window takes it away once the work arrived
    yield 1.2
    expect('and stays so once it is no task', ui.now_text() == texts.t('now_submit_changed_ask'), ui.now_text())
    yield 0.4
    picture('files-6e-changed-ask')
    expect('the file itself was not touched', file.read_bytes() == before)
    bpy.ops.m3ds.original(filepath=str(flow.bundle.app / 'sample/original.mp4'))
    yield 0.4
    yield from settled()
    yield 1
    yield from settled()
    expect('the video is there now', bool(flow.job) and flow.job.video is not None, m.trouble)
    expect('and behind the camera', any(i.name.startswith(flow.VIDEO) for i in bpy.data.images))
    bpy.ops.m3ds.step(n=4)
    yield 0.6
    picture('files-7-with-video')
    bpy.ops.m3ds.step(n=1)
    yield 0.6
    expect('listed by its own name', any(s.title == 'Walk scene' for s in m.shots))
    picture('files-8-recent')
    job = flow.job
    bpy.ops.m3ds.do(what='close_file')
    yield 1
    versions.keep(job, always=True)
    job.blend.unlink()  # as a virus scanner does
    flow.want(job.package)  # opens it and moves on to Fix by itself
    yield 1
    yield from settled()
    yield 3
    yield from settled()
    expect('an earlier save took its place, said on Fix too', m.step >= 3 and bool(m.recovered), m.step, m.recovered)
    picture('files-9-recovered')
    bpy.ops.m3ds.do(what='close_recovered')
    expect('closed for good', not m.recovered and not flow.job.state.get('recovered'))
    m.guessed = {m.people[0].object}
    bpy.ops.m3ds.do(what='check')
    yield 0.6
    expect('sent to Identify and told why', m.step == 2 and bool(m.said) and m.said[0] == 'names_guessed', m.said)
    picture('files-10-guessed')


play(story())
