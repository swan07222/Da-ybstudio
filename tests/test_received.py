"""Work submitted from another PC (received.py): only a whole package of the right shot counts, and only Studio's own script may run"""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from model3d_studio import checks, received
from model3d_studio.packcheck import Answer, Stop

P = 'p1_t001-1'
VIDEO = b'the original'
SHA = hashlib.sha256(VIDEO).hexdigest()
OWN = b'print("the script Studio packs")'


def parts(package=P, script=OWN, video=VIDEO):
    return {
        'meta/meta.json': json.dumps({'id': package, 'frames': 24}).encode(),
        'target/original.mp4': video,
        'white_model/blendervid.mp4': b'white',
        'comparison/comparison.mp4': b'both',
        f'model_3d/{package}.blend': b'blend',
        'model_3d/reconstruction/reconstruct.py': script,
        'model_3d/reconstruction/scene.json': b'{}',
    }


class Received(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='received '))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.file = self.root / f'{P}.zip'

    def zip(self, files):
        with zipfile.ZipFile(self.file, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)

    def look(self):
        out = received.look(self.file, P, SHA)
        self.assertTrue(out['whole'] and out['video'] == 'same' or (out['zh'] and out['en']))
        return out['whole'], out['video']

    def test_a_whole_package(self):
        self.zip(parts())
        self.assertEqual(self.look(), (True, 'same'))
        self.assertEqual(received.look(self.file, P)['video'], '')

    def test_a_text_file_is_no_package(self):
        self.file.write_text('score 5, passed')
        self.assertEqual(self.look(), (False, ''))

    def test_an_empty_or_other_or_damaged_package(self):
        self.zip({'meta/meta.json': json.dumps({'id': P})})
        self.assertEqual(self.look(), (False, ''))
        self.zip(parts('p2_t001-1') | {f'model_3d/{P}.blend': b'x'})
        self.assertEqual(self.look(), (False, ''))
        self.zip(parts() | {'../out.txt': b'x'})
        self.assertEqual(self.look(), (False, ''))
        for meta in (b'[]', b'{', b'[' * 100_000):
            self.zip(parts() | {'meta/meta.json': meta})
            self.assertEqual(self.look(), (False, ''))
        self.zip(parts() | {'white_model/blendervid.mp4': bytes(range(256)) * 40})
        data = bytearray(self.file.read_bytes())
        at = data.index(b'white_model/blendervid.mp4') + 60
        data[at : at + 8] = b'\xff' * 8
        self.file.write_bytes(data)
        self.assertEqual(self.look(), (False, ''))

    def test_another_video_is_said(self):
        self.zip(parts(video=b'another'))
        self.assertEqual(self.look(), (True, 'other'))

    def recheck(self, status='passed', fails=(), warns=(), meanwhile=lambda bundle: None):
        seen = []

        def check(tools, package, out, script=None, frames=0):
            seen.append((package.name, script, frames))
            meanwhile(bundle)
            self.assertTrue(package.is_file(), 'the files of the check were taken away')
            raw = {
                'findings': [
                    {'id': f, 'level': level, 'msg': f}
                    for level, ids in (('fail', fails), ('warn', warns))
                    for f in ids
                ],
                'layers': {'manifest': {'rebuild': {'compared': script is not None, 'consistent': True}}},
            }
            return Answer({'machine_status': status, 'score': 4.5}, raw, out)

        folders = {k: self.root / k for k in ('jobs', 'finished')}
        bundle = SimpleNamespace(scratch=self.root / 'tmp', temp=self.root / 'tmp', skills=self.root, **folders)
        own = {hashlib.sha256(OWN).hexdigest()}
        with (
            mock.patch.object(received, 'check', check),
            mock.patch.object(received, '_own_scripts', lambda _: own),
            mock.patch.object(checks, 'tools_of', lambda *_: None),
            mock.patch.object(received.update, 'in_use', lambda _: mock.MagicMock()),
            mock.patch.object(checks.space, 'clean', lambda _: None),
        ):
            try:
                out = received.recheck(bundle, self.file, P, SHA)
            finally:
                self.assertEqual(list(bundle.scratch.iterdir()) if bundle.scratch.exists() else [], [])
        return out, seen

    def test_checked_again_here(self):
        self.zip(parts())
        out, seen = self.recheck()
        self.assertEqual((out['passed'], out['score']), (True, 4.5))
        self.assertEqual(seen, [(f'{P}.zip', hashlib.sha256(OWN).hexdigest(), 24)])
        out, _ = self.recheck('failed', ['contact'])
        self.assertFalse(out['passed'])
        self.assertIn('contact', out['en'])

    def test_blender_that_starts_meanwhile_leaves_the_check_alone(self):
        self.zip(parts())
        out, _ = self.recheck(meanwhile=checks.recover)
        self.assertTrue(out['passed'])

    def test_a_check_that_could_not_finish_says_nothing_of_the_work(self):
        self.zip(parts())
        with self.assertRaises(Stop) as stopped:
            self.recheck(warns=['rebuild_skipped'])
        self.assertIn('rebuild_skipped', stopped.exception.details)
        self.assertTrue(stopped.exception.zh and stopped.exception.en)
        out, _ = self.recheck('failed', ['contact'], ['rebuild_skipped'])
        self.assertFalse(out['passed'], 'a fault that was found counts all the same')

    def test_a_script_of_somebody_else_never_runs(self):
        self.zip(parts(script=b'import os; os.remove("everything")'))
        out, seen = self.recheck()
        self.assertEqual(seen[0][1], None, 'the checker was allowed to run it')
        self.assertFalse(out['passed'])
        self.assertIn('not', out['en'])

    def test_what_is_no_package_is_not_checked(self):
        self.file.write_text('x')
        out, seen = self.recheck()
        self.assertEqual((out['passed'], seen), (False, []))
