'use strict';

// The workspace (app/workspace) between an owner and members on this PC, over real network connections (127.0.0.1).

const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('crypto');
const fs = require('fs');
const https = require('https');
const os = require('os');
const path = require('path');
const ws = { ...require('../app/workspace/host'), ...require('../app/workspace/member'), ...require('../app/workspace/discovery'), ...require('../app/workspace/protocol'), ...require('../app/common/files') };

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'ybw '));
const put = (file, text) => { fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); return file; };
const sha = (data) => crypto.createHash('sha256').update(data).digest('hex');
const refused = (code) => (e) => e.code === code && Boolean(e.zh && e.en);

async function room(t, options = {}) {
    const folder = path.join(tmp(), 'workspace');
    const host = new ws.Host(folder, { port: 0, ...options });
    host.create('Room 1', 'Boss');
    await host.open();
    t.after(() => host.close());
    return host;
}

async function addTask(host, name = 'scene_1-1', video = true) {
    const { id, folder } = host.newFolder();
    put(path.join(folder, name, 'start.blend'), `blend ${name}`);
    put(path.join(folder, name, 'job.json'), '{}');
    put(path.join(folder, name, 'work', 'state.json'), 'private');
    if (video) put(path.join(folder, name, 'target', 'original.mp4'), Buffer.alloc(300e3, 7));
    await host.addTask(id, { package: name, title: name, video });
    return id;
}

async function member(host, name, code = host.state.code) {
    const m = new ws.Member(path.join(tmp(), 'member.json'), { pc: crypto.randomUUID() });
    await m.join({ host: '127.0.0.1', port: host.port, code, name });
    await m.sync({ name, doing: null });
    return m;
}

const finished = (name, data = 'PK zip', checked = true) => {
    const file = put(path.join(tmp(), name), data);
    return { file, size: Buffer.byteLength(data), sha256: sha(data), checked, score: 5 };
};
/** A connection as a member's Studio makes it, or (no member) with a key nobody knows */
const keyed = (m) => {
    const [who, token] = m ? m.state.token.split('.') : ['nobody', 'x'];
    return { agent: false, ciphers: 'ECDHE-PSK-CHACHA20-POLY1305', maxVersion: 'TLSv1.2', checkServerIdentity: () => undefined, pskCallback: () => ({ psk: Buffer.from(sha(token), 'hex'), identity: who }) };
};
const status = (host, id) => host.task(id).status;

test('join, claim, download, submit, return with notes, submit again, accept', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna', host.state.code.toLowerCase().replace(/(....)/, '$1-'));
    assert.deepEqual(anna.last.tasks.map((x) => [x.title, x.status, x.mine]), [['scene_1-1', 'available', false]]);
    const got = await anna.claim(id);
    assert.deepEqual(got.files.map((f) => f.rel), ['start.blend', 'job.json', 'target/original.mp4'], 'nobody\'s work/ is given out');
    const to = await anna.download({ id, ...got }, tmp());
    assert.equal(fs.readFileSync(path.join(to, 'start.blend'), 'utf8'), 'blend scene_1-1');
    assert.equal(fs.statSync(path.join(to, 'target', 'original.mp4')).size, 300e3);
    await anna.sync({ name: 'Anna B', doing: { task: id, busy: 'check', progress: 0.4, blender: true } });
    const [shown] = host.view('owner').members;
    assert.deepEqual([shown.name, shown.here, shown.doing.task, shown.doing.progress], ['Anna B', true, 'scene_1-1', 0.4]);
    anna.queue(id, finished('scene_1-1.zip'));
    assert.equal(await anna.sendWaiting(), null);
    assert.equal(status(host, id), 'submitted');
    assert.deepEqual(anna.state.waiting, {});
    host.giveBack(id, 'Hand clips');
    const notes = [];
    for (let i = 0; i < 2; i++) await anna.sync({ name: 'Anna', doing: null, onNotes: async (x) => notes.push(x.notes) });
    assert.deepEqual(notes, ['Hand clips'], 'told once');
    anna.queue(id, finished('scene_1-1-repair.zip', 'PK better'));
    assert.equal(await anna.sendWaiting(), null);
    host.accept(id);
    const [done] = host.accepted();
    assert.equal(path.basename(done.file), 'scene_1-1-repair.zip');
    assert.equal(fs.readFileSync(done.file, 'utf8'), 'PK better');
    assert.equal(fs.readdirSync(path.dirname(done.file)).length, 1, 'the version before is gone');
    const again = new ws.Host(host.folder, { port: 0 });
    assert.deepEqual([again.state.name, again.state.tasks[0].status, Object.keys(again.state.members).length], ['Room 1', 'accepted', 1], 'kept over a restart');
});

test('two claim at the same moment: one gets it, the other is told who has it', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const people = await Promise.all(['Anna', 'Ben', 'Cy'].map((n) => member(host, n)));
    const out = await Promise.allSettled(people.map((m) => m.claim(id)));
    assert.equal(out.filter((x) => x.status === 'fulfilled').length, 1);
    const winner = people[out.findIndex((x) => x.status === 'fulfilled')];
    const loser = people[out.findIndex((x) => x.status === 'rejected')];
    for (const x of out) if (x.status === 'rejected') assert.ok(refused('taken')(x.reason) && x.reason.en.includes(host.who(host.task(id).by)));
    await winner.claim(id); // asked again after a lost answer: still theirs
    await assert.rejects(loser.download({ id, package: 'scene_1-1', files: host.task(id).files }, tmp()), refused('not-yours'));
    host.release(id);
    await loser.claim(id);
    winner.queue(id, finished('scene_1-1.zip'));
    assert.equal((await winner.sendWaiting()).code, 'not-yours', 'the owner gave it to someone else');
    assert.deepEqual(winner.state.waiting, {});
    assert.equal(status(host, id), 'claimed');
});

test('the owner away: finished work waits, also over a restart, and is sent when the owner is back', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    const { port } = host;
    await host.close();
    anna.queue(id, finished('scene_1-1.zip'));
    assert.equal((await anna.sendWaiting()).code, 'network');
    anna.looked = Date.now();
    await anna.sync({ name: 'Anna', doing: null });
    assert.deepEqual([anna.online, anna.last.tasks.length], [false, 1], 'the list stays to be read');
    const later = new ws.Member(anna.file, { pc: anna.pc });
    host.first = port;
    host.answerSearches = async () => {};
    await host.open();
    assert.equal(await later.sendWaiting(), null);
    assert.equal(status(host, id), 'submitted');
    later.queue(id, finished('scene_1-1.zip'));
    assert.equal(await later.sendWaiting(), null, 'sent twice after a lost answer: no error, nothing doubled');
});

test('work that came, was returned, and is sent once more after a lost answer: it stays returned', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    const work = { ...finished('scene_1-1.zip'), round: 0 };
    anna.queue(id, work);
    assert.equal(await anna.sendWaiting(), null);
    host.giveBack(id, 'Hand clips');
    anna.queue(id, work); // the answer was lost: it is still in the list
    assert.equal(await anna.sendWaiting(), null);
    assert.deepEqual([status(host, id), host.task(id).notes, host.task(id).history.map((h) => h.what)], ['returned', 'Hand clips', ['claimed', 'submitted', 'returned']]);
    assert.deepEqual([anna.state.waiting, [...anna.returned]], [{}, [id]], 'it waits no more, and is not said to be submitted');
    anna.queue(id, { ...work, round: 1 }); // the person wants it so
    assert.equal(await anna.sendWaiting(), null);
    assert.deepEqual([status(host, id), [...anna.returned]], ['submitted', []]);
    host.accept(id);
    anna.queue(id, { ...work, round: 1 });
    assert.equal(await anna.sendWaiting(), null, 'accepted meanwhile: no error');
    assert.equal(status(host, id), 'accepted');
});

