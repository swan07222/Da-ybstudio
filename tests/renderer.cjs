'use strict';

// Run with npm run test:ui. Exercise the actual sandboxed renderer without accessing local jobs or the network.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { app, BrowserWindow, ipcMain, nativeTheme } = require('electron');

const dir = path.join(__dirname, '..', 'app', 'window');
const state = { lang: 'en', shots: [], blender: true, versions: [], errors: [], now: {} };
const workspace = { role: null, tasks: [], members: [], me: '' };
const calls = [];
const asked = []; // with what each was called
const answers = {}; // to what is asked for next, by its name: used once. Also a promise of one
let maya = { ok: false, zh: '不行', en: 'Did not work' };
ipcMain.handle('do', (_, name, ...args) => {
    calls.push(name);
    asked.push([name, ...args]);
    if (answers[name] && answers[name].length) return answers[name].shift();
    switch (name) {
        case 'filesWait': return { any: false, busy: false };
        case 'settings': return { zoom: 1.25, zooms: [1, 1.1, 1.25, 1.5], theme: 'dark', autoUpdate: true, checkSent: false, root: 'C:\\Documents\\Ybtianke Studio' };
        case 'setSetting': case 'setLang': case 'setName': case 'getBlender': case 'copyInvitation': return {};
        case 'state': return state;
        case 'workspace': return workspace;
        case 'find': return [];
        case 'maya': return maya;
        case 'sizes': return { shots: { one: 3200 }, kept: [{ key: 'a/one', package: 'one', bytes: 3000, time: Date.now() }, { key: 'b/one', package: 'one', bytes: 2000, time: Date.now(), waiting: true }], zips: 5e6, leftovers: 0 };
        default: return { cancelled: true };
    }
});

