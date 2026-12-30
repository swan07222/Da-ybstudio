"""Faults found by the review of 2026-12-24, each with the case that showed it: an update on a Studio without its own Blender, one bad shot
hiding all the others, an old ZIP left in finished/, a video lost while it is changed, a passed check thrown away"""

import contextlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from model3d_studio import checks, conversion, files, fsutil, jobs, launcher, selftest, shot, space, storage, update
from model3d_studio.packcheck import Stop
import test_files
import test_space

P, Q = 'p1_t001-1', 'p1_t002-1'
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))  # studio.py


class Shots(test_space.Shots):
    def good_and(self, bad):
        self.shot(Q)
        folder = self.bundle.jobs / P
        folder.mkdir(parents=True)
        (folder / 'start.blend').write_bytes(b'start')
        bad(folder)
        found, _ = jobs.load_all(self.bundle.jobs)
        by_name = {j.package: j for j in found}
        self.assertIsNone(by_name[Q].problem)
        self.assertIsInstance(by_name[P].problem, Stop)
        rows = {s['package']: s for s in launcher.state(self.bundle)['shots']}
        self.assertEqual((rows[P]['status'], rows[Q]['status']), ('broken', 'working'))
        self.assertTrue(rows[P]['en'])


class BadShot(Shots):
    def test_target_is_a_file(self):
        self.good_and(lambda d: (d / 'target').write_text('x'))

    def test_job_json_nested_too_deep(self):
        self.good_and(lambda d: (d / 'job.json').write_text('[' * 100_000))

    def test_version_with_thousands_of_digits(self):
        def bad(d):
            (d / 'target').mkdir()
            (d / 'target/original.mp4').write_bytes(b'v')
            facts = {'schema': 1, 'package': P, 'min_tool_version': '9' * 5000}
            (d / 'job.json').write_text(json.dumps(facts))

        with mock.patch.dict(shot.OWN, {'tool': '0.8.4'}):
            self.good_and(bad)

    def test_a_bad_version_beside_the_shot(self):
        self.shot(Q)
        aside = self.bundle.jobs / '.incoming' / ('a' * 16) / P
        aside.mkdir(parents=True)
        (aside / 'target').write_text('x')
        out = launcher.state(self.bundle)
        self.assertEqual([s['package'] for s in out['shots']], [Q])
        self.assertTrue(out['versions'][0]['en'])

    def test_zip_with_a_damaged_name(self):
        self.shot(Q)
        file = self.bundle.jobs / 'batch.zip'
        with zipfile.ZipFile(file, 'w') as z:
            z.writestr(f'{P}/é.txt', 'x')
        file.write_bytes(file.read_bytes().replace('é'.encode(), b'\xff\xfe'))
        found, errors = jobs.load_all(self.bundle.jobs)
        self.assertEqual([j.package for j in found], [Q])
        self.assertEqual([name for name, _ in errors], ['batch.zip'])


class Moved(Shots):
    def moved(self):
        """A shot whose jobs and finished folders were copied into a new installation"""
        with mock.patch.dict(shot.OWN, {'installation': 'old'}):
            job = self.shot()
            job.save_state(installation='old')
            return job, self.passed(job)

    def test_the_old_zip_leaves_finished(self):
        job, file = self.moved()
        digest = jobs.sha256(file)
        with mock.patch.dict(shot.OWN, {'installation': 'new'}):
            job = jobs.Job(job.folder)
            job.open_copy()
            storage.reconcile(self.bundle, job)
        self.assertFalse(file.exists())
        self.assertTrue((job.work_dir / 'archive' / f'{digest}.zip').is_file())

    def test_a_zip_in_use_leaves_later(self):
        job, file = self.moved()
        with mock.patch.dict(shot.OWN, {'installation': 'new'}):
            job = jobs.Job(job.folder)
            job.open_copy()
            with file.open('rb'):
                storage.reconcile(self.bundle, job)
            self.assertTrue(file.exists())
            storage.reconcile(self.bundle, job)
            self.assertFalse(file.exists())


class Video(Shots):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(conversion, '_blender', test_files.as_is)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_old_one_stays_until_the_new_one_is_there(self):
        made = files.open_file(self.bundle, self.file('one.blend', b'one'), self.file('a.mov', b'old'))
        job = jobs.Job(self.bundle.jobs / made['package'])
        job.open_copy()
        real = fsutil.replace

        def held(a, b, *r):
            if str(a).endswith('.new'):
                raise PermissionError(13, 'held')
            return real(a, b, *r)

        with mock.patch.object(fsutil, 'replace', held), self.assertRaises(OSError):
            files.replace_video(self.bundle, job, self.file('b.mp4', b'new'))
        again = jobs.Job(job.folder)
        self.assertIsNone(again.problem)
        self.assertEqual(again.video.read_bytes(), b'old')

    def test_what_was_said_of_its_length_goes_too(self):
        made = files.open_file(self.bundle, self.file('one.blend', b'one'), self.file('a.mov', b'old'))
        job = jobs.Job(self.bundle.jobs / made['package'])
        job.open_copy()
        job.save_state(length=[10, 20], video={'frames': 20})
        files.replace_video(self.bundle, job, self.file('b.mp4', b'new'))
        state = jobs.Job(job.folder).state
        self.assertFalse({'length', 'video'} & set(state))


