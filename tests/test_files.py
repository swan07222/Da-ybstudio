"""Opening a Blender, Maya or FBX file as a shot, exporting it, and the tasks of a workspace. The conversions themselves run in a real
Blender when this PC has one (Convert); everywhere else a stand-in copies the file"""

import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock
import zipfile

from built_tool import TOOL
from folders import fresh
from model3d_studio import checks, conversion, exporting, files, jobs, launcher, notes, setup_scene
from model3d_studio.bundle import Bundle
from model3d_studio.packcheck import NO_WINDOW, Stop

BLENDER = Path(r'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe')


def as_is(bundle, mode, source, target, cancelled=None):
    if mode == 'save' or Path(source).suffix == '.fbx':
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_bytes(Path(source).read_bytes())
    return {'as_is': mode in ('open', 'whole') and Path(source).suffix == '.blend'}


class Folders(unittest.TestCase):
    def setUp(self):
        self.dir = fresh(self)
        self.bundle = Bundle(self.dir / 'studio')
        for d in (self.bundle.jobs, self.bundle.finished, self.bundle.settings):
            d.mkdir(parents=True)
        self.bundle.version_file.write_text(json.dumps({'tool': '1.0.0', 'blender': '5.3.0'}))
        self.bundle = Bundle(self.dir / 'studio')  # it looks for its Blender by the version

    def here(self):
        return [p.name for p in self.bundle.jobs.iterdir() if not p.name.startswith('.')]

    def file(self, name, data=b'scene', folder='desk'):
        path = self.dir / folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return path

    def job(self, name):
        return jobs.Job(self.bundle.jobs / name)