test('wrong codes: refused, then made to wait; a removed member is out', async (t) => {
    let now = 1e12;
    const host = await room(t, { now: () => now });
    for (let i = 0; i < 5; i++) await assert.rejects(member(host, 'X', 'AAAAAAAA'), refused('code'));
    await assert.rejects(member(host, 'X'), refused('code'), 'even with the right one');
    now += 61e3;
    const anna = await member(host, 'Anna');
    const id = await addTask(host);
    await anna.claim(id);
    host.removeMember(Object.keys(host.state.members)[0]);
    assert.equal(status(host, id), 'available');
    await assert.rejects(anna.claim(id), refused('out'));
    const text = JSON.stringify(host.state);
    assert.equal(text.includes(anna.pc) || text.includes(anna.state.token.split('.')[1]), false, 'neither the PC\'s number nor its key is kept');
});

test('a PC that goes on trying while it waits keeps nobody out for longer', async (t) => {
    let now = 1e12;
    const host = await room(t, { now: () => now });
    for (let i = 0; i < 5; i++) await assert.rejects(member(host, 'X', 'AAAAAAAA'), refused('code'));
    const ends = () => [...host.wrong].map(([key, w]) => [key, w.n, w.until]);
    const set = ends();
    assert.deepEqual(set.map(([, n, until]) => [n, until]), [[5, now + 60e3], [5, now + 60e3]], 'this PC, and all of them');
    for (const code of ['AAAAAAAA', host.state.code, 'BBBBBBBB']) {
        now += 15e3;
        await assert.rejects(member(host, 'X', code), refused('code'));
        assert.deepEqual(ends(), set, 'the wait ends when it was to end');
    }
    now += 16e3; // 61 seconds after the fifth wrong code, 16 after the last try
    const anna = await member(host, 'Anna');
    assert.equal(anna.last.tasks.length, 0);
    await assert.rejects(member(host, 'X', 'AAAAAAAA'), refused('code'));
    assert.deepEqual(ends().map(([, n]) => n), [1, 1], 'counted from one again');
});

test('the same PC joins again and still has its tasks', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    const again = new ws.Member(path.join(tmp(), 'm.json'), { pc: anna.pc });
    await again.join({ host: '127.0.0.1', port: host.port, code: host.state.code, name: 'Anna' });
    await again.sync({ name: 'Anna', doing: null });
    assert.equal(again.last.tasks[0].mine, true);
});

test('work that is cut off, damaged or not checked is never taken', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const free = await addTask(host, 'free-1', false);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    await anna.claim(free);
    anna.queue(id, { ...finished('scene_1-1.blend', 'BLENDER', false) });
    assert.equal((await anna.sendWaiting()).code, 'unchecked', 'a task with a video needs its final check');
    assert.equal(id in anna.state.waiting, false, 'it can never be taken like this, so it is not sent again and again');
    const send = (headers, data, end) => new Promise((resolve) => {
        const req = https.request({ ...keyed(anna), host: '127.0.0.1', port: host.port, method: 'PUT', path: `/submit?task=${id}&sha256=${sha('whole')}&checked=1&name=..%5C..%5Cx.zip`, headers: { 'x-ybstudio': 2, authorization: `Bearer ${anna.state.token}`, ...headers } });
        req.on('response', (res) => { res.resume(); resolve(res.statusCode); });
        req.on('error', () => resolve(0));
        req.write(data);
        if (end) req.end(); else setTimeout(() => req.destroy(), 50);
    });
    assert.equal(await send({ 'content-length': 5 }, 'other', true), 409);
    assert.equal(await send({ 'content-length': 5 }, 'wh', false), 0);
    await new Promise((r) => setTimeout(r, 100));
    assert.equal(status(host, id), 'claimed');
    assert.deepEqual(fs.readdirSync(path.join(host.folder, 'sent', id)), [], 'nothing half is left');
    assert.equal(await send({ 'content-length': 5 }, 'whole', true), 200);
    assert.deepEqual(fs.readdirSync(path.join(host.folder, 'sent', id)), ['scene_1-1.zip'], 'the owner\'s PC names the file');
    anna.queue(free, finished('free-1.blend', 'BLENDER', false));
    assert.equal(await anna.sendWaiting(), null);
    assert.equal(host.task(free).sent.checked, false);
});

test('strangers get nothing: no web page, no key, no file outside a task', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const get = (where, headers = {}, m = null) => new Promise((resolve) => {
        https.get({ ...keyed(m), host: '127.0.0.1', port: host.port, path: where, headers }, (res) => { res.resume(); resolve(res.statusCode); }).on('error', () => resolve(0));
    });
    assert.equal(await get(`/file?task=${id}&n=0`), 0, 'no key: not even an answer');
    const anna = await member(host, 'Anna');
    assert.equal(await get(`/file?task=${id}&n=0`, {}, anna), 401);
    assert.equal(await get(`/file?task=${id}&n=0`, { 'x-ybstudio': '2', authorization: 'Bearer __proto__.x' }, anna), 401);
    assert.equal(await get('/', { 'x-ybstudio': '9' }, anna), 409, 'another version is said');
    const mine = { 'x-ybstudio': '2', authorization: `Bearer ${anna.state.token}` };
    assert.equal(await get(`/file?task=${id}&n=0`, mine, anna), 409, 'not claimed');
    await anna.claim(id);
    assert.equal(await get(`/file?task=${id}&n=..%2F..%2Fstate.json`, mine, anna), 409);
    await assert.rejects(anna.download({ id, package: 'scene_1-1', files: [{ rel: '../../x', size: 1, sha256: sha('') }] }, tmp()), refused('broken'));
    assert.equal(JSON.stringify(anna.last).includes(host.state.code), false, 'only the owner sees the code');
});

test('the same file added twice makes two tasks, and that is said', async (t) => {
    const host = await room(t);
    const add = async (name, source) => {
        const { id, folder } = host.newFolder();
        put(path.join(folder, name, 'start.blend'), 'blend');
        return host.addTask(id, { package: name, title: 'walk', video: false, source });
    };
    assert.deepEqual([await add('walk_a-1', 'aa'), await add('walk_b-1', 'aa'), await add('walk_c-1', 'cc'), await add('walk_d-1', undefined)], ['', 'walk', '', '']);
    assert.equal(host.state.tasks.length, 4, 'it may be meant: nothing is refused');
    assert.equal('source' in host.view('owner').tasks[0], false);
});

test('found by searching the network, and by a typed address', async (t) => {
    const host = new ws.Host(path.join(tmp(), 'workspace'), { port: 48910 });
    host.create('Room\u202e 7', 'Boss');
    await host.open();
    t.after(() => host.close());
    const [found] = await ws.find({ port: 48910, wait: 600, to: ['127.0.0.1'] });
    assert.deepEqual({ ...found, id: 0 }, { id: 0, name: 'Room 7', owner: 'Boss', host: '127.0.0.1', port: 48910 });
    assert.deepEqual(ws.readAddress(' 192.168.1.5 '), { host: '192.168.1.5', port: ws.PORT });
    assert.deepEqual(ws.readAddress('10.0.0.2:47811'), { host: '10.0.0.2', port: 47811 });
    for (const bad of ['', 'http://x', '1.2.3.4:99999']) assert.throws(() => ws.readAddress(bad), refused('address'));
});