class Held(Shots):
    def test_a_passed_check_is_kept_when_the_zip_before_is_in_use(self):
        job = self.shot()
        target = self.passed(job, b'before')
        staged = self.bundle.root / 'staged.zip'
        staged.write_bytes(b'after')
        digest = jobs.sha256(staged)
        record = {'outcome': 'passed', 'zip': target.name, 'zip_sha256': digest, 'zip_bytes': 5, 'stamp': job.stamp()}
        with target.open('rb'), self.assertRaises(Stop) as said:
            storage.publish(job, staged, target, record)
        self.assertIn(target.name, said.exception.en)
        self.assertEqual(target.read_bytes(), b'before')
        storage.reconcile(self.bundle, jobs.Job(job.folder))
        self.assertEqual(target.read_bytes(), b'after')
        self.assertEqual(jobs.Job(job.folder).status, 'ready')

    def test_said_before_minutes_of_rendering(self):
        job = self.shot()
        target = self.passed(job, b'before')
        with target.open('rb'), mock.patch.object(checks, 'pack_and_check') as render:
            out = checks.full_check(self.bundle, job)
        render.assert_not_called()
        self.assertEqual(out['outcome'], 'unfinished')
        self.assertIn(target.name, out['en'])


class Zips(Shots):
    def zipped(self):
        file = self.dir / 'batch.zip'
        with zipfile.ZipFile(file, 'w') as z:
            z.writestr(f'{P}/start.blend', b'x' * 5000)
            z.writestr(f'{P}/target/original.mp4', b'video')
        return file

    def test_the_copy_the_window_made_goes_when_it_is_unpacked(self):
        file = self.zipped()
        self.assertEqual(launcher.add(self.bundle, [file])['added'], [P])
        self.assertEqual(list(self.bundle.jobs.glob('*.zip')), [])
        self.assertTrue(file.exists())
        self.assertEqual(launcher.add(self.bundle, [file])['there'], ['batch.zip'])

    def test_one_put_there_by_hand_is_shown_and_goes_only_when_asked(self):
        put = self.bundle.jobs / 'batch.zip'
        put.write_bytes(self.zipped().read_bytes())
        jobs.load_all(self.bundle.jobs)
        size = put.stat().st_size
        self.assertGreaterEqual(space.sizes(self.bundle)['zips'], size)
        space.clean(self.bundle)
        self.assertTrue(put.exists())  # what runs by itself at every start
        self.assertGreaterEqual(space.clean(self.bundle, zips=True)['freed'], size)
        self.assertFalse(put.exists())
        self.assertEqual([j.package for j in jobs.load_all(self.bundle.jobs)[0]], [P])

    def test_a_version_that_waits_is_listed_and_can_go(self):
        self.shot()
        out = launcher.add(self.bundle, [self.zipped()])
        self.assertEqual(out['versions'], [P])
        kept = space.sizes(self.bundle)['kept']
        self.assertEqual([(k['package'], k['waiting']) for k in kept], [(P, True)])
        space.delete_kept(self.bundle, kept[0]['key'])
        self.assertEqual(launcher.state(self.bundle)['versions'], [])


class Tool(Shots):
    def test_an_update_lists_blender_and_this_studio_has_none_inside(self):
        app = self.bundle.app
        (app / 'studio.py').write_text('s')
        version = {'tool': '1.0.1', 'blender': '5.3.0', 'sizes': {'studio.py': 1, 'blender/blender.exe': 9}}
        (app / 'version.json').write_text(json.dumps({**version, 'sha256': {'blender/5.3/x.py': 'a' * 64}}))
        self.assertIsNone(selftest.files(self.bundle, None, full=True))
        (app / 'blender').mkdir()  # the portable folder: a part of its Blender is missing
        self.assertIn('2 tool file', selftest.files(self.bundle, None, full=True)[1])

    def test_no_update_while_a_check_runs(self):
        with update.in_use(self.bundle), self.assertRaises(Stop), update.exchanging(self.bundle):
            self.fail('exchanged under a check')
        with update.exchanging(self.bundle):
            pass
        with update.in_use(self.bundle), update.in_use(self.bundle):
            pass  # two checks at once are no trouble

    def test_open_from_the_command_line_says_when_it_was_opened_before(self):
        import studio

        ns = SimpleNamespace(package='x.blend', video=None, choice=None)
        out = io.StringIO()
        with mock.patch.object(files, 'open_file', return_value={'same': P}), contextlib.redirect_stdout(out):
            self.assertEqual(studio._open(self.bundle, ns), 1)
        self.assertIn('--continue', out.getvalue())


if __name__ == '__main__':
    unittest.main()
