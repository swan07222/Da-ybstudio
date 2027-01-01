'use strict';

// The owner's side of a workspace: its tasks, answered for on the local network. The members ask it (member.js), it asks nobody.

const crypto = require('crypto');
const fs = require('fs');
const https = require('https');
const path = require('path');
const { pipeline } = require('stream/promises');
const { clean } = require('../common/names');
const { answerSearches } = require('./discovery');
const { PORT, PROTOCOL, HEADER, TLS, JOIN, WRONG, codeKey, digest, doing } = require('./protocol');
const { Tasks, GONE } = require('./tasks');

const TRIES = 10; // ports tried, from PORT on

const same = (a, b) => crypto.timingSafeEqual(Buffer.from(digest(a)), Buffer.from(digest(b)));

async function body(req) {
    let text = '';
    req.setEncoding('utf8');
    for await (const part of req) {
        text += part;
        if (text.length > 20e3) throw WRONG.broken();
    }
    try {
        const value = JSON.parse(text || '{}');
        if (value && typeof value === 'object') return value;
    } catch (_) { /* said below */ }
    throw WRONG.broken();
}

/** Listen on a port → the one it is, or 0 when that one is taken */
const listen = (server, port) => new Promise((resolve, reject) => {
    const failed = (e) => { server.off('listening', listening); if (['EADDRINUSE', 'EACCES'].includes(e.code)) resolve(0); else reject(e); };
    const listening = () => { server.off('error', failed); resolve(server.address().port); };
    server.once('error', failed).once('listening', listening).listen(port, '0.0.0.0');
});

/** What a member can ask, by method and address: (host, who asks, the task's number, the request) → the answer. A file answers by itself */
const ASKED = {
    async 'POST /sync'(host, who, id, { req }) {
        const q = await body(req);
        const name = clean(q.name, 40);
        host.seen.set(who, { at: host.now(), doing: doing(q.doing) });
        if (name && host.state.members[who].name !== name) { host.state.members[who].name = name; host.save(); } else host.onChange();
        return host.view(who);
    },
    'POST /claim'(host, who, id) {
        const t = host.claim(id, who);
        return { package: t.package, files: t.files, notes: t.notes };
    },
    'POST /give-up'(host, who, id) { host.giveUp(id, who); return {}; },
    'POST /leave'(host, who) { host.removeMember(who); return {}; },
    'GET /file': (host, who, id, { query, res }) => host.sendFile(id, who, query, res),
    async 'PUT /submit'(host, who, id, { req, query }) {
        const returned = await host.submit(id, who, req, { size: Number(req.headers['content-length']), sha256: query.get('sha256') || '', checked: query.get('checked') === '1', score: query.has('score') ? Number(query.get('score')) : null, name: query.get('name') || '', round: query.has('round') ? Number(query.get('round')) : undefined });
        return returned ? { returned } : {};
    }
};

class Host extends Tasks {
    /** port: the first one tried; 0: any, and searches are not answered */
    constructor(folder, { port = PORT, ...options } = {}) {
        super(folder, options);
        this.first = port;
        this.port = 0;
        this.wrong = new Map(); // address -> { n, until }
        this.callers = new WeakMap(); // connection -> { who, address }: whose key it has
    }

    /** The TLS key of who calls, by the name they give: 'join', or a member's number. A removed member's still works, to be told so */
    keyOf(who, address) {
        if (who === JOIN) {
            if (this.blocked(address)) return null;
            if (!this.key || this.key.code !== this.state.code) this.key = { code: this.state.code, key: codeKey(this.state.code) };
            return this.key.key;
        }
        const m = Object.hasOwn(this.state.members, who) ? this.state.members[who].token : Object.hasOwn(this.state.removed || {}, who) ? this.state.removed[who] : '';
        return m ? Buffer.from(m, 'hex') : null;
    }

    /** Five wrong codes from one PC, or fifty from all, and it waits a minute from the last of them. What it tries meanwhile makes the wait no longer */
    blocked(address) {
        return [[address, 5], ['all', 50]].some(([key, most]) => { const w = this.wrong.get(key); return w && w.until > this.now() && w.n >= most; });
    }

    wrongCode(address) {
        const now = this.now();
        for (const [key, w] of this.wrong) if (w.until <= now) this.wrong.delete(key);
        for (const key of [address, 'all']) this.wrong.set(key, { n: ((this.wrong.get(key) || {}).n || 0) + 1, until: now + 60e3 });
    }

