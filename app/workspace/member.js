'use strict';

// The side of someone who joined a workspace. The work stays on their own PC; what is finished waits here while the network is down.

const fs = require('fs');
const path = require('path');
const { problem } = require('../common/errors');
const { readJson, sizeOf } = require('../common/files');
const { SHOT, clean } = require('../common/names');
const { call } = require('./call');
const { find } = require('./discovery');
const { WRONG, codeKey, heard } = require('./protocol');
const { isObject, readKept, writeJson } = require('./storage');
const { sha256, fetchFile, canFetch } = require('./transfer');

const AGAIN = new Set(['network', 'strange', 'failed', 'disk']); // the owner's PC did not take it now; asked again, it may

/** Workspaces this PC left while their owner's PC was off. It is told at the next chance: until then it keeps the tasks for this person */
class Left {
    /** file: app/settings/workspace-left.json */
    constructor(file, { every = 60e3, keep = 60 * 24 * 3600e3 } = {}) {
        Object.assign(this, { file, every, keep });
        const kept = readKept(file, Array.isArray) || [];
        this.list = kept.filter((w) => isObject(w) && [w.id, w.host, w.token].every((v) => typeof v === 'string' && v) && Number.isInteger(w.port) && Number.isFinite(w.at));
        this.next = 0;
        this.telling = null;
    }

    save() {
        if (this.list.length) { writeJson(this.file, this.list); return; }
        for (const f of [this.file, `${this.file}.bak`]) fs.rmSync(f, { force: true });
    }

    add(one) { if (one) { this.list = [...this.list.filter((w) => w.id !== one.id), one]; this.next = 0; this.save(); } }

    /** This PC is in that workspace again: what was to be said is not true any more */
    drop(id) { if (this.list.some((w) => w.id === id)) { this.list = this.list.filter((w) => w.id !== id); this.save(); } }

    /** Those that can be reached now are told; asked again too soon, nothing happens */
    tell() {
        if (!this.telling && this.list.length && Date.now() >= this.next) {
            this.telling = this.say().finally(() => { this.telling = null; this.next = Date.now() + this.every; });
        }
        return this.telling || Promise.resolve();
    }

    async say() {
        let there = null; // the owner's PC may have another address today
        for (const w of [...this.list]) {
            let done = Date.now() - w.at > this.keep;
            for (let i = 0; i < 2 && !done; i++) {
                try { await call(w, 'POST', '/leave'); done = true; } catch (e) { done = !AGAIN.has(e.code); }
                if (done || i) break;
                there ||= await find();
                const now = there.find((x) => x.id === w.id);
                if (!now || (now.host === w.host && now.port === w.port)) break;
                Object.assign(w, { host: now.host, port: now.port });
            }
            if (done) this.drop(w.id);
        }
    }
}

class Member {
    /** file: app/settings/workspace.json. pc: this PC's own hidden number */
    constructor(file, { pc, onChange = () => {} }) {
        this.file = file;
        this.pc = pc;
        this.onChange = onChange;
        this.state = readKept(file, (s) => isObject(s) && [s.token, s.host, s.id].every((v) => typeof v === 'string' && v));
        if (this.state) for (const k of ['waiting', 'notes', 'sent']) if (!isObject(this.state[k])) this.state[k] = {};
        // what the owner's PC said last: its tasks are kept over a restart, so they are there while it is off
        const kept = this.state && heard(readJson(this.lastFile));
        this.last = kept && kept.id === this.state.id ? { ...kept, members: [] } : null;
        this.retry = new Map(); // task -> { n, at, code }: work the owner's PC did not take now is offered again, later each time
        this.returned = new Set(); // tasks whose work the owner's PC had already, and returned since
        this.online = false;
        this.error = null;
    }

    save() { writeJson(this.file, this.state); this.onChange(); }

    get lastFile() { return `${this.file.replace(/\.json$/, '')}-tasks.json`; }

    get out() { return Boolean(this.error && this.error.code === 'out'); }

    keepLast() {
        const { id, name, owner, tasks } = this.last;
        const text = JSON.stringify({ id, name, owner, tasks });
        if (text === this.kept) return;
        try { writeJson(this.lastFile, JSON.parse(text)); this.kept = text; } catch (_) { /* the next answer is kept instead */ }
    }

    async join({ host, port, code, name }) {
        const r = await call({ host, port, key: codeKey(code) }, 'POST', '/join', { json: { name: clean(name, 40), pc: this.pc } });
        this.state = { host, port, id: r.id, name: r.name, token: r.token, waiting: {}, notes: {}, sent: {} };
        this.save();
    }

    /** → null, or, when the owner's PC could not be told now, what it takes to tell it later (Left) */
    async leave() {
        const { id, name, host, port, token } = this.state;
        let later = null;
        try { await call(this.state, 'POST', '/leave'); } catch (e) { if (AGAIN.has(e.code)) later = { id, name, host, port, token, at: Date.now() }; }
        this.forget();
        return later;
    }

    forget() {
        this.state = null;
        this.last = null;
        for (const f of [this.file, `${this.file}.bak`, this.lastFile, `${this.lastFile}.bak`]) fs.rmSync(f, { force: true });
        this.onChange();
    }

