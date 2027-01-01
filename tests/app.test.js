'use strict';

// The window's own logic (app/studio) on temporary folders: setting up from the installer's copy, finding Blender, and the
// shot list and adding shots through Studio's Python (with the Blender of this PC, when there is one and the tool is built).

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const lib = { ...require('../app/studio'), ...require('../app/common/errors') };
const files = require('../app/common/files');
const { version } = require('../package.json');

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'ybs '));
const put = (file, text = '') => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); };
const source = (tool, revision = 1) => {
    const dir = tmp();
    put(path.join(dir, 'version.json'), JSON.stringify({ tool, bundleRevision: revision, blender: '5.3.0' }));
    put(path.join(dir, 'studio.py'), `# ${tool}.${revision}`);
    return dir;
};

test('setting up: a newer tool goes in, settings and the version before are kept, an older one never does', async () => {
    const root = tmp();
    const read = () => fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8');
    assert.equal(await lib.setup(root, source('1.0.0')), true);
    put(path.join(root, 'app', 'settings', 'blender.txt'), 'kept');
    assert.equal(await lib.setup(root, source('1.0.0', 2)), true);
    assert.equal(read(), '# 1.0.0.2');
    assert.equal(fs.readFileSync(path.join(root, 'app', 'previous', 'studio.py'), 'utf8'), '# 1.0.0.1');
    assert.equal(fs.readFileSync(path.join(root, 'app', 'settings', 'blender.txt'), 'utf8'), 'kept');
    assert.equal(await lib.setup(root, source('0.9.0', 9)), false);
    assert.equal(read(), '# 1.0.0.2');
});

test('another build under the same number takes the place of the whole tool, its list with it', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    const other = source('1.0.0');
    const list = path.join(other, 'version.json');
    const version = JSON.parse(fs.readFileSync(list, 'utf8'));
    fs.writeFileSync(path.join(other, 'studio.py'), 'another build');
    version.sha256 = { ...version.sha256, 'studio.py': require('node:crypto').createHash('sha256').update('another build').digest('hex') };
    fs.writeFileSync(list, JSON.stringify(version));
    assert.equal(await lib.setup(root, other), true);
    assert.equal(fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8'), 'another build');
    assert.deepEqual(JSON.parse(fs.readFileSync(path.join(root, 'app', 'version.json'), 'utf8')), version);
    assert.equal(await lib.setup(root, other), false);
});

test('the same version again: a damaged or missing tool file is put right, and nothing else is touched', async () => {
    const root = tmp();
    const from = source('1.0.0');
    put(path.join(from, 'addon', 'a.py'), 'good');
    put(path.join(from, 'version.json'), JSON.stringify({ tool: '1.0.0', bundleRevision: 1, sizes: { 'addon/a.py': 4 }, sha256: { 'studio.py': '' } }));
    await lib.setup(root, from);
    assert.equal(await lib.setup(root, from), false);
    const at = (rel) => path.join(root, 'app', rel);
    fs.rmSync(at('addon/a.py'));
    put(at('studio.py'), 'broken');
    put(at('settings/blender.txt'), 'kept');
    assert.equal(await lib.setup(root, from), true);
    assert.deepEqual(['addon/a.py', 'studio.py', 'settings/blender.txt'].map((rel) => fs.readFileSync(at(rel), 'utf8')), ['good', '# 1.0.0.1', 'kept']);
    assert.equal(fs.existsSync(at('previous')), false, 'the version before stays what it was');
    assert.equal(await lib.setup(root, from), false);
});

test('Blender: only one of the series the tool is made for counts', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    const programs = tmp();
    const env = { ProgramFiles: programs };
    assert.equal(lib.findBlender(root, env), '');
    const other = path.join(tmp(), 'blender.exe');
    put(other);
    put(path.join(path.dirname(other), '4.2', 'x'));
    assert.equal(lib.chooseBlender(root, other), false);
    const exe = path.join(programs, 'Blender Foundation', 'Blender 5.3', 'blender.exe');
    put(exe);
    put(path.join(path.dirname(exe), '5.3', 'python', 'bin', 'python.exe'));
    assert.equal(lib.findBlender(root, env), exe);
    assert.equal(lib.pythonOf(exe), path.join(path.dirname(exe), '5.3', 'python', 'bin', 'python.exe'));
});