// ---------- The workspace joined to the shots on this PC (app/workspace/session.js), with a stand-in for studio.py ----------

const session = require('../app/workspace/session');
/** Asks nothing of the real network */
class Session extends session.Session { constructor(root, how) { super(root, { search: async () => [], ...how }); } }

async function studio(t, port, name) {
    const root = tmp();
    const asked = [];
    const ask = async (args) => {
        asked.push(args);
        const [what, a, b] = args;
        if (what === 'make-task') {
            if (/alone/.test(a) && !args.includes('--without')) return { ok: true, need_video: true };
            put(path.join(b, 'scene_1-1', 'start.blend'), 'blend');
            return { ok: true, package: 'scene_1-1', title: 'Scene', video: !args.includes('--without') };
        }
        if (what === 'take-task') {
            if (ask.full) return { ok: false, zh: '满', en: 'Full' };
            fs.cpSync(a, path.join(root, 'jobs', path.basename(a)), { recursive: true });
        }
        if (what === 'submission') return { ok: true, ...finished(`${a}.zip`, ask.work), saved: ask.saved };
        if (what === 'review') put(path.join(root, 'jobs', a, 'review', 'notes.txt'), fs.readFileSync(b, 'utf8'));
        return { ok: true };
    };
    Object.assign(ask, { work: 'PK zip', saved: 0 }); // what is finished here, and when it was saved
    const said = [];
    const news = [];
    const about = []; // how the task stood that each piece of news is about
    const s = new Session(root, { ask, port, onSaid: (e) => said.push(e.en), onNews: (e) => { news.push(e.en); about.push(e.about ? e.about.status : ''); }, mayCheck: () => Boolean(ask.free) });
    await s.setName(name);
    t.after(() => s.stop());
    const at = (...rel) => path.join(root, 'jobs', 'scene_1-1', ...rel);
    return Object.assign(s, { asked, said, news, about, at, fake: ask });
}

test('a claimed task becomes a shot here; Finish and submit in Blender sends it; the owner\'s notes come to the shot', async (t) => {
    const boss = await studio(t, 48930, 'Boss');
    const anna = await studio(t, 48930, 'Anna');
    await boss.create('Room');
    assert.deepEqual(await boss.addTask('C:/alone.blend'), { need_video: true, guess: '' });
    await boss.addTask('C:/Scene.blend');
    await assert.rejects(boss.addTask('C:/Scene.blend'), refused('there'));
    const [task] = boss.view().tasks;
    await anna.join({ address: `127.0.0.1:${boss.host.port}`, code: boss.view().code });
    anna.fake.full = true;
    await assert.rejects(anna.claim(task.id), (e) => e.en === 'Full');
    assert.equal(boss.view().tasks[0].status, 'available', 'could not be used here: free again');
    anna.fake.full = false;
    await anna.tick();
    await anna.claim(task.id);
    assert.equal(fs.existsSync(anna.at('work', 'workspace.json')), true, 'Blender shows Finish and submit');
    await anna.tick();
    put(anna.at('work', 'submit-request.json'), '{}');
    await anna.tick();
    await anna.tick();
    assert.deepEqual([boss.view().tasks[0].status, anna.said], ['submitted', []]);
    assert.equal(fs.existsSync(anna.at('work', 'workspace.json')), false);
    assert.equal(json(anna.at('work', 'submit-result.json')).state, 'sent');
    await assert.rejects(boss.giveBack(task.id, '  '), /Write what/);
    await boss.giveBack(task.id, 'Hand clips');
    await anna.tick();
    assert.equal(fs.readFileSync(anna.at('review', 'notes.txt'), 'utf8'), 'Hand clips');
    assert.equal(fs.existsSync(anna.at('work', 'workspace.json')), true);
    assert.equal(fs.existsSync(anna.at('work', 'submit-result.json')), false, 'Blender does not say Submitted of returned work');
    anna.fake.work = 'PK better';
    await anna.submit(task.id);
    boss.host.accept(task.id);
    assert.equal(JSON.parse(fs.readFileSync(boss.exportItems(), 'utf8'))[0].title, 'Scene');
    await anna.leave();
    assert.deepEqual([boss.view().tasks[0].by, boss.view().members, anna.view().role], ['Anna', [], null], 'whose work it was stays');
    await boss.closeWorkspace();
    assert.equal(boss.view().mineBefore, 'Room');
    await boss.create('Room 2');
    assert.equal(boss.view().tasks[0].status, 'accepted', 'opened again with its tasks');
});

const noDisk = Object.assign(new Error('full'), { code: 'full', zh: '满', en: 'full' });
const json = (file) => JSON.parse(fs.readFileSync(file, 'utf8'));

test('that work passed is only what the other PC says, until the owner\'s PC has looked at it', async (t) => {
    const boss = await studio(t, 48990, 'Boss');
    await boss.create('Room');
    const id = await addTask(boss.host);
    const anna = await member(boss.host, 'Anna');
    const look = () => boss.view().tasks[0].sent.look;
    const answers = [{ ok: true, whole: false, video: '', zh: '不是 ZIP', en: 'No ZIP' }, { ok: false, zh: '不行', en: 'Cannot' }];
    const real = boss.ask;
    boss.ask = async (args, signal) => {
        if (!/-submission$/.test(args[0])) return real(args, signal);
        boss.asked.push(args);
        const r = answers.shift();
        if (!r.ok) throw Object.assign(new Error(r.en), r);
        return r;
    };
    await anna.claim(id);
    anna.queue(id, finished('scene_1-1.zip', 'I passed, score 5')); // checked: true, as it says itself
    await anna.sendWaiting();
    assert.equal(look(), undefined, 'nobody looked yet');
    await boss.tick();
    const task = boss.host.task(id);
    assert.deepEqual(boss.asked.at(-1), ['look-submission', boss.host.sentFile(task), 'scene_1-1', sha(Buffer.alloc(300e3, 7))]);
    assert.deepEqual([look().whole, look().en], [false, 'No ZIP']);
    assert.match(boss.news.at(-1), /problem.*scene_1-1.*No ZIP/);
    await anna.sync({ name: 'Anna', doing: null });
    assert.equal(anna.last.tasks[0].sent.look, undefined, 'the owner\'s own business');
    boss.host.giveBack(id, 'Again');
    anna.queue(id, finished('scene_1-1.zip', 'PK two'));
    await anna.sendWaiting();
    assert.equal(look(), undefined, 'new work: nothing is known of it');
    const asked = boss.asked.length;
    await boss.tick();
    await boss.tick();
    assert.deepEqual([look(), boss.asked.length - asked], [undefined, 1], 'could not be told: not asked every four seconds');
    answers.push({ ok: true, whole: true, video: 'same', passed: true, score: 4 });
    assert.equal((await boss.recheck(id)).passed, true);
    assert.deepEqual([look().passed, look().score], [true, 4]);
    boss.host.accept(id);
    assert.equal(boss.host.accepted()[0].sha256, sha('PK two'), 'an export can tell whether the file is still that one');
});