    /** Tell what this PC does and hear how the workspace is; what waits is sent. onNotes(task): the owner returned it */
    async sync({ name, doing: now, onNotes = async () => {}, onTrouble = () => {} }) {
        try {
            const last = heard(await call(this.state, 'POST', '/sync', { json: { name, doing: now } }));
            if (!this.state) return; // left meanwhile
            if (!last) throw WRONG.version();
            this.last = last;
            this.online = true;
            this.error = null;
        } catch (e) {
            this.online = false;
            this.error = e;
            if (['network', 'strange'].includes(e.code) && this.state) await this.lookAgain();
            this.onChange();
            return;
        }
        this.state.name = this.last.name;
        this.keepLast();
        for (const id of Object.keys(this.state.sent)) if (!this.last.tasks.some((t) => t.id === id && t.mine)) delete this.state.sent[id];
        for (const t of this.last.tasks) {
            if (!t.mine || t.status !== 'returned' || this.state.notes[t.id] === t.round) continue;
            const r = this.retry.get(`notes ${t.id}`);
            if (r && r.at > Date.now()) continue;
            try { await onNotes(t); } catch (e) { // one shot's notes keep nothing else back
                this.later(`notes ${t.id}`, e.code || e.message);
                if (!r) onTrouble(e);
                continue;
            }
            this.retry.delete(`notes ${t.id}`);
            if (!this.state) return;
            this.state.notes[t.id] = t.round;
            this.save();
        }
        this.onChange();
    }

    /** Not now: again after 15 s, then twice as long each time, at most 5 minutes. → it is the same trouble as before */
    later(key, code) {
        const r = this.retry.get(key);
        const n = r ? r.n + 1 : 0;
        this.retry.set(key, { n, code, at: Date.now() + Math.min(15e3 * 2 ** n, 300e3) });
        return Boolean(r && r.code === code);
    }

    /** The owner's PC may have another address today: it is looked for by the workspace's own number */
    async lookAgain() {
        if (this.looked && Date.now() - this.looked < 30e3) return;
        this.looked = Date.now();
        const there = (await find()).find((w) => this.state && w.id === this.state.id);
        if (there && this.state) { Object.assign(this.state, { host: there.host, port: there.port }); this.save(); }
    }

    claim(id) { return call(this.state, 'POST', `/claim?task=${encodeURIComponent(id)}`); }

    giveUp(id) { return call(this.state, 'POST', `/give-up?task=${encodeURIComponent(id)}`); }

    /** The files of a claimed task into folder/<package> */
    async download({ id, package: name, files }, folder, onPercent = () => {}, signal = undefined) {
        if (!SHOT.test(name) || !canFetch(files)) throw WRONG.broken();
        const total = files.reduce((n, f) => n + f.size, 0) || 1;
        let got = 0;
        const to = path.join(folder, name);
        for (const [n, f] of files.entries()) {
            const open = (from, take) => call(this.state, 'GET', `/file?task=${encodeURIComponent(id)}&n=${n}${from ? `&from=${from}` : ''}`, { timeout: 60e3, signal, onReply: take });
            await fetchFile(open, path.join(to, f.rel), f, (bytes) => { got += bytes; onPercent(Math.floor(got * 100 / total)); });
        }
        return to;
    }

    /** Finished work, kept in the list until the owner's PC has it: { file, size, sha256, checked, score, round } */
    queue(id, work) { this.state.waiting[id] = { ...work, at: Date.now() }; this.retry.delete(id); this.save(); }

    /** It waits no more: the owner's PC has it, or will not have it */
    drop(id) { delete this.state.waiting[id]; this.retry.delete(id); this.save(); }

    /**
     * Send what waits → the first error, when the owner's PC did not take something (quiet: the same one as last time). One task's trouble
     * keeps nothing else back; no network keeps all. Work no longer wanted or changed since leaves the list
     */
    async sendWaiting(onPercent = () => {}, signal = undefined) {
        if (this.sending) return null;
        this.sending = true;
        this.returned.clear();
        this.refused = new Map(); // task -> why its work will not be sent again
        let first = null;
        try {
            for (const [id, w] of Object.entries((this.state || {}).waiting || {})) {
                if ((this.retry.get(id) || {}).at > Date.now()) continue;
                let sent = 0;
                try {
                    if (sizeOf(w.file) !== w.size || await sha256(w.file) !== w.sha256) {
                        throw problem('完成的文件后来又改了，没有提交。请重新检查并提交。', 'The finished work changed since, so it was not submitted. Check it again and submit.', { code: 'changed' });
                    }
                    const q = new URLSearchParams({ task: id, sha256: w.sha256, checked: w.checked ? '1' : '0', name: path.basename(w.file), ...(Number.isFinite(w.score) ? { score: w.score } : {}), ...(Number.isSafeInteger(w.round) ? { round: w.round } : {}) });
                    const answer = await call(this.state, 'PUT', `/submit?${q}`, { file: w.file, size: w.size, timeout: 120e3, signal, onBytes: (n) => { sent += n; onPercent(Math.floor(sent * 100 / w.size), id); } });
                    if (answer && answer.returned) this.returned.add(id);
                } catch (e) {
                    if (!this.state) return null;
                    e.task = id;
                    if (['network', 'strange', 'out'].includes(e.code)) return first || e;
                    if (['not-yours', 'gone', 'changed', 'unchecked', 'cancelled'].includes(e.code)) {
                        this.refused.set(id, e);
                        this.drop(id);
                    } else {
                        e.quiet = this.later(id, e.code);
                        w.error = { zh: e.zh || '', en: e.en || e.message };
                        this.save();
                    }
                    if (e.code === 'cancelled') return e;
                    first = first || e;
                    continue;
                }
                if (!this.state) return first;
                this.state.sent[id] = { sha256: w.sha256, at: w.at || 0 }; // to tell work that comes back and is sent again as it was
                this.drop(id);
            }
            return first;
        } finally { this.sending = false; }
    }
}

module.exports = { Member, Left };
