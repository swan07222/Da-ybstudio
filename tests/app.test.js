'use strict';

// The window's own logic (app/lib.js) on temporary folders: setting up from the installer's copy, finding Blender, and the
// shot list and adding shots through Studio's Python (with the Blender of this PC, when there is one and the tool is built).

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const lib = require('../app/lib');
const { version } = require('../package.json');

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'ybs '));
const put = (file, text = '') => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); };
const source = (tool, revision = 1) => {
    const dir = tmp();
    put(path.join(dir, 'version.json'), JSON.stringify({ tool, bundleRevision: revision, blender: '5.3.0' }));
    put(path.join(dir, 'studio.py'), `# ${tool}.${revision}`);
    return dir;
};

test('setting up: a newer tool goes in, settings and the version before are kept, an older one never does', () => {
    const root = tmp();
    const read = () => fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8');
    assert.equal(lib.setup(root, source('1.0.0')), true);
    put(path.join(root, 'app', 'settings', 'blender.txt'), 'kept');
    assert.equal(lib.setup(root, source('1.0.0', 2)), true);
    assert.equal(read(), '# 1.0.0.2');
    assert.equal(fs.readFileSync(path.join(root, 'app', 'previous', 'studio.py'), 'utf8'), '# 1.0.0.1');
    assert.equal(fs.readFileSync(path.join(root, 'app', 'settings', 'blender.txt'), 'utf8'), 'kept');
    assert.equal(lib.setup(root, source('0.9.0', 9)), false);
    assert.equal(read(), '# 1.0.0.2');
});

test('Blender: only one of the series the tool is made for counts', () => {
    const root = tmp();
    lib.setup(root, source('1.0.0'));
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

test('with the built tool and this PC\'s Blender: add a shot folder, then list it', { skip: !(fs.existsSync(built) && blenderHere) && 'needs npm run dist and Blender 5.3', timeout: 120e3 }, async () => {
    const root = tmp();
    lib.setup(root, built);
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
