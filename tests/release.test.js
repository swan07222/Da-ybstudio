'use strict';

/* New versions of Studio over the internet (app/studio/release.js), against a server on this PC and with a key made for the test. The
   installer is never run: what would be started is only noted */
const assert = require('node:assert/strict');
const { execFileSync, spawnSync } = require('node:child_process');
const crypto = require('node:crypto');
const { EventEmitter } = require('node:events');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { Updates, KEYS, readRelease, turnOf } = require('../app/studio');

const ROOT = path.join(__dirname, '..');
const pair = () => {
    const { publicKey, privateKey } = crypto.generateKeyPairSync('ed25519');
    return { hex: publicKey.export({ format: 'der', type: 'spki' }).subarray(-32).toString('hex'), privateKey };
};
const ours = pair();
const sha = (data) => crypto.createHash('sha256').update(data).digest('hex');
const EXE = crypto.randomBytes(300000);
const facts = (more = {}) => ({ schema: 1, kind: 'studio-installer', version: '1.1.0', revision: 1, file: 'Setup-1.1.0.exe', size: EXE.length, sha256: sha(EXE), blender: '5.3.0', ...more });
const signed = (what, key = ours) => { const listed = JSON.stringify(what); return { listed, sig: crypto.sign(null, Buffer.from(listed), key.privateKey).toString('hex') }; };

/** A server with files that can be changed, and Studio's updates in a new folder */
async function place(t, { have = { tool: '1.0.0', bundleRevision: 1 }, ...more } = {}) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ybr '));
    const web = { notice: signed(facts()), exe: EXE, cut: 0, ranges: true, silent: false, asked: [] };
    const server = http.createServer((q, a) => {
        web.asked.push([q.url, q.headers.range || '']);
        if (q.url.endsWith('.json')) {
            if (web.silent) return;
            a.writeHead(web.notice ? 200 : 404).end(web.notice ? JSON.stringify(web.notice) : '');
            return;
        }
        const from = web.ranges && q.headers.range ? Number(/\d+/.exec(q.headers.range)[0]) : 0;
        a.writeHead(from ? 206 : 200);
        if (!web.cut) { a.end(web.exe.subarray(from)); return; }
        a.write(web.exe.subarray(from, web.cut), () => setTimeout(() => a.destroy(), 30));
        web.cut = 0;
    });
    await new Promise((resolve) => { server.listen(0, '127.0.0.1', resolve); });
    t.after(() => { server.closeAllConnections(); server.close(); fs.rmSync(dir, { recursive: true, force: true }); });
    const started = [];
    const start = (file, args) => { started.push([path.basename(file), args]); const child = Object.assign(new EventEmitter(), { unref() {} }); setImmediate(() => child.emit('spawn')); return child; };
    const folder = path.join(dir, 'update');
    const make = () => new Updates({ folder, have, keys: { t: ours.hex }, feed: `http://127.0.0.1:${server.address().port}/latest/studio-release.json`, blender: () => '5.3.0', start, ...more });
    return { web, folder, started, make, updates: make() };
}
const stage = async (u) => (await u.check()).stage;

test('a newer version is fetched, and its installer runs without questions when Studio closes', async (t) => {
    const { web, folder, started, updates } = await place(t);
    assert.deepEqual(await updates.check(), { stage: 'ready', version: '1.1.0', percent: 100 });
    assert.deepEqual(web.asked.map((a) => a[0]), ['/latest/studio-release.json', '/latest/Setup-1.1.0.exe']);
    assert.deepEqual(fs.readFileSync(path.join(folder, 'Setup-1.1.0.exe')), EXE);
    await updates.check();
    assert.equal(web.asked.length, 3, 'what is here is not fetched again');
    assert.equal(await updates.install(), true);
    assert.equal(await updates.install({ again: true }), true);
    assert.deepEqual(started, [['Setup-1.1.0.exe', ['/S', '--updated']], ['Setup-1.1.0.exe', ['/S', '--updated', '--force-run']]]);
});

test('the same, an older or no version: nothing is fetched, and an installer that did its work is cleared away', async (t) => {
    const { web, folder, started, updates } = await place(t, { have: { tool: '1.1.0', bundleRevision: 1 } });
    fs.mkdirSync(folder);
    fs.writeFileSync(path.join(folder, 'Setup-1.1.0.exe'), 'old');
    assert.equal(await stage(updates), 'none');
    assert.deepEqual(fs.readdirSync(folder), []);
    web.notice = signed(facts({ version: '1.0.9' }));
    assert.equal(await stage(updates), 'none');
    web.notice = null;
    assert.equal(await stage(updates), 'none', 'none published yet');
    assert.equal(await updates.install(), false);
    assert.deepEqual(started, []);
    web.notice = signed(facts({ revision: 2 }));
    assert.equal(await stage(updates), 'ready', 'the same version, built again');
});

