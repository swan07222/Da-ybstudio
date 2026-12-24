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

const { Session } = require('../app/workspace/session');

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
        if (what === 'submission') return { ok: true, ...finished(`${a}.zip`) };
        if (what === 'review') put(path.join(root, 'jobs', a, 'review', 'notes.txt'), fs.readFileSync(b, 'utf8'));
        return { ok: true };
    };
    const said = [];
    const news = [];
    const s = new Session(root, { ask, port, onSaid: (e) => said.push(e.en), onNews: (e) => news.push(e.en) });
    await s.setName(name);
    t.after(() => s.stop());
    const at = (...rel) => path.join(root, 'jobs', 'scene_1-1', ...rel);
    return Object.assign(s, { asked, said, news, at, fake: ask });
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
    await boss.stop();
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