    async open() {
        if (this.server) return;
        const pskCallback = (socket, who) => {
            const address = socket.remoteAddress || '';
            const key = this.keyOf(String(who), address);
            this.callers.set(socket, { who: String(who), address, waits: String(who) === JOIN && !key });
            return key;
        };
        const server = https.createServer({ ...TLS, handshakeTimeout: 20e3, pskCallback }, (req, res) => { this.answer(req, res); });
        server.on('tlsClientError', (e, socket) => { const c = this.callers.get(socket); if (c && c.who === JOIN && !c.waits) this.wrongCode(c.address); socket.destroy(); }); // one refused while it waits is not counted: the minute ends when it was to end
        server.requestTimeout = 0; // a video over a slow network takes as long as it takes; a silent connection ends (below)
        server.headersTimeout = 20e3;
        server.timeout = 60e3;
        for (let i = 0; i < TRIES && !this.port; i++) this.port = await listen(server, this.first ? this.first + i : 0);
        if (!this.port) throw WRONG.busy();
        server.on('error', () => {});
        this.server = server;
        if (!this.first) return;
        const { socket, ready } = answerSearches(this.first - 1, () => ({ id: this.state.id, name: this.state.name, owner: this.state.owner.name, port: this.port }), () => { this.search = null; });
        this.search = socket;
        await ready;
    }

    async close() {
        if (this.search) { try { this.search.close(); } catch (_) { /* closed */ } this.search = null; }
        const server = this.server;
        this.server = null;
        this.port = 0;
        if (server) await new Promise((resolve) => { server.close(resolve); server.closeAllConnections(); });
    }

    async answer(req, res) {
        const say = (status, value) => {
            if (res.headersSent || res.destroyed) return res.destroy();
            const data = Buffer.from(JSON.stringify(value));
            res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'content-length': data.length, ...(status >= 400 ? { connection: 'close' } : {}) });
            return res.end(data);
        };
        req.on('error', () => {});
        res.on('error', () => {});
        try {
            const { pathname, searchParams: query } = new URL(req.url, 'http://x');
            if (!req.headers[HEADER]) throw WRONG.out();
            if (req.headers[HEADER] !== String(PROTOCOL)) throw WRONG.version();
            const ask = `${req.method} ${pathname}`;
            if (ask === 'POST /join') return say(200, this.join(await body(req), req.socket));
            const who = this.member(req);
            if (!Object.hasOwn(ASKED, ask)) return say(404, WRONG.version());
            const answer = await ASKED[ask](this, who, query.get('task') || '', { req, res, query });
            return answer && say(200, answer);
        } catch (e) {
            const status = { out: 401, code: 403 }[e.code] || (e.zh ? 409 : 500);
            return say(status, e.zh ? { code: e.code, zh: e.zh, en: e.en } : { code: 'failed', zh: '负责人的电脑没能完成。请重试。', en: 'The owner\'s PC could not do that. Try again.' });
        }
    }

    /** One file of a task to who has it, from where an earlier try ended */
    async sendFile(id, who, query, res) {
        const t = this.task(id);
        if (t.by !== who) throw WRONG.notYours();
        const f = t.files[Number(query.get('n'))];
        if (!f) throw WRONG.gone();
        const from = Number(query.get('from') || 0);
        if (!Number.isSafeInteger(from) || from < 0 || (from && from >= f.size)) throw WRONG.gone();
        // opened before anything is answered: a file that is gone is said in words, not as a broken connection
        const file = await fs.promises.open(path.join(this.folder, 'tasks', t.id, t.package, f.rel)).catch((e) => { throw GONE.includes(e.code) ? this.lost(t, who) : e; });
        res.writeHead(200, { 'content-type': 'application/octet-stream', 'content-length': f.size - from });
        await pipeline(file.createReadStream({ start: from }), res);
    }

    member(req) {
        const [id, token] = String(req.headers.authorization || '').replace(/^Bearer /, '').split('.');
        const m = Object.hasOwn(this.state.members, id || '') ? this.state.members[id] : null;
        if (!m || !token || (this.callers.get(req.socket) || {}).who !== id || !same(digest(token), m.token)) throw WRONG.out();
        return id;
    }

    /** The TLS key was the join code's, or nobody would get here */
    join(q, socket) {
        const now = this.now();
        if ((this.callers.get(socket) || {}).who !== JOIN) throw WRONG.code(); // a member's key, also a removed one's, is not the code
        const pc = /^[0-9a-f-]{36}$/.test(String(q.pc)) ? digest(`${this.state.id} ${q.pc}`).slice(0, 24) : '';
        const name = clean(q.name, 40);
        if (!pc || !name) throw WRONG.code();
        this.wrong.delete(socket.remoteAddress || '');
        const token = crypto.randomBytes(32).toString('hex');
        this.state.members[pc] = { name, token: digest(token), joined: now }; // the same PC again keeps its tasks
        if (this.state.removed) delete this.state.removed[pc];
        this.seen.set(pc, { at: now, doing: null });
        this.save();
        return { id: this.state.id, name: this.state.name, token: `${pc}.${token}` };
    }
}

module.exports = { Host };
