'use strict';

// Run with npm run test:ui, after renderer.cjs. The real main process (app/main) in a Studio folder of its own: Windows' dialogs are
// answered here, and studio.py by a stand-in, so neither Blender nor anything of the person's is touched.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { app, dialog, shell, BrowserWindow, Menu } = require('electron');
const lib = require('../app/studio');
const { Host } = require('../app/workspace/host');

const PORT = 19480;
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ybm '));
const root = path.join(dir, 'Ybtianke Studio');
const put = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); return file; };
app.setPath('userData', path.join(dir, 'profile'));
Object.assign(process.env, { YBSTUDIO_DOCUMENTS: dir, YBSTUDIO_PORT: String(PORT), YBSTUDIO_APP: '', YBSTUDIO_FEED: 'http://127.0.0.1:9/none.json' });

// ---------- Stand-ins ----------

const asked = []; // questions put to the person
const exported = [];
let yes = false;
let picked = '';
let restarts = 0;
dialog.showMessageBox = async (_, o) => { asked.push(o.message); return { response: yes ? 0 : 1 }; };
dialog.showSaveDialog = async () => ({ canceled: false, filePath: picked });
dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [picked] });
dialog.showErrorBox = (_, message) => { throw new Error(message); };
shell.showItemInFolder = () => {};
app.relaunch = () => { restarts++; };
app.quit = () => {};
lib.setup = async () => {};
const updating = { stage: 'none', installs: [], checks: 0, stops: 0, fail: null };
lib.Updates = class {
    constructor(o) { updating.options = o; }

    view() { return { stage: updating.stage, version: '9.9.9', percent: 100 }; }

    async check() { updating.checks++; if (updating.fail) throw updating.fail; return this.view(); }

    stop() { updating.stops++; }

    async install(how) { updating.installs.push(how); return true; }
};
lib.running = () => false;
lib.findBlender = () => 'blender.exe';
lib.ask = async (_, [what, a, b]) => {
    if (what === 'state') return { ok: true, shots: [], versions: [], errors: [] };
    if (what === 'export') { exported.push(b); put(b, 'new'); return { ok: true, file: b }; }
    if (what === 'make-task') { put(path.join(b, 'scene_1-1', 'start.blend'), 'blend'); return { ok: true, package: 'scene_1-1', title: 'Scene', video: false }; }
    return { ok: true };
};
app.on('browser-window-created', (_, win) => win.hide());

// ---------- The checks ----------

const block = (port) => new Promise((resolve, reject) => { const s = net.createServer(); s.once('error', reject); s.listen(port, '0.0.0.0', () => resolve(s)); });