const built = path.join(__dirname, '..', 'dist', version, 'installer', 'app');
const blenderHere = fs.existsSync('C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe');

/** A Studio folder with the built tool and the add-on as it is in this repository now */
const ready = async () => {
    const root = tmp();
    await lib.setup(root, built);
    const repo = path.join(__dirname, '..');
    fs.cpSync(path.join(repo, 'addon', 'model3d_studio'), path.join(root, 'app', 'addon', 'model3d_studio'), { recursive: true });
    fs.copyFileSync(path.join(repo, 'shared', 'packcheck.py'), path.join(root, 'app', 'addon', 'model3d_studio', 'packcheck.py'));
    fs.copyFileSync(path.join(repo, 'studio.py'), path.join(root, 'app', 'studio.py'));
    return root;
};

test('with the built tool and this PC\'s Blender: add a shot folder, then list it', { skip: !(fs.existsSync(built) && blenderHere) && 'needs npm run dist and Blender 5.3', timeout: 120e3 }, async () => {
    const root = await ready();
    const stick = tmp();
    const shot = path.join(stick, 'p1_t001-1');
    put(path.join(shot, 'start.blend'), 'x');
    put(path.join(shot, 'target', 'original.mp4'), 'x');
    put(path.join(shot, 'work', 'state.json'), '{}');
    const added = await lib.ask(root, ['add', stick]);
    assert.deepEqual(added.added, ['p1_t001-1']);
    assert.equal(fs.existsSync(path.join(root, 'jobs', 'p1_t001-1', 'work')), false, 'local state comes from no one else');
    const state = await lib.ask(root, ['state']);
    assert.equal(state.ok, true);
    assert.deepEqual(state.shots.map((s) => [s.package, s.status]), [['p1_t001-1', 'new']]);
});

const withTool = { skip: !(fs.existsSync(built) && blenderHere) && 'needs npm run dist and Blender 5.3', timeout: 120e3 };

test('a returned folder of the same name is offered, and taken over only when asked', withTool, async () => {
    const root = await ready();
    const make = (dir, blend, notes) => {
        put(path.join(dir, 'p1_t001-1', 'start.blend'), blend);
        put(path.join(dir, 'p1_t001-1', 'target', 'original.mp4'), 'x');
        if (notes) put(path.join(dir, 'p1_t001-1', 'review', 'notes.txt'), notes);
        return dir;
    };
    await lib.ask(root, ['add', make(tmp(), 'one')]);
    assert.deepEqual((await lib.ask(root, ['add', make(tmp(), 'two', 'Hand clips')])).versions, ['p1_t001-1']);
    const [v] = (await lib.ask(root, ['state'])).versions;
    assert.equal(v.notes, 'Hand clips');
    assert.equal((await lib.ask(root, ['use-version', v.key])).ok, true);
    const state = await lib.ask(root, ['state']);
    assert.deepEqual([state.versions.length, state.shots[0].fix], [0, true]);
    assert.deepEqual((await lib.ask(root, ['export-all', tmp(), 'zip'])).done, [], 'nothing finished');
});

test('one Blender: a window opened again finds the one running, also from its heartbeat; an ended one does not count', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    const programs = tmp();
    put(path.join(programs, '5.3', 'x'));
    put(path.join(programs, 'blender.exe'));
    lib.chooseBlender(root, path.join(programs, 'blender.exe'));
    let started = 0;
    const fake = () => { const c = new (require('events'))(); started++; return Object.assign(c, { pid: 4242, exitCode: null, killed: false, unref() {} }); };
    const again = () => { delete require.cache[require.resolve('../app/studio/running')]; return require('../app/studio/running'); };
    const pid = path.join(root, 'app', 'settings', 'blender-pid.json');
    let child;
    const ends = [];
    assert.equal(lib.openBlender(root, '', { start: () => (child = fake()), check: () => false, onExit: (failed) => ends.push(failed) }), 'started');
    assert.equal(again().openBlender(root, 'practice', { start: fake, check: (n) => n === 4242 }), 'asked');
    const beat = path.join(root, 'tmp', 'studio-status.json');
    put(beat, JSON.stringify({ pid: 4242, at: new Date().toISOString(), shot: 'a-1' }));
    child.emit('exit', 11);
    assert.deepEqual([ends, fs.existsSync(pid), fs.existsSync(beat)], [[true], false, false], 'what it said last does not make the shot look open');
    lib.openBlender(root, '', { start: () => (child = fake()), check: () => false });
    put(beat, JSON.stringify({ pid: 77 }));
    child.emit('exit', 0);
    assert.equal(fs.existsSync(beat), true, 'of another Blender: it stays');
    assert.equal(again().openBlender(root, '', { start: fake, check: (n) => n === 77 }), 'asked');
    assert.equal(again().openBlender(root, '', { start: fake, check: () => false }), 'started');
    assert.equal(started, 3);
    assert.equal(again().running(root), false, 'this very process number is no Blender');
    put(beat, JSON.stringify({ pid: process.pid }));
    assert.equal(again().running(root), false, 'node is no Blender');
});

