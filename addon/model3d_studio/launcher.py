"""What the Ybtianke Studio window (app/) asks for, as plain values: the shots in jobs/ and adding shots to it. Kept apart from
Blender's panels (no bpy), and the shots are read by the same jobs.py and upload.py as everywhere else."""

from __future__ import annotations

from pathlib import Path
import shutil

from . import jobs, upload
from .jobs import is_link


def state(bundle):
    """{'shots': [...], 'errors': [...]}: every shot with what it is up to, and the ZIPs that could not be used"""
    found, errors = jobs.load_all(bundle.jobs)
    shots = []
    for job in found:
        status = job.status
        done = upload.finished_zip(bundle, job)
        if status == jobs.READY and not done:
            status = jobs.WORKING
        shots.append(
            {
                'package': job.package,
                'fix': job.fix,
                'status': status,
                'zip': done.name if done else None,
                'handedIn': bool(done and upload.uploaded(bundle, job)),
                'zh': getattr(job.problem, 'zh', '') if job.problem else '',
                'en': getattr(job.problem, 'en', '') if job.problem else '',
            }
        )
    return {
        'shots': shots,
        'errors': [{'zip': name, 'zh': stop.zh, 'en': stop.en} for name, stop in errors],
        'drives': upload.drives(),
    }


def _sources(paths):
    """The shot folders and ZIPs named: each path itself, or what a folder of shots holds"""
    for path in map(Path, paths):
        if is_link(path):
            yield path, None
        elif path.is_file() and path.suffix.lower() == '.zip':
            yield path, 'zip'
        elif path.is_dir() and jobs.NAME_RE.fullmatch(path.name):
            yield path, 'folder'
        elif path.is_dir():
            inner = [
                p
                for p in sorted(path.iterdir())
                if not is_link(p)
                and ((p.is_dir() and jobs.NAME_RE.fullmatch(p.name)) or (p.is_file() and p.suffix.lower() == '.zip'))
            ]
            if not inner:
                yield path, None
            for p in inner:
                yield p, 'folder' if p.is_dir() else 'zip'
        else:
            yield path, None


def add(bundle, paths):
    """Copy shots from a USB stick or a shared folder into jobs/. Nothing there is written over, and a shot folder's work/ is
    never taken (local state comes from no one else). → {'added': [], 'there': [], 'skipped': []}"""
    out = {'added': [], 'there': [], 'skipped': []}
    folder = Path(bundle.jobs)
    folder.mkdir(parents=True, exist_ok=True)
    for source, kind in _sources(paths):
        target = folder / source.name
        if kind is None:
            out['skipped'].append(source.name)
        elif target.exists():
            out['there'].append(source.name)
        else:
            part = folder / f'.{source.name}.part'
            if kind == 'zip':
                shutil.copyfile(source, part)
            else:
                shutil.rmtree(part, ignore_errors=True)
                top = str(source)

                def left_out(current, names, top=top):
                    return [n for n in names if is_link(Path(current) / n) or (current == top and n.lower() == 'work')]

                shutil.copytree(source, part, ignore=left_out)
            part.rename(target)
            out['added'].append(source.name)
    return out
