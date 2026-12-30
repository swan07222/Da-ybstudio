"""Ybtianke Offline Studio without its panels: test the folder, list the jobs, check one.

studio.bat                      start-up test, the jobs, then asks which to check
studio.bat selftest | list | check PACKAGE [--who "character=person in the video"]...
studio.bat help-file [PACKAGE] [--video] [--blend]    a help file for the coordinator, in the help folder
studio.bat update | go-back                           install the studio-update ZIP in the folder, or return to the version before
studio.bat open FILE [--video FILE] [--continue | --new]    take a .blend, .fbx, .ma or .mb into jobs
studio.bat export PACKAGE --to FILE                    save a shot's work as .blend, .fbx, .ma or .mb
"""

import argparse
import json
from pathlib import Path
import sys
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'addon'))

from model3d_studio import checks, conversion, coordinator, exporting, files, helpfile, jobs, launcher, packcheck  # noqa: E402
from model3d_studio import received, selftest, space, storage, texts, update, upload  # noqa: E402
from model3d_studio.bundle import Bundle  # noqa: E402
from model3d_studio.packcheck import Stop  # noqa: E402

STATUS = {key: ' '.join(texts.TEXTS[key]) for key in ('new', 'working', 'problems', 'ready', 'broken')}
OUTCOME = {
    'passed': '通过 PASSED',
    'problems': '有问题 PROBLEMS FOUND',
    'unfinished': '没有完成 NOT FINISHED',
    'cancelled': '已取消 CANCELLED',
}
STAGE = {
    'copy': '复制工程 copying',
    'pack': '打包 packing',
    'render': '渲染 rendering',
    'check': '自检 checking',
    'deliver': '生成 ZIP making the ZIP',
}


def self_test(bundle, full=False):
    ok = True
    for r in selftest.run(bundle, full=full):
        if r['ok']:
            print(
                f"  ok    {r['id']}"
                + (f"\n        {r['zh']}{r['do_zh']}\n        {r['en']} {r['do_en']}" if r.get('warn') else '')
            )
        else:
            ok = False
            print(
                f"  FAIL  {r['id']}: {r['zh']}{r['do_zh']}\n        {r['en']} {r['do_en']}\n        {r['details'][:500]}"
            )
    return ok


def show_jobs(bundle):
    found, errors = jobs.load_all(bundle.jobs)
    for name, stop in errors:
        print(f'  ! {name}: {stop}')
    for i, job in enumerate(found, 1):
        status = upload.status_of(bundle, job)
        print(
            f"  {i}. {job.package}{' (返修 fix)' if job.fix else ''}  {STATUS[status]}"
            + (f'\n     {job.problem}' if job.problem else '')
        )
    if not found:
        print('  把镜头文件夹或批量 ZIP 放进 jobs 文件夹。\n  Put job folders or batch ZIPs into the jobs folder.')
    return found


def ask_people(characters):
    links = {}
    for name in characters:
        while True:
            who = input(f'  {name}: 这是原片里的谁？ Who is this in the original video? > ').strip()
            if who and who not in links.values():
                links[name] = who
                break
            print('  不能留空或重复。 It cannot be empty or the same as another.')
    return links


def check(bundle, job, links=None, **options):
    stop, last = threading.Event(), [None]

    def progress(stage, done, total):
        text = STAGE[stage] + (f' {done}/{total}' if stage == 'render' and total else '')
        if text != last[0]:
            last[0] = text
            print(f'\r  {text}            ', end='', flush=True)

    box = {}
    work = threading.Thread(
        target=lambda: box.update(
            r=checks.full_check(
                bundle,
                job,
                links=links,
                **options,
                ask=ask_people if sys.stdin.isatty() else None,
                progress=progress,
                cancelled=stop.is_set,
            )
        )
    )
    work.start()
    while work.is_alive():
        try:
            work.join(0.3)
        except KeyboardInterrupt:
            print('\n  正在取消… Cancelling…')
            stop.set()
    r = box.get('r') or {'outcome': 'unfinished', 'findings': [], 'left_out': [], 'score': None, 'seconds': 0}
    print(f"\n  {OUTCOME[r['outcome']]}   score {r['score']}   {r['seconds']} s")
    if r.get('zh'):
        print(f"  {r['zh']}\n  {r['en']}")
    for f in r['findings']:
        print(f"   - [{f['level']}] {f['id']}: {f['msg'][:200]}")
    for x in r['left_out']:
        print(f'   ! 没有检查 not checked: {x[:200]}')
    if r.get('zip'):
        print(f"  finished/{r['zip']}")
    return r


def _progress():
    """tell(done, total): a line of JSON each time another hundredth is done"""
    last = [None]

    def tell(done, total):
        now = done * 100 // total if total else 100
        if now != last[0]:
            last[0] = now
            print(json.dumps({'percent': now}), flush=True)

    return tell