test('Blender goes on when Studio ends: the unsaved work in it is not lost', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    const programs = tmp();
    put(path.join(programs, '5.3', 'x'));
    put(path.join(programs, 'blender.exe'));
    lib.chooseBlender(root, path.join(programs, 'blender.exe'));
    // a Studio of its own, with a Node that waits in place of Blender, started just as Blender is; then that Studio ends
    const studio = `const { spawn } = require('child_process');
        const start = (exe, args, how) => spawn(process.execPath, ['-e', 'setTimeout(() => {}, 30e3)'], how);
        require(${JSON.stringify(path.join(__dirname, '../app/studio/running'))}).openBlender(${JSON.stringify(root)}, '', { start, check: () => false });
        setTimeout(() => process.exit(), 300);`;
    require('child_process').execFileSync(process.execPath, ['-e', studio], { windowsHide: true });
    const { pid } = JSON.parse(fs.readFileSync(path.join(root, 'app', 'settings', 'blender-pid.json'), 'utf8'));
    await new Promise((resolve) => { setTimeout(resolve, 500); });
    assert.doesNotThrow(() => process.kill(pid, 0), 'it is still there');
    process.kill(pid);
    assert.equal(require('../app/studio/running').running(root, (n) => n === pid), true, 'and a Studio opened again finds it');
});

test('damaged tool files: said in words, and a help file can still be made', withTool, async () => {
    const root = await ready();
    put(path.join(root, 'app', 'studio.py'), 'raise SystemExit(1)');
    const error = await lib.ask(root, ['state']).catch((e) => e);
    assert.equal(error.code, 'tool');
    assert.match(lib.said(error).en, /it repairs them/);
    put(path.join(root, 'app', 'studio.py'), 'print("odd")');
    assert.equal((await lib.ask(root, ['state']).catch((e) => e)).code, 'tool');
    fs.rmSync(path.join(root, 'app', 'studio.py'));
    const text = fs.readFileSync(lib.plainHelp(root, `failed in ${root}`), 'utf8');
    assert.match(text, /studio\.py/);
    assert.equal(text.includes(root), false);
});

test('a version the person went back to is not put back; a newer one is', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0', 1));
    put(path.join(root, 'app', 'settings', 'stay.json'), JSON.stringify({ not: { tool: '1.0.0', bundleRevision: 2 } }));
    assert.equal(await lib.setup(root, source('1.0.0', 2)), false);
    assert.equal(await lib.setup(root, source('1.0.0', 3)), true);
});

test('while Blender is open no tool file is replaced, and it is said in words', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    put(path.join(root, 'tmp', 'studio-status.json'), JSON.stringify({ pid: 77 }));
    const check = (pid) => pid === 77;
    const same = source('1.0.0');
    assert.equal(await lib.setup(root, same, { check }), false, 'nothing to do: no trouble');
    const error = await lib.setup(root, source('1.0.1'), { check }).catch((e) => e);
    assert.equal(error.code, 'blender-open');
    assert.match(lib.said(error).en, /close Blender/);
    assert.equal(fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8'), '# 1.0.0.1');
});

const left = (root) => fs.readdirSync(path.join(root, 'app')).filter((n) => n.startsWith('.update'));

