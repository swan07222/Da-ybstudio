"""What the Studio window asks for: a returned shot is never taken for one that is here already, another ZIP of the same name is
read, and taking a version over keeps the work"""

import json
import os
from pathlib import Path
import shutil
import unittest
from unittest import mock
import zipfile

from folders import fresh
from model3d_studio import cards, exporting, files, fsutil, jobs, launcher, storage
from model3d_studio.bundle import Bundle
from model3d_studio.packcheck import Stop

P, Q = 'p1_t001-1', 'p1_t002-1'


class Launcher(unittest.TestCase):
    def setUp(self):
        self.dir = fresh(self)
        self.bundle = Bundle(self.dir / 'studio')
        for d in (self.bundle.jobs, self.bundle.finished, self.bundle.settings):
            d.mkdir(parents=True)
        (self.bundle.app / 'version.json').write_text(json.dumps({'tool': '1.0.0'}))
        self.count = 0

    def shot(self, name=P, blend=b'one', notes=None):
        self.count += 1
        folder = self.dir / f'stick{self.count}' / name
        (folder / 'target').mkdir(parents=True)
        (folder / 'start.blend').write_bytes(blend)
        (folder / 'target/original.mp4').write_bytes(b'video')
        (folder / 'work').mkdir()
        (folder / 'work/state.json').write_text('{}')
        if notes:
            (folder / 'review').mkdir()
            (folder / 'review/notes.txt').write_text(notes, 'utf-8')
        return folder

    def zip(self, name, *shots):
        self.count += 1
        file = self.dir / f'stick{self.count}' / name
        file.parent.mkdir()
        with zipfile.ZipFile(file, 'w') as z:
            for folder in shots:
                for rel, path in jobs.shot_files(folder).items():
                    z.write(path, f'{folder.name}/{rel}')
        return file

    def add(self, *paths):
        return launcher.add(self.bundle, paths)

    def passed(self, name=P):
        self.add(self.shot(name))
        job = jobs.Job(self.bundle.jobs / name)
        job.open_copy().write_bytes(b'my work')
        z = self.bundle.finished / f'{name}.zip'
        z.write_bytes(b'zip' + name.encode())
        last = {'outcome': 'passed', 'zip': z.name, 'zip_sha256': jobs.sha256(z), 'zip_bytes': z.stat().st_size}
        job.save_state(last={**last, 'stamp': job.stamp()})
        return job

    def test_the_same_folder_again_is_there(self):
        self.assertEqual(self.add(self.shot())['added'], [P])
        self.assertFalse((self.bundle.jobs / P / 'work').exists())
        self.assertEqual(self.add(self.shot()), {'added': [], 'there': [P], 'versions': [], 'skipped': []})

    def test_returned_folder_waits_and_keeps_the_work(self):
        job = self.passed()
        self.assertEqual(self.add(self.shot(notes='Hand clips'))['versions'], [P])
        self.assertEqual(self.add(self.shot(notes='Hand clips'))['versions'], [P], 'said each time until it is chosen')
        (version,) = launcher.state(self.bundle)['versions']
        self.assertEqual((version['notes'], version['fix'], version['linked']), ('Hand clips', True, False))
        self.assertEqual(job.blend.read_bytes(), b'my work')
        with storage.writer(job), self.assertRaises(Stop) as stop:
            launcher.use_version(self.bundle, version['key'])
        self.assertIn('open in Blender', stop.exception.en)
        backup = launcher.use_version(self.bundle, version['key'])['backup']
        self.assertEqual(jobs.Job(backup).blend.read_bytes(), b'my work')
        state = launcher.state(self.bundle)
        self.assertEqual((state['versions'], state['shots'][0]['fix'], state['shots'][0]['status']), ([], True, 'new'))
        self.assertRaises(Stop, launcher.use_version, self.bundle, version['key'])

    def test_a_version_of_a_shot_that_was_removed_is_added(self):
        job = self.passed()
        self.add(self.shot(notes='Hand clips'))
        self.assertTrue(launcher.state(self.bundle)['versions'][0]['own'])
        shutil.rmtree(job.folder)
        (version,) = launcher.state(self.bundle)['versions']
        self.assertFalse(version['own'], 'there is nothing of theirs to back up')
        self.assertEqual(launcher.use_version(self.bundle, version['key']), {'package': P, 'backup': ''})
        state = launcher.state(self.bundle)
        self.assertEqual((state['versions'], [s['package'] for s in state['shots']]), ([], [P]))

    def test_a_copy_for_a_reviewer_is_no_version(self):
        self.add(self.shot())
        key = 'review-0123456789ab/' + P
        shutil.copytree(self.bundle.jobs / P, self.bundle.jobs / '.incoming' / key)
        self.assertEqual(launcher.state(self.bundle)['versions'], [])
        self.assertRaises(Stop, launcher.use_version, self.bundle, key)

    def test_every_return_under_the_same_zip_name_is_read(self):
        self.add(self.shot())
        name = P + '-repair.zip'
        first, second = self.zip(name, self.shot(notes='First')), self.zip(name, self.shot(notes='Second'))
        for file, notes in ((first, 'First'), (second, 'Second')):
            self.assertEqual(self.add(file)['versions'], [P])
            state = launcher.state(self.bundle)
            self.assertEqual(state['errors'], [], 'shown as a version, not twice')
            (version,) = [v for v in state['versions'] if v['notes'] == notes]
            launcher.use_version(self.bundle, version['key'])
            state = launcher.state(self.bundle)
            self.assertEqual((state['versions'], state['errors']), ([], []))
        self.assertEqual(jobs.Job(self.bundle.jobs / P).notes, 'Second')
        self.assertEqual(self.add(second)['there'], [name])

    def test_another_single_shot_zip_keeps_its_shot_name(self):
        def single(blend):
            self.count += 1
            file = self.dir / f'stick{self.count}' / f'{P}-repair.zip'
            file.parent.mkdir()
            with zipfile.ZipFile(file, 'w') as z:
                z.writestr('target/original.mp4', b'v')
                z.writestr('model_3d/x.blend', blend)
            return file

        self.assertEqual(self.add(single(b'a'))['added'], [P])
        self.assertEqual(self.add(single(b'b'))['versions'], [P])
        self.assertTrue(launcher.state(self.bundle)['versions'][0]['fix'])

    def test_two_batches_of_one_name(self):
        out = self.add(self.zip('batch.zip', self.shot()), self.zip('batch.zip', self.shot(Q)))
        self.assertEqual(out['added'], [P, Q])

    def test_linked_shot_is_left_to_the_desktop_app(self):
        self.passed()
        jobs.write_json(self.bundle.jobs / P / 'work/site.json', {'taskId': '1'})
        self.add(self.shot(blend=b'two'))
        (version,) = launcher.state(self.bundle)['versions']
        self.assertTrue(version['linked'])
        with self.assertRaises(Stop):
            launcher.use_version(self.bundle, version['key'])
        self.assertEqual(jobs.Job(self.bundle.jobs / P).blend.read_bytes(), b'my work')

    def test_the_list_says_what_is_finished_and_the_newest_comes_first(self):
        self.passed()
        self.add(self.shot(Q))
        os.utime(self.bundle.jobs / Q, (4e9, 4e9))
        shots = launcher.state(self.bundle)['shots']
        self.assertEqual([(s['title'], s['status'], s['video']) for s in shots], [(Q, 'new', True), (P, 'ready', True)])
        items = exporting.finished_items(self.bundle, jobs.load_all(self.bundle.jobs)[0])
        self.assertEqual([i['title'] for i in items], [P])

    def test_the_list_says_what_to_fix_first(self):
        self.add(self.shot())
        job = jobs.Job(self.bundle.jobs / P)
        job.open_copy()
        found = [
            {'id': 'foot_slide', 'level': 'warn', 'msg': 'A slides'},
            {'id': 'floating', 'level': 'fail', 'msg': 'A floats'},
            {'id': 'no such finding', 'level': 'fail', 'msg': 'x'},
        ]
        jobs.write_json(job.work_dir / 'checks/1212103849/checker-raw.qc.json', {'findings': found})
        last = {'outcome': 'problems', 'score': 2, 'check': '1212103849'}
        job.save_state(last={**last, 'stamp': job.stamp()})

        def row():
            return launcher.state(self.bundle)['shots'][0]

        problems = [c for c in cards.cards({'findings': found}) if c.level == 'fail']  # as Blender's panel counts them
        self.assertEqual(len(problems), 2, 'the foot that slides is a warning')
        self.assertEqual(
            (row()['status'], row()['first'], row()['more'], row()['score']), ('problems', problems[0].title, 1, 2)
        )
        (job.work_dir / 'checks/1212103849/checker-raw.qc.json').write_text('no report')
        self.assertEqual((row()['score'], 'first' in row()), (2, False))
        job.blend.write_bytes(b'fixed since')
        self.assertEqual(
            (row()['status'], 'score' in row()), ('working', False), 'an old check says nothing of new work'
        )

    def test_the_list_says_when_nothing_was_done_since_the_return(self):
        self.add(self.shot())
        job = jobs.Job(self.bundle.jobs / P)
        job.open_copy()
        files.review(job, 'The hand goes through the table')

        def as_returned():
            return launcher.state(self.bundle)['shots'][0].get('asReturned', False)

        os.utime(job.blend, (1e9, 1e9))
        self.assertTrue(as_returned())
        job.blend.write_bytes(b'fixed')
        os.utime(job.blend, (4e9, 4e9))
        self.assertFalse(as_returned())

    def test_what_is_submitted_says_when_the_work_was_saved(self):
        """With it, work that nobody touched since it was returned is noticed (session.js)"""
        job = self.passed()
        sent = launcher.submission(self.bundle, P, self.dir / 'submit')
        when = int(job.blend.stat().st_mtime * 1000)
        self.assertEqual((sent['checked'], sent['saved'], Path(sent['file']).name), (True, when, f'{P}.zip'))
        self.assertEqual(jobs.read_json(job.work_dir / jobs.TAKEN), {'work': jobs.work_mark(job)})

    def test_the_shots_in_zips_and_folders_become_tasks(self):
        batch = self.zip('batch.zip', self.shot(notes='The foot slides'), self.shot(Q))
        loose = self.shot('p1_t003-1')
        scenes = self.dir / 'scenes'
        scenes.mkdir()
        (scenes / 'walk.fbx').write_bytes(b'x')
        (scenes / 'walk.mp4').write_bytes(b'x')
        empty = self.dir / 'empty'
        empty.mkdir()
        bad = self.dir / 'bad.zip'
        bad.write_bytes(b'no zip')
        out = launcher.unpack_tasks(self.dir / 'new', [batch, loose, scenes, empty, bad])
        self.assertEqual([Path(f).parent.name for f in out['files']], [P, Q, 'p1_t003-1', 'scenes'])
        self.assertEqual([f['title'] for f in out['failed']], ['bad.zip', 'empty'])
        self.assertTrue(batch.is_file() and loose.is_dir(), 'what was chosen is only read')
        made = [files.make_task(self.bundle, f, self.dir / f'task{n}') for n, f in enumerate(out['files'][:3])]
        self.assertEqual(
            [(m['package'], m['instructions']) for m in made], [(P, 'The foot slides'), (Q, ''), ('p1_t003-1', '')]
        )
        self.assertEqual(self.bundle.jobs.is_dir() and list(self.bundle.jobs.iterdir()), [], 'not among the own shots')

    def test_a_zip_added_again_brings_back_a_deleted_shot(self):
        import shutil

        batch = self.zip('batch.zip', self.shot(), self.shot(Q))
        self.add(batch)
        self.assertEqual(self.add(batch)['there'], ['batch.zip'])
        shutil.rmtree(self.bundle.jobs / Q)
        self.assertEqual(self.add(batch)['added'], [Q])

    def test_a_folder_of_zips_called_like_a_shot_is_no_shot(self):
        folder = self.dir / 'p5_t005-1'
        folder.mkdir()
        self.zip('batch.zip', self.shot()).rename(folder / 'batch.zip')
        self.assertEqual(self.add(folder)['added'], [P])
        self.assertEqual(self.add(self.dir / 'p5_t005-1')['there'], ['batch.zip'])

    def test_the_list_waits_for_blender_then_says_so(self):
        with mock.patch.object(launcher, 'WAIT', 0.3), fsutil.lock(self.bundle.jobs / '.import.lock'):
            self.assertEqual(launcher.state(self.bundle)['shots'], [], 'nothing to unpack: no waiting')
            (self.bundle.jobs / 'new.zip').write_bytes(self.zip('batch.zip', self.shot()).read_bytes())
            with self.assertRaises(Stop) as stop:
                launcher.state(self.bundle)
        self.assertIn('Blender', stop.exception.en)

    def test_help_file_takes_the_last_shot(self):
        self.passed()
        jobs.write_json(self.bundle.settings / 'studio.json', {'last_shot': P})
        with zipfile.ZipFile(launcher.help_file(self.bundle)) as z:
            self.assertTrue(any(n.startswith('shot/') for n in z.namelist()), z.namelist())

    def test_full_disk_is_said_in_words(self):
        self.assertIn('disk is full', launcher.trouble(OSError(28, 'x')).en)