async function run() {
    const win = new BrowserWindow({
        show: false, width: 900, height: 498, useContentSize: true,
        webPreferences: { preload: path.join(dir, 'preload.js'), sandbox: true, backgroundThrottling: false }
    });
    win.setMenu(null);
    const page = win.webContents;
    const js = (code) => page.executeJavaScript(code).catch((e) => { throw new Error(`${e.message}\n${code}`); });
    page.on('console-message', (e) => { if (e.level === 'error') console.error(e.message); });
    const until = async (expression, seconds = 3) => {
        for (let i = 0; i < seconds * 33; i++) {
            if (await js(expression)) return;
            await new Promise((resolve) => setTimeout(resolve, 30));
        }
        assert.fail(expression);
    };
    const checkLayout = async () => {
        const issues = await js(`[...document.querySelectorAll('body,header,main,aside,nav,.row,button,dialog,h1,h2')]
            .filter(el => el.clientWidth && (el.scrollWidth > el.clientWidth + 1 ||
                (el.matches('button,h1,h2') && !el.textContent.trim() && !el.ariaLabel)))
            .map(el => el.outerHTML.slice(0, 130))`);
        assert.deepEqual(issues, []);
    };
    const dialog = async (action, id) => {
        await js(`void (${action})`);
        await until(`document.getElementById('${id}').open`);
        await checkLayout();
        await js("document.querySelector('dialog[open] .cancel').click()");
    };
    const texts = (selector) => js(`[...document.querySelectorAll(${JSON.stringify(selector)})].map((el) => el.innerText)`);
    const click = (selector) => js(`document.querySelector(${JSON.stringify(selector)}).click()`);
    const last = (name) => asked.filter(([n]) => n === name).at(-1);
    /** The answer kept for that was fetched, and what follows from it is on the page */
    const answered = async (name) => {
        for (let i = 0; i < 100 && answers[name].length; i++) await new Promise((resolve) => setTimeout(resolve, 30));
        assert.equal(answers[name].length, 0, name);
        await until('!acting && !reading');
    };
    // Optional guide pictures use synthetic shots, members and invitation details only.
    const capture = async (name) => {
        await js('refresh()');
        // A hidden BrowserWindow may suspend animation frames. Let fonts and transitions settle.
        await js('document.fonts.ready.then(() => true)');
        await new Promise((resolve) => setTimeout(resolve, 450));
        await checkLayout();
        const picture = await page.capturePage();
        fs.writeFileSync(path.join(process.env.PICTURES || path.join(__dirname, '../guide/pics'), state.lang + '-' + name + '.jpg'), picture.toJPEG(91));
    };
    // the workspace is often there before the shots are read: the fixed words of the page come all the same
    for (const lang of ['zh', 'en']) {
        state.lang = lang;
        let read;
        answers.state = [new Promise((resolve) => { read = () => resolve({ ...state }); })];
        await win.loadFile(path.join(dir, 'index.html'));
        page.send('workspace');
        await until("typeof drawn === 'string' && drawn");
        read();
        await until("document.getElementById('start').offsetWidth && !acting && !reading");
        assert.deepEqual(await js("[...document.querySelectorAll('[data-t]')].filter((el) => !el.textContent.trim()).map((el) => el.dataset.t)"), [], 'no empty label');
        assert.deepEqual(await texts('#library button'), lang === 'zh' ? ['添加镜头文件夹…', '完成的 ZIP 文件夹', '磁盘空间'] : ['Add shot folder…', 'Finished ZIP folder', 'Disk space']);
    }
    for (const lang of ['en', 'zh']) {
        state.lang = lang;
        state.shots = [];
        Object.assign(workspace, { role: null, tasks: [], members: [], me: '' });
        await js('refresh()');
        await checkLayout();
        assert.equal(await js("document.querySelectorAll('.learn button > svg').length"), 4);
        await dialog("$('create').click()", 'create-box');
        await dialog("$('join').click()", 'join-box');
        await js("$('start').click()");
        await until('!acting && !reading');
        assert.ok(calls.includes('openFile'));

        const en = lang === 'en';
        state.shots = [{ package: 'one', title: 'A'.repeat(100), status: 'problems', video: true, first: ['脚没有踩到地面', 'Feet do not touch the floor'], more: 2, score: 61 }];
        await js('refresh()');
        await checkLayout();
        // what the last check found, and what to do with the shot: Open first; Export only in the menu, for it did not pass
        assert.deepEqual((await texts('#list .what'))[0].split('\n'), en ? ['Needs fixes · score 61', 'First: Feet do not touch the floor (2 more)'] : ['需要修正 · 61 分', '先改：脚没有踩到地面（另有 2 处）']);
        const rowButtons = () => js("[...document.querySelectorAll('#list .row')].map((r) => [...r.querySelectorAll('.buttons button')].map((b) => b.dataset.key.split(':')[1] + (b.classList.contains('main') ? '!' : '')))");
        const menuOf = async (key) => {
            await click(`[data-key="${key}:more"]`);
            const items = await js("[...document.querySelectorAll('#menu button')].map((b) => [b.innerText.split('\\n').length, b.disabled])");
            await js("$('menu').hidePopover()");
            return items;
        };
        assert.deepEqual([await rowButtons(), await menuOf('one')], [[['open!', 'more']], [[2, false], [1, false], [1, false]]]);
        assert.deepEqual([await js("$('open').classList.contains('main')"), await js("document.querySelector('[data-key=\"export-all\"]').disabled")], [false, true]);
        const now = state.shots[0];
        state.shots = [{ ...now, status: 'new', first: undefined }, { ...now, package: 'two', title: 'Two', status: 'ready', exported: false }, { ...now, package: 'three', title: 'Three', status: 'ready', exported: true, video: false }];
        await js('refresh()');
        assert.deepEqual([await rowButtons(), (await menuOf('one'))[0]], [[['open!', 'more'], ['open', 'export', 'more'], ['open', 'export', 'more']], [2, true]], 'an untouched shot cannot be exported, and it says why');
        assert.match((await texts('[data-key="export-all"]'))[0], /2/);
        state.shots.shift();
        await js('refresh()');
        assert.deepEqual(await rowButtons(), [['open', 'export!', 'more'], ['open', 'export', 'more']]);
        // what waits is on the left; a click goes to its row, also when a search hides it
        assert.deepEqual(await texts('#waiting small'), [en ? 'Finished, not exported yet' : '已完成，还没有导出']);
        await js("$('find').value='three'; $('find').dispatchEvent(new Event('input'))");
        assert.equal((await texts('#list .row')).length, 1);
        await click('#waiting button');
        assert.deepEqual([await js("$('find').value"), await js("document.querySelector('.row.shown').dataset.row")], ['', 'two']);
        // a double click opens; on a button it is that button's
        await js("document.querySelector('[data-row=two] .name').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))");
        assert.deepEqual(last('open'), ['open', 'two', false]);
        const opens = calls.filter((c) => c === 'open').length;
        await js("document.querySelector('[data-row=two] .buttons button').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))");
        assert.equal(calls.filter((c) => c === 'open').length, opens);
        state.shots = [now];
        await js('refresh()');
        assert.equal(await js("$('waiting-part').hidden"), true, 'nothing waits: no heading without a list');
        await js("dispatchEvent(new KeyboardEvent('keydown', {key: 'f', ctrlKey: true}))");
        assert.equal(await js('document.activeElement.id'), 'find');
        await js("$('find').value='missing'; $('find').dispatchEvent(new Event('input'))");
        await js("document.querySelector('.hint button').click()");
        assert.equal(await js("$('find').value"), '');
        await js("document.querySelector('.row [aria-haspopup]').click()");
        assert.equal(await js("$('menu').matches(':popover-open')"), true);
        await js("document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))");
        assert.equal(await js("document.activeElement.getAttribute('aria-expanded')"), 'false');
        await dialog("document.querySelector('[data-action=space]').click()", 'space-box');
        await js("document.querySelector('[data-action=space]').click()");
        await until("document.querySelectorAll('#space-list section').length === 5");
        // a version that waits is chosen, never "restored"; the ZIPs have a row of their own
        assert.deepEqual(await js("[...document.querySelectorAll('#space-list section')].map((s) => [...s.querySelectorAll('button')].map((b) => b.textContent))"),
            await js("[[t.useVersion, t.erase], [t.restore, t.erase], [], [t.erase], [t.removeShot]]"));
        await js("document.querySelector('#space-box .cancel').click()");
        await dialog('exportOne(files.shots[0])', 'kind-box');
        await dialog('settings()', 'settings-box');

        Object.assign(workspace, {
            role: 'owner', name: 'Demo', me: 'Alex', online: true, code: '123456', address: ['192.168.1.2'],
            members: [{ name: 'B'.repeat(40), here: true, id: 'member' }],
            tasks: [{ ...state.shots[0], id: 'task', status: 'submitted', by: 'Sam', sent: { checked: true, score: 95 } }]
        });
        await js('refresh()');
        await checkLayout();
        await dialog("document.querySelector('[data-key=\"task:return\"]').click()", 'notes-box');
        await dialog("editTask(room.tasks[0])", 'task-box');
        assert.equal(await js("$('me-part').hidden"), false, 'the name is asked for where others see it');
        assert.match((await texts('#waiting small'))[0], en ? /look at it/ : /请查看/);
        // what another PC says of its work is said to be that; what this PC found counts more
        const said = () => js("document.querySelector('.row .what').innerText");
        const sentWith = async (look) => { workspace.tasks[0].sent.look = look; await js('refresh()'); await checkLayout(); return said(); };
        assert.match(await said(), en ? /Reported by Sam’s PC/ : /Sam 的电脑报告/);
        assert.match(await sentWith({ whole: true, video: 'same', zh: '', en: '' }), en ? /Not checked on this PC/ : /还没有在这台电脑上检查/);
        workspace.checking = { id: 'task', percent: 0 };
        assert.match(await sentWith(undefined), en ? /\nBeing checked on this PC…$/ : /\n正在这台电脑上检查…$/);
        workspace.checking = { id: 'task', percent: 40 };
        workspace.tasks[0].history = [{ what: 'returned', by: 'Alex', at: 1766700000000, notes: 'Hand on the handle' }, { what: 'submitted', by: 'Sam', at: 1766700900000 }];
        assert.match(await sentWith({ whole: true, video: 'same', zh: '', en: '' }), en ? /\nBeing checked on this PC… 40%\nYou asked for: Hand on the handle$/ : /\n正在这台电脑上检查… 40%\n你上次要求：Hand on the handle$/);
        workspace.checking = null;
        // long words are folded, short ones stand in the row
        workspace.tasks[0].history[0].notes = `Hand on the handle\n${'x '.repeat(2000)}`;
        await js('refresh()');
        assert.doesNotMatch(await said(), /x x/);
        assert.deepEqual(await texts('.todo'), [en ? 'You asked for: Hand on the handle…' : '你上次要求：Hand on the handle…']);
        workspace.tasks[0].history = [];
        assert.match(await sentWith({ whole: false, video: '', zh: '不是 ZIP', en: 'No ZIP' }), en ? /\nNo ZIP\n/ : /\n不是 ZIP\n/);
        assert.equal(await js("document.querySelector('[data-key=\"task:accept\"]').classList.contains('main')"), false);
        assert.match(await sentWith({ whole: true, video: 'same', zh: '', en: '', passed: true, score: 4 }), en ? /\nChecked on this PC too/ : /\n这台电脑也检查过/);
        assert.equal(await js("$('add').hidden"), false);
        assert.equal(await js("$('open').classList.contains('main')"), false);
        Object.assign(workspace, { role: 'member', online: false, known: true });
        await js('refresh()');
        await checkLayout();
        assert.equal(await js("$('add').hidden"), true);
        assert.equal(await js("$('open').classList.contains('main')"), true);
        assert.equal(await js("$('invite').hidden"), true);

        // a member's own task: what it is about, long words folded; sent back and untouched, there is nothing new to submit
        const ready = { ...now, status: 'ready', first: undefined, asReturned: true, fix: true };
        const task = { id: 'task', package: 'one', title: 'Alley', status: 'returned', mine: true, video: true, notes: 'Hand', history: [], instructions: 'Only the people.' };
        state.shots = [ready];
        workspace.tasks = [task];
        await js('refresh()');
        await checkLayout();
        assert.deepEqual([(await rowButtons())[0], await texts('.todo')], [['open!', 'submit', 'more'], [en ? 'To do: Only the people.' : '要做：Only the people.']]);
        workspace.tasks = [{ ...task, instructions: `First line.\n${'x '.repeat(200)}` }];
        state.shots = [{ ...ready, asReturned: undefined }];
        await js('refresh()');
        assert.deepEqual([(await rowButtons())[0], await texts('.todo')], [['open', 'submit!', 'more'], [en ? 'To do: First line…' : '要做：First line…']]);
        await click('.todo summary');
        await until("document.querySelector('.todo .words').offsetHeight > 0");
        workspace.tasks[0].title = 'Alley 2';
        await js('refresh()');
        assert.equal(await js("document.querySelector('.todo').open"), true, 'still unfolded when the list is drawn again');
        await click('.todo summary');
        await until('!opened.size');
        workspace.tasks = [{ ...task, instructions: '', notes: 'y'.repeat(5000) }];
        await js('refresh()');
        await checkLayout();
        assert.deepEqual([(await said()).includes('yyy'), (await texts('.todo summary')).map((x) => x.length < 130)], [false, [true]]);
        await click('.todo summary');
        await until("document.querySelector('.todo .words').offsetHeight > 0");
        await checkLayout();
        await click('.todo summary');
        await until('!opened.size');
        // submitted, it can be looked at and exported; accepted, the files here can go
        for (const [status, items] of [['submitted', 1], ['accepted', 2]]) {
            workspace.tasks = [{ ...task, status, notes: '', sent: { checked: true, score: 90 } }];
            await js('refresh()');
            assert.deepEqual([(await rowButtons())[0], (await menuOf('task')).length], [['look', 'more'], items]);
            await click('[data-key="task:look"]');
            assert.deepEqual(last('open'), ['open', 'one', true]);
        }
        delete workspace.checking;
    }
    // a name that is cleared comes back
    workspace.me = 'Alex';
    await js('refreshRoom()');
    await js("$('me').value = ''; $('me').dispatchEvent(new Event('change'))");
    assert.equal(await js("$('me').value"), 'Alex');
    // something dropped is opened, and never replaces the page
    await until('!acting && !reading');
    assert.equal(await js(`(() => {
        const data = new DataTransfer();
        data.items.add(new File(['x'], 'a.blend'));
        dispatchEvent(new DragEvent('dragenter', { dataTransfer: data, cancelable: true }));
        const shown = !$('drop').hidden;
        const free = dispatchEvent(new DragEvent('drop', { dataTransfer: data, cancelable: true }));
        return shown && !free && $('drop').hidden;
    })()`), true);
    await until('!acting && !reading');
    assert.ok(calls.includes('openDropped'));
    // whether Maya is here could not be told: no Maya kinds are offered, and it is asked again the next time. Said once, in the language of now
    assert.deepEqual(await texts('.notice.error .text'), ['不行']);
    assert.equal(await js("document.querySelectorAll('#kinds input').length"), 2);
    maya = true;
    await dialog('exportOne(files.shots[0])', 'kind-box');
    assert.equal(await js("document.querySelectorAll('#kinds input').length"), 4);

    // exporting what is finished: nothing, all of it, only what is new
    Object.assign(state, { lang: 'en', shots: [{ package: 'one', title: 'One', status: 'ready', video: true, exported: true }, { package: 'two', title: 'Two', status: 'ready', video: true, exported: false }] });
    Object.assign(workspace, { role: null, tasks: [], members: [] });
    await js('refresh()');
    await js('void exportAll()');
    await until("$('kind-box').open");
    assert.deepEqual(await texts('#fresh-text'), ['Only what was not exported before (1 of 2)']);
    answers.exportAll = [{ ok: true, done: ['Two.zip'], failed: [] }];
    await click('#kind-box .main');
    await answered('exportAll');
    assert.deepEqual([last('exportAll'), await texts('#toasts .text')], [['exportAll', 'zip', true], ['Exported: 1.']]);
    answers.export = [{ ok: true, file: 'C:\\One-fixed.fbx' }];
    await js('void exportOne(files.shots[0])');
    await until("$('kind-box').open");
    assert.equal(await js("$('fresh-part').hidden"), true);
    await click('#kinds [value=".fbx"]');
    await click('#kind-box .main');
    await answered('export');
    assert.deepEqual(last('export'), ['export', 'one', 'One', '.fbx', true], 'the check passed: the name may say that it is fixed');
    // the checked ZIP is offered first once there is one, under its own name
    answers.export = [{ ok: true, file: 'C:\\one.zip' }];
    await js("void exportOne({ ...files.shots[0], status: 'ready', video: true, zip: 'one.zip' })");
    await until("$('kind-box').open");
    await click('#kind-box .main');
    await answered('export');
    assert.deepEqual(last('export'), ['export', 'one', 'One', '.zip', true, 'one.zip']);
    state.shots = [{ package: 'one', title: 'One', status: 'working', video: true }];
    await js('refresh()');
    await js('exportAll()');
    assert.deepEqual([await js("$('kind-box').open"), await texts('#toasts .text')], [false, ['No finished files to export yet.']]);

    // while the Studio folder is moved every button waits, also one that is drawn anew; the one that stops it does not
    const off = "[...document.querySelectorAll('nav button, main button')].map((b) => b.disabled)";
    let moved;
    answers.moveFolder = [new Promise((resolve) => { moved = resolve; })];
    await js('void moveFolder()');
    await js('refresh()');
    const waiting = await js(off);
    assert.ok(waiting.length && waiting.every(Boolean), 'nothing else is done meanwhile');
    assert.equal(await js("$('stop').disabled"), false);
    moved({ cancelled: true });
    await until('!acting && !reading');
    assert.ok((await js(off)).includes(false));

    // a shot on its way to Blender: a bar until Blender has it, then for a moment that it has; a check shows how far it is
    answers.open = ['started'];
    await click('[data-key="one:open"]');
    await until("!$('opening').hidden");
    assert.deepEqual(await texts('#opening-text'), ['Opening “One” in Blender…']);
    await checkLayout();
    const shown = (now) => { state.now = now; page.send('blender', now); };
    shown({ open: true, shot: null, look: null, step: 'choose', busy: null, progress: null });
    await until("!$('blender-open').hidden");
    assert.deepEqual(await texts('#blender-stays'), ['Blender stays open when you close Studio. Save in Blender before you shut down the PC.']);
    await checkLayout();
    assert.equal(await js("$('opening').hidden"), false, 'Blender is there, the shot is not');
    shown({ open: true, shot: 'one', look: null, step: 'work', busy: null, progress: null });
    await until("$('opening').hidden");
    assert.deepEqual([await texts('#toasts .text'), await texts('#blender-open')], [['“One” is open in Blender.'], ['“One” is open in Blender']]);
    shown({ open: true, shot: 'one', look: null, step: 'check', busy: 'check', progress: 42 });
    await until("document.querySelector('.row .what').innerText.includes('Being checked in Blender… 42%')");
    answers.open = ['asked', 'asked'];
    await js("void openShot('practice')");
    await until("!$('opening').hidden");
    assert.deepEqual(await texts('#opening-text'), ['Opening “Five-minute practice” in Blender… Switch to the Blender window.']);
    shown({ open: true, shot: null, look: null, step: 'prepare', busy: null, progress: null });
    await until("$('opening').hidden");
    assert.deepEqual(await texts('#blender-open'), ['Blender is open'], 'not the shot before it any more, not for a moment');
    await js("void openShot('one')");
    await until("!$('opening').hidden");
    shown({ open: false, shot: null, look: null, step: null, busy: null, progress: null });
    page.send('ended', false);
    await until("$('opening').hidden && $('blender-open').hidden");
    // or Blender says why it is not opened. What it said before the shot was asked for is not taken for that, unless it stays
    const said = (en) => shown({ open: true, shot: null, look: null, step: 'choose', busy: null, progress: null, error: { zh: '不行', en } });
    await js("$('notices').replaceChildren()");
    said('Old');
    await until("files.now.error && files.now.error.en === 'Old' && !reading");
    answers.open = ['asked', 'asked'];
    await js("void openShot('one')");
    await until("!$('opening').hidden");
    said('Old');
    said('The path is too long');
    await until("$('opening').hidden");
    assert.deepEqual(await texts('#notices .notice.error .text'), ['The path is too long']);
    await js("$('notices').replaceChildren(); void openShot('one')");
    await until("!$('opening').hidden");
    assert.equal(await js("$('notices').children.length"), 0);
    await js("opening.old = ''; nowOpen()"); // as after a while
    assert.deepEqual([await js("$('opening').hidden"), await texts('#notices .notice.error .text')], [true, ['The path is too long']]);
    shown({ open: false, shot: null, look: null, step: null, busy: null, progress: null, error: null });
    await until("$('blender-open').hidden && !reading");
    await js("$('notices').replaceChildren()");

    // files opened from Windows: one that fails does not hold up the next, and while something else is on they wait
    const wait = { any: true, busy: false };
    answers.filesWait = [{ any: true, busy: true }, wait, wait, { any: false, busy: false }];
    answers.openWanted = [{ ok: false, zh: '坏', en: 'Broken' }, { ok: true, opened: 1, blender: 'started', package: 'one', turned: true }];
    await js("$('notices').replaceChildren(); $('toasts').replaceChildren(); void openWanted()");
    await until("$('toasts').children.length && !taking");
    assert.deepEqual([answers.filesWait.length, answers.openWanted.length, await texts('#notices .text')], [0, 0, ['Broken']]);
    assert.match((await texts('#toasts .text'))[0], /stored sideways.*upright copy/);
    page.send('ended', false);

    // plain information goes by itself, errors stay; both follow the language
    await js("$('toasts').replaceChildren(); notice('info', () => t.copied)");
    assert.equal(await js("$('notices').children.length + ' ' + $('toasts').children.length"), '1 1');
    state.lang = 'zh';
    await js('refresh()');
    assert.deepEqual([...await texts('#notices .text'), ...await texts('#toasts .text')], ['坏', '邀请已复制。粘贴到聊天或邮件里发给对方即可。']);
    state.lang = 'en';
    await js('refresh()');
    await js("$('toasts').firstChild.dispatchEvent(new MouseEvent('mouseenter')); $('toasts').firstChild.dispatchEvent(new MouseEvent('mouseleave'))");
    await until("!$('toasts').children.length", 6);
    assert.deepEqual(await texts('#notices .text'), ['Broken']);
    await js("$('notices').replaceChildren()");

    // Settings: each change counts at once
    await js('void settings()');
    await until("$('settings-box').open");
    const form = (name) => `document.querySelector('#settings-box form').elements.${name}`;
    assert.deepEqual(await js(`[${form('zoom')}.value, ${form('autoUpdate')}.checked, ${form('checkSent')}.checked, $('folder-path').textContent]`), ['1.25', true, false, 'C:\\Documents\\Ybtianke Studio']);
    for (const [name, change, call] of [['zoom', "value = '1.5'", ['setSetting', 'zoom', 1.5]], ['theme', "value = 'light'", ['setSetting', 'theme', 'light']], ['autoUpdate', 'checked = false', ['setSetting', 'autoUpdate', false]], ['checkSent', 'checked = true', ['setSetting', 'checkSent', true]], ['lang', "value = 'zh'", ['setLang', 'zh']], ['me', "value = 'Kim'", ['setName', 'Kim']]]) {
        await js(`${form(name)}.${change}; ${form(name)}.dispatchEvent(new Event('change'))`);
        await until('true');
        assert.deepEqual(last(call[0]), call);
    }
    await click('#settings-box .cancel');

    // the menu says what cannot be done now instead of nothing
    for (const [role, what, words] of [[null, 'addTasks', 'Only the owner of a workspace can do this.'], [null, 'backUp', 'Only the owner of a workspace can do this.'], [null, 'leave', 'You are in no workspace.'], ['member', 'openBackup', 'Leave the workspace you are in first.'], ['owner', 'create', 'Leave the workspace you are in first.']]) {
        workspace.role = role;
        await js('refreshRoom()');
        await js("$('toasts').replaceChildren()");
        page.send('menu', what);
        await until("$('toasts').children.length");
        assert.deepEqual([await texts('#toasts .text'), calls.includes(what)], [[words], false], what);
    }
    // the owner: ZIPs and folders as tasks, the invitation, the backup; a member who leaves while the owner is away
    workspace.role = 'owner';
    await js('refreshRoom()');
    answers.addTaskFolders = [{ ok: true, added: 3, turned: 2, same: ['walk'], failed: [{ title: 'x.zip', zh: '坏了', en: 'It is damaged.' }] }];
    page.send('menu', 'addTaskFolders');
    await until("$('notices').children.length");
    assert.match((await texts('.notice.news .text'))[0], /^The same file was added before, so there are two tasks of it now: walk\./);
    assert.deepEqual([await texts('#toasts .text'), await texts('#notices .notice.error .text')], [['Tasks added: 3.\n2 original videos were stored sideways, as phones do. Studio uses upright copies; your files were not changed.'], ['“x.zip” was not added: It is damaged.']]);
    assert.deepEqual(await js("[t.turned(1, 4), t.turned(1), WORDS.zh.turned(1, 4), WORDS.zh.turned(1)].map((x) => x.split(/ was | stored |是/)[0])"), ['1 of the original videos', 'The original video', '有 1 个原片', '原片'], 'one of several is said to be one of them');
    await click('#copy-invite');
    await until("$('toasts').innerText.includes('invitation is copied')");
    assert.ok(calls.includes('copyInvitation'));
    answers.backUp = [{ ok: true, folder: 'Backup 1', missing: ['Alley'] }];
    await js("$('notices').replaceChildren()");
    page.send('menu', 'backUp');
    await until("$('notices').children.length");
    assert.match((await texts('#notices .text'))[0], /“Backup 1”[^]*give it to nobody[^]*Alley/);
    workspace.role = 'member';
    await js("refreshRoom()");
    answers.leave = [{ later: true }];
    await js("$('notices').replaceChildren()");
    await click('#leave');
    await until("$('notices').children.length");
    assert.match((await texts('#notices .text'))[0], /You have left\. .* as soon as it can/);
    Object.assign(workspace, { role: null });
    await js("$('notices').replaceChildren()");

    // no Blender: where it comes from is one press away
    state.blender = '';
    await js('refresh()');
    await checkLayout();
    page.send('menu', 'space');
    await until("$('notices').innerText.includes('Studio works inside Blender 5.3')");
    assert.equal(await js("$('space-box').open"), false, 'no dialog with nothing but an error in it');
    await click('#get-blender');
    await until("$('notices').innerText.includes('about 380 MB')");
    assert.ok(calls.includes('getBlender'));
    state.blender = true;
    await js("refresh().then(() => { $('notices').replaceChildren(); $('toasts').replaceChildren(); })");
    Object.assign(workspace, { role: 'member', online: false, known: true });
    await js('refreshRoom()');

    // good news is no error, and one piece of news does not take away another
    await js("$('notices').replaceChildren()");
    for (const en of ['“A” was accepted.', '“B” was accepted.']) page.send('said', { zh: en, en, details: '', news: true });
    await until("document.querySelectorAll('.notice.news').length === 2");
    assert.equal(await js("document.querySelectorAll('.notice.error').length"), 0);
    // what was said about a task goes when that task went on, and only then
    const before = workspace.tasks;
    const stands = async (...how) => { workspace.tasks = how.map((status, i) => ({ ...before[0], id: `t${i + 1}`, status })); await js('refreshRoom()'); };
    await stands('returned', 'returned');
    for (const [id, en] of [['t1', '“C” was returned: The foot'], ['t2', '“D” was returned: The hand']]) page.send('said', { zh: en, en, details: '', news: true, about: { id, status: 'returned' } });
    await until("document.querySelectorAll('.notice.news').length === 4");
    await stands('returned', 'returned');
    assert.equal(await js("document.querySelectorAll('.notice.news').length"), 4, 'nothing changed: it is still said');
    await stands('submitted', 'returned');
    assert.deepEqual((await texts('#notices .text')).sort(), ['“A” was accepted.', '“B” was accepted.', '“D” was returned: The hand']);
    workspace.tasks = before;
    await js('refreshRoom()');
    await js("$('notices').replaceChildren()");
    if (process.argv.includes('--pictures')) {
        await page.insertCSS('* { transition: none !important; }');
        win.setContentSize(1180, 680);
        for (const lang of ['en', 'zh']) {
            state.lang = lang;
            const zh = lang === 'zh';
            state.shots = [];
            Object.assign(workspace, { role: null, tasks: [], members: [], me: '' });
            await capture('studio');
            const titles = zh ? ['屋顶追逐', '林间小路', '街角相遇'] : ['Rooftop chase', 'Forest path', 'Street corner'];
            state.shots = titles.map((title, i) => ({
                title, package: 'shot' + i, status: ['working', 'problems', 'ready'][i], video: true,
                ...(i === 1 ? { first: ['脚没有踩到地面', 'Feet do not touch the floor'], more: 2, score: 61 } : {}), ...(i === 2 ? { exported: false } : {})
            }));
            await capture('library');
            const name = zh ? '小林' : 'Sam';
            Object.assign(workspace, {
                role: 'owner', name: zh ? '动画小组' : 'Animation team', me: zh ? '小陈' : 'Alex',
                members: [{ name, id: 'member', here: true }], online: true, searchable: true,
                tasks: state.shots.map((s, i) => ({
                    ...s, id: s.package, status: ['available', 'claimed', 'accepted'][i], by: name, size: 34200000,
                    urgent: !i, sent: i === 2 ? { checked: true, score: 5 } : undefined
                }))
            });
            await capture('workspace');
        }
    }
    // a new version of Studio: on its way (without reading the shots again for every percent), then ready, in both languages
    for (const [lang, coming, ready] of [['zh', '正在后台下载 Studio 9.9.9…42%', '立即重启并更新'], ['en', 'Downloading Studio 9.9.9 in the background… 42%', 'Restart and update']]) {
        state.lang = lang;
        state.update = { stage: 'ready', version: '9.9.9', percent: 100, auto: true };
        await js('refresh()');
        await until("document.getElementById('update-now').offsetWidth > 0");
        assert.equal(await js("document.getElementById('update-now').innerText"), ready);
        // with automatic updates off, closing Studio installs nothing: it must not be promised
        assert.match(await js("$('update-text').textContent"), lang === 'zh' ? /关闭 Studio 时安装/ : /installed when you close Studio/);
        page.send('update', { stage: 'ready', version: '9.9.9', percent: 100, auto: false });
        await until(`$('update-text').textContent.includes(${JSON.stringify(ready)})`);
        assert.doesNotMatch(await js("$('update-text').textContent"), /关闭 Studio 时|when you close/);
        page.send('update', { stage: 'ready', version: '9.9.9', percent: 100, auto: true });
        await checkLayout();
        const reads = calls.filter((c) => c === 'state').length;
        page.send('update', { stage: 'downloading', version: '9.9.9', percent: 42 });
        await until(`document.getElementById('update-text').textContent === '${coming}'`);
        assert.equal(await js("document.getElementById('update-now').offsetWidth"), 0);
        assert.equal(calls.filter((c) => c === 'state').length, reads);
        page.send('update', { stage: 'ready', version: '9.9.9', percent: 100 });
        await until("document.getElementById('update-now').offsetWidth > 0");
        await js("document.getElementById('update-now').click()");
        await until('true');
        assert.equal(calls.at(-1), 'restartUpdate');
    }
    state.update = { stage: 'none', version: '', percent: 0 };
    await js('refresh()');
    await until("document.getElementById('update').hidden");
    state.lang = 'en';
    state.errors = [{ zip: 'bad.zip', zh: '无法解压', en: 'Cannot unpack' }];
    await js('refresh()');
    await until("[...document.querySelectorAll('button')].some((b) => b.dataset.key === 'bad.zip:remove')");
    await js("[...document.querySelectorAll('button')].find((b) => b.dataset.key === 'bad.zip:remove').click()");
    await until('true');
    assert.ok(calls.includes('removeZip'), 'a ZIP that cannot be unpacked can be taken off the list');
    Object.assign(workspace, { role: 'owner', me: 'Alex', members: [], online: true, tasks: [{ id: 't1', package: 'one', title: 'One', status: 'available', by: '', size: 5, notes: '', lost: true }] });
    for (const [lang, words] of [['en', 'missing or damaged'], ['zh', '丢失或损坏']]) {
        state.lang = lang;
        await js('refresh()');
        await js('refreshRoom()');
        await until(`document.querySelector('#list').innerText.includes('${words}')`);
        await checkLayout();
    }
    console.log('Studio renderer checks passed in English and Chinese.');
}

app.whenReady().then(() => { nativeTheme.themeSource = process.argv.includes('--light') ? 'light' : 'dark'; }).then(run).then(() => app.quit(), (error) => { console.error(error); app.exit(1); });
