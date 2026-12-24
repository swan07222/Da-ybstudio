"""Run the tests with the built folder's own Python: python tests/run.py [--full] [--source] [unittest arguments]
Every tests/test_*.py runs (found by name, so a new test file is never left out), except test_shots.py, which packs and checks real
shots in Blender (about 15 minutes): --full adds it.
--source  test the add-on in addon (with shared/packcheck.py) instead of the built copy; Blender, FFmpeg and the skills
          still come from the built folder, which may then be an older build.
After the unit tests every page is drawn in Blender without a window (ui_pages_in_blender.py; seconds), unless tests were named."""

import os
from pathlib import Path
from built_tool import TOOL as BUILT_TOOL, check_version
import subprocess
import sys

here = Path(__file__).resolve().parent
studio = here.parent
tool = BUILT_TOOL
python = next(tool.glob('app/blender/*/python/bin/python.exe'), None)
if not python:
    sys.exit('Build first: python build.py')
source = '--source' in sys.argv
check_version(source)
SLOW = {'test_shots'}
args = [a for a in sys.argv[1:] if a not in ('--full', '--source')]
names = args or sorted(p.stem for p in here.glob('test_*.py') if '--full' in sys.argv or p.stem not in SLOW)
addon = studio / 'addon' if source else tool / 'app/addon'
env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': str(addon)}
failed = subprocess.run([python, '-s', '-m', 'unittest', '-v', *names], cwd=here, env=env).returncode
if not args:
    blender = tool / 'app/blender/blender.exe'
    flags = '--background --factory-startup --offline-mode --disable-autoexec --python-exit-code 1 --python'.split()
    drawn = subprocess.run(
        [blender, *flags, here / 'ui_pages_in_blender.py'], cwd=here, env={**env, 'STUDIO_ADDON': str(addon)}
    ).returncode
    failed = failed or drawn
sys.exit(failed)
