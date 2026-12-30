'use strict';

// Run with npm run test:ui, after renderer.cjs. The real main process (app/main) in a Studio folder of its own: Windows' dialogs are
// answered here, and studio.py by a stand-in, so neither Blender nor anything of the person's is touched.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const { app, clipboard, dialog, shell, BrowserWindow, Menu } = require('electron');
require('../app/workspace/discovery').find = async () => []; // nothing is asked of the network
const { WRONG } = require('../app/workspace/protocol');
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
const named = []; // names offered for an export
const said = { copied: '', web: '' };
let yes = false;
let picked = '';
let restarts = 0;
let detail = ''; // of the last of them
dialog.showMessageBox = async (_, o) => { asked.push(o.message); detail = o.detail; return { response: yes ? 0 : 1 }; };
dialog.showSaveDialog = async (_, o) => { named.push(path.basename(o.defaultPath)); return { canceled: false, filePath: picked }; };
dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [picked] });
dialog.showErrorBox = (_, message) => { throw new Error(message); };
shell.showItemInFolder = () => {};
shell.openPath = async () => '';
shell.openExternal = async (url) => { said.web = url; };
clipboard.writeText = (text) => { said.copied = text; };
app.relaunch = () => { restarts++; };
app.quit = () => {};
lib.setup = async () => {};
const updating = { stage: 'none', installs: [], checks: 0, stops: 0, fail: null };
lib.Updates = class {
    constructor(o) { updating.options = o; }

    view() { return { stage: updating.stage, version: '9.9.9', percent: 100 }; }

    async check() { updating.checks++; if (updating.fail) throw updating.fail; return this.view(); }

    stop() { updating.stops++; }

    clearOld() { updating.cleared = true; }

    async install(how) { updating.installs.push(how); return true; }
};
lib.running = () => false;
lib.findBlender = () => 'blender.exe';
lib.ask = async (_, [what, a, b, c]) => {
    if (what === 'state') return { ok: true, shots: [], versions: [], errors: [] };
    if (what === 'export') { exported.push(b); put(b, 'new'); return { ok: true, file: b }; }
    if (what === 'export-all') return { ok: true, done: ['Scene.zip'], failed: [], tasks: JSON.parse(fs.readFileSync(c, 'utf8')).map((x) => x.task) };
    if (what === 'unpack-tasks') return { ok: true, files: [put(path.join(a, 'one', 'start.blend'), 'x'), put(path.join(a, 'two', 'start.blend'), 'x')], failed: [{ title: 'bad.zip', zh: '坏', en: 'Bad' }] };
    if (what === 'make-task') {
        const name = `scene_${require('../app/main/state').state.session.host.state.tasks.length + 1}-1`; // no two tasks have the same shot
        put(path.join(b, name, 'start.blend'), 'blend');
        return { ok: true, package: name, title: 'Scene', video: false };
    }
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
    const menuItem = (menu, label) => Menu.getApplicationMenu().items[menu].submenu.items.find((i) => (typeof label === 'number' ? i === Menu.getApplicationMenu().items[menu].submenu.items.at(label) : i.label === label));
    const settings = () => JSON.parse(fs.readFileSync(path.join(root, 'app', 'settings', 'window.json'), 'utf8'));
    const { state } = require('../app/main/state');

    // no port free: said at the start and while it lasts; opened by hand, it is over
    await until('the workspace says why it is not open', async () => (await act('state')).trouble);
    const { trouble } = await act('state');
    assert.ok(trouble.zh && trouble.en);
    // a name of spaces only is said in the dialog, where the name is typed
    assert.equal((await act('create', 'Room', '  ')).en, 'Write your name.');
    assert.equal((await act('join', { address: '127.0.0.1', code: 'x', me: ' ' })).en, 'Write your name.');
    assert.equal((await act('create', 'Room', 'Boss')).ok, false);
    assert.deepEqual((await act('state')).trouble, trouble, 'still so: still said');
    await Promise.all(blockers.map((s) => new Promise((resolve) => { s.close(resolve); })));
    assert.equal((await act('create', '   ', 'Boss')).en, 'Write a name for the workspace.');
    assert.deepEqual(await act('create', 'Room', 'Boss'), {});
    assert.equal((await act('state')).trouble, null, 'open now: the old message is gone');

    // Settings: each is kept, and counts at once; the text size also from the menu and the keys
    const page0 = page();
    assert.deepEqual([(await act('settings')).zoom, page0.getZoomFactor(), state.win.getMinimumSize()[0]], [1, 1, 900]);
    assert.deepEqual(await act('setSetting', 'zoom', 1.25), {});
    assert.deepEqual([settings().zoom, page0.getZoomFactor() > 1.24, state.win.getMinimumSize()[0] > 900], [1.25, true, true]);
    menuItem(2, 'Larger text').click();
    menuItem(2, 'Larger text').click();
    assert.equal(settings().zoom, 1.5, 'and no further');
    menuItem(2, 'Normal size').click();
    assert.deepEqual([settings().zoom, page0.getZoomFactor(), state.win.getMinimumSize()[0]], [1, 1, 900]);
    assert.deepEqual([(await act('setSetting', 'zoom', 7)).ok, (await act('setSetting', 'other', 1)).ok, settings().zoom], [false, false, 1]);
    // dark or light: kept, and the page follows at once; what Blender kept counts from the next look at the shots
    const { nativeTheme } = require('electron');
    const isLight = () => page0.executeJavaScript("matchMedia('(prefers-color-scheme: light)').matches + ' ' + getComputedStyle(document.body).backgroundColor");
    const shows = async (what) => { for (let i = 0; i < 40 && await isLight() !== what; i++) await new Promise((r) => { setTimeout(r, 50); }); assert.equal(await isLight(), what); };
    assert.equal((await act('settings')).theme, 'dark');
    await shows('false rgb(18, 18, 18)');
    await act('setSetting', 'theme', 'light');
    assert.equal(settings().theme, 'light');
    await shows('true rgb(243, 243, 243)');
    assert.equal((await act('setSetting', 'theme', 'pink')).ok, false);
    await page0.executeJavaScript("document.getElementById('theme').click()");
    await shows('false rgb(18, 18, 18)');
    fs.writeFileSync(path.join(root, 'app', 'settings', 'window.json'), JSON.stringify({ ...settings(), theme: 'system' }));
    await act('state');
    assert.equal(nativeTheme.themeSource, 'system');
    await act('setSetting', 'theme', 'dark');
    await act('setSetting', 'checkSent', false);
    assert.deepEqual([settings().checkSent, (await act('settings')).checkSent], [false, false]);

    // Blender's makers have the right installer; the address is made here, not by the page
    put(path.join(root, 'app', 'version.json'), JSON.stringify({ tool: '1.0.1', bundleRevision: 2, blender: '5.3.0' }));
    await act('getBlender', 'https://example.com');
    assert.equal(said.web, 'https://download.blender.org/release/Blender5.3/blender-5.3.0-windows-x64.msi');
    // what somebody needs to join, to be pasted into a chat
    for (const lang of ['zh', 'en']) {
        await act('setLang', lang);
        await act('copyInvitation');
        const { code, address } = await act('workspace');
        assert.ok(said.copied.includes(`“Room”`) && said.copied.includes(code) && said.copied.includes(address[0]), said.copied);
    }

    // questions name a shot as the list does, never by its folder; a backup also by its time
    const nameless = 'walk_0c78fc97-1';
    const kept1 = `${'e45ab4'.padEnd(32, '0')}/${nameless}`;
    for (const at of [nameless, `.previous/${kept1}`, `.incoming/0123456789abcdef/${nameless}`]) put(path.join(root, 'jobs', at, 'job.json'), JSON.stringify({ title: 'walk' }));
    await act('archiveShot', nameless);
    await act('deleteKept', kept1);
    assert.match(detail, new RegExp(`^\\d.*${new Date().getFullYear()}.*\\nThis deletes the backup`));
    await act('useVersion', `0123456789abcdef/${nameless}`);
    picked = path.join(dir, 'new.mp4');
    await act('replaceVideo', nameless);
    assert.deepEqual(question(), ['Remove “walk” from the list?', 'Permanently delete this backup of “walk”?', 'Use the other version of “walk”?', 'Use “new.mp4” as the original of “walk”?']);
    fs.rmSync(path.join(root, 'jobs'), { recursive: true, force: true });

    // without Blender nothing can be opened or added: said before a file is chosen
    const { showOpenDialog } = dialog;
    const { findBlender } = lib;
    let chosen = 0;
    dialog.showOpenDialog = async () => { chosen++; return { canceled: true, filePaths: [] }; };
    lib.findBlender = () => '';
    for (const how of [['openFile'], ['addFolder'], ['addTasks'], ['addTaskFolders'], ['replaceVideo', nameless]]) assert.match((await act(...how)).en, /Blender was not found/, how[0]);
    assert.equal(chosen, 0);
    lib.findBlender = findBlender;
    dialog.showOpenDialog = showOpenDialog;

    // a broken video of the file's own name is told of in the question about the video
    await require('../app/main/dialogs').askVideo('C:\\x\\walk.blend', { bad: 'C:\\x\\walk.mp4' });
    assert.match(detail, /^“walk\.mp4” beside it cannot be opened as a video/);
    question();

    // what is not saved in Blender yet is not exported behind the person's back
    const beat = (more) => put(path.join(root, 'tmp', 'studio-status.json'), JSON.stringify({ at: new Date().toISOString(), shot: 'scene_1-1', ...more }));
    beat({ unsaved: true });
    const early = await act('export', 'scene_1-1', 'Scene', '.blend');
    assert.deepEqual([early.ok, /Save it there first/.test(early.en), /保存/.test(early.zh), named, exported], [false, true, true, [], []]);
    beat({ unsaved: false });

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
    await act('export', 'scene_1-1', 'Scene', '.blend', true);
    assert.deepEqual([question(), exported.splice(0)], [[], [there, `${picked}.blend`]], 'nothing to ask');
    assert.deepEqual([named[0], named.at(-1)], ['Scene-edited.blend', 'Scene-fixed.blend'], 'only what passed the check is called fixed');

    // dropped on the window: files Studio opens, and folders; nothing else, and nothing the page makes up
    const opened = [];
    const { ask } = lib;
    yes = false; // to be opened here, not added as tasks
    lib.ask = async (at, args, ...more) => { if (['open-file', 'add'].includes(args[0])) { opened.push(args.slice(0, 2)); return { ok: true, added: [], versions: [], there: [], skipped: [] }; } return ask(at, args, ...more); };
    const text = put(path.join(dir, 'out', 'notes.txt'), 'x');
    assert.equal((await act('openDropped', [text, 'relative.blend', 5])).ok, false);
    assert.equal((await act('openDropped', [there, path.dirname(there)])).ok, true);
    assert.deepEqual(opened, [['add', path.dirname(there)], ['open-file', there]]);
    assert.deepEqual(question(), ['What should happen with these 2 files?']);
    assert.deepEqual(await act('filesWait'), { any: false, busy: false });
    lib.ask = ask;
    // the same file under another name: the question says which work it would go on with
    const { askSame } = require('../app/main/dialogs');
    await askSame('C:\\x\\Final from Anna.blend', { title: 'Alley', time: 1766700000 });
    assert.deepEqual(question(), ['“Final from Anna.blend” is the same file as your shot “Alley”.']);

    // ZIPs and folders as tasks, from the dialogs or dropped: each shot in them is one
    const zip = put(path.join(dir, 'in', 'shots.zip'), 'x');
    const clear = () => { for (const t of [...state.session.host.state.tasks]) state.session.host.removeTask(t.id); };
    picked = zip;
    const old = await act('addTasks');
    assert.deepEqual([old.ok, /earlier version/.test(old.en)], [false, true], 'the version gone back to cannot do it yet');
    put(path.join(root, 'app', 'studio.py'), "'unpack-tasks' '--only-new'");
    const got = await act('addTasks');
    assert.deepEqual([got.added, got.failed.map((f) => f.title), fs.readdirSync(path.join(root, 'tmp')).filter((n) => n.startsWith('task-in'))], [2, ['bad.zip'], []]);
    picked = path.dirname(zip);
    assert.equal((await act('addTaskFolders')).added, 2);
    clear();
    yes = true;
    const dropped = await act('openDropped', [zip, there]);
    assert.deepEqual([dropped.tasks.added, question(), opened.length], [3, ['What should happen with these 2 files?'], 2]);
    clear();
    yes = false;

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

    // accepted work is exported once, unless all of it is wanted again
    picked = path.join(dir, 'Scene.blend');
    await act('addTasks');
    const { host } = state.session;
    const [mine] = host.state.tasks;
    host.claim(mine.id, 'owner');
    await host.submit(mine.id, 'owner', fs.createReadStream(zip), { name: 'scene_1-1.zip', size: 1, sha256: require('node:crypto').createHash('sha256').update('x').digest('hex'), checked: true, score: 90 });
    host.accept(mine.id);
    picked = path.join(dir, 'out');
    assert.equal((await act('exportAll', 'zip', true)).ok, true);
    assert.ok((await tasks())[0].exported);
    const none = await act('exportAll', 'zip', true);
    assert.deepEqual([none.ok, (await act('exportAll', 'zip')).ok], [false, true]);

    // work that was sent back and not touched since is only sent again when the person says so
    const { submit } = state.session;
    const tries = [];
    state.session.submit = async (_, how) => { tries.push(Boolean(how.again)); if (!how.again) throw WRONG.unchanged(); return {}; };
    yes = false;
    assert.deepEqual([await act('submit', mine.id), question(), tries.splice(0)], [{ cancelled: true }, ['Submit it again without changes?'], [false]]);
    yes = true;
    assert.deepEqual([await act('submit', mine.id), question().length, tries], [{ ok: true }, 1, [false, true]]);
    state.session.submit = submit;

    // a backup of the workspace, and going on with it; the one that was here is put aside
    picked = path.join(dir, 'backups');
    fs.mkdirSync(picked);
    const kept = await act('backUp');
    assert.deepEqual([kept.ok, kept.missing, fs.readdirSync(picked)], [true, [], [kept.folder]]);
    assert.equal((await act('openBackup')).ok, false, 'not while a workspace is open');
    await act('leave');
    assert.deepEqual([question(), (await act('workspace')).role], [['Close the workspace?'], null]);
    picked = path.join(picked, kept.folder);
    assert.equal((await act('openBackup')).ok, true);
    assert.deepEqual([question(), (await act('workspace')).role, (await tasks()).map((t) => t.status)], [['Open this workspace on this PC?'], 'owner', ['accepted']]);
    assert.equal(fs.readdirSync(root).filter((n) => n.startsWith('workspace-before')).length, 1);

    // back to the version before, from the menu, while the tool here may not even start; then forth again
    const version = (tool, more) => JSON.stringify({ tool, bundleRevision: 2, blender: '5.3.0', sha256: { 'studio.py': '', 'addon/a.py': '' }, ...more });
    const tool = (at, name) => { put(path.join(at, 'studio.py'), 'broken'); put(path.join(at, 'addon', 'a.py'), name); put(path.join(at, 'version.json'), version(name)); };
    tool(path.join(root, 'app'), '1.0.1');
    assert.equal(menuItem(3, 'Go back to 1.0.0…'), undefined);
    assert.equal((await act('goBack')).ok, false);
    tool(path.join(root, 'app', 'previous'), '1.0.0');
    await act('setLang', 'en');
    assert.ok(menuItem(3, 'Go back to 1.0.0…'));
    yes = false;
    assert.deepEqual([await act('goBack'), question()], [{ cancelled: true }, ['Use version 1.0.0 of Studio’s tool?']]);
    yes = true;
    assert.deepEqual([await act('goBack'), question().length, fs.readFileSync(path.join(root, 'app', 'addon', 'a.py'), 'utf8')], [{ ok: true, version: '1.0.0' }, 1, '1.0.0']);
    assert.ok(menuItem(3, 'Use 1.0.1 again…'));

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

    // while the folder is copied nothing is done in the old one, which is left behind; the page can still be drawn, and the copy stopped
    picked = path.join(dir, 'moved');
    fs.mkdirSync(picked);
    const { copyFolder, openBlender } = lib;
    const refusals = [];
    let started = 0;
    lib.openBlender = () => { started++; return 'started'; };
    lib.copyFolder = async () => {
        for (const how of [['open', 'practice'], ['accept', mine.id], ['giveBack', mine.id, 'x'], ['setTask', mine.id, { title: 'Late' }], ['leave'], ['setSetting', 'zoom', 1.25], ['restartUpdate']]) refusals.push([how[0], await act(...how)]);
        assert.equal((await act('workspace')).tasks[0].title, 'Scene');
        assert.equal((await act('state')).root, root);
        assert.deepEqual(await act('filesWait'), { any: false, busy: true });
        assert.deepEqual(await act('cancel'), {});
        throw require('../app/common/errors').cancelled();
    };
    assert.equal((await act('moveFolder')).cancelled, true);
    for (const [name, answer] of refusals) assert.ok(answer.ok === false && answer.zh && /being moved/.test(answer.en), `${name}: ${JSON.stringify(answer)}`);
    assert.deepEqual([refusals.length, started, question().length], [7, 0, 1]);
    lib.openBlender = openBlender;
    assert.deepEqual(await act('setTask', mine.id, { title: 'Scene' }), {}, 'over: everything works again');
    // Blender was opened from elsewhere meanwhile: its work would stay behind, so the copy goes and the old folder is used on
    lib.copyFolder = copyFolder;
    let looks = 0;
    lib.running = () => looks++ > 0;
    const late = await act('moveFolder');
    lib.running = () => false;
    assert.deepEqual([late.ok, /Blender/.test(late.en), restarts, fs.readdirSync(picked), fs.existsSync(path.join(dir, 'profile', 'folder.json'))], [false, true, 0, [], false]);
    assert.equal((await act('workspace')).role, 'owner');
    question();

    // an update that waits for a Blender from before this window goes in when that one is closed, without a click on the window
    fs.rmSync(path.join(root, 'tmp', 'studio-status.json'), { force: true });
    state.trouble = { zh: '等', en: 'Waits', code: 'blender-open' };
    lib.running = () => true;
    await new Promise((resolve) => { setTimeout(resolve, 6000); });
    assert.ok(state.trouble);
    lib.running = () => false;
    await until('the update goes on by itself', () => !state.trouble);

    // a new version: asked for by hand; the switch in Settings is kept; "Restart and update" closes, installs and comes back
    assert.equal((await act('checkUpdate')).stage, 'none');
    assert.equal(updating.cleared, true, 'installers that did their work go, whatever Settings say');
    assert.equal(updating.options.have.bundleRevision, require('../package.json').bundleRevision);
    const { due } = require('../app/main/update');
    const hours = (n) => due(Date.now() + n * 3600e3);
    assert.deepEqual([hours(0), hours(3.9), hours(4.01), hours(-1)], [false, false, true, true], 'the server is asked every four hours, and when the clock was put back');
    assert.ok(Date.now() - (await act('state')).update.looked < 60e3);
    updating.fail = new Error('net::ERR_INTERNET_DISCONNECTED');
    const offline = await act('checkUpdate');
    assert.deepEqual([offline.ok, /could not be reached/.test(offline.en), Boolean(offline.zh)], [false, true, true]);
    assert.deepEqual([hours(0.4), hours(0.51)], [false, true], 'not reached: again after half an hour');
    updating.fail = null;
    assert.equal((await act('settings')).autoUpdate, true, 'on until it is switched off');
    await act('setSetting', 'autoUpdate', false);
    assert.deepEqual([settings().autoUpdate, (await act('settings')).autoUpdate, updating.stops], [false, false, 1]);
    assert.deepEqual(await act('restartUpdate'), { cancelled: true }, 'nothing is ready');
    updating.stage = 'ready';
    assert.equal((await act('state')).update.version, '9.9.9');
    // File > Exit is the X: the window closes, and what waits is installed. Electron's own way out would pass that over
    const exit = menuItem(0, -1);
    let closes = 0;
    state.win.close = () => { closes++; };
    exit.click();
    assert.deepEqual([exit.label, exit.role || '', closes], ['Exit', '', 1]);
    delete state.win.close;
    // Blender stays open without this window, and that is said first
    beat({ unsaved: true });
    yes = false;
    question();
    assert.deepEqual([await act('restartUpdate'), question(), updating.installs], [{ cancelled: true }, ['Blender is still open.'], []]);
    yes = true;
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