test('installers of versions this Studio is past are cleared away without asking the server; what is still to be put in and all else stay', async (t) => {
    const { web, folder, updates } = await place(t, { have: { tool: '1.1.0', bundleRevision: 1 } });
    updates.clearOld(); // no folder yet
    fs.mkdirSync(folder);
    const names = (v) => [`Ybtianke-Studio-Setup-${v}.exe`, `Ybtianke-Studio-Setup-${v}.exe.part`];
    const mine = ['notes.txt', 'Other-Setup-1.0.0.exe', 'Ybtianke-Studio-Setup-1.0.0.exe.txt'];
    for (const n of [...names('1.0.9'), ...names('1.1.0'), ...names('1.2.0'), ...mine]) fs.writeFileSync(path.join(folder, n), 'x');
    updates.clearOld();
    assert.deepEqual(fs.readdirSync(folder).sort(), [...mine, ...names('1.1.0'), ...names('1.2.0')].sort(), 'this version again was built anew: it waits');
    fs.writeFileSync(path.join(folder, 'tried.json'), '{}');
    updates.clearOld();
    assert.deepEqual(fs.readdirSync(folder).sort(), ['tried.json', ...mine, ...names('1.2.0')].sort(), 'it was run: it did its work');
    assert.deepEqual(web.asked, []);
});

test('nothing that is not signed by us is ever fetched or run', async (t) => {
    const { web, started, updates } = await place(t);
    const good = signed(facts());
    const bad = [signed(facts(), pair()), { ...good, listed: good.listed.replace('1.1.0', '1.2.0') }, { listed: good.listed }, { ...good, sig: '00'.repeat(64) }, [], 'x',
        signed(facts({ kind: 'other' })), signed(facts({ file: '../../x.exe' })), signed(facts({ file: 'https://else/x.exe' })), signed(facts({ size: 2 ** 40 })), signed(facts({ hours: 5 })), signed(facts({ hours: 5000, from: '2026-12-26T00:00:00Z' })), signed({ schema: 1, version: '9.0.0', files: {} })];
    for (const notice of bad) {
        web.notice = notice;
        await assert.rejects(updates.check(), (e) => Boolean(e.zh && e.en), JSON.stringify(notice).slice(0, 80));
    }
    assert.ok(web.asked.every(([url]) => url.endsWith('.json')));
    assert.deepEqual([updates.view().stage, await updates.install(), started], ['none', false, []]);
});

test('a damaged file is refused; one changed after it came is not run', async (t) => {
    const { web, folder, started, updates } = await place(t);
    web.exe = Buffer.from(EXE);
    web.exe[5] ^= 1;
    await assert.rejects(updates.check(), (e) => /did not arrive whole/.test(e.en));
    assert.deepEqual([updates.view().stage, fs.readdirSync(folder)], ['none', []]);
    web.exe = EXE;
    assert.equal(await stage(updates), 'ready');
    fs.writeFileSync(path.join(folder, 'Setup-1.1.0.exe'), web.exe.toReversed());
    assert.deepEqual([await updates.install(), updates.view().stage, started], [false, 'none', []]);
});

test('a download that broke goes on where it ended, also after a restart, and with a server that cannot do that', async (t) => {
    const { web, folder, make, updates } = await place(t);
    web.cut = 100000;
    await assert.rejects(updates.check());
    const half = fs.statSync(path.join(folder, 'Setup-1.1.0.exe.part')).size;
    assert.ok(half > 0 && half <= 100000);
    assert.equal(await stage(make()), 'ready');
    assert.equal(web.asked.at(-1)[1], `bytes=${half}-`);
    assert.deepEqual(fs.readFileSync(path.join(folder, 'Setup-1.1.0.exe')), EXE);
    fs.rmSync(folder, { recursive: true });
    const other = make();
    web.cut = 100000;
    await assert.rejects(other.check());
    web.ranges = false;
    await assert.rejects(other.check(), (e) => e.code === 'broken');
    assert.equal(await stage(other), 'ready');
});

test('an installer that changed nothing is not run for ever; the person can still try', async (t) => {
    const { started, make } = await place(t);
    for (const wanted of ['ready', 'ready', 'stuck']) {
        const u = make(); // Studio was opened again, still the old one
        assert.equal(await stage(u), wanted);
        assert.equal(await u.install(), wanted === 'ready');
    }
    assert.equal(started.length, 2);
    const u = make();
    await u.check();
    assert.equal(await u.install({ by: true, again: true }), true);
});

