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
        case 'sizes': return { shots: { one: 3200 }, kept: [{ package: 'one', bytes: 3000, time: Date.now() }] };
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
        assert.equal(await js("$('add').hidden"), false);
        assert.equal(await js("$('open').classList.contains('main')"), false);
        Object.assign(workspace, { role: 'member', online: false, known: true });
        await js('refresh()');
        await checkLayout();
        assert.equal(await js("$('add').hidden"), true);
        assert.equal(await js("$('open').classList.contains('main')"), true);
        assert.equal(await js("$('invite').hidden"), true);
    }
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
