"""Opening a Blender, Maya or FBX file as a shot, exporting it, and the tasks of a workspace. The conversions themselves run in a real
Blender when this PC has one (Convert); everywhere else a stand-in copies the file"""

import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest import mock
import zipfile

from folders import fresh
from model3d_studio import checks, files, jobs, launcher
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
        patch = mock.patch.object(files, '_blender', as_is)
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
        job.open_copy()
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
        self.assertEqual(self.open(copy, without=True), {'same': name})
        self.assertEqual(self.open(copy, choice='continue'), {'package': name})
        self.assertEqual(files.source_of(self.job(name)), Path(os.path.normcase(copy)))
        self.assertEqual(self.open(copy), {'package': name})
        self.assertNotEqual(self.open(self.dir / 'desk/a.blend', without=True, choice='new')['package'], name)

    def test_maya_gets_the_surroundings_of_the_person(self):
        given = json.dumps({'ProgramData': 'C:/PD', 'ADSKFLEX': '1', 'SECRET': 'x'})
        with mock.patch.dict(os.environ, {'YB_MAYA_ENV': given, 'PROGRAMDATA': 'other'}):
            env = files._maya_env()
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
                self.assertIn(word, files.export_all(self.bundle, out, 'zip', items)['failed'][0]['en'])
        changed = [{**items[0], 'sha256': '0' * 64}]
        self.assertIn('Check the shot', files.export_all(self.bundle, out, 'zip', changed)['failed'][0]['en'])
        with mock.patch('model3d_studio.upload.read_back', return_value='0'):
            self.assertIn('not whole', files.export_all(self.bundle, out, 'zip', items)['failed'][0]['en'])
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
        with mock.patch.object(files, 'mayapy', lambda: None), self.assertRaises(Stop) as stop:
            self.open(self.file('a.mb'), without=True)
        self.assertIn('FBX', stop.exception.en)
        self.assertEqual(self.here(), [], 'nothing half made is left')

    def test_maya_goes_through_fbx(self):
        ran = []

        def run(bundle, args, env, what, cancelled=None):
            ran.append([str(a) for a in args[1:]])
            Path(args[-1]).write_bytes(b'made')
            return {'saved': True}

        with mock.patch.object(files, 'mayapy', lambda: Path('mayapy.exe')), mock.patch.object(files, '_run', run):
            job = self.job(self.open(self.file('a.ma'), without=True)['package'])
            out = files.export(self.bundle, job, self.dir / 'desk/back.mb')
        self.assertEqual([r[1] for r in ran], ['to-fbx', 'from-fbx'])
        self.assertEqual(out.read_bytes(), b'made')

    def test_export(self):
        job = self.job(self.open(self.file('a.blend'), without=True)['package'])
        job.open_copy().write_bytes(b'my work')
        for name in ('out.blend', 'out.fbx'):
            self.assertEqual(files.export(self.bundle, job, self.dir / 'desk' / name).read_bytes(), b'my work')
        self.assertRaises(Stop, files.export, self.bundle, job, self.dir / 'desk/out.obj')
        self.assertRaises(Stop, files.export, self.bundle, job, job.blend)
        self.assertEqual([p.name for p in (self.dir / 'desk').iterdir() if 'part' in p.name], [])

    def test_a_place_that_cannot_be_written_to_is_no_damaged_file(self):
        job = self.job(self.open(self.file('a.blend'), without=True)['package'])
        in_the_way = self.file('no-folder', b'')
        with mock.patch.object(files, '_blender', side_effect=AssertionError('Blender was started')):
            for kind in ('.blend', '.fbx'):
                with self.assertRaises(Stop) as stop:
                    files.export(self.bundle, job, in_the_way / f'out{kind}')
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
        done = files.export_all(self.bundle, out, '.fbx', items, lambda *n: told.append(n))
        self.assertEqual(
            (done['done'], [f['title'] for f in done['failed']]), (['Walk_ 1.fbx', 'Walk_ 1 (2).fbx'], ['bad'])
        )
        self.assertEqual((out / 'Walk_ 1.fbx').read_bytes(), b'my work')
        self.assertEqual(told[-1], (3, 3))
        self.assertEqual(files.export_all(self.bundle, out, 'zip', items[:1])['done'], ['Walk_ 1.zip'])
        named = [{'title': 'good', 'file': str(good)}]
        self.assertEqual(files.export_all(self.bundle, out, 'zip', named)['done'], ['good.zip'])
        self.assertRaises(Stop, files.export_all, self.bundle, self.bundle.jobs, 'zip', items)

    def test_a_task_from_its_owner_to_a_member_and_back(self):
        file = self.file('scene.blend')
        self.file('scene.mp4', b'video')
        made = files.make_task(self.bundle, file, self.dir / 'task')
        self.assertEqual((made['title'], made['video']), ('scene', True))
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
        files.review(job, '手穿过桌子')
        self.assertEqual((job.notes, job.fix, job.status), ('手穿过桌子', True, 'working'), 'returned: checked again')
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
        fbx = files.export(self.bundle, first, self.dir / 'out.fbx')
        again = self.job(files.open_file(self.bundle, fbx, without=True)['package'])
        self.assertEqual(self.run_blender(self.LOOK, again.start, 'x'), 'LOOK 40 3.0 True')
        blend = files.export(self.bundle, again, self.dir / 'out.blend')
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