test('a workspace that cannot be written closed stays open; an emptied name is not taken', async (t) => {
    const boss = await studio(t, 49000, 'Boss');
    await boss.create('Room');
    await boss.setName('  ');
    assert.equal(boss.pc.name, 'Boss');
    const { host } = boss;
    host.save = () => { throw new Error('disk'); };
    await assert.rejects(boss.closeWorkspace(), /disk/);
    assert.equal(boss.host, host);
    delete host.save;
    host.state.closed = false;
    await boss.closeWorkspace();
    assert.equal(boss.host, null);
});

test('one task the owner\'s PC does not take keeps nothing else back, and is not offered again at once', async (t) => {
    const host = await room(t);
    const [a, b] = [await addTask(host, 'aa-1'), await addTask(host, 'bb-1')];
    const anna = await member(host, 'Anna');
    await anna.claim(a);
    await anna.claim(b);
    const submit = host.submit.bind(host);
    let tries = 0;
    host.submit = async (id, ...more) => { if (id === a) { tries++; throw noDisk; } return submit(id, ...more); };
    anna.queue(a, finished('aa-1.zip'));
    anna.queue(b, finished('bb-1.zip'));
    const e = await anna.sendWaiting();
    assert.deepEqual([e.code, e.quiet, status(host, b)], ['full', false, 'submitted']);
    for (let i = 0; i < 4; i++) assert.equal(await anna.sendWaiting(), null);
    assert.equal(tries, 1);
    anna.retry.get(a).at = 0;
    assert.equal((await anna.sendWaiting()).quiet, true, 'said once');
    host.submit = submit;
    anna.queue(a, anna.state.waiting[a]);
    assert.equal(await anna.sendWaiting(), null, 'pressed again: at once');
    assert.equal(status(host, a), 'submitted');
});

test('what cannot be written did not happen; a file held for a moment is written all the same', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const { renameSync } = fs;
    fs.renameSync = () => { throw Object.assign(new Error('EPERM'), { code: 'EPERM' }); };
    try { assert.throws(() => host.claim(id, 'owner'), refused('disk')); } finally { fs.renameSync = renameSync; }
    assert.equal(status(host, id), 'available');
    host.claim(id, 'owner');
    let held = 3;
    fs.renameSync = (...a) => { if (held-- > 0) throw Object.assign(new Error('EBUSY'), { code: 'EBUSY' }); return renameSync(...a); };
    try { host.rename({ name: 'Later' }); } finally { fs.renameSync = renameSync; }
    assert.deepEqual([ws.readJson(host.file).name, ws.readJson(host.file).tasks[0].status], ['Later', 'claimed']);
});

test('a removed member is told so, cannot join with the old key, and their returned work is free for others', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    anna.queue(id, finished('scene_1-1.zip'));
    assert.equal(await anna.sendWaiting(), null);
    host.removeMember(Object.keys(host.state.members)[0]);
    await anna.sync({ name: 'Anna', doing: null });
    assert.deepEqual([anna.online, anna.out], [false, true]);
    const join = await new Promise((resolve) => {
        const req = https.request({ ...keyed(anna), host: '127.0.0.1', port: host.port, method: 'POST', path: '/join', headers: { 'x-ybstudio': 2 } }, (res) => { res.resume(); resolve(res.statusCode); });
        req.end(JSON.stringify({ pc: anna.pc, name: 'Anna' }));
    });
    assert.equal(join, 403, 'without the code');
    host.giveBack(id, 'Hand clips');
    assert.deepEqual([status(host, id), host.task(id).by, host.task(id).notes], ['available', null, 'Hand clips']);
    const ben = await member(host, 'Ben');
    assert.equal((await ben.claim(id)).notes, 'Hand clips', 'who goes on with it knows what to change');
});

test('a PC that only pretends to be the owner\'s gets no member\'s key', async (t) => {
    const host = await room(t);
    const anna = await member(host, 'Anna');
    const other = await room(t);
    anna.state.port = other.port;
    let asked = 0;
    other.answer = () => { asked++; };
    anna.looked = Date.now();
    await anna.sync({ name: 'Anna', doing: null });
    assert.deepEqual([anna.error.code, asked], ['strange', 0]);
});

test('a download that broke goes on where it ended, and can be stopped', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    const got = await anna.claim(id);
    const to = tmp();
    const at = (rel) => path.join(to, 'scene_1-1', rel);
    const n = got.files.findIndex((f) => f.rel === 'target/original.mp4');
    put(at('target/original.mp4.part'), Buffer.alloc(200e3, 7));
    let sent = 0;
    const answer = host.answer.bind(host);
    host.answer = (req, res) => { res.on('finish', () => { if (req.url.includes(`n=${n}`)) sent += Number(res.getHeader('content-length') || 100e3); }); return answer(req, res); };
    const seen = [];
    await anna.download({ id, ...got }, to, (p) => seen.push(p));
    assert.deepEqual([sent, seen.at(-1), sha(fs.readFileSync(at('target/original.mp4')))], [100e3, 100, got.files[n].sha256]);
    fs.rmSync(at('start.blend'));
    put(at('start.blend.part'), 'wrong');
    await assert.rejects(anna.download({ id, ...got }, to), refused('broken'));
    await anna.download({ id, ...got }, to);
    assert.equal(fs.readFileSync(at('start.blend'), 'utf8'), 'blend scene_1-1');
    fs.rmSync(at('start.blend'));
    await assert.rejects(anna.download({ id, ...got }, to, () => {}, AbortSignal.abort()), (e) => e.cancelled === true);
});

test('a task kept for one member, with a date; and what happened to it', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const [anna, ben] = [await member(host, 'Anna'), await member(host, 'Ben')];
    const annaId = Object.entries(host.state.members).find(([, m]) => m.name === 'Anna')[0];
    host.setTask(id, { for: annaId, due: '2027-01-05', urgent: true, title: 'Kitchen' });
    await assert.rejects(ben.claim(id), refused('kept'));
    await anna.sync({ name: 'Anna', doing: null });
    const [seen] = anna.last.tasks;
    assert.deepEqual([seen.forMe, seen.for, seen.due, seen.urgent, seen.title, 'forId' in seen], [true, 'Anna', '2027-01-05', true, 'Kitchen', false]);
    host.setTask(id, { due: 'soon' });
    assert.equal(host.task(id).due, '');
    await anna.claim(id);
    anna.queue(id, finished('scene_1-1.zip'));
    await anna.sendWaiting();
    host.giveBack(id, 'Feet float');
    assert.deepEqual(host.view('owner').tasks[0].history.map((h) => [h.what, h.by, h.notes]), [['claimed', 'Anna', undefined], ['submitted', 'Anna', undefined], ['returned', 'Boss', 'Feet float']]);
    host.removeMember(annaId);
    assert.equal(host.task(id).for, null);
});