test('an exchange that fails half way puts the old version back, and the one before it', async (t) => {
    const root = tmp();
    const at = (...rel) => fs.readFileSync(path.join(root, 'app', ...rel), 'utf8');
    await lib.setup(root, source('1.0.0'));
    await lib.setup(root, source('1.0.1'));
    const real = fs.promises.rename;
    t.mock.method(fs.promises, 'rename', (from, to) => (path.basename(from) === '.update-new-version.json' ? Promise.reject(Object.assign(new Error('full'), { code: 'ENOSPC' })) : real(from, to)));
    await assert.rejects(lib.setup(root, source('1.0.2')), /full/);
    assert.deepEqual([at('studio.py'), at('previous', 'studio.py'), JSON.parse(at('version.json')).tool, left(root)], ['# 1.0.1.1', '# 1.0.0.1', '1.0.1', []]);
    t.mock.restoreAll();
    assert.equal(await lib.setup(root, source('1.0.2')), true);
    assert.deepEqual([at('studio.py'), at('previous', 'studio.py'), left(root)], ['# 1.0.2.1', '# 1.0.1.1', []]);
});

test('an exchange cut off by a power cut is undone at the next start', async () => {
    const root = tmp();
    const app = path.join(root, 'app');
    await lib.setup(root, source('1.0.0'));
    fs.mkdirSync(path.join(app, '.update-old-previous'));
    fs.mkdirSync(path.join(app, 'previous'));
    fs.renameSync(path.join(app, 'studio.py'), path.join(app, 'previous', 'studio.py'));
    put(path.join(app, 'studio.py'), '# half');
    await lib.setup(root, null);
    assert.equal(fs.readFileSync(path.join(app, 'studio.py'), 'utf8'), '# 1.0.0.1');
    assert.deepEqual([fs.existsSync(path.join(app, 'previous')), left(root)], [false, []]);
});

