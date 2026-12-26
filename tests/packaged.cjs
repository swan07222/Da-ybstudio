'use strict';

// node tests/packaged.cjs   after npm run dist; release.ps1 runs it before anything is published.
// The packaged Studio (dist/setup/win-unpacked), really started: its page must be there, with its words and without an error. The other
// tests run from the source, where a wrong packaging setting (package.json: electronFuses, files) does not show. It gets a profile and a
// Studio folder of its own, so the person's are not touched, also while their Studio is open.
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const exe = path.resolve(process.argv[2] || path.join(__dirname, '../dist/setup/win-unpacked/Ybtianke Studio.exe'));
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ybp '));
const profile = path.join(dir, 'profile');
const root = path.join(dir, 'Studio');
const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
const LOOK = `({ url: location.href, text: document.body ? document.body.innerText : '', ready: typeof files === 'object' && !files.setup && !reading && document.getElementById('title') !== null,
    errors: [...document.querySelectorAll('.notice.error')].map((el) => el.innerText), root: typeof files === 'object' ? files.root : '' })`;

async function look(port) {
    const [page] = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).filter((x) => x.type === 'page');
    const socket = new WebSocket(page.webSocketDebuggerUrl);
    try {
        await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
        const answer = new Promise((resolve) => { socket.onmessage = (m) => resolve(JSON.parse(m.data)); });
        socket.send(JSON.stringify({ id: 1, method: 'Runtime.evaluate', params: { expression: LOOK, returnByValue: true } }));
        return (await answer).result.result.value;
    } finally { socket.close(); }
}

async function run() {
    fs.mkdirSync(profile, { recursive: true });
    fs.mkdirSync(path.join(root, 'app'), { recursive: true });
    fs.writeFileSync(path.join(profile, 'folder.json'), JSON.stringify({ root })); // as after Help > Move the Studio folder
    const child = spawn(exe, [`--user-data-dir=${profile}`, '--remote-debugging-port=0'], { stdio: 'ignore' });
    const ended = new Promise((resolve) => { child.once('exit', resolve); child.once('error', resolve); });
    let seen = null;
    try {
        for (const until = Date.now() + 60e3; Date.now() < until && child.exitCode === null; await wait(500)) {
            try { seen = await look(fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0]); } catch (_) { continue; /* it still starts */ }
            if (seen && (seen.ready || seen.url.startsWith('chrome-error'))) break;
        }
    } finally {
        child.kill();
        await Promise.race([ended, wait(5000)]);
    }
    if (!seen) throw new Error('Studio did not open a page.');
    if (!seen.url.endsWith('/app/window/index.html')) throw new Error(`The window is empty: its page could not be loaded (${seen.url}). See electronFuses in package.json.`);
    if (!seen.ready || !/Library|文件管理/i.test(seen.text) || seen.errors.length) throw new Error(`The window is not as it should be:\n${JSON.stringify(seen, null, 1)}`);
    if (path.resolve(seen.root) !== root) throw new Error(`The test opened another Studio folder: ${seen.root}`);
    console.log('The packaged Studio opens and shows its window.');
}

run().catch((e) => { console.error(e.message); process.exitCode = 1; }).finally(() => {
    try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch (_) { /* a file is still held: Windows clears its temporary folder */ }
});