test('news for both; unsaved work is not sent; the tasks are there while the owner is off; a removed member starts again', async (t) => {
    const boss = await studio(t, 48950, 'Boss');
    const anna = await studio(t, 48950, 'Anna');
    await boss.create('Room');
    await boss.addTask('C:/Scene.blend');
    const [{ id, package: shot }] = boss.view().tasks;
    const where = { address: `127.0.0.1:${boss.host.port}`, code: boss.view().code };
    await anna.join(where);
    boss.host.setTask(id, { for: boss.view().members[0].id });
    await anna.tick();
    await anna.claim(id);
    const beat = (unsaved) => put(path.join(anna.root, 'tmp', 'studio-status.json'), JSON.stringify({ at: new Date().toISOString(), shot, unsaved }));
    beat(true);
    await assert.rejects(anna.submit(id), /not saved/);
    beat(false);
    assert.deepEqual(await anna.submit(id), {});
    assert.equal(json(anna.at('work', 'submit-result.json')).state, 'sent');
    await boss.giveBack(id, 'Again');
    const write = anna.notes;
    anna.notes = async () => { throw new Error('held'); };
    for (let i = 0; i < 4; i++) await anna.tick();
    assert.equal(anna.said.length, 1, 'said once');
    anna.notes = write;
    anna.member.retry.clear();
    await anna.tick();
    assert.equal(anna.member.state.notes[id], 1);
    assert.deepEqual(boss.news, ['Anna submitted “Scene”.']);
    assert.deepEqual(anna.news, ['The owner kept “Scene” for you.', '“Scene” was returned: Again']);
    assert.deepEqual([boss.about, anna.about], [['submitted'], ['available', 'returned']], 'so that it goes when the task went on');
    await boss.stop();
    anna.fake.work = 'PK better';
    assert.deepEqual(await anna.submit(id), { waiting: true });
    assert.equal(json(anna.at('work', 'submit-result.json')).state, 'waiting');
    await anna.stop();
    const later = new Session(anna.root, { ask: async () => ({ ok: true }), port: 48950 });
    t.after(() => later.stop());
    await later.start();
    let v = later.view();
    assert.deepEqual([v.online, v.known, v.tasks.length, v.waiting], [false, true, 1, [id]]);
    const [m] = boss.view().members;
    boss.host.removeMember(m.id);
    await boss.host.open();
    later.member.state.port = boss.host.port;
    await later.tick();
    v = later.view();
    assert.deepEqual([v.out, v.tasks, v.waiting], [true, [], []]);
    assert.equal(fs.existsSync(anna.at('work', 'workspace.json')), false, 'Blender no longer offers to submit');
    await later.join({ ...where, address: `127.0.0.1:${boss.host.port}` });
    assert.deepEqual([later.view().out, later.view().tasks.length], [false, 1]);
    await Promise.all([later.tick(), later.leave()]);
    assert.equal(later.view().role, null, 'left while it asked');
});

test('a task whose files are gone at the owner\'s, and a task the owner removes, are said in words', async (t) => {
    const boss = await studio(t, 48970, 'Boss');
    const anna = await studio(t, 48970, 'Anna');
    await boss.create('Room');
    await boss.addTask('C:/Scene.blend');
    const [{ id, package: shot }] = boss.view().tasks;
    await anna.join({ address: `127.0.0.1:${boss.host.port}`, code: boss.view().code });
    await anna.tick();
    const start = path.join(boss.host.folder, 'tasks', id, shot, 'start.blend');
    fs.renameSync(start, `${start}.away`);
    await assert.rejects(anna.claim(id), refused('lost'));
    fs.renameSync(`${start}.away`, start);
    await anna.claim(id);
    await anna.tick();
    boss.host.removeTask(id);
    await anna.tick();
    await anna.tick();
    assert.deepEqual(anna.news, ['The owner removed the task “Scene”. Your files stay on this PC.'], 'once');
    assert.ok(fs.existsSync(anna.at('start.blend')));
});

test('a new submission that cannot be put in place leaves the one before whole; the next try takes its place', async (t) => {
    const host = await room(t);
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    await anna.claim(id);
    anna.queue(id, finished('scene_1-1.zip', 'first'));
    assert.equal(await anna.sendWaiting(), null);
    host.giveBack(id, 'Again');
    const folder = path.join(host.folder, 'sent', id);
    const kept = () => fs.readFileSync(host.sentFile(host.task(id)), 'utf8');
    const { renameSync } = fs;
    t.after(() => { fs.renameSync = renameSync; });
    // the new file cannot be put in its place; it can, and then the list cannot be written
    for (const broken of [(from) => /\.in-[0-9a-f]+$/.test(from), (from, to) => to === host.file]) {
        fs.renameSync = (from, to) => { if (broken(String(from), String(to))) throw Object.assign(new Error('no'), { code: 'EIO' }); return renameSync(from, to); };
        anna.queue(id, finished('scene_1-1.zip', 'second'));
        assert.ok(await anna.sendWaiting());
        fs.renameSync = renameSync;
        assert.deepEqual([status(host, id), host.task(id).notes, kept()], ['returned', 'Again', 'first']);
        assert.equal(sha(kept()), host.task(id).sent.sha256);
        assert.deepEqual(fs.readdirSync(folder), ['scene_1-1.zip'], 'nothing half is left');
    }
    anna.queue(id, finished('scene_1-1.zip', 'second'));
    assert.equal(await anna.sendWaiting(), null);
    assert.deepEqual([status(host, id), kept(), path.basename(host.sentFile(host.task(id))), fs.readdirSync(folder).length], ['submitted', 'second', 'scene_1-1.zip', 1]);
    host.giveBack(id, 'Once more');
    anna.queue(id, finished('scene_1-1.zip', 'third'));
    assert.equal(await anna.sendWaiting(), null);
    assert.deepEqual([kept(), fs.readdirSync(folder)], ['third', ['scene_1-1.zip']]);
    host.accept(id);
    assert.equal(fs.readFileSync(host.accepted()[0].file, 'utf8'), 'third');
});

test('task files gone at the owner\'s: the task is free again, the owner is told which one, and it works again once they are back', async (t) => {
    const news = [];
    const host = await room(t, { onNews: (n) => news.push(n) });
    const id = await addTask(host);
    const anna = await member(host, 'Anna');
    const ben = await member(host, 'Ben');
    const got = await anna.claim(id);
    const video = path.join(host.folder, 'tasks', id, 'scene_1-1', 'target', 'original.mp4');
    fs.renameSync(video, `${video}.away`);
    // lost while it is fetched: an older Studio shows the words that come with the answer, and sees a free task as ever
    await assert.rejects(anna.download({ id, ...got }, tmp()), refused('lost'));
    const [seen] = host.view('owner').tasks;
    assert.deepEqual([seen.status, seen.by, seen.lost, seen.history.at(-1).what, seen.history.at(-1).by], ['available', '', true, 'lost', 'Anna']);
    assert.equal(news.length, 1);
    assert.match(news[0].en, /“scene_1-1”.*Anna/);
    assert.match(news[0].zh, /“scene_1-1”/);
    assert.deepEqual(news[0].about, { id, status: 'available' });
    // lost before it is claimed: nobody gets stuck with it, and the owner is not told again and again
    await assert.rejects(ben.claim(id), refused('lost'));
    assert.throws(() => host.claim(id, 'owner'), refused('lost'));
    assert.deepEqual([status(host, id), news.length], ['available', 1]);
    await ben.sync({ name: 'Ben', doing: null });
    assert.deepEqual([ben.last.tasks[0].status, ben.last.tasks[0].lost], ['available', true]);
    assert.equal(new ws.Host(host.folder, { port: 0 }).view('owner').tasks[0].lost, true, 'also after a restart');
    fs.renameSync(`${video}.away`, video);
    await ben.download({ id, ...await ben.claim(id) }, tmp());
    assert.deepEqual([status(host, id), host.view('owner').tasks[0].lost], ['claimed', false]);
    // whoever has the files already goes on with them, whatever becomes of the owner's
    fs.rmSync(video);
    await assert.rejects(anna.claim(id), refused('taken'));
    assert.equal(status(host, id), 'claimed');
    ben.queue(id, finished('scene_1-1.zip'));
    assert.equal(await ben.sendWaiting(), null);
    assert.equal(status(host, id), 'submitted');
});

