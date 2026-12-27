"""Make the notice installed Studios look for: python release.py [--hours 24]   (after npm run dist; release.ps1 does both and publishes)
Writes dist/setup/studio-release.json: the version of the installer beside it, its size and SHA-256, signed with the key of the offline
updates (build.py says where it is). --hours: over how many hours the installed Studios take the version, one after another; without it
all take it at their next look. release.ps1 puts both files on the site, where installed Studios look. Nothing is uploaded from here."""

from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
import sys

import build

HERE = Path(__file__).resolve().parent
KIND = 'studio-installer'
MOST_HOURS = 14 * 24  # as in release.js


def notice(secret, installer, package, blender, hours=0, now=None):
    """The signed notice of an installer, as bytes. app/studio/release.js reads it; Studios before 0.8.8 pass over the hours"""
    from model3d_studio import signature

    now = now or datetime.datetime.now(datetime.timezone.utc)
    spread = {'from': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'hours': hours} if hours else {}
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
            **spread,
        }
    )
    return (json.dumps({'listed': listed, 'sig': signature.sign(secret, listed.encode()).hex()}) + '\n').encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--hours', type=int, default=0, choices=range(0, MOST_HOURS + 1), metavar=f'0..{MOST_HOURS}')
    hours = parser.parse_args().hours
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
    out.write_bytes(notice(secret, installer, package, built['blender'], hours))
    print(f'Wrote {out}')


if __name__ == '__main__':
    main()