def _options(args):
    """The plain arguments, and {'video', 'without', 'choice'} of an opened file"""
    args, video = list(args), None
    if '--video' in args:
        at = args.index('--video')
        video = args[at + 1] if at + 1 < len(args) else ''
        del args[at : at + 2]
    without = '--without' in args
    choice = 'continue' if '--continue' in args else 'new' if '--new' in args else ''
    plain = [a for a in args if a not in ('--without', '--continue', '--new')]
    return plain, {'video': video or None, 'without': without, 'choice': choice}


def _make_task(bundle, file, folder, options):
    return files.make_task(bundle, file, folder, options['video'], options['without'])


ONLY_NEW = '--only-new'  # of export-all


def _items(bundle, which):
    """What to export: a list in a JSON file (the accepted tasks of a workspace), else the finished shots of this PC; '--only-new': those
    not exported before"""
    if which and which != ONLY_NEW:
        return json.loads(Path(which).read_text('utf-8'))
    return exporting.finished_items(bundle, jobs.load_all(bundle.jobs)[0], new=which == ONLY_NEW)


def _review(bundle, package, file):
    files.review(launcher.find(bundle, package), Path(file).read_text('utf-8'))
    return {}


def _set_video(bundle, package, video):
    job = launcher.find(bundle, package)
    with storage.writer(job):
        turned = files.set_video(bundle, job, video)
    return {'package': package, 'turned': turned}


WINDOW = {  # command: (how many arguments at least, what it does)
    'state': (0, lambda b, a, o: launcher.state(b)),
    'add': (0, lambda b, a, o: launcher.add(b, a)),
    'use-version': (1, lambda b, a, o: launcher.use_version(b, a[0])),
    'selftest': (0, lambda b, a, o: {'bad': launcher.check_pc(b)}),
    'help-file': (0, lambda b, a, o: {'file': str(launcher.help_file(b))}),
    'open-file': (1, lambda b, a, o: files.open_file(b, a[0], **o)),
    'set-video': (2, lambda b, a, o: _set_video(b, a[0], a[1])),
    'replace-video': (2, lambda b, a, o: files.replace_video(b, launcher.find(b, a[0]), a[1])),
    'sizes': (0, lambda b, a, o: space.sizes(b)),
    'archive-shot': (1, lambda b, a, o: space.archive_shot(b, a[0])),
    'restore-shot': (1, lambda b, a, o: space.restore_shot(b, a[0])),
    'delete-kept': (1, lambda b, a, o: space.delete_kept(b, a[0])),
    'clean': (0, lambda b, a, o: space.clean(b)),
    'clean-zips': (0, lambda b, a, o: space.clean(b, zips=True)),
    'maya': (0, lambda b, a, o: {'maya': conversion.mayapy() is not None}),
    'export': (2, lambda b, a, o: {'file': str(exporting.export(b, launcher.find(b, a[0]), a[1]))}),
    'export-all': (
        2,
        lambda b, a, o: exporting.export_all(b, a[0], a[1], _items(b, a[2] if a[2:] else ''), _progress()),
    ),
    'make-task': (2, lambda b, a, o: _make_task(b, a[0], a[1], o)),
    'unpack-tasks': (2, lambda b, a, o: launcher.unpack_tasks(a[0], a[1:])),
    'take-task': (1, lambda b, a, o: {'how': launcher.take_task(b, a[0])}),
    'submission': (2, lambda b, a, o: launcher.submission(b, a[0], a[1])),
    'look-submission': (2, lambda b, a, o: received.of_task(b, *a[:3])),
    'recheck-submission': (2, lambda b, a, o: received.of_task(b, *a[:3], again=True)),
    'review': (2, lambda b, a, o: _review(b, a[0], a[1])),
    'comparison': (2, lambda b, a, o: {'file': str(checks.take_comparison(a[0], Path(a[1])))}),
}


def window(bundle, command, args):
    """For the Ybtianke Studio window: the last line is the answer, in JSON; an export says before it how far it is.
    The window stops a command by ending this program: the Blender, Maya or FFmpeg it started ends with it"""
    try:
        packcheck.die_together()
        least, what = WINDOW.get(command, (0, None))
        args, options = _options(args)
        if what is None or len(args) < least:
            value = {'ok': False, 'zh': '未知命令', 'en': 'Unknown command'}
        else:
            value = {'ok': True, **what(bundle, args, options)}
    except Stop as stop:
        value = {'ok': False, 'zh': stop.zh, 'en': stop.en, 'details': stop.details}
    except Exception as exc:  # noqa: BLE001 - said in the window, never lost
        stop = launcher.trouble(exc)
        value = {'ok': False, 'zh': stop.zh, 'en': stop.en, 'details': stop.details}
    print(json.dumps(value, ensure_ascii=False))
    return 0


def _help_file(bundle, ns):
    job = next((j for j in jobs.load_all(bundle.jobs)[0] if j.package == ns.package), None) if ns.package else None
    print(f'  {helpfile.make(bundle, job, bool(ns.video), ns.blend)}')
    return 0