test('the same workspace open on another PC too: it is said once, and nobody is locked out', async (t) => {
    const boss = await studio(t, 49060, 'Boss');
    let found = () => [];
    boss.search = async () => found();
    await boss.create('Room');
    const { id } = boss.host.state;
    const at = (host, more) => ({ id, name: 'Room', owner: 'Boss', host, port: boss.host.port, ...more });
    found = () => [at('127.0.0.1'), at('192.0.2.8', { id: 'other' })]; // this very one, and another workspace
    await boss.lookForTwin();
    assert.deepEqual(boss.said, []);
    found = () => [at('127.0.0.1'), at('192.0.2.7')];
    await boss.lookForTwin();
    await boss.lookForTwin();
    assert.equal(boss.said.length, 1);
    assert.match(boss.said[0], /open on another PC too \(192\.0\.2\.7\)/);
    assert.equal(boss.view().role, 'owner', 'it stays open');
    // each PC answers for itself: the first answer must not hide the other
    const copy = new ws.Host(path.join(tmp(), 'workspace'), { port: 49064 });
    copy.create('Room', 'Boss');
    copy.state.id = id;
    await copy.open();
    t.after(() => copy.close());
    const all = await ws.find({ port: 49064, wait: 600, to: ['127.0.0.1'], every: true });
    assert.deepEqual(all.map((w) => [w.id, w.port]), [[id, copy.port]]);
});

test('accepted work does not seem to be sent back still, also when the workspace was left', async (t) => {
    const { boss, anna, id } = await pair(t, 49070);
    const done = anna.at('work', 'accepted.json');
    await anna.submit(id);
    await boss.giveBack(id, 'Hand');
    await anna.tick();
    assert.equal(fs.existsSync(done), false);
    anna.fake.work = 'PK better';
    await anna.submit(id);
    boss.host.accept(id);
    await anna.tick();
    assert.equal(fs.existsSync(done), true);
    await anna.leave();
    assert.equal(fs.existsSync(done), true);
});

test('a workspace that could not open is opened by hand, and then hears Blender too', async (t) => {
    const first = await studio(t, 48970, 'Boss');
    await first.create('Room');
    await first.stop();
    const { open } = ws.Host.prototype;
    ws.Host.prototype.open = async () => { throw Object.assign(new Error('busy'), { zh: '忙', en: 'busy' }); };
    const again = new Session(first.root, { ask: async () => ({ ok: true }), port: 48970 });
    t.after(() => again.stop());
    try { await assert.rejects(again.start(), /busy/); } finally { ws.Host.prototype.open = open; }
    await again.create('Room');
    assert.ok(again.timer);
});

test('a state file of the wrong shape: the version before is used; with neither, new tasks never take the place of old files', async (t) => {
    const host = await room(t);
    await addTask(host);
    const file = path.join(host.folder, 'state.json');
    const good = fs.readFileSync(file, 'utf8');
    for (const bad of ['', 'null', '5', '[]', '{}', '{"tasks":[]}', good.replace(/"tasks":/, '"other":'), good.replace(/"package": "scene_1-1"/, '"package": "../x"')]) {
        fs.writeFileSync(file, bad);
        fs.writeFileSync(`${file}.bak`, good);
        const again = new ws.Host(host.folder, { port: 0 });
        assert.deepEqual([again.view('owner').tasks.length, ws.Host.nameOf(host.folder)], [1, 'Room 1'], bad);
        fs.writeFileSync(`${file}.bak`, bad);
        assert.deepEqual([new ws.Host(host.folder, { port: 0 }).state, ws.Host.nameOf(host.folder)], [null, ''], bad);
    }
    put(path.join(host.folder, 'sent', 't7', 'scene_1-1.zip'), 'work');
    const boss = new Session(path.dirname(host.folder), { ask: async () => ({ ok: true }), port: 48980 });
    t.after(() => boss.stop());
    await assert.rejects(boss.start(), /damaged/);
    await boss.setName('Boss');
    await boss.create('Room 2');
    assert.equal(boss.host.newFolder().id, 't8');
    assert.equal(fs.readFileSync(path.join(host.folder, 'tasks', 't1', 'scene_1-1', 'start.blend'), 'utf8'), 'blend scene_1-1');
});

test('damaged settings of a member: nothing breaks, and the PC keeps its own number', async (t) => {
    const root = tmp();
    const at = (name) => path.join(root, 'app', 'settings', name);
    const make = () => new Session(root, { ask: async () => ({ ok: true }), port: 48990 });
    const first = make();
    await first.setName('Anna');
    fs.writeFileSync(at('pc.json'), '[1]');
    assert.equal(make().pc.id, first.pc.id);
    for (const [bad, role] of [['{"token":"x"}', null], ['[]', null], ['{"token":"a.b","host":"127.0.0.1","port":1,"id":"1","name":"R","waiting":[],"notes":5}', 'member']]) {
        put(at('workspace.json'), bad);
        const s = make();
        t.after(() => s.stop());
        await s.start();
        assert.equal(s.view().role, role, bad);
        assert.deepEqual(s.view().waiting || [], []);
    }
});

test('an owner\'s PC that sends nonsense: no file outside its place, no endless errors', async (t) => {
    const boss = await studio(t, 49000, 'Boss');
    const anna = await studio(t, 49000, 'Anna');
    await boss.create('Room');
    await boss.addTask('C:/Scene.blend');
    await anna.join({ address: `127.0.0.1:${boss.host.port}`, code: boss.view().code });
    const [good] = boss.host.view('owner').tasks;
    const bad = { ...good, mine: true, status: 'returned', notes: 'x', round: 1 };
    let answer = null;
    boss.host.view = () => answer;
    for (const last of [5, [], {}, { tasks: 5 }, { tasks: null }]) {
        answer = last;
        await anna.tick();
        assert.equal(anna.view().online, false, JSON.stringify(last));
        assert.equal(anna.view().tasks.length, 1, 'what was known stays');
    }
    answer = { role: 'owner', tasks: [null, 5, { ...bad, package: '../../out' }, { ...bad, package: 5 }, { ...bad, id: '../../../t1' }, { ...bad, id: 7 }, { ...good, title: 5, notes: 7, history: 'x', sent: 4 }], members: [null, { name: 5, doing: 3 }] };
    await anna.tick();
    assert.deepEqual([anna.view().tasks.map((x) => [x.id, x.package, x.title]), anna.view().role, anna.said], [[[good.id, 'scene_1-1', '5']], 'member', []]);
    assert.deepEqual(anna.asked.filter(([what]) => what === 'review'), []);
});

/** An owner and a member with a claimed task */
async function pair(t, port) {
    const boss = await studio(t, port, 'Boss');
    const anna = await studio(t, port, 'Anna');
    await boss.create('Room');
    await boss.addTask('C:/Scene.blend');
    const [{ id }] = boss.view().tasks;
    const where = { address: `127.0.0.1:${boss.host.port}`, code: boss.view().code };
    await anna.join(where);
    await anna.claim(id);
    await anna.tick();
    return { boss, anna, id, where };
}

