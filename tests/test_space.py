"""Disk space of the shots (space.py), and what studio.py's window commands and killed programs leave behind"""

import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
import zipfile

from model3d_studio import checks, fsutil, jobs, launcher, space, storage
from model3d_studio.bundle import INSTALLED, Bundle
from model3d_studio.packcheck import NO_WINDOW, Stop
from test_files import Folders
from unittest import mock

P, Q = 'p1_t001-1', 'p1_t002-1'
HERE = Path(__file__).resolve().parent.parent


class Shots(Folders):
    def shot(self, name=P, work=b'my work'):
        folder = self.bundle.jobs / name
        (folder / 'target').mkdir(parents=True)
        (folder / 'start.blend').write_bytes(b'start')
        (folder / 'target/original.mp4').write_bytes(b'video')
        job = jobs.Job(folder)
        job.open_copy().write_bytes(work)
        return job

    def passed(self, job, data=b'zip'):
        file = self.bundle.finished / f'{job.package}.zip'
        file.write_bytes(data)
        last = {'outcome': 'passed', 'zip': file.name, 'zip_sha256': jobs.sha256(file), 'zip_bytes': len(data)}
        job.save_state(last={**last, 'check': 'a', 'stamp': job.stamp()})
        return file


class Space(Shots):
    def test_aside_and_back_with_its_zip(self):
        file = self.passed(self.shot())
        self.assertGreater(space.sizes(self.bundle)['shots'][P], 10)
        key = space.archive_shot(self.bundle, P)['key']
        self.assertFalse((self.bundle.jobs / P).exists() or file.exists())
        out = space.sizes(self.bundle)
        self.assertEqual((out['shots'], [(k['key'], k['package']) for k in out['kept']]), ({}, [(key, P)]))
        self.assertGreater(out['kept'][0]['bytes'], 10)
        self.assertEqual(out['kept'][0]['title'], P, 'what it is called; this one has no other name')
        self.assertEqual(space.restore_shot(self.bundle, key), {'package': P, 'backup': ''})
        self.assertEqual(self.job(P).blend.read_bytes(), b'my work')
        self.assertEqual((file.read_bytes(), self.job(P).status), (b'zip', 'ready'))
        self.assertEqual(space.sizes(self.bundle)['kept'], [])

    def test_the_two_change_places(self):
        self.shot(work=b'one')
        key = space.archive_shot(self.bundle, P)['key']
        self.shot(work=b'two')
        out = space.restore_shot(self.bundle, key)
        self.assertEqual(self.job(P).blend.read_bytes(), b'one')
        self.assertEqual([k['key'] for k in space.sizes(self.bundle)['kept']], [out['backup']])
        self.assertGreater(space.delete_kept(self.bundle, out['backup'])['freed'], 10)
        self.assertEqual(space.sizes(self.bundle)['kept'], [])
        self.assertEqual(self.job(P).blend.read_bytes(), b'one')

    def test_an_open_shot_or_a_strange_key_is_refused(self):
        job = self.shot()
        file = self.passed(job)
        with storage.writer(job), self.assertRaises(Stop):
            space.archive_shot(self.bundle, P)
        self.assertTrue(job.blend.exists() and file.exists())
        self.assertEqual(list((self.bundle.jobs / '.previous').glob('*')), [])
        for key in ('../x', f'../{P}', P, '', f"{'0' * 32}/{P}"):
            self.assertRaises(Stop, space.delete_kept, self.bundle, key)
            self.assertRaises(Stop, space.archive_shot, self.bundle, key + '/')

    def test_leftovers_go_but_not_what_is_at_work(self):
        root = self.bundle.jobs
        old = time.time() - 3 * 86400
        for folder in (root / '.open-dead', root / '.incoming/abc/tmpdead', self.bundle.temp / 'export-dead'):
            folder.mkdir(parents=True)
            (folder / 'x').write_bytes(b'12345')
            os.utime(folder, (old, old))
        (root / '.open-young').mkdir()
        (self.bundle.temp / 'submit').mkdir()
        (self.bundle.temp / 'window.log').write_text('x')
        killed = root / '.copy-killed'
        killed.mkdir()
        (killed / fsutil.HELD).write_bytes(b'')  # its program is gone: nobody holds the lock
        with fsutil.work_folder(root, '.open-') as working:
            self.assertGreaterEqual(space.clean(self.bundle)['freed'], 15)
            self.assertTrue(working.is_dir())
        self.assertFalse(killed.exists() or (root / '.open-dead').exists() or (root / '.incoming/abc').exists())
        self.assertTrue((root / '.open-young').is_dir() and (self.bundle.temp / 'submit').is_dir())
        self.assertTrue((self.bundle.temp / 'window.log').is_file())

    def test_what_the_window_left_goes_after_a_day(self):
        temp, old = self.bundle.temp, time.time() - 30 * 86400
        half = temp / 'task-1234abcd-t3/p1_t001-1/target/original.mp4.part'  # a broken download
        goes_on = temp / 'task-1234abcd-t4/p1_t002-1/target/original.mp4.part'  # one tried again just now
        seen, sent, waits = temp / 'watch-t3.mp4', temp / 'submit/p1_t001-1.blend', temp / 'submit/p1_t002-1.blend'
        for file in (half, goes_on, seen, sent, waits):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'1234567890')
            for path in (file, *file.parents):
                if path == temp:
                    break
                os.utime(path, (old, old))
        os.utime(goes_on)
        jobs.write_json(self.bundle.settings / 'workspace.json', {'waiting': {'t2': {'file': str(waits)}}})
        self.assertEqual(space.sizes(self.bundle)['leftovers'], 30)
        self.assertEqual(space.clean(self.bundle), {'freed': 30})
        self.assertFalse(half.exists() or seen.exists() or sent.exists())
        self.assertTrue(goes_on.is_file())
        self.assertTrue(waits.is_file(), 'finished work that waits for the owner is not thrown away')

    def test_a_cut_off_check_does_not_block_another_version(self):
        job = self.shot()
        job.save_state(running='251212090000')
        with zipfile.ZipFile(self.bundle.jobs / 'back.zip', 'w') as z:
            z.writestr(f'{P}/start.blend', b'other')
            z.writestr(f'{P}/target/original.mp4', b'video')
        (version,) = launcher.state(self.bundle)['versions']
        launcher.use_version(self.bundle, version['key'])
        self.assertEqual(self.job(P).start.read_bytes(), b'other')

    def test_big_temporary_files_of_the_installed_studio_leave_documents(self):
        local = self.dir / 'local'
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': str(local)}):
            self.assertEqual(Bundle(self.dir / INSTALLED).scratch, local.resolve() / INSTALLED / 'tmp')
            self.assertEqual(Bundle(self.dir / 'usb').scratch, (self.dir / 'usb/tmp').resolve())