class Files(Folders):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(conversion, '_blender', as_is)
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, file, **options):
        return files.open_file(self.bundle, file, **options)

    def test_a_file_with_its_video_is_a_shot(self):
        file = self.file('角色 Walk v2.blend')
        self.file('other.mp4', b'other')
        video = self.file('角色 Walk v2.MOV', b'video')
        name = self.open(file)['package']
        job = self.job(name)
        self.assertIsNone(job.problem)
        self.assertRegex(name, r'^walk_v2_[0-9a-f]{8}-1$')
        self.assertEqual((job.title, job.video.read_bytes(), job.status), (file.stem, video.read_bytes(), 'new'))
        self.assertEqual(files.source_of(job), Path(os.path.normcase(file)))
        self.assertEqual(self.open(file)['package'], name, 'opened again: the same work')
        file.write_bytes(b'a new scene')
        self.assertNotEqual(self.open(file)['package'], name, 'a changed file never replaces the work on the old one')

    def test_no_video_is_asked_for_and_can_be_left_out(self):
        file = self.file('a.blend')
        self.file('one.mp4'), self.file('two.mp4')
        self.assertEqual(self.open(file), {'need_video': True, 'guess': ''})
        self.assertEqual(self.here(), [])
        job = self.job(self.open(file, without=True)['package'])
        self.assertIsNone(job.problem)
        self.assertIsNone(job.video)
        self.assertEqual(launcher.submission(self.bundle, job.package, self.dir / 'submit')['saved'], 0, 'never opened')
        work = job.open_copy()
        work.write_bytes(b'my work')
        sent = launcher.submission(self.bundle, job.package, self.dir / 'submit')
        when = int(work.stat().st_mtime * 1000)
        self.assertEqual((sent['checked'], sent['saved'], Path(sent['file']).read_bytes()), (False, when, b'my work'))
        self.assertEqual(job.video_digest(), '')
        self.assertEqual(launcher.state(self.bundle)['shots'][0]['video'], False)
        self.assertEqual(
            checks.full_check(self.bundle, job)['en'], checks.NO_VIDEO[1], 'never passed without its video'
        )
        self.assertRaises(Stop, files.set_video, self.bundle, job, file)
        files.set_video(self.bundle, job, self.file('one.mp4', b'the video'))
        job = self.job(job.package)
        self.assertIsNone(job.problem)
        self.assertEqual(job.video.read_bytes(), b'the video')
        job.verify_video()

    def test_a_strange_video_is_only_a_guess(self):
        file, video = self.file('scene.blend'), self.file('holiday.mp4')
        self.assertEqual(self.open(file), {'need_video': True, 'guess': str(video)})
        self.assertEqual(self.here(), [])

    def test_the_video_of_another_scene_is_no_guess(self):
        self.file('A.blend')
        theirs, mine = self.file('A.mp4'), self.file('B.blend')
        self.assertEqual(self.open(mine), {'need_video': True, 'guess': ''})
        reference = self.file('reference.mov')
        self.assertEqual(self.open(mine)['guess'], str(reference))
        for name in ('A v2.blend', 'A-fixed.blend', 'a (2).fbx'):  # another version of the same scene
            reference.unlink(missing_ok=True)
            self.assertEqual(self.open(self.file(name))['guess'], str(theirs), name)
        self.file('shot_001.blend', folder='numbers')
        self.file('shot_001.mp4', folder='numbers')
        self.assertEqual(self.open(self.file('shot_002.blend', folder='numbers'))['guess'], '')

    def test_the_wrong_original_can_be_replaced(self):
        job = self.job(self.open(self.file('a.blend'), video=self.file('one.mp4', b'wrong'))['package'])
        job.open_copy().write_bytes(b'my work')
        zipped = self.bundle.finished / f'{job.package}.zip'
        zipped.write_bytes(b'zip')
        job.save_state(
            people=[], links={'a': 'b'}, last={'outcome': 'passed', 'zip': zipped.name, 'stamp': job.stamp()}
        )
        files.replace_video(self.bundle, job, self.file('two.mov', b'right'))
        job = self.job(job.package)
        self.assertEqual((job.problem, job.video.name, job.video.read_bytes()), (None, 'original.mov', b'right'))
        job.verify_video()
        self.assertEqual(job.blend.read_bytes(), b'my work')
        self.assertEqual(
            {k: job.state.get(k) for k in ('people', 'links', 'last')},
            {'people': None, 'links': {'a': 'b'}, 'last': None},
        )
        self.assertFalse(zipped.exists())
        self.assertRaises(Stop, files.replace_video, self.bundle, job, self.file('a.webm'))
        (job.work_dir / files.SOURCE).unlink()
        self.assertRaises(Stop, files.replace_video, self.bundle, job, self.file('one.mp4'))

    def test_the_same_file_from_another_place(self):
        name = self.open(self.file('a.blend'), without=True)['package']
        copy = self.file('a.blend', folder='stick')
        same = self.open(copy, without=True)
        self.assertEqual((same['same'], same['title']), (name, 'a'))
        self.assertEqual(same['time'], self.job(name).worked_on)
        self.assertEqual(self.open(copy, choice='continue'), {'package': name})
        self.assertEqual(files.source_of(self.job(name)), Path(os.path.normcase(copy)))
        self.assertEqual(self.open(copy), {'package': name})
        self.assertNotEqual(self.open(self.dir / 'desk/a.blend', without=True, choice='new')['package'], name)

    def test_maya_gets_the_surroundings_of_the_person(self):
        given = json.dumps({'ProgramData': 'C:/PD', 'ADSKFLEX': '1', 'SECRET': 'x'})
        with mock.patch.dict(os.environ, {'YB_MAYA_ENV': given, 'PROGRAMDATA': 'other'}):
            env = conversion._maya_env()
        self.assertEqual({env[k] for k in env if k.upper() == 'PROGRAMDATA'}, {'C:/PD'})
        self.assertEqual((env['ADSKFLEX'], 'SECRET' in env, 'YB_MAYA_ENV' in env), ('1', False, False))

    def test_why_an_export_failed(self):
        good = self.file('good.zip', b'zip')
        out = self.dir / 'out'
        out.mkdir()
        items = [{'title': 'a', 'file': str(good)}]
        for exc, word in (
            (OSError(28, 'x'), 'full'),
            (OSError(30, 'x'), 'write-protected'),
            (PermissionError(), 'using'),
        ):
            with mock.patch.object(files.fsutil, 'atomic_copy', side_effect=exc):
                self.assertIn(word, exporting.export_all(self.bundle, out, 'zip', items)['failed'][0]['en'])
        changed = [{**items[0], 'sha256': '0' * 64}]
        self.assertIn('Check the shot', exporting.export_all(self.bundle, out, 'zip', changed)['failed'][0]['en'])
        with mock.patch('model3d_studio.upload.read_back', return_value='0'):
            self.assertIn('not whole', exporting.export_all(self.bundle, out, 'zip', items)['failed'][0]['en'])
        self.assertEqual(list(out.iterdir()), [])

    def test_a_shot_of_the_website_keeps_its_name(self):
        shot = self.dir / 'stick/p1_t001-1'
        (shot / 'target').mkdir(parents=True)
        (shot / 'start.blend').write_bytes(b'one')
        (shot / 'target/original.mp4').write_bytes(b'video')
        self.assertEqual(self.open(shot / 'start.blend')['package'], 'p1_t001-1')
        self.assertEqual(self.open(self.bundle.jobs / 'p1_t001-1/start.blend')['package'], 'p1_t001-1')
        loose = self.file('p1_t002-1.blend')
        self.assertEqual(self.open(loose, without=True)['package'], 'p1_t002-1')

    def test_what_cannot_be_opened_is_said(self):
        for file in (self.file('a.txt'), self.dir / 'gone.blend'):
            self.assertRaises(Stop, self.open, file)
        with mock.patch.object(conversion, 'mayapy', lambda: None), self.assertRaises(Stop) as stop:
            self.open(self.file('a.mb'), without=True)
        self.assertIn('FBX', stop.exception.en)
        self.assertEqual(self.here(), [], 'nothing half made is left')

    def test_no_maya_is_said_before_the_video_is_asked_for(self):
        file = self.file('a.ma')
        with mock.patch.object(conversion, 'mayapy', lambda: None):
            for ask in (self.open, lambda f: files.make_task(self.bundle, f, self.dir / 'task')):
                with self.assertRaises(Stop) as stop:
                    ask(file)
                self.assertIn('Maya is not on this PC', stop.exception.en)
        with mock.patch.object(conversion, 'mayapy', lambda: Path('mayapy.exe')):
            self.assertTrue(self.open(file)['need_video'])

    def test_maya_goes_through_fbx(self):
        ran = []

        def run(bundle, args, env, what, cancelled=None):
            ran.append([str(a) for a in args[1:]])
            Path(args[-1]).write_bytes(b'made')
            return {'saved': True}

        with (
            mock.patch.object(conversion, 'mayapy', lambda: Path('mayapy.exe')),
            mock.patch.object(conversion, '_run', run),
        ):
            job = self.job(self.open(self.file('a.ma'), without=True)['package'])
            out = exporting.export(self.bundle, job, self.dir / 'desk/back.mb')
        self.assertEqual([r[1] for r in ran], ['to-fbx', 'from-fbx'])
        self.assertEqual(out.read_bytes(), b'made')

    def test_export(self):
        job = self.job(self.open(self.file('a.blend'), without=True)['package'])
        job.open_copy().write_bytes(b'my work')
        for name in ('out.blend', 'out.fbx'):
            self.assertEqual(exporting.export(self.bundle, job, self.dir / 'desk' / name).read_bytes(), b'my work')
        self.assertRaises(Stop, exporting.export, self.bundle, job, self.dir / 'desk/out.obj')
        self.assertRaises(Stop, exporting.export, self.bundle, job, job.blend)
        self.assertEqual([p.name for p in (self.dir / 'desk').iterdir() if 'part' in p.name], [])

    def test_a_place_that_cannot_be_written_to_is_no_damaged_file(self):
        job = self.job(self.open(self.file('a.blend'), without=True)['package'])
        in_the_way = self.file('no-folder', b'')
        with mock.patch.object(conversion, '_blender', side_effect=AssertionError('Blender was started')):
            for kind in ('.blend', '.fbx'):
                with self.assertRaises(Stop) as stop:
                    exporting.export(self.bundle, job, in_the_way / f'out{kind}')
                self.assertNotIn('damaged', stop.exception.en)
                self.assertIn('Writing went wrong', stop.exception.en)

    def test_export_all_goes_on_past_a_bad_one(self):
        good = self.dir / 'good.zip'
        with zipfile.ZipFile(good, 'w') as z:
            z.writestr('model_3d/x.blend', 'my work')
        bad = self.file('bad.zip', b'not a zip')
        items = [{'title': t, 'file': str(f)} for t, f in (('Walk: 1', good), ('Walk: 1', good), ('bad', bad))]
        out, told = self.dir / 'out', []
        out.mkdir()
        done = exporting.export_all(self.bundle, out, '.fbx', items, lambda *n: told.append(n))
        self.assertEqual(
            (done['done'], [f['title'] for f in done['failed']]), (['Walk_ 1.fbx', 'Walk_ 1 (2).fbx'], ['bad'])
        )
        self.assertEqual((out / 'Walk_ 1.fbx').read_bytes(), b'my work')
        self.assertEqual(told[-1], (3, 3))
        self.assertEqual(exporting.export_all(self.bundle, out, 'zip', items[:1])['done'], ['Walk_ 1.zip'])
        named = [{'title': 'good', 'file': str(good)}]
        self.assertEqual(exporting.export_all(self.bundle, out, 'zip', named)['done'], ['good.zip'])
        self.assertRaises(Stop, exporting.export_all, self.bundle, self.bundle.jobs, 'zip', items)

    def test_what_was_exported_is_remembered(self):
        out = self.dir / 'out'
        out.mkdir()
        shots = []
        for name in ('a', 'b'):
            job = self.job(self.open(self.file(f'{name}.blend', name.encode()), video=self.file('v.mp4'))['package'])
            job.open_copy()
            zipped = self.bundle.finished / f'{job.package}.zip'
            zipped.write_bytes(name.encode())
            last = {'outcome': 'passed', 'zip': zipped.name, 'zip_sha256': jobs.sha256(zipped), 'zip_bytes': 1}
            job.save_state(last={**last, 'stamp': job.stamp()})
            shots.append(job)

        def names(new=False):
            return [i['title'] for i in exporting.finished_items(self.bundle, shots, new)]

        def rows():
            return {r['title']: r.get('exported') for r in launcher.state(self.bundle)['shots']}

        self.assertEqual((names(), rows()), (['a', 'b'], {'a': False, 'b': False}))
        gone = {**exporting.finished_items(self.bundle, shots)[1], 'file': str(self.dir / 'gone.zip')}
        made = exporting.export_all(self.bundle, out, 'zip', [exporting.finished_items(self.bundle, shots)[0], gone])
        self.assertEqual((made['done'], [f['title'] for f in made['failed']]), ([f'{shots[0].package}.zip'], ['b']))
        self.assertEqual(
            (names(new=True), rows()), (['b'], {'a': True, 'b': False}), 'the one that failed is still new'
        )
        self.assertEqual(names(), ['a', 'b'])
        with mock.patch.object(conversion, 'from_blend', side_effect=lambda bundle, blend, target, cancelled: target):
            exporting.export(self.bundle, shots[1], out / 'b.fbx')  # one shot alone, in any form
        self.assertEqual(rows(), {'a': True, 'b': True})
        alone = out / 'alone.zip'
        self.assertEqual(exporting.export(self.bundle, shots[1], alone).read_bytes(), b'b')
        self.assertRaises(Stop, exporting.export, self.bundle, shots[1], self.bundle.finished / 'x.zip')
        zipped = self.bundle.finished / f'{shots[0].package}.zip'  # fixed and checked again: new work
        zipped.write_bytes(b'better')
        last = {'outcome': 'passed', 'zip': zipped.name, 'zip_sha256': jobs.sha256(zipped), 'zip_bytes': 6}
        shots[0].save_state(last={**last, 'stamp': shots[0].stamp()})
        self.assertEqual(names(new=True), ['a'])
        tasks = [{'title': 't', 'file': str(zipped), 'task': 't4'}, {'title': 'x', 'file': 'gone.zip', 'task': 't5'}]
        self.assertEqual(exporting.export_all(self.bundle, out, 'zip', tasks)['tasks'], ['t4'])

    def test_a_task_from_its_owner_to_a_member_and_back(self):
        file = self.file('scene.blend')
        self.file('scene.mp4', b'video')
        made = files.make_task(self.bundle, file, self.dir / 'task')
        self.assertEqual((made['title'], made['video'], made['source']), ('scene', True, jobs.sha256(file)))
        source = self.dir / 'task' / made['package']
        self.assertEqual(launcher.take_task(self.bundle, source), 'added')
        job = self.job(made['package'])
        job.open_copy().write_bytes(b'my work')
        self.assertEqual(launcher.take_task(self.bundle, source), 'there', 'the work begun is kept')
        self.assertEqual(job.blend.read_bytes(), b'my work')
        with self.assertRaises(Stop) as stop:
            launcher.submission(self.bundle, job.package, self.dir)
        self.assertIn('final check', stop.exception.en)
        z = self.bundle.finished / f'{job.package}.zip'
        z.write_bytes(b'zip')
        last = {'outcome': 'passed', 'zip': z.name, 'zip_sha256': jobs.sha256(z), 'zip_bytes': 3, 'score': 5}
        job.save_state(last={**last, 'stamp': job.stamp()})
        sent = launcher.submission(self.bundle, job.package, self.dir)
        self.assertEqual((sent['file'], sent['checked'], sent['score'], sent['size']), (str(z), True, 5, 3))
        done = notes.note_key('手穿过桌子')
        job.save_state(notes={done: {'status': notes.DONE, 'range': [3, 4]}, 'n0': {'status': notes.DONE}})
        files.review(job, '手穿过桌子')
        self.assertEqual(
            job.state['notes'], {done: {'range': [3, 4]}, 'n0': {'status': notes.DONE}}, 'asked again: open'
        )
        self.assertEqual((job.notes, job.fix, job.status), ('手穿过桌子', True, 'working'), 'returned: checked again')

        def shown():
            return {k: launcher.state(self.bundle)['shots'][0].get(k) for k in ('fix', 'asReturned')}

        old = job.folder / 'review/notes.txt'
        os.utime(old, (old.stat().st_atime, old.stat().st_mtime + 60))
        self.assertEqual(shown(), {'fix': True, 'asReturned': True})
        accepted = job.work_dir / 'accepted.json'
        accepted.write_text('{}')
        os.utime(accepted, (0, old.stat().st_mtime + 60))
        self.assertEqual((shown(), job.fix), ({'fix': False, 'asReturned': None}, True), 'accepted: nothing to edit')
        os.utime(old, (0, old.stat().st_mtime + 120))
        self.assertEqual(shown(), {'fix': True, 'asReturned': True}, 'sent back once more')
        (source / 'start.blend').write_bytes(b'other')
        self.assertRaises(Stop, launcher.take_task, self.bundle, source)

    def test_a_task_without_a_video_is_never_called_checked(self):
        file = self.file('scene.blend')
        self.assertEqual(files.make_task(self.bundle, file, self.dir / 'task'), {'need_video': True, 'guess': ''})
        made = files.make_task(self.bundle, file, self.dir / 'task', without=True)
        launcher.take_task(self.bundle, self.dir / 'task' / made['package'])
        self.job(made['package']).open_copy().write_bytes(b'my work')
        sent = launcher.submission(self.bundle, made['package'], self.dir / 'out')
        self.assertEqual((sent['checked'], Path(sent['file']).read_bytes()), (False, b'my work'))