test('a return is not undone by the same work that still waited, and Blender does not say it was submitted', async (t) => {
    const { boss, anna, id } = await pair(t, 49330);
    const { member: m } = anna;
    const { queue } = m;
    let work;
    m.queue = (...args) => { [, work] = args; return queue.apply(m, args); };
    await anna.submit(id);
    await boss.giveBack(id, 'Hand clips');
    queue.call(m, id, work); // as after a lost answer
    await anna.tick();
    assert.deepEqual([boss.view().tasks[0].status, boss.view().tasks[0].notes, m.state.waiting], ['returned', 'Hand clips', {}]);
    assert.equal(fs.existsSync(anna.at('work', 'submit-result.json')), false);
    assert.equal(anna.asked.filter(([what]) => what === 'review').length, 1, 'the notes reach the shot, once');
    assert.deepEqual(await anna.submit(id, { again: true }), {});
    assert.equal(boss.view().tasks[0].status, 'submitted');
});

test('work that was returned is not sent again as it was, unless the person says so', async (t) => {
    const { boss, anna, id } = await pair(t, 49010);
    await anna.submit(id);
    await boss.giveBack(id, 'Hand clips');
    await anna.tick();
    await assert.rejects(anna.submit(id), refused('unchanged'));
    assert.deepEqual([boss.view().tasks[0].status, boss.view().tasks[0].notes], ['returned', 'Hand clips'], 'the request still stands');
    assert.equal(fs.existsSync(anna.at('work', 'submit-result.json')), false, 'the window asks: nothing failed');
    put(anna.at('work', 'submit-request.json'), '{}');
    await anna.tick();
    assert.equal(json(anna.at('work', 'submit-result.json')).state, 'failed', 'Blender says why');
    assert.match(anna.said.at(-1), /Nothing was saved since/);
    // checked once more without any change: another ZIP of the same work. This PC's own clock tells, not the owner's
    Object.assign(anna.fake, { work: 'PK packed again', saved: anna.member.state.sent[id].at - 1000 });
    boss.host.task(id).sent.at = 0;
    await assert.rejects(anna.submit(id), refused('unchanged'));
    delete anna.member.last.tasks[0].sent; // an owner's Studio of before does not say what it has
    await assert.rejects(anna.submit(id), refused('unchanged'));
    assert.deepEqual(await anna.submit(id, { again: true }), {});
    await boss.giveBack(id, 'Really');
    await anna.tick();
    anna.fake.saved = Date.now() + 1000;
    anna.fake.work = 'PK fixed';
    await anna.submit(id);
    assert.deepEqual([boss.view().tasks[0].status, fs.readFileSync(boss.host.sentFile(boss.host.task(id)), 'utf8')], ['submitted', 'PK fixed']);
    boss.host.accept(id);
    await anna.tick();
    await anna.tick();
    assert.deepEqual(Object.keys(anna.member.state.sent), [id], 'kept as long as the task is theirs');
    boss.host.removeTask(id);
    await anna.tick();
    assert.deepEqual(anna.member.state.sent, {});
    // the same for a task the owner does themself
    await boss.addTask('C:/Scene.blend');
    const [own] = boss.view().tasks;
    await boss.claim(own.id);
    await boss.submit(own.id);
    await boss.giveBack(own.id, 'Hand clips');
    await assert.rejects(boss.submit(own.id), refused('unchanged'));
    boss.fake.work = 'PK fixed';
    assert.deepEqual(await boss.submit(own.id), {});
});

test('left while the owner\'s PC was off: the owner hears it later, also after a restart; not when the person came back', async (t) => {
    const { boss, anna, id, where } = await pair(t, 49020);
    const { port } = boss.host;
    const kept = path.join(anna.settings, 'workspace-left.json');
    await boss.host.close();
    assert.deepEqual(await anna.leave(), { later: true });
    assert.deepEqual([anna.view().role, json(kept).length, boss.view().tasks[0].by], [null, 1, 'Anna']);
    await anna.stop();
    const again = new Session(anna.root, { ask: async () => ({ ok: true }), port: 49020 });
    t.after(() => again.stop());
    await again.left.tell(); // still off
    assert.equal(again.left.list.length, 1);
    boss.host.first = port;
    boss.host.answerSearches = async () => {};
    await boss.host.open();
    assert.equal(boss.host.port, port);
    await again.left.tell();
    assert.equal(again.left.list.length, 1, 'not asked again and again');
    again.left.next = 0;
    await again.left.tell();
    assert.deepEqual([again.left.list, fs.existsSync(kept), boss.view().tasks[0].status, boss.view().members], [[], false, 'available', []]);
    // in it again before it could be said: it is not true any more
    await again.join(where);
    await boss.host.close();
    await again.leave();
    assert.equal(again.left.list.length, 1);
    await boss.host.open();
    again.left.next = Infinity;
    await again.join({ ...where, address: `127.0.0.1:${boss.host.port}` });
    assert.deepEqual([again.left.list, boss.view().members.length], [[], 1]);
    // the key of before means nothing any more: refused once, and forgotten
    again.left.add({ id: 'x', name: 'R', host: '127.0.0.1', port: boss.host.port, token: `${boss.view().members[0].id}.${'0'.repeat(64)}`, at: Date.now() - 1e10 });
    await again.left.tell();
    assert.deepEqual([again.left.list, boss.view().members.length], [[], 1]);
    fs.writeFileSync(kept, '[5, {"id":"a"}, null]');
    assert.deepEqual(new Session(anna.root, { ask: async () => ({ ok: true }), port: 49020 }).left.list, []);
    assert.ok(id);
});

test('what is to be done goes with the task, to the list and to Blender', async (t) => {
    const { boss, anna, id } = await pair(t, 49030);
    const mark = () => json(anna.at('work', 'workspace.json'));
    assert.deepEqual(mark(), { task: id, instructions: '', due: '', urgent: false });
    boss.host.setTask(id, { instructions: `  Only the hands\nframe 12 to 20 ${'x'.repeat(6000)}`, due: '2027-01-05', urgent: true });
    await anna.tick();
    assert.equal(boss.view().tasks[0].instructions.length, 5000);
    assert.match(anna.view().tasks[0].instructions, /^Only the hands\nframe 12/);
    assert.deepEqual([mark().instructions.length, mark().due, mark().urgent], [5000, '2027-01-05', true]);
    const { mtimeMs } = fs.statSync(anna.at('work', 'workspace.json'));
    await anna.tick();
    assert.equal(fs.statSync(anna.at('work', 'workspace.json')).mtimeMs, mtimeMs, 'written only when it says something else');
    boss.host.setTask(id, { title: 'Kitchen' });
    assert.equal(boss.view().tasks[0].instructions.length, 5000, 'left as it is by everything else');
    // a shot that brings its reviewer's words
    const { id: other, folder } = boss.host.newFolder();
    put(path.join(folder, 'scene_2-1', 'start.blend'), 'blend');
    await boss.host.addTask(other, { package: 'scene_2-1', title: 'Two', video: false, instructions: 'Feet float' });
    await anna.tick();
    assert.equal(anna.view().tasks[1].instructions, 'Feet float', 'before anybody claims it');
});