class Killed(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32', 'job objects')
    def test_what_studio_py_started_dies_with_it(self):
        code = (
            'import subprocess,sys,time\n'
            'from model3d_studio import packcheck\n'
            'packcheck.die_together()\n'
            "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])\n"
            'print(p.pid,flush=True)\n'
            'time.sleep(60)\n'
        )
        env = {**os.environ, 'PYTHONPATH': str(HERE / 'addon')}
        parent = subprocess.Popen(
            [sys.executable, '-c', code], stdout=subprocess.PIPE, text=True, env=env, creationflags=NO_WINDOW
        )
        child = parent.stdout.readline().strip()
        parent.kill()
        parent.wait()
        parent.stdout.close()
        for _ in range(50):
            said = subprocess.run(
                ['tasklist', '/FI', f'PID eq {child}', '/NH'], capture_output=True, creationflags=NO_WINDOW, check=False
            ).stdout
            if child.encode() not in said:
                break
            time.sleep(0.1)
        self.assertNotIn(child.encode(), said)


class Studio(Folders):
    def studio(self, *args):
        """studio.py works on the folder above its own: a copy in a stand-in for the tool, never the one here"""
        copy = self.bundle.app / 'studio.py'
        shutil.copyfile(HERE / 'studio.py', copy)
        return subprocess.run(
            [sys.executable, str(copy), *args],
            capture_output=True,
            text=True,
            encoding='utf-8',
            env={**os.environ, 'PYTHONPATH': str(HERE / 'addon')},
            creationflags=NO_WINDOW,
            check=False,
        )

    def test_the_new_commands_answer(self):
        file = self.file('a.blend')
        said = [
            json.loads(self.studio('window', *args).stdout)
            for args in (('sizes',), ('clean',), ('open-file', str(file)), ('archive-shot', P), ('delete-kept', 'x'))
        ]
        self.assertEqual(said[0], {'ok': True, 'shots': {}, 'kept': [], 'zips': 0, 'leftovers': 0})
        self.assertEqual((said[1]['freed'], said[2]['need_video'], said[2]['guess']), (0, True, ''))
        self.assertTrue(all(not s['ok'] and s['zh'] and s['en'] for s in said[3:]))

    def test_who_without_a_name_is_said(self):
        done = self.studio('check', P, '--who', 'nobody')
        self.assertEqual(done.returncode, 2)
        self.assertNotIn('Traceback', done.stderr)

    def test_the_window_still_gets_its_answer(self):
        done = self.studio('window', 'nothing')
        self.assertEqual((done.returncode, json.loads(done.stdout)['ok']), (0, False))


class Repeat(Shots):
    """A passed shot checked again"""

    def check_fails(self, job):
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(checks, 'check_series', side_effect=Stop('坏', 'no luck')))
            return checks.full_check(self.bundle, job)

    def test_a_check_that_could_not_run_takes_nothing_away(self):
        job = self.shot()
        file = self.passed(job)
        out = self.check_fails(job)
        self.assertEqual((out['outcome'], out['kept'], job.status), ('unfinished', True, 'ready'))
        self.assertEqual(file.read_bytes(), b'zip')
        self.assertEqual(job.state['failed']['en'], 'no luck')
        job.blend.write_bytes(b'changed work')
        out = self.check_fails(job)
        self.assertNotIn('kept', out)
        self.assertEqual((job.state['last']['outcome'], job.state.get('failed')), ('unfinished', None))

    def test_the_checker_gets_english_names_and_the_person_sees_their_own(self):
        links = {'a': '红色人物', 'b': '红色人物 2', 'c': 'Tom'}
        job = self.shot()
        job.save_state(links=links)
        given, temp = {}, {}

        def packed(tools, copy, name, folder, **options):
            given.update(options['links'])
            temp['said'] = [{'id': 'actor_links', 'level': 'fail', 'msg': '画面人物 red person 2 / red person / Tom'}]
            answer = mock.Mock(findings=temp['said'], fails=temp['said'], item={'score': 1}, characters=['a'])
            answer.rebuild, answer.needs_names, answer.report_dir = {}, False, folder
            return folder / 'x.zip', answer

        facts = {'frames': 1, 'width': 2, 'height': 2, 'rate': 24}
        with contextlib.ExitStack() as stack:
            for target, name, value in (
                (checks, 'check_series', lambda *a: None),
                (checks.setup_scene, 'probe_video', lambda *a: facts),
                (checks.setup_scene, 'exact_speed', lambda *a: None),
                (checks, 'pack_and_check', packed),
            ):
                stack.enter_context(mock.patch.object(target, name, value))
            out = checks.full_check(self.bundle, job)
        self.assertEqual(given, {'a': 'red person', 'b': 'red person 2', 'c': 'Tom'})
        self.assertEqual(out['findings'][0]['msg'], '画面人物 红色人物 2 / 红色人物 / Tom')
        self.assertEqual(job.state['last']['stamp']['links'], links)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows holds open files')
    def test_a_comparison_a_player_holds_gets_a_number(self):
        package = self.dir / 'made.zip'
        with zipfile.ZipFile(package, 'w') as z:
            z.writestr('comparison/comparison.mp4', b'new')
        target = self.dir / 'x.mp4'
        self.assertEqual(checks.take_comparison(package, target), target)
        with target.open('rb'):
            self.assertEqual(checks.take_comparison(package, target).name, 'x (2).mp4')
        self.assertEqual(checks.take_comparison(package, target), target)


if __name__ == '__main__':
    unittest.main()