def _update(bundle, ns):
    for f in update.look(bundle, declined_too=True):
        print(f"  {f.file.name}: {f.version}" + (f'  {f.problem}' if f.problem else ''))
    found = update.offered(bundle, declined_too=True)  # asked for by name: also a version gone back from
    if found is None:
        print('  没有可以安装的更新。 No update to install.')
        return 1
    print(f'  现在是 {update.install(bundle, found)} 版。 Version {found.version} is in place.')
    return 0


def _go_back(bundle, ns):
    print(f'  现在是 {update.go_back(bundle)} 版。 Back to the version before.')
    return 0


ADDED = {  # what became of the shots of a ZIP (launcher.add)
    'added': '已加入 added',
    'there': '已经有了 here already',
    'versions': '有另一个版本，请在 Studio 窗口里选择 another version came; choose in the Studio window',
    'skipped': '不能使用 cannot be used',
}


def _open(bundle, ns):
    video = ns.video if isinstance(ns.video, str) else None
    out = files.open_file(bundle, ns.package, video, without=not video, choice=ns.choice or '')
    if out.get('same'):
        print(
            f"  这个文件已经打开过：jobs/{out['same']}。加上 --continue 继续那个镜头，或加上 --new 新建一个。\n"
            f"  This file was opened before: jobs/{out['same']}. Add --continue to go on with that shot, or --new for another one."
        )
        return 1
    if out.get('package'):
        print(f"  jobs/{out['package']}")
        return 0
    for key, said in ADDED.items():
        for name in out.get(key) or ():
            print(f'  {name}: {said}')
    return 0 if out.get('added') or out.get('there') else 1


def _export(bundle, ns):
    print(f'  {exporting.export(bundle, launcher.find(bundle, ns.package), ns.to)}')
    return 0


def _run_queue(bundle, found):
    try:
        return 0 if coordinator.drain(bundle, found, check) else 1
    except Stop as stop:  # the queue runs in another window: said, and ended as any other stop
        print(f'  {stop}')
        return 1


ALONE = {  # commands that need no list of the shots: (the arguments they need, what it does)
    'selftest': ((), lambda b, ns: 0 if self_test(b, full=True) else 1),  # asked for: every tool file is read again
    'help-file': ((), _help_file),
    'update': ((), _update),
    'go-back': ((), _go_back),
    'open': (('package',), _open),
    'export': (('package', 'to'), _export),
}
WITH_SHOTS = ('list', 'check', 'queue', 'run-queue', 'handoff', 'review-sheet')


def _arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', nargs='?', choices=(*ALONE, *WITH_SHOTS))
    parser.add_argument('package', nargs='?')
    parser.add_argument('--who', action='append', default=[])
    parser.add_argument('--video', nargs='?', const=True, default=None)
    parser.add_argument('--to')
    parser.add_argument('--blend', action='store_true')
    parser.add_argument('--continue', dest='choice', action='store_const', const='continue')
    parser.add_argument('--new', dest='choice', action='store_const', const='new')
    ns = parser.parse_args()
    wrong = next((w for w in ns.who if '=' not in w), None)
    if wrong is not None:
        parser.error(f'--who "{wrong}": 请写成“角色=原片里的人”。 Write it as "character=person in the video".')
    return ns


def _with_shots(bundle, ns):
    """The commands that begin with the list of the shots"""
    for package in checks.recover(bundle):
        print(f'  {package}: 上次检查被中断，请再检查一次。 The last check was cut off. Check again.')
    print('镜头 Jobs')
    found = show_jobs(bundle)
    if ns.command == 'handoff':
        print(storage.handoff(bundle, found))
        return 0
    if ns.command == 'run-queue':
        return _run_queue(bundle, found)
    if ns.command == 'list' or not found:
        return 0
    if ns.command is None:
        pick = input('要检查哪一个？输入编号。 Which one to check? Type its number. > ').strip()
        job = found[int(pick) - 1] if pick.isdigit() and 0 < int(pick) <= len(found) else None
    else:
        job = next((j for j in found if j.package == ns.package), None)
    if job is None:
        print('  没有这个镜头。 No such job.')
        return 1
    if ns.command == 'queue':
        print(coordinator.enqueue(bundle, job))
        return 0
    if ns.command == 'review-sheet':
        print(coordinator.sheet(bundle, job))
        return 0
    return 0 if check(bundle, job, dict(w.split('=', 1) for w in ns.who) or None)['outcome'] == 'passed' else 1


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8', errors='replace')
    asked = sys.argv[1:]
    ns = None if asked[:1] == ['window'] else _arguments()
    bundle = Bundle(HERE.parent)
    jobs.know_versions(bundle)
    if ns is None:
        return window(bundle, asked[1] if len(asked) > 1 else '', asked[2:])
    needs, alone = ALONE.get(ns.command, ((), None))
    if alone and all(getattr(ns, name) for name in needs):
        return alone(bundle, ns)
    if ns.command is None:
        print('启动检查 Start-up test')
        if not self_test(bundle):
            return 1
    return _with_shots(bundle, ns)


if __name__ == '__main__':
    try:
        code = main()
    except (Stop, OSError) as stop:
        print(stop)
        code = 1
    sys.exit(code)