test('submitted work is checked here by itself: one after another, behind everything the person does', async (t) => {
    const boss = await studio(t, 49040, 'Boss');
    await boss.create('Room');
    const ids = [await addTask(boss.host, 'aa-1'), await addTask(boss.host, 'bb-1'), await addTask(boss.host, 'cc-1', false)];
    const anna = await member(boss.host, 'Anna');
    for (const [n, name] of ['aa-1', 'bb-1', 'cc-1'].entries()) {
        await anna.claim(ids[n]);
        anna.queue(ids[n], finished(`${name}.zip`, `PK ${name}`, n < 2));
    }
    await anna.sendWaiting();
    const real = boss.ask;
    const runs = [];
    boss.ask = (args, signal, more) => {
        if (args[0] === 'look-submission') return Promise.resolve({ whole: true, video: 'same' });
        if (args[0] !== 'recheck-submission') return real(args, signal, more);
        return new Promise((resolve, reject) => {
            runs.push({ package: args[2], more, end: resolve });
            signal.addEventListener('abort', () => reject(Object.assign(new Error('x'), { code: 'cancelled', cancelled: true })));
        });
    };
    await boss.tick();
    assert.deepEqual([runs.length, boss.view().checking], [0, null], 'something the person started runs');
    boss.fake.free = true;
    await boss.tick();
    await boss.tick();
    assert.deepEqual([runs.map((r) => r.package), runs[0].more.low, boss.view().checking], [['aa-1'], true, { id: ids[0], percent: 0 }]);
    runs[0].more.onPercent(40);
    assert.equal(boss.view().checking.percent, 40);
    // the person asks for one: it goes first, and the other begins again
    const asked = boss.recheck(ids[1], new AbortController().signal);
    await new Promise((resolve) => { setTimeout(resolve, 20); });
    assert.deepEqual([runs.map((r) => r.package), boss.view().checking], [['aa-1', 'bb-1'], null]);
    runs[1].end({ whole: true, video: 'same', passed: true, score: 5 });
    await asked;
    await boss.tick();
    assert.deepEqual(runs.map((r) => r.package), ['aa-1', 'bb-1', 'aa-1']);
    const before = boss.news.length;
    runs[2].end({ whole: true, video: 'same', passed: false, score: 2, zh: '不', en: 'no' });
    await boss.checking.done;
    assert.match(boss.news[before], /“aa-1” did not pass the check on this PC/);
    await boss.tick();
    assert.deepEqual([runs.length, boss.view().checking], [3, null], 'all are checked; one without a video cannot be');
    // new work of the same task is checked; returned meanwhile, it is needed no more
    boss.host.giveBack(ids[0], 'Again');
    anna.queue(ids[0], finished('aa-1.zip', 'PK two'));
    await anna.sendWaiting();
    await boss.tick();
    assert.equal(boss.view().checking.id, ids[0]);
    boss.host.giveBack(ids[0], 'And again');
    await boss.tick();
    await new Promise((resolve) => { setTimeout(resolve, 20); });
    assert.equal(boss.view().checking, null);
    anna.queue(ids[0], finished('aa-1.zip', 'PK three'));
    await anna.sendWaiting();
    put(path.join(boss.root, 'tmp', 'studio-status.json'), JSON.stringify({ at: new Date().toISOString(), busy: 'check' }));
    await boss.tick();
    assert.equal(boss.view().checking, null, 'a check runs in Blender');
    fs.rmSync(path.join(boss.root, 'tmp', 'studio-status.json'));
    await boss.tick();
    await boss.stop();
    assert.equal(boss.checking, null, 'it ends with Studio');
});

test('what was exported is known, until newer work takes its place', async (t) => {
    const { boss, anna, id } = await pair(t, 49050);
    await anna.submit(id);
    boss.host.accept(id);
    assert.equal(json(boss.exportItems(true))[0].task, id);
    boss.exported([]); // it failed
    assert.equal(json(boss.exportItems(true)).length, 1);
    boss.exported([id]);
    assert.throws(() => boss.exportItems(true), /nothing to export/);
    assert.equal(json(boss.exportItems())[0].task, id, 'all of it can still be had');
    assert.ok(boss.view().tasks[0].exported > 0);
    assert.equal(new ws.Host(boss.folder, { port: 0 }).accepted(true).length, 0, 'also after a restart');
    await anna.tick();
    assert.equal(anna.view().tasks[0].exported, undefined, 'the owner\'s own business');
    boss.host.giveBack(id, 'Again');
    await anna.tick();
    anna.fake.work = 'PK better';
    await anna.submit(id);
    boss.host.accept(id);
    assert.equal(boss.host.accepted(true).length, 1);
});

test('a backup of the workspace is whole, and work goes on with it on another PC', async (t) => {
    const { boss, anna, id } = await pair(t, 49060);
    await anna.submit(id);
    const disk = tmp();
    await assert.rejects(boss.backUp(path.join(boss.root, 'jobs')), (e) => /outside the Studio folder/.test(e.en));
    await assert.rejects(boss.backUp(disk, AbortSignal.abort()), (e) => e.cancelled === true);
    assert.deepEqual(fs.readdirSync(disk), [], 'nothing half');
    // newer work comes in while the files are copied: the copy holds that one
    const { copyFile } = fs.promises;
    const newer = async () => {
        boss.host.giveBack(id, 'Again');
        await anna.tick();
        anna.fake.work = 'PK newer';
        await anna.submit(id);
    };
    let once = false;
    t.mock.method(fs.promises, 'copyFile', async (from, to) => { if (/sent/.test(from) && !once) { once = true; await newer(); } return copyFile(from, to); });
    const { folder, missing } = await boss.backUp(disk);
    t.mock.restoreAll();
    assert.match(path.basename(folder), /^Room \d{4}-\d\d-\d\d \d{4}$/);
    const sent = json(path.join(folder, 'state.json')).tasks[0].sent;
    assert.deepEqual([missing, fs.readFileSync(path.join(folder, 'sent', id, sent.file), 'utf8'), fs.readdirSync(disk).length], [[], 'PK newer', 1]);
    assert.notEqual((await boss.backUp(disk)).folder, folder, 'never over another');
    // the PC is gone; another one, which had a workspace of its own once
    await boss.stop();
    const cara = await studio(t, 49060, 'Cara');
    await cara.create('Old');
    await cara.closeWorkspace();
    await assert.rejects(cara.openCopy(disk), (e) => /no workspace in that folder/i.test(e.en));
    // a list that names something outside the backup, whoever wrote it, is not followed
    const list = path.join(folder, 'state.json');
    const good = fs.readFileSync(list, 'utf8');
    for (const wrong of [(task) => { task.files[0].rel = '../../../../outside.txt'; }, (task) => { task.id = '..'; }, (task) => { task.sent.file = '../../state.json'; }]) {
        const state = JSON.parse(good);
        wrong(state.tasks[0]);
        fs.writeFileSync(list, JSON.stringify(state));
        await assert.rejects(cara.openCopy(folder), (e) => /list of tasks in this backup is not right/.test(e.en));
    }
    assert.equal(ws.Host.nameOf(cara.folder), 'Old', 'nothing was changed');
    fs.writeFileSync(list, good);
    await cara.openCopy(folder);
    assert.deepEqual([cara.view().name, cara.view().role, cara.view().tasks[0].status, cara.host.state.owner.name], ['Room', 'owner', 'submitted', 'Cara']);
    const aside = fs.readdirSync(cara.root).filter((n) => n.startsWith('workspace-before'));
    assert.deepEqual([aside.length, ws.Host.nameOf(path.join(cara.root, aside[0]))], [1, 'Old'], 'put aside, not lost');
    anna.member.state.port = cara.host.port; // found by the workspace's own number (lookAgain)
    await anna.tick();
    assert.deepEqual([anna.view().online, anna.view().tasks[0].status], [true, 'submitted'], 'without joining again');
    cara.host.accept(id);
    await assert.rejects(cara.openCopy(folder), (e) => /Leave the workspace/.test(e.en));
    // files that are gone are said, and keep nothing else from being saved
    fs.rmSync(cara.host.sentFile(cara.host.task(id)));
    assert.deepEqual((await cara.backUp(disk)).missing, ['Scene']);
});