async function run() {
    const page = () => BrowserWindow.getAllWindows()[0].webContents;
    const act = (name, ...args) => page().executeJavaScript(`window.studio.do(...${JSON.stringify([name, ...args])})`);
    const until = async (what, good) => {
        for (let i = 0; i < 200; i++) {
            try { if (await good()) return; } catch (_) { /* the page still loads */ }
            await new Promise((resolve) => setTimeout(resolve, 50));
        }
        assert.fail(what);
    };
    const question = () => asked.splice(0);

    // no port free: said at the start and while it lasts; opened by hand, it is over
    await until('the workspace says why it is not open', async () => (await act('state')).trouble);
    const { trouble } = await act('state');
    assert.ok(trouble.zh && trouble.en);
    assert.equal((await act('create', 'Room', 'Boss')).ok, false);
    assert.deepEqual((await act('state')).trouble, trouble, 'still so: still said');
    await Promise.all(blockers.map((s) => new Promise((resolve) => { s.close(resolve); })));
    assert.deepEqual(await act('create', 'Room', 'Boss'), {});
    assert.equal((await act('state')).trouble, null, 'open now: the old message is gone');

    // an export over a file Windows did not ask about, for its ending was added here
    const there = put(path.join(dir, 'out', 'mine.v2.blend'), 'old');
    picked = there.slice(0, -'.blend'.length);
    assert.deepEqual(await act('export', 'scene_1-1', 'Scene', '.blend'), { cancelled: true });
    assert.deepEqual([question(), exported, fs.readFileSync(there, 'utf8')], [['Replace “mine.v2.blend”?'], [], 'old']);
    yes = true;
    assert.equal((await act('export', 'scene_1-1', 'Scene', '.blend')).ok, true);
    assert.deepEqual([question().length, exported.splice(0), fs.readFileSync(there, 'utf8')], [1, [there], 'new']);
    picked = there; // Windows itself asked about this one
    await act('export', 'scene_1-1', 'Scene', '.blend');
    picked = path.join(dir, 'out', 'free');
    await act('export', 'scene_1-1', 'Scene', '.blend');
    assert.deepEqual([question(), exported.splice(0)], [[], [there, `${picked}.blend`]], 'nothing to ask');

    // dropped on the window: files Studio opens, and folders; nothing else, and nothing the page makes up
    const opened = [];
    const { ask } = lib;
    lib.ask = async (at, args, ...more) => { if (['open-file', 'add'].includes(args[0])) { opened.push(args.slice(0, 2)); return { ok: true, added: [], versions: [], there: [], skipped: [] }; } return ask(at, args, ...more); };
    const text = put(path.join(dir, 'out', 'notes.txt'), 'x');
    assert.equal((await act('openDropped', [text, 'relative.blend', 5])).ok, false);
    assert.equal((await act('openDropped', [there, path.dirname(there)])).ok, true);
    assert.deepEqual(opened, [['add', path.dirname(there)], ['open-file', there]]);
    lib.ask = ask;

    // a task nobody has yet is not removed without a question
    picked = path.join(dir, 'Scene.blend');
    assert.equal((await act('addTasks')).added, 1);
    const tasks = async () => (await act('workspace')).tasks;
    const [{ id, status }] = await tasks();
    assert.equal(status, 'available');
    const files = path.join(root, 'workspace', 'tasks', id, 'scene_1-1', 'start.blend');
    yes = false;
    for (const [lang, words] of [['en', 'Remove the task “Scene”?'], ['zh', '删除任务“Scene”？']]) {
        await act('setLang', lang);
        assert.deepEqual(await act('removeTask', id), { cancelled: true });
        assert.deepEqual([question(), (await tasks()).length, fs.existsSync(files)], [[words], 1, true]);
    }
    yes = true;
    await act('removeTask', id);
    assert.deepEqual([question().length, await tasks(), fs.existsSync(files)], [1, [], false]);
    await act('setLang', 'en');

    // the Studio folder is not moved to where Studio could not start: said before anything is asked, stopped or copied
    const before = fs.readdirSync(root, { recursive: true }).filter((f) => !f.startsWith('tmp'));
    picked = path.join(dir, 'a long name '.repeat(8).trim());
    fs.mkdirSync(picked);
    const r = await act('moveFolder');
    assert.deepEqual([r.ok, question(), restarts, fs.readdirSync(picked)], [false, [], 0, []]);
    assert.match(r.en, /too long/);
    assert.match(r.zh, /太长/);
    assert.deepEqual(fs.readdirSync(root, { recursive: true }).filter((f) => !f.startsWith('tmp')), before);
    assert.equal(fs.existsSync(path.join(dir, 'profile', 'folder.json')), false);
    assert.equal((await act('workspace')).role, 'owner', 'the workspace stays open');

    // a new version: asked for by hand; the switch in Help is kept; "Restart and update" closes, installs and comes back
    assert.equal((await act('checkUpdate')).stage, 'none');
    assert.equal(updating.options.have.bundleRevision, require('../package.json').bundleRevision);
    updating.fail = new Error('net::ERR_INTERNET_DISCONNECTED');
    const offline = await act('checkUpdate');
    assert.deepEqual([offline.ok, /could not be reached/.test(offline.en), Boolean(offline.zh)], [false, true, true]);
    updating.fail = null;
    const auto = () => Menu.getApplicationMenu().items[2].submenu.items.find((i) => i.label === 'Update automatically');
    assert.equal(auto().checked, true, 'on until it is switched off');
    auto().click();
    assert.equal(JSON.parse(fs.readFileSync(path.join(root, 'app', 'settings', 'window.json'), 'utf8')).autoUpdate, false);
    await act('setLang', 'en');
    assert.deepEqual([auto().checked, updating.stops], [false, 1]);
    assert.deepEqual(await act('restartUpdate'), { cancelled: true }, 'nothing is ready');
    updating.stage = 'ready';
    assert.equal((await act('state')).update.version, '9.9.9');
    act('restartUpdate').catch(() => {}); // the page goes with the window
    await until('the installer was started', () => updating.installs.length);
    assert.deepEqual(updating.installs, [{ again: true, by: true }]);
    console.log('Studio main process checks passed.');
}

let blockers = [];
function end(code) {
    try { fs.rmSync(dir, { recursive: true, force: true }); } catch (_) { /* the profile is still in use */ }
    app.exit(code);
}
setTimeout(() => { console.error('Too slow.'); end(1); }, 90e3).unref();
(async () => {
    new Host(path.join(root, 'workspace'), { port: PORT }).create('Room', 'Boss');
    blockers = await Promise.all([...Array(10).keys()].map((i) => block(PORT + i)));
    require('../app/main');
    await app.whenReady();
    await run();
})().then(() => end(0), (error) => { console.error(error); end(1); });
