'use strict';

// Run with npm run test:ui, after renderer.cjs. The real main process (app/main) in a Studio folder of its own: Windows' dialogs are
// answered here, and studio.py by a stand-in, so neither Blender nor anything of the person's is touched.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { app, dialog, shell, BrowserWindow } = require('electron');
const lib = require('../app/studio');
const { Host } = require('../app/workspace/host');

const PORT = 19480;
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ybm '));
const root = path.join(dir, 'Ybtianke Studio');
const put = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); return file; };
app.setPath('userData', path.join(dir, 'profile'));
Object.assign(process.env, { YBSTUDIO_DOCUMENTS: dir, YBSTUDIO_PORT: String(PORT), YBSTUDIO_APP: '' });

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