test('an update of Studio\'s own that was cut off: recover.py goes first; when it cannot, everything is copied again', async () => {
    const root = tmp();
    const from = source('1.0.0');
    await lib.setup(root, from);
    const journal = path.join(root, 'app', '.update-journal');
    const exe = path.join(tmp(), 'blender.exe');
    put(exe);
    put(path.join(path.dirname(exe), '5.3', 'python', 'bin', 'python.exe'));
    assert.equal(lib.chooseBlender(root, exe), true);
    put(journal, '{}');
    let args;
    const run = (_, a, __, done) => { args = a; fs.rmSync(journal); done(null); };
    assert.equal(await lib.setup(root, from, { run }), false);
    assert.deepEqual([args[0], path.basename(args[1])], ['-I', 'recover.py']);
    put(journal, '{}');
    put(path.join(root, 'app', 'studio.py'), 'half');
    assert.equal(await lib.setup(root, from, { run: (_, __, ___, done) => done(new Error('no')) }), true);
    assert.deepEqual([fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8'), left(root)], ['# 1.0.0.1', []]);
});

test('Maya gets the person\'s own surroundings, and nothing private with them', () => {
    const env = lib.toolEnv(tmp(), { Path: 'P', PROGRAMDATA: 'D', MAYA_LOCATION: 'M', ADSKFLEX_LICENSE_FILE: 'L', TEMP: 'T', SECRET_KEY: 'x' });
    assert.deepEqual(JSON.parse(env.YB_MAYA_ENV), { Path: 'P', PROGRAMDATA: 'D', MAYA_LOCATION: 'M', ADSKFLEX_LICENSE_FILE: 'L', TEMP: 'T' });
    assert.equal(env.SECRET_KEY, undefined);
});

test('a long command can be stopped: the program ends, and it is no error', withTool, async () => {
    const root = await ready();
    put(path.join(root, 'app', 'studio.py'), 'import os, pathlib, time\npathlib.Path(__file__).with_name("pid").write_text(str(os.getpid()))\ntime.sleep(60)');
    const stop = new AbortController();
    const asked = lib.ask(root, ['state'], { signal: stop.signal }).catch((e) => e);
    const file = path.join(root, 'app', 'pid');
    while (!fs.existsSync(file) || !fs.readFileSync(file, 'utf8')) await new Promise((done) => { setTimeout(done, 50); });
    stop.abort();
    assert.equal((await asked).cancelled, true);
    const gone = () => { try { process.kill(Number(fs.readFileSync(file, 'utf8')), 0); return false; } catch (_) { return true; } };
    for (let i = 0; i < 40 && !gone(); i++) await new Promise((done) => { setTimeout(done, 50); });
    assert.equal(gone(), true);
    assert.equal((await lib.ask(root, ['state'], { signal: stop.signal }).catch((e) => e)).cancelled, true, 'stopped before it began');
});

test('the Studio folder goes to another place whole, or not at all', async () => {
    const root = tmp();
    put(path.join(root, 'jobs', 'a', 'start.blend'), 'work');
    put(path.join(root, 'tmp', 'x'), 'x');
    put(path.join(root, 'app', 'settings', 'blender-pid.json'), '{}');
    const to = path.join(tmp(), 'Ybtianke Studio');
    assert.equal(await lib.copyFolder(root, to), 1);
    assert.equal(fs.readFileSync(path.join(to, 'jobs', 'a', 'start.blend'), 'utf8'), 'work');
    assert.deepEqual([fs.existsSync(path.join(to, 'tmp')), fs.existsSync(path.join(root, 'jobs', 'a', 'start.blend'))], [false, true]);
    await assert.rejects(lib.copyFolder(root, to), (e) => /not empty/.test(e.en));
    await assert.rejects(lib.copyFolder(root, path.join(root, 'in')), (e) => /outside/.test(e.en));
    const other = path.join(tmp(), 'n');
    await assert.rejects(lib.copyFolder(root, other, { free: () => 10 }), (e) => /free space/.test(e.en));
    const stop = new AbortController();
    stop.abort();
    await assert.rejects(lib.copyFolder(root, other, { signal: stop.signal }), (e) => e.cancelled);
    assert.equal(fs.existsSync(other), false);
});

test('a place with too long a path is refused, by the same limit as the start-up test of the tool', () => {
    const python = fs.readFileSync(path.join(__dirname, '..', 'addon', 'model3d_studio', 'selftest.py'), 'utf8');
    assert.equal(lib.LONGEST_ROOT, Number(/^LONGEST_ROOT = (\d+)/m.exec(python)[1]));
    const at = (n) => `D:\\${'x'.repeat(n - 3)}`;
    lib.shortEnough(at(lib.LONGEST_ROOT));
    assert.throws(() => lib.shortEnough(at(lib.LONGEST_ROOT + 1)), (e) => /too long/.test(e.en) && /太长/.test(e.zh));
});

test('a folder is inside another one by its whole name, in capitals or not, and on the same disk', () => {
    const inside = (inner) => lib.inOneDrive(inner, { OneDrive: 'C:\\Users\\a\\One Drive' });
    assert.equal(inside('C:\\Users\\a\\One Drive'), true); // the folder itself
    assert.equal(inside('c:\\users\\A\\one drive\\Studio\\jobs'), true);
    assert.equal(inside('C:\\Users\\a\\One Drive 2\\Studio'), false);
    assert.equal(inside('C:\\Users\\a'), false);
    assert.equal(inside('D:\\Users\\a\\One Drive\\Studio'), false);
});

test('OneDrive is noticed; the window\'s log stays small and goes into the help file', () => {
    assert.equal(lib.inOneDrive('C:\\U\\OneDrive\\Documents\\Y', { OneDrive: 'c:\\u\\onedrive' }), true);
    assert.equal(lib.inOneDrive('C:\\U\\OneDrive2\\Y', { OneDrive: 'C:\\U\\OneDrive' }), false);
    const root = tmp();
    fs.mkdirSync(path.join(root, 'tmp'));
    for (let i = 0; i < 500; i++) lib.log(root, `line ${i}`, 'x\n'.repeat(1000));
    const sizes = fs.readdirSync(path.join(root, 'tmp')).map((n) => fs.statSync(path.join(root, 'tmp', n)).size);
    assert.equal(sizes.length, 2);
    assert.ok(Math.max(...sizes) < 300e3);
    assert.match(fs.readFileSync(lib.plainHelp(root, ''), 'utf8'), /line 499/);
    assert.equal(path.basename(lib.plainHelp(root, '', new Date(2026, 0, 2, 3, 4, 5))), 'studio-help-20260102030405.txt', 'the time on this PC, not that of Greenwich');
});

test('back to the version before, and forth again, without running anything of the tool; the window does not put the left one in again', async (t) => {
    const root = tmp();
    const at = (...rel) => path.join(root, 'app', ...rel);
    const read = (...rel) => fs.readFileSync(at(...rel), 'utf8');
    const make = (tool, more = {}) => {
        const from = source(tool);
        put(path.join(from, 'addon', 'a.py'), tool);
        put(path.join(from, 'version.json'), JSON.stringify({ tool, bundleRevision: 1, blender: '5.3.0', sha256: { 'addon/a.py': '', 'ffmpeg/x.exe': '' }, sizes: { 'studio.py': 9 }, ...more }));
        return from;
    };
    await lib.setup(root, make('1.0.0'));
    assert.equal(lib.before(root), null);
    await assert.rejects(lib.goBack(root), (e) => /no earlier version/.test(e.en));
    const bad = make('1.0.1');
    await lib.setup(root, bad);
    put(at('studio.py'), 'raise SystemExit(1)'); // the reason to go back
    put(at('settings', 'blender.txt'), 'kept');
    assert.deepEqual(lib.before(root), { tool: '1.0.0', bundleRevision: 1, newer: false });
    put(path.join(root, 'tmp', 'studio-status.json'), JSON.stringify({ pid: 77 }));
    await assert.rejects(lib.goBack(root, { check: (pid) => pid === 77 }), (e) => /close Blender/.test(e.en));
    fs.rmSync(path.join(root, 'tmp', 'studio-status.json'));
    assert.equal(await lib.goBack(root), '1.0.0');
    assert.deepEqual([read('studio.py'), read('addon', 'a.py'), read('previous', 'addon', 'a.py'), read('settings', 'blender.txt'), left(root)], ['# 1.0.0.1', '1.0.0', '1.0.1', 'kept', []]);
    assert.equal(await lib.setup(root, bad), false, 'not put in again behind the person\'s back');
    assert.deepEqual(lib.before(root), null, 'the broken file is not of the size it should have');
    put(at('previous', 'studio.py'), '# 1.0.1.1');
    assert.deepEqual(lib.before(root), { tool: '1.0.1', bundleRevision: 1, newer: true });
    // a full disk half way: the version in use stays whole
    const real = fs.promises.rename;
    t.mock.method(fs.promises, 'rename', (from, to) => (path.basename(from) === '.update-new-version.json' ? Promise.reject(Object.assign(new Error('full'), { code: 'ENOSPC' })) : real(from, to)));
    await assert.rejects(lib.goBack(root), /full/);
    t.mock.restoreAll();
    assert.deepEqual([read('studio.py'), read('previous', 'addon', 'a.py'), left(root)], ['# 1.0.0.1', '1.0.1', []]);
    assert.equal(await lib.goBack(root), '1.0.1');
    assert.equal(await lib.setup(root, make('1.0.2')), true, 'a newer one goes in as ever');
    fs.rmSync(at('previous', 'addon', 'a.py'));
    assert.equal(lib.before(root), null, 'files are missing');
    put(at('previous', 'version.json'), JSON.stringify({ tool: '1.0.1', blender: '5.2.0' }));
    assert.equal(lib.before(root), null, 'it needs another Blender');
});

test('the address of Blender\'s installer comes from the version the tool is made for', () => {
    const root = tmp();
    const page = (blender) => { put(path.join(root, 'app', 'version.json'), JSON.stringify({ blender })); return lib.blenderPage(root); };
    assert.equal(page('5.3.0'), 'https://download.blender.org/release/Blender5.3/blender-5.3.0-windows-x64.msi');
    for (const bad of ['', '5.3', '../../x', '5.3.0/../x', 5]) assert.equal(page(bad), 'https://www.blender.org/download/', String(bad));
});

test('what Blender does now: which shot is open, how far a check is; an old heartbeat counts for nothing', () => {
    const root = tmp();
    const beat = (facts, at = new Date()) => { put(path.join(root, 'tmp', 'studio-status.json'), JSON.stringify({ at: at.toISOString(), ...facts })); return lib.blenderNow(root); };
    const nothing = { open: false, shot: null, look: null, step: null, busy: null, progress: null, error: null };
    assert.deepEqual(lib.blenderNow(root), nothing);
    assert.deepEqual(beat({ shot: 'a-1', busy: 'check', progress: 0.429 }), { ...nothing, open: true, shot: 'a-1', busy: 'check', progress: 42 });
    assert.deepEqual(beat({ look: 'a-1', busy: null, progress: 0.4 }), { ...nothing, open: true, look: 'a-1' });
    assert.deepEqual(beat({ shot: 5, busy: {}, progress: 'x' }), { ...nothing, open: true });
    // why no shot is open, in its words; beside an open one it is about something else
    const error = { zh: '工具文件夹的路径太长。', en: 'The path of the tool folder is too long.' };
    assert.deepEqual(beat({ step: 'choose', error }), { ...nothing, open: true, step: 'choose', error });
    assert.deepEqual([beat({ shot: 'a-1', error }).error, beat({ error: { zh: 5 } }).error, beat({ error: 'x' }).error], [null, null, null]);
    assert.deepEqual(beat({ shot: 'a-1' }, new Date(Date.now() - 60e3)), nothing);
});

test('a shot opened only to be looked at says so to Blender', async () => {
    const root = tmp();
    await lib.setup(root, source('1.0.0'));
    const programs = tmp();
    put(path.join(programs, '5.3', 'x'));
    put(path.join(programs, 'blender.exe'));
    lib.chooseBlender(root, path.join(programs, 'blender.exe'));
    put(path.join(root, 'tmp', 'studio-status.json'), JSON.stringify({ pid: 77 }));
    const wish = (more) => { lib.openBlender(root, 'a-1', { check: (pid) => pid === 77, ...more }); return JSON.parse(fs.readFileSync(path.join(root, 'app', 'settings', 'open.json'), 'utf8')); };
    assert.deepEqual([wish({ look: true }), wish({})], [{ package: 'a-1', look: true }, { package: 'a-1' }]);
    const settings = path.join(root, 'app', 'settings');
    assert.equal(fs.readFileSync(path.join(settings, 'open.json'), 'utf8'), '{"package":"a-1"}', 'as Blender reads it: the same name and text as ever');
    assert.deepEqual(fs.readdirSync(settings).filter((n) => n.endsWith('.tmp')), []);
});

test('a small file is written whole or not at all: a crash half way leaves the one before', (t) => {
    const file = path.join(tmp(), 'settings', 'stay.json');
    const text = (value) => JSON.stringify(value);
    const there = () => fs.readdirSync(path.dirname(file)).sort();
    files.writeText(file, text({ not: { tool: '1.0.1', bundleRevision: 2 } }));
    files.writeText(file, text({ language: '中文' }));
    assert.deepEqual([fs.readFileSync(file), there()], [Buffer.from('{"language":"中文"}', 'utf8'), ['stay.json']], 'UTF-8 without a mark, and nothing beside it');
    // the PC went off while the next one was written: half of it lies beside the file
    put(`${file}.tmp`, '{"language":"en');
    assert.deepEqual(files.readJson(file), { language: '中文' });
    files.writeText(file, text({ language: 'en' }));
    assert.deepEqual([files.readJson(file), there()], [{ language: 'en' }, ['stay.json']]);
    // the disk is full, or the new file cannot take the place of the old one: the old one stays as it was
    const fails = (code) => t.mock.method(fs, 'renameSync', () => { throw Object.assign(new Error(code), { code }); });
    fails('ENOSPC');
    assert.throws(() => files.writeText(file, text({ language: 'zh' })), /ENOSPC/);
    assert.deepEqual([files.readJson(file), there()], [{ language: 'en' }, ['stay.json']]);
    // held by a program that reads it for longer than the tries last: written into it, as before
    t.mock.restoreAll();
    fails('EBUSY');
    files.writeText(file, text({ language: 'zh' }));
    assert.deepEqual([files.readJson(file), there()], [{ language: 'zh' }, ['stay.json']]);
    t.mock.restoreAll();
});