test('a version for another Blender is told of, never put in by itself', async (t) => {
    const { web, updates, started } = await place(t);
    web.notice = signed(facts({ blender: '5.4.1' }));
    assert.equal(await stage(updates), 'blender');
    assert.deepEqual([await updates.install({ by: true }), started, web.asked.length], [false, [], 1]);
});

test('a new version reaches the PCs one after another; asked for by hand it comes at once', async (t) => {
    const from = '2026-12-26T00:00:00Z';
    const start = Date.parse(from);
    const spread = facts({ from, hours: 24 });
    const turns = Array.from({ length: 400 }, (_, i) => (turnOf(spread, `pc ${i}`) - start) / 3600e3);
    assert.ok(turns.every((h) => h >= 0 && h < 24));
    const first = turns.filter((h) => h < 6).length; // a quarter of the time, about a quarter of the PCs
    assert.ok(first > 60 && first < 140, String(first));
    assert.notEqual(turnOf(spread, 'pc 1') - start, turnOf({ ...spread, version: '1.2.0' }, 'pc 1') - start, 'not always the same ones first');
    assert.equal(turnOf(facts(), 'pc 1'), 0);

    let now = turnOf(spread, 'mine') - 1000;
    const { web, make } = await place(t, { pc: () => 'mine', now: () => now });
    web.notice = signed(spread);
    const u = make();
    assert.equal(await stage(u), 'none', 'not its turn yet');
    assert.ok(web.asked.every(([url]) => url.endsWith('.json')));
    const both = [u.check(), u.check({ by: true })];
    assert.deepEqual((await Promise.all(both)).map((v) => v.stage), ['none', 'ready'], 'the person does not get the answer of the quiet look');
    assert.equal(await stage(u), 'ready', 'and it stays');
    assert.equal(await stage(make()), 'ready', 'also when Studio is opened again');
    fs.rmSync(u.folder, { recursive: true });
    assert.equal(await stage(make()), 'none');
    now += 2000;
    assert.equal(await stage(make()), 'ready');
});

test('stopped, or a server that says nothing: it ends, and works the next time', async (t) => {
    const { web, updates } = await place(t, { quiet: 300 });
    web.silent = true;
    await assert.rejects(updates.check(), (e) => !e.cancelled);
    const looking = updates.check();
    setTimeout(() => updates.stop(), 30);
    await assert.rejects(looking, (e) => e.cancelled === true);
    web.silent = false;
    const [a, b] = await Promise.all([updates.check(), updates.check()]);
    assert.deepEqual([a.stage, b, web.asked.filter(([url]) => url.endsWith('.exe')).length], ['ready', a, 1]);
});

test('the keys are those of the offline updates, and release.py makes what Studio reads', () => {
    const source = fs.readFileSync(path.join(ROOT, 'addon/model3d_studio/update.py'), 'utf8');
    const first = /PUBLIC_KEY = bytes\.fromhex\('([0-9a-f]{64})'\)/.exec(source)[1];
    const trusted = Object.fromEntries([.../^TRUSTED = \{(.*?)\}/ms.exec(source)[1].matchAll(/'([\w-]+)': (?:bytes\.fromhex\('([0-9a-f]+)'\)|PUBLIC_KEY)/g)].map((m) => [m[1], m[2] || first]));
    assert.deepEqual(KEYS, trusted);
    assert.match(require('../package.json').updates, /^https:\/\//);

    const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'ybr ')), 'Ybtianke-Studio-Setup-1.1.0.exe');
    fs.writeFileSync(file, EXE);
    const secret = ours.privateKey.export({ format: 'der', type: 'pkcs8' }).subarray(-32).toString('hex'); // made above, for this run only
    const code = 'import sys; from pathlib import Path; sys.path[:0] = ["addon", "shared", "."]; import release; sys.stdout.buffer.write(release.notice(bytes.fromhex(sys.argv[1]), Path(sys.argv[2]), {"version": "1.1.0", "bundleRevision": 3}, "5.3.0", int(sys.argv[3])))';
    const make = (hours) => JSON.parse(execFileSync('python', ['-c', code, secret, file, hours], { cwd: ROOT, encoding: 'utf8' }));
    const made = make('0');
    const slow = readRelease(make('48'), { t: ours.hex });
    fs.rmSync(path.dirname(file), { recursive: true });
    assert.deepEqual(readRelease(made, { t: ours.hex }), facts({ file: path.basename(file), revision: 3 }));
    assert.deepEqual([slow.hours, Math.abs(Date.parse(slow.from) - Date.now()) < 60e3], [48, true]);
    assert.throws(() => readRelease(made), (e) => e.code === 'signature');
});