FFMPEG = TOOL / 'app/ffmpeg/ffmpeg.exe'


@unittest.skipUnless(FFMPEG.is_file(), 'needs the FFmpeg of a built tool')
class Videos(Folders):
    """Real videos and real FFmpeg. A phone stores an upright one sideways, with a mark that tells players to turn it"""

    def setUp(self):
        super().setUp()
        self.bundle.ffmpeg, self.bundle.ffprobe = FFMPEG, FFMPEG.with_name('ffprobe.exe')
        patch = mock.patch.object(conversion, '_blender', as_is)
        patch.start()
        self.addCleanup(patch.stop)

    def ffmpeg(self, *args):
        subprocess.run([str(a) for a in (FFMPEG, '-v', 'error', *args)], check=True, creationflags=NO_WINDOW)

    def video(self, name, *mark):
        plain, out = self.dir / 'plain.mp4', self.dir / 'desk' / name
        out.parent.mkdir(exist_ok=True)
        if not plain.exists():
            look = ['-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=30000/1001', '-f', 'lavfi', '-i', 'sine']
            self.ffmpeg(*look, '-t', '1', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', plain)
        self.ffmpeg(*mark, '-i', plain, '-c', 'copy', out)
        return out

    def facts(self, video):
        return setup_scene.probe_video(files._tools(self.bundle), video, self.dir / 'facts.log')

    def streams(self, video):
        ask = [self.bundle.ffprobe, '-v', 'error', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0', video]
        return subprocess.run([str(a) for a in ask], capture_output=True, text=True, creationflags=NO_WINDOW).stdout

    def test_a_sideways_video_gets_upright_frames(self):
        file, video = self.file('walk.blend'), self.video('walk.mov', '-display_rotation', '90')
        before = video.read_bytes()
        was = self.facts(video)
        self.assertEqual((was['width'], was['height']), (320, 180), 'the packer takes it for a wide one')
        made = files.open_file(self.bundle, file)
        self.assertTrue(made['turned'])
        job = self.job(made['package'])
        now = self.facts(job.video)
        self.assertEqual((now['width'], now['height']), (180, 320))
        self.assertEqual(
            (now['frames'], now['rate']), (was['frames'], was['rate']), 'the same frames at the same times'
        )
        self.assertEqual(setup_scene.turned(files._tools(self.bundle), job.video, self.dir / 'again.log'), 0)
        self.assertEqual(sorted(self.streams(job.video).split()), ['audio', 'video'])
        self.assertEqual(video.read_bytes(), before, "the person's own file is only read")
        job.verify_video()

    def test_a_file_that_is_no_video_is_not_taken_for_one(self):
        file, text = self.file('walk.blend'), self.file('notes.mp4', b'only words')
        sound = self.dir / 'desk/sound.m4v'
        self.ffmpeg('-f', 'lavfi', '-i', 'sine', '-t', '1', '-c:a', 'aac', sound)
        cut = self.file('cut.mp4', self.video('good.mp4').read_bytes()[:20000])
        shot = self.job(files.open_file(self.bundle, file, without=True)['package'])
        for bad in (text, self.file('empty.mov', b''), sound, cut):
            for take in (
                lambda video: files.open_file(self.bundle, self.file('other.blend', b'2'), video),
                lambda video: files.make_task(self.bundle, file, self.dir / 'task', video),
                lambda video: files.set_video(self.bundle, shot, video),
                lambda video: files.replace_video(self.bundle, shot, video),
            ):
                with self.assertRaises(Stop, msg=bad.name) as stop:
                    take(bad)
                self.assertIn(f'“{bad.name}” cannot be opened as a video', stop.exception.en)
        self.assertEqual((self.here(), self.job(shot.package).video), ([shot.package], None), 'nothing was made')

    def test_a_broken_video_beside_the_file_is_said_and_can_be_left_out(self):
        file, bad = self.file('walk.blend'), self.file('walk.mp4', b'x')
        asked = {'need_video': True, 'guess': '', 'bad': str(bad)}
        self.assertEqual(files.open_file(self.bundle, file), asked)
        self.assertEqual(files.make_task(self.bundle, file, self.dir / 'task'), asked)
        job = self.job(files.open_file(self.bundle, file, without=True)['package'])
        self.assertEqual((job.problem, job.video), (None, None))
        other = self.file('run.blend', b'2')
        bad.unlink()
        self.file('strange.mp4', b'x')
        self.assertEqual(files.open_file(self.bundle, other), {'need_video': True, 'guess': ''}, 'nor offered')

    def test_what_studio_could_use_before_is_still_taken(self):
        plain = self.video('walk.mp4')
        for name, how in (
            ('a.mov', ['-c:v', 'prores_ks']),
            ('b.mkv', ['-c:v', 'ffv1']),
            ('c.avi', ['-c:v', 'mpeg4', '-an']),
            ('d.m4v', ['-c:v', 'libx264', '-frames:v', '1']),
            ('e.mkv', ['-c:v', 'libvpx-vp9', '-an']),
        ):
            with self.subTest(name):
                out = self.dir / 'desk' / name
                try:
                    self.ffmpeg('-i', plain, *how, out)
                except subprocess.CalledProcessError:
                    self.skipTest('this FFmpeg cannot write it')
                self.assertEqual(files._video_or_stop(self.bundle, out), out)

    def test_an_upright_one_is_copied_as_it_is(self):
        file, video = self.file('walk.blend'), self.video('walk.mp4')
        made = files.open_file(self.bundle, file)
        self.assertNotIn('turned', made)
        self.assertEqual(self.job(made['package']).video.read_bytes(), video.read_bytes())

    def test_a_replaced_original_is_turned_too(self):
        job = self.job(files.open_file(self.bundle, self.file('a.blend'), without=True)['package'])
        for name, mark, want in (('one.mp4', '-90', (180, 320)), ('two.mov', '180', (320, 180))):
            self.assertTrue(
                files.replace_video(self.bundle, job, self.video(name, '-display_rotation', mark))['turned']
            )
            job = self.job(job.package)
            facts = self.facts(job.video)
            self.assertEqual((facts['width'], facts['height']), want)
            job.verify_video()
        self.assertEqual([p.name for p in (job.folder / 'target').iterdir()], ['original.mov'])


@unittest.skipUnless(BLENDER.is_file(), 'needs Blender 5.3')
class Convert(Folders):
    MAKE = (
        'import bpy,sys\n'
        "o=bpy.data.objects['Cube']\n"
        'for f,x in ((5,0),(45,3)):\n o.location.x=x; o.keyframe_insert("location",frame=f)\n'
        "bpy.context.scene.frame_start,bpy.context.scene.frame_end=5,45\n"
        'bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n'
    )
    LOOK = (
        'import bpy,sys\n'
        's=bpy.context.scene; o=bpy.data.objects["Cube"]\n'
        's.frame_set(s.frame_end)\n'
        'print("LOOK",s.frame_end-s.frame_start,round(o.matrix_world.translation.x,2),s.camera is not None)\n'
    )

    def run_blender(self, code, *args):
        args = [BLENDER, '-b', '--factory-startup', *args[:-1], '--python-expr', code, '--', args[-1]]
        done = subprocess.run(
            [str(a) for a in args], capture_output=True, text=True, creationflags=NO_WINDOW, timeout=120
        )
        return next((x for x in done.stdout.splitlines() if x.startswith('LOOK')), '')

    def test_there_and_back_through_fbx(self):
        source = self.dir / 'moving.blend'
        self.run_blender(self.MAKE, source)
        self.assertTrue(source.is_file())
        first = self.job(files.open_file(self.bundle, source, without=True)['package'])
        self.assertEqual(jobs.sha256(first.start), jobs.sha256(source), 'a file of this Blender is taken as it is')
        fbx = exporting.export(self.bundle, first, self.dir / 'out.fbx')
        again = self.job(files.open_file(self.bundle, fbx, without=True)['package'])
        self.assertEqual(self.run_blender(self.LOOK, again.start, 'x'), 'LOOK 40 3.0 True')
        blend = exporting.export(self.bundle, again, self.dir / 'out.blend')
        self.assertEqual(self.run_blender(self.LOOK, blend, 'x'), 'LOOK 40 3.0 True')

    def test_a_task_brings_its_pictures_and_no_links(self):
        desk = self.dir / 'desk'
        desk.mkdir()
        self.run_blender(
            'import bpy,sys\n'
            "i=bpy.data.images.new('p',4,4); i.filepath_raw=sys.argv[-1]+'.png'; i.file_format='PNG'; i.save()\n"
            'i.source="FILE"; i.use_fake_user=True\n'
            'bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n'
            'bpy.ops.wm.read_factory_settings(use_empty=True)\n'
            'with bpy.data.libraries.load(sys.argv[-1],link=True) as (a,b): b.objects=["Cube"]\n'
            'bpy.context.collection.objects.link(b.objects[0])\n'
            'bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1]+".linked.blend")\n',
            desk / 'a.blend',
        )
        made = files.make_task(self.bundle, desk / 'a.blend', self.dir / 'task', without=True)
        look = 'import bpy\nprint("LOOK",[bool(i.packed_file) for i in bpy.data.images if i.name=="p"])\n'
        start = self.dir / 'task' / made['package'] / 'start.blend'
        self.assertEqual(self.run_blender(look, start, 'x'), 'LOOK [True]')
        with self.assertRaises(Stop) as stop:
            files.make_task(self.bundle, desk / 'a.blend.linked.blend', self.dir / 'task', without=True)
        self.assertIn('Make Local', stop.exception.en)

    def test_a_damaged_file_is_said(self):
        with self.assertRaises(Stop) as stop:
            files.open_file(self.bundle, self.file('bad.blend', b'nothing'), without=True)
        self.assertIn('could not be converted', stop.exception.en)


if __name__ == '__main__':
    unittest.main()
