'use strict';

// Run with npm run test:ui. Exercise the actual sandboxed renderer without accessing local jobs or the network.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { app, BrowserWindow, ipcMain } = require('electron');

const dir = path.join(__dirname, '..', 'app', 'window');
const state = { lang: 'en', shots: [], blender: true, versions: [], errors: [] };
const workspace = { role: null, tasks: [], members: [], me: '' };
const calls = [];
let maya = { ok: false, zh: '不行', en: 'Did not work' };
ipcMain.handle('do', (_, name) => {
    calls.push(name);
    switch (name) {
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
    const js = (code) => page.executeJavaScript(code);
    const until = async (expression) => {
        for (let i = 0; i < 100; i++) {
            if (await js(expression)) return;
            await new Promise((resolve) => setTimeout(resolve, 30));
        }
        assert.fail(expression);
    };
    const checkLayout = async () => {
        const issues = await js(`[...document.querySelectorAll('body,header,main,aside,nav,.row,button,dialog,h1,h2')]
            .filter(el => el.clientWidth && (el.scrollWidth > el.clientWidth + 1 ||
                (el.matches('button,h1,h2') && !el.textContent.trim())))
            .map(el => el.outerHTML.slice(0, 130))`);
        assert.deepEqual(issues, []);
    };
    const dialog = async (action, id) => {
        await js(`void (${action})`);
        await until(`document.getElementById('${id}').open`);
        await checkLayout();
        await js("document.querySelector('dialog[open] .cancel').click()");
    };
    // Optional guide pictures use synthetic shots, members and invitation details only.
    const capture = async (name) => {
        await js('refresh()');
        // A hidden BrowserWindow may suspend animation frames. Let fonts and transitions settle.
        await js('document.fonts.ready.then(() => true)');
        await new Promise((resolve) => setTimeout(resolve, 450));
        await checkLayout();
        const picture = await page.capturePage();
        fs.writeFileSync(path.join(__dirname, '../guide/pics', state.lang + '-' + name + '.jpg'), picture.toJPEG(91));
    };
    await win.loadFile(path.join(dir, 'index.html'));
    await until("document.getElementById('start').offsetWidth && !acting && !reading");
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

        state.shots = [{ package: 'one', title: 'A'.repeat(100), status: 'problems', video: true }];
        await js('refresh()');
        await checkLayout();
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
        await dialog("document.querySelector('[data-key=\"one:export\"]').click()", 'kind-box');

        Object.assign(workspace, {
            role: 'owner', name: 'Demo', me: 'Alex', online: true, code: '123456', address: ['192.168.1.2'],
            members: [{ name: 'B'.repeat(40), here: true, id: 'member' }],
            tasks: [{ ...state.shots[0], id: 'task', status: 'submitted', by: 'Sam', sent: { checked: true, score: 95 } }]
        });
        await js('refresh()');
        await checkLayout();
        await dialog("document.querySelector('[data-key=\"task:return\"]').click()", 'notes-box');
        await dialog("editTask(room.tasks[0])", 'task-box');
        // what another PC says of its work is said to be that; what this PC found counts more
        const said = () => js("document.querySelector('.row .what').innerText");
        const sentWith = async (look) => { workspace.tasks[0].sent.look = look; await js('refresh()'); await checkLayout(); return said(); };
        const en = lang === 'en';
        assert.match(await said(), en ? /Reported by Sam’s PC/ : /Sam 的电脑报告/);
        assert.match(await sentWith({ whole: true, video: 'same', zh: '', en: '' }), en ? /Not checked on this PC/ : /还没有在这台电脑上检查/);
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
    // whether Maya is here could not be told: no Maya kinds are offered, and it is asked again the next time
    assert.deepEqual(await js("[...document.querySelectorAll('.notice.error')].map((el) => el.dataset.text)"), ['不行', 'Did not work']);
    assert.equal(await js("document.querySelectorAll('#kinds input').length"), 2);
    maya = true;
    await dialog("document.querySelector('[data-key=\"one:export\"]').click()", 'kind-box');
    assert.equal(await js("document.querySelectorAll('#kinds input').length"), 4);
    // good news is no error, and one piece of news does not take away another
    await js("$('notices').replaceChildren()");
    for (const en of ['“A” was accepted.', '“B” was accepted.']) page.send('said', { zh: en, en, details: '', news: true });
    await until("document.querySelectorAll('.notice.news').length === 2");
    assert.equal(await js("document.querySelectorAll('.notice.error').length"), 0);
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
                title, package: 'shot' + i, status: ['working', 'problems', 'ready'][i], video: true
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
        state.update = { stage: 'ready', version: '9.9.9', percent: 100 };
        await js('refresh()');
        await until("document.getElementById('update-now').offsetWidth > 0");
        assert.equal(await js("document.getElementById('update-now').innerText"), ready);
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

app.whenReady().then(run).then(() => app.quit(), (error) => { console.error(error); app.exit(1); });
