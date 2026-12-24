"""For the tests that need Blender: runs one of the *_in_blender.py programs without a window and reads what it says (one line 'CASE {json}'
per case, written by blender_side.tell)."""

import json
from pathlib import Path
import subprocess

from built_tool import TOOL
import model3d_studio
from model3d_studio.bundle import Bundle

HERE = Path(__file__).resolve().parent
BUNDLE = Bundle(TOOL)
# Blender runs the add-on these tests import: built, or the source (run.py --source)
ADDON = Path(model3d_studio.__file__).resolve().parents[1]
PRACTICE = BUNDLE.app / 'sample/start.blend'


def cases(program, *args, timeout=900):
    """{case: what the program said of it}. An error in the program fails the test with the end of what Blender printed"""
    paths = [str(p) for p in (ADDON, HERE.parent / 'shared', HERE)]
    done = subprocess.run(
        [
            BUNDLE.blender,
            '-b',
            '--factory-startup',
            '--offline-mode',
            '--disable-autoexec',
            '--python-exit-code',
            '3',
            '--python-expr',
            f'import sys; sys.path[:0] = {paths!r}',
            '--python',
            HERE / program,
            '--',
            *args,
        ],
        capture_output=True,
        timeout=timeout,
    )
    said = (done.stdout + done.stderr).decode('utf-8', 'replace')
    assert done.returncode == 0, said[-3000:]
    return {c['case']: c for c in (json.loads(x[5:]) for x in said.splitlines() if x.startswith('CASE '))}
