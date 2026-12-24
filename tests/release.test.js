'use strict';

/* New versions of Studio over the internet (app/studio/release.js), against a server on this PC and with a key made for the test. The
   installer is never run: what would be started is only noted */
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const crypto = require('node:crypto');
const { EventEmitter } = require('node:events');
const fs = require('node:fs');
const http = require('node:http');
const os = require('node:os');
const path = require('node:path');
const { test } = require('node:test');
const { Updates, KEYS, readRelease } = require('../app/studio');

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

test('nothing that is not signed by us is ever fetched or run', async (t) => {
    const { web, started, updates } = await place(t);
    const good = signed(facts());
    const bad = [signed(facts(), pair()), { ...good, listed: good.listed.replace('1.1.0', '1.2.0') }, { listed: good.listed }, { ...good, sig: '00'.repeat(64) }, [], 'x',
        signed(facts({ kind: 'other' })), signed(facts({ file: '../../x.exe' })), signed(facts({ file: 'https://else/x.exe' })), signed(facts({ size: 2 ** 40 })), signed({ schema: 1, version: '9.0.0', files: {} })];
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
    const code = 'import sys; from pathlib import Path; sys.path[:0] = ["addon", "shared", "."]; import release; sys.stdout.buffer.write(release.notice(bytes.fromhex(sys.argv[1]), Path(sys.argv[2]), {"version": "1.1.0", "bundleRevision": 3}, "5.3.0"))';
    const made = JSON.parse(execFileSync('python', ['-c', code, secret, file], { cwd: ROOT, encoding: 'utf8' }));
    fs.rmSync(path.dirname(file), { recursive: true });
    assert.deepEqual(readRelease(made, { t: ours.hex }), facts({ file: path.basename(file), revision: 3 }));
    assert.throws(() => readRelease(made), (e) => e.code === 'signature');
});
