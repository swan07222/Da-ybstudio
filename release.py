"""Make the notice installed Studios look for: python release.py   (after npm run dist; npm run release does both)
Writes dist/setup/studio-release.json: the version of the installer beside it, its size and SHA-256, signed with the key of the offline
updates (build.py says where it is). Put both files on a GitHub release marked "Latest": from then on installed Studios fetch it.
Nothing is uploaded from here."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import build

HERE = Path(__file__).resolve().parent
KIND = 'studio-installer'


def notice(secret, installer, package, blender):
    """The signed notice of an installer, as bytes. app/studio/release.js reads it"""
    from model3d_studio import signature

    listed = json.dumps(
        {
            'schema': 1,
            'kind': KIND,
            'version': package['version'],
            'revision': package.get('bundleRevision', 0),
            'file': installer.name,
            'size': installer.stat().st_size,
            'sha256': build.sha256(installer),
            'blender': blender,
        }
    )
    return (json.dumps({'listed': listed, 'sig': signature.sign(secret, listed.encode()).hex()}) + '\n').encode()


def main():
    package = json.loads((HERE / 'package.json').read_text('utf-8'))
    version = package['version']
    installer = HERE / 'dist/setup' / f'Ybtianke-Studio-Setup-{version}.exe'
    inside = HERE / 'dist' / version / 'installer/app/version.json'
    if not installer.is_file() or not inside.is_file():
        sys.exit(f'Build first: npm run dist. Not there: {installer if not installer.is_file() else inside}')
    built = json.loads(inside.read_text('utf-8'))
    if (built['tool'], built.get('bundleRevision', 0)) != (version, package.get('bundleRevision', 0)):
        sys.exit('The installer was built from another version than package.json says. Build it again: npm run dist')
    if installer.stat().st_mtime < inside.stat().st_mtime:
        sys.exit('The installer is older than the tool built for it. Build it again: npm run dist')
    commit, changes = build.source_state()
    build.need_committed(commit, changes)
    if built.get('commit') != commit:
        sys.exit(
            'The installer was built from another commit, or from changes not committed. Build it again: npm run dist'
        )
    sys.path.insert(0, str(HERE / 'addon'))
    secret, _ = build.signing_key()
    out = installer.with_name('studio-release.json')
    out.write_bytes(notice(secret, installer, package, built['blender']))
    print(f'Wrote {out}\nPut it and {installer.name} on a GitHub release marked "Latest".')


if __name__ == '__main__':
    main()