test('release.ps1: a version that fails one test is never pushed or published; -Try leaves everything as it is', { skip: process.platform !== 'win32' }, () => {
    // the script itself, with everything it calls replaced by a stand-in that writes down what was asked: no server, no git
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ybr '));
    const repo = path.join(dir, 'studio');
    const text = fs.readFileSync(path.join(ROOT, 'release.ps1'), 'utf8').replace(/'C:\\Program Files\\Git\\usr\\bin\\(ssh|scp)\.exe'/g, "'Use-$1'");
    assert.doesNotMatch(text, /\.exe'\r?\n/, 'no real program to reach the server with');
    fs.mkdirSync(path.join(repo, 'dist', 'setup'), { recursive: true });
    fs.mkdirSync(path.join(repo, 'node_modules'));
    fs.mkdirSync(path.join(dir, 'website', 'scripts'), { recursive: true });
    fs.writeFileSync(path.join(dir, 'website', 'scripts', 'vm-key'), '');
    fs.writeFileSync(path.join(repo, 'package.json'), JSON.stringify({ version: '1.2.3', updates: 'https://example.com/x.json' }));
    fs.writeFileSync(path.join(repo, 'dist', 'setup', 'studio-release.json'), '{}');
    fs.writeFileSync(path.join(repo, 'release.ps1'), text);
    fs.writeFileSync(path.join(dir, 'run.ps1'), `
function Note($name, $list) {
    $line = "$name $($list -join ' ')"
    Add-Content -LiteralPath $env:ASKED -Value $line -Encoding UTF8
    $global:LASTEXITCODE = [int]($env:FAILS -and $line.Contains($env:FAILS))
}
function git { Note git $args; if ($args[0] -eq 'branch') { 'main' }; if ($args[0] -eq 'diff' -and $args -contains '--quiet') { $global:LASTEXITCODE = 1 }; if ($args[0] -eq 'tag' -and $args[2] -eq 'v1.2.3') { 'v1.2.3' } }
function python { Note python $args }
function node { Note node $args }
function ruff { Note ruff $args }
function npm.cmd { Note npm $args }
function Use-scp { Note scp $args }
function Use-ssh { Note ssh $args; if ("$args" -like '*mktemp*') { '/tmp/m3d-release.ABCDEFGHIJ' }; if ("$args" -like '*curl*') { '{}' } }
& "$PSScriptRoot\\studio\\release.ps1" @args
`);
    const run = (fails, ...args) => {
        const log = path.join(dir, 'asked.txt');
        fs.rmSync(log, { force: true });
        const r = spawnSync('powershell', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', path.join(dir, 'run.ps1'), ...args], { encoding: 'utf8', env: { ...process.env, ASKED: log, FAILS: fails, TEMP: dir, TMP: dir } });
        return { ok: r.status === 0, asked: fs.readFileSync(log, 'utf8').replace(/^\uFEFF/, '').trim().split(/\r?\n/), text: r.stdout + r.stderr };
    };
    const tests = ['ruff check', 'ruff format', 'npm run test:app', 'npm run test:ui', 'node tests/packaged.cjs', 'python tests/run.py --full'];
    try {
        const done = run('');
        assert.ok(done.ok, done.text);
        const order = ['npm version 1.2.4', 'git commit', 'npm run dist', 'python build.py', ...tests, 'python release.py --hours 24', 'git push origin main', 'scp ', 'bash /tmp', 'git tag v1.2.4'].map((what) => done.asked.findIndex((line) => line.includes(what)));
        assert.ok(order.every((at, i) => at > (i ? order[i - 1] : -1)), JSON.stringify([order, done.asked], null, 1));
        const outside = (line) => /^scp|push|app-release|mktemp|bash|release\.py/.test(line);
        for (const fails of ['tests/run.py', 'test:ui']) {
            const r = run(fails);
            assert.deepEqual([r.ok, r.asked.filter(outside)], [false, []], fails);
        }
        const tried = run('', '-Try');
        assert.ok(tried.ok, tried.text);
        assert.deepEqual(tried.asked.filter((line) => /^(git|ssh|scp)|version|release\.py|guide/.test(line)), []);
        assert.ok(tests.every((what) => tried.asked.some((line) => line.includes(what))));
        assert.ok(run('', '-Hours', '0').asked.includes('python release.py --hours 0'));
    } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});
