"""Location shared by tests of the current Studio version."""

import json
import os
from pathlib import Path

STUDIO = Path(__file__).resolve().parents[1]
PACKAGE = json.loads((STUDIO / 'package.json').read_text('utf-8'))
# YBSTUDIO_BUILD: the folder of a trial build (python build.py --out DIR), to test that one instead
BUILD = Path(os.environ.get('YBSTUDIO_BUILD') or STUDIO / 'dist' / PACKAGE['version']).resolve()
TOOL = BUILD / 'Ybtianke-Offline-Studio'


def check_version(source=False):
    """The built tool is this version. source: the add-on in addon/ is tested, so an older build only lends its Blender: it is said"""
    manifest = json.loads((TOOL / 'app/version.json').read_text('utf-8'))
    if (manifest['tool'], manifest.get('bundleRevision')) == (PACKAGE['version'], PACKAGE['bundleRevision']):
        return
    if not source:
        raise SystemExit('Incorrect Studio build or revision. Run python build.py first.')
    print(f"Note: the built tool is revision {manifest.get('bundleRevision')}, not {PACKAGE['bundleRevision']}.")
