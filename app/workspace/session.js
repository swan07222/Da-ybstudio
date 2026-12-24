'use strict';

// The workspace this PC is in, as its owner or as a member, joined to the shots on this PC: a claimed task becomes a shot in jobs/, its
// finished work is sent back, and the owner's notes on a returned one are put where the shot's own notes are.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { problem, cancelled } = require('../common/errors');
const { writeText } = require('../common/files');
const { clean } = require('../common/names');
const { heartbeat } = require('../studio/heartbeat');
const { find, addresses, readAddress } = require('./discovery');
const { Host } = require('./host');
const { Member } = require('./member');
const { PORT, going } = require('./protocol');
const { readKept, writeJson } = require('./storage');

const EVERY = 4000; // ms between two words with the owner's PC

class Session {
    /** ask(args, onPercent): a `studio.py window` command → its answer. onChange(): draw again. onSaid({zh, en, details}): tell the person */
    constructor(root, { ask, onChange = () => {}, onPercent = () => {}, onSaid = () => {}, onNews = () => {}, port = PORT }) {
        Object.assign(this, { root, onChange, onPercent, onSaid, onNews, port });
        this.ask = async (args, signal) => {
            const r = await ask(args, onPercent, signal);
            if (r.cancelled) throw cancelled();
            if (!r.ok) throw problem(r.zh, r.en, { details: r.details });
            return r;
        };
        this.settings = path.join(root, 'app', 'settings');
        this.folder = path.join(root, 'workspace');
        const known = readKept(path.join(this.settings, 'pc.json')) || {};
        this.pc = { id: known.id || crypto.randomUUID(), name: clean(known.name, 40) };
        if (!known.id) this.savePc();
        this.host = null;
        this.member = null;
        this.getting = new Set(); // tasks whose files are on their way
        this.gave = new Set(); // tasks this person gave up: no news to them
        this.lookedAt = new Set(); // submissions looked at since the start, also in vain
        this.sending = null; // { id, percent }: finished work on its way
    }

    savePc() { writeJson(path.join(this.settings, 'pc.json'), this.pc); }

    get memberFile() { return path.join(this.settings, 'workspace.json'); }

    tasks() {
        if (this.member && this.member.out) return []; // removed by the owner: nothing there is theirs now
        return this.host ? this.host.view('owner').tasks : this.member?.last?.tasks || [];
    }

    newHost() { return new Host(this.folder, { port: this.port, onChange: this.onChange, onNews: this.onNews }); }

    newMember() { return new Member(this.memberFile, { pc: this.pc.id, onChange: this.onChange }); }

    /** Go on with the workspace this PC was in */
    async start() {
        // first: a workspace that cannot open now is opened by hand later, and needs it too
        this.timer = setInterval(() => { this.tick(); }, EVERY);
        const member = this.newMember();
        if (member.state) this.member = member;
        else if (Host.exists(this.folder)) {
            const host = this.newHost();
            if (!host.state) throw problem('工作区的列表损坏了，打不开。任务和提交的作品还在 workspace 文件夹里。请重新创建工作区，其他人要重新加入。', 'The workspace\'s list is damaged, so it cannot open. Its tasks and submitted work are still in the workspace folder. Create a workspace again; the others then have to join again.');
            if (!host.state.closed) await this.hostNow(host);
        }
        await this.tick();
    }

    async stop() {
        clearInterval(this.timer);
        if (this.host) await this.host.close();
    }

    async hostNow(host) {
        await host.open();
        this.host = host;
        this.onChange();
    }

    async setName(name) {
        const given = clean(name, 40);
        if (!given && this.pc.name) return; // a cleared field takes nobody's name away
        this.pc.name = given;
        this.savePc();
        if (this.host && this.pc.name) this.host.rename({ owner: this.pc.name });
        else await this.tick();
    }

    needName() { if (!this.pc.name) throw problem('请先写上你的名字。', 'Type your name first.'); }

    alone() { if (this.host || (this.member && !this.member.out)) throw problem('请先离开现在的工作区。', 'Leave the workspace you are in first.'); }

    async create(name) {
        this.needName();
        this.alone();
        const host = this.newHost();
        if (host.state) { // the one closed before: opened again, with its tasks and members
            host.state.closed = false;
            host.rename({ name, owner: this.pc.name });
        } else host.create(name, this.pc.name);
        await this.hostNow(host);
    }

    async closeWorkspace() {
        const { host } = this;
        host.state.closed = true;
        host.save(); // when that fails it stays open, here and at the next start
        this.unmark();
        this.host = null;
        await host.close();
        this.onChange();
    }

    find() { return find({ port: this.port }); }

    async join({ host, port, address, code }) {
        this.needName();
        this.alone();
        const where = address ? readAddress(address) : { host: String(host), port: Number(port) };
        const member = this.newMember();
        await member.join({ ...where, code, name: this.pc.name });
        this.member = member;
        await this.tick();
    }

    async leave() {
        const { member } = this;
        this.unmark();
        this.member = null;
        await member.leave();
        this.onChange();
    }

    // ---------- Shots that are tasks ----------

    work(t, name) { return path.join(this.root, 'jobs', t.package, 'work', name); }

    /** The shot of that task is on this PC */
    here(t) { return fs.existsSync(path.join(this.root, 'jobs', t.package)); }

    /** work/workspace.json tells Blender that the shot is submitted here, so it shows "Finish and submit" */
    mark(t) { if (this.here(t)) writeJson(this.work(t, 'workspace.json'), { task: t.id }); }

    unmark(tasks = this.tasks()) { for (const t of tasks) for (const f of ['workspace.json', 'workspace.json.bak']) fs.rmSync(this.work(t, f), { force: true }); }

    /** What this PC is doing with its tasks, from Blender's heartbeat */
    doing() {
        const s = heartbeat(this.root);
        if (!s) return { task: null, busy: null, progress: null, blender: false };
        const t = this.tasks().find((x) => x.mine && x.package === s.shot);
        return { task: t ? t.id : null, busy: t ? s.busy : null, progress: t ? s.progress : null, blender: true };
    }

    /** One at a time: asked while one runs, it is that one */
    tick() {
        this.ticking = this.ticking || this.look().finally(() => { this.ticking = null; });
        return this.ticking;
    }

    async look() {
        try {
            if (this.member) await this.sync();
            if (this.member && this.member.out) { this.unmark((this.member.last || {}).tasks || []); return; }
            for (const t of this.tasks()) {
                const mine = t.mine && going(t);
                const marked = fs.existsSync(this.work(t, 'workspace.json'));
                if (marked && !mine) this.unmark([t]);
                else if (!marked && mine && !this.getting.has(t.id)) this.mark(t);
                const asked = this.work(t, 'submit-request.json');
                if (marked && fs.existsSync(asked)) { // "Finish and submit" was pressed in Blender
                    fs.rmSync(asked, { force: true });
                    if (mine) await this.submit(t.id, { saved: true });
                }
            }
            if (this.host) await this.lookAtNew();
            if (this.member && this.member.online && Object.keys(this.member.state.waiting).length) await this.send();
        } catch (e) {
            if (!e.quiet && !e.cancelled) this.onSaid(e.zh ? e : problem('操作没有完成。请重试。', `That did not work. Try again. (${e.message})`));
        }
    }

    /** Hear how the workspace is, and tell the person what is new for them */
    async sync() {
        const before = this.member.online || this.member.last ? this.tasks() : null;
        await this.member.sync({ name: this.pc.name, doing: this.doing(), onNotes: (t) => this.notes(t), onTrouble: (e) => this.onSaid(e.zh ? e : problem('修改意见没有写进镜头。会再试。', 'The notes could not be put into the shot. It is tried again.')) });
        if (this.member && this.member.online && before) this.tell(before, this.tasks());
    }

    /** What became of the person's tasks since the owner's PC was asked last */
    tell(before, now) {
        const news = (zh, en) => this.onNews({ zh, en });
        for (const was of before) if (was.mine && going(was) && !now.some((t) => t.id === was.id)) news(`负责人删除了任务“${was.title}”。你电脑上的文件会保留。`, `The owner removed the task “${was.title}”. Your files stay on this PC.`);
        for (const t of now) {
            const was = before.find((x) => x.id === t.id);
            if (t.mine && t.status === 'returned' && !(was && was.status === 'returned' && was.round === t.round)) news(`“${t.title}”被退回了：${t.notes.slice(0, 120)}`, `“${t.title}” was returned: ${t.notes.slice(0, 120)}`);
            else if (t.mine && t.status === 'accepted' && was && was.status !== 'accepted') news(`“${t.title}”已被接受。`, `“${t.title}” was accepted.`);
            else if (t.forMe && t.status === 'available' && !(was && was.forMe)) news(`负责人把“${t.title}”留给了你。`, `The owner kept “${t.title}” for you.`);
            else if (was && was.mine && going(was) && !t.mine && !this.gave.delete(t.id)) news(`“${t.title}”不再是你的任务了。`, `“${t.title}” is no longer yours.`);
        }
    }

    /** Work that came in from other PCs: is it a whole package of that task? What cannot be told now is asked again at the next start */
    async lookAtNew() {
        const { host } = this;
        for (const t of host.state.tasks) {
            if (!t.sent || !t.sent.checked || t.sent.look || t.by === 'owner' || this.lookedAt.has(t.sent.sha256)) continue;
            const { sha256 } = t.sent;
            this.lookedAt.add(sha256);
            const look = await this.ask(['look-submission', host.sentFile(t), t.package, host.videoSha(t)]).catch(() => null);
            if (this.host !== host) return;
            if (!look || typeof look.whole !== 'boolean') continue;
            host.looked(t.id, sha256, look);
            if (!look.whole) this.onNews({ zh: `“${t.title}”提交的文件有问题：${look.zh}`, en: `There is a problem with what was submitted for “${t.title}”: ${look.en}` });
        }
    }

    /** The final check on submitted work, by this PC's own checker */
    async recheck(id, signal) {
        const { host } = this;
        const t = host.task(id);
        if (!t.sent || !t.sent.checked) throw problem('这个提交不能检查：没有原片。', 'This submission cannot be checked: it has no original video.');
        const { sha256 } = t.sent;
        const look = await this.ask(['recheck-submission', host.sentFile(t), t.package, host.videoSha(t)], signal);
        host.looked(id, sha256, look);
        return look;
    }

    /** work/submit-result.json: what became of "Finish and submit", for Blender to show */
    result(t, state, e = {}) {
        if (!this.here(t)) return;
        try { writeJson(this.work(t, 'submit-result.json'), { state, zh: e.zh || '', en: e.en || '', at: new Date().toISOString() }); } catch (_) { /* the window says it too */ }
    }

    /** Blender has edits of this shot that are not saved yet: what would be sent is not what the person sees */
    unsaved(t) {
        const s = heartbeat(this.root);
        return Boolean(s && s.unsaved && s.shot === t.package);
    }

    async notes(t) {
        if (!this.here(t)) return;
        const file = path.join(this.root, 'tmp', `notes-${t.id}.txt`);
        fs.rmSync(this.work(t, 'submit-result.json'), { force: true }); // sent back: "Submitted" is not true any more
        writeText(file, t.notes || '');
        try { await this.ask(['review', t.package, file]); } finally { fs.rmSync(file, { force: true }); }
    }

    find1(id) {
        const t = this.tasks().find((x) => x.id === id);
        if (!t) throw problem('这个任务已经不在了。', 'That task is not there any more.');
        return t;
    }

    /** Claim a task and get its files; asked again, only what is missing. → its shot's name */
    async claim(id, signal) {
        const t = this.find1(id);
        if (this.getting.has(id)) return t.package;
        this.getting.add(id);
        this.gave.delete(id);
        // kept when the network breaks, so that the next try goes on where this one ended; another workspace has another folder
        const holder = path.join(this.root, 'tmp', `task-${this.member ? this.member.state.id.slice(0, 8) : 'own'}-${id}`);
        let notes = '';
        try {
            let from = path.join(this.folder, 'tasks', id, t.package);
            if (this.host) notes = this.host.claim(id, 'owner').notes;
            else {
                try {
                    const got = await this.member.claim(id);
                    notes = String(got.notes || '');
                    from = await this.member.download({ id, ...got }, holder, this.onPercent, signal);
                } catch (e) {
                    if (e.code === 'lost') { this.gave.add(id); this.tick(); } // free again, as this error says: no news on top
                    throw e;
                }
            }
            try { await this.ask(['take-task', from], signal); } catch (e) { // it cannot be worked on here: free for the others
                if (!e.cancelled) await this.giveUp(id).catch(() => {});
                throw e;
            }
            this.mark(t);
            fs.rmSync(holder, { recursive: true, force: true });
            if (notes) await this.notes({ ...t, notes });
        } finally { this.getting.delete(id); }
        if (this.member) this.tick(); else this.onChange();
        return t.package;
    }

    async giveUp(id) {
        const t = this.find1(id);
        if (this.host) this.host.giveUp(id, 'owner'); else { this.gave.add(id); await this.member.giveUp(id); }
        this.unmark([t]);
        if (this.member) this.tick();
    }

    /** Finished work to the owner. → { waiting: true } when the owner's PC cannot be reached now: it goes by itself later */
    async submit(id, { signal, saved = false } = {}) {
        const t = this.find1(id);
        if (!saved && this.unsaved(t)) throw problem('这个镜头在 Blender 里有没保存的修改。请先在 Blender 里保存（Ctrl+S），再提交。', 'This shot has changes in Blender that are not saved. Save it there first (Ctrl+S), then submit.');
        this.result(t, 'sending');
        try {
            const w = await this.ask(['submission', t.package, path.join(this.root, 'tmp', 'submit')], signal);
            if (this.host) {
                await this.host.submit(id, 'owner', fs.createReadStream(w.file), { ...w, name: path.basename(w.file) });
                this.unmark([t]);
                this.result(t, 'sent');
                return {};
            }
            this.member.queue(id, { file: w.file, size: w.size, sha256: w.sha256, checked: w.checked, score: w.score });
        } catch (e) { this.result(t, 'failed', e); throw e; }
        return this.send(signal);
    }

    async send(signal) {
        const { member } = this;
        const sent = new Set(Object.keys(member.state.waiting));
        if (member.sending) return { waiting: true }; // something else is on its way: this goes next
        const e = await member.sendWaiting((percent, id) => { this.sending = { id, percent }; if (signal) this.onPercent(percent); else this.onChange(); }, signal);
        this.sending = null;
        if (!member.state || this.member !== member) return {};
        const { waiting } = member.state;
        const failed = member.refused; // left the list without being taken
        for (const t of this.tasks()) {
            if (!sent.has(t.id)) continue;
            if (waiting[t.id]) this.result(t, 'waiting', waiting[t.id].error);
            else if (e && e.cancelled && e.task === t.id) fs.rmSync(this.work(t, 'submit-result.json'), { force: true });
            else if (failed.has(t.id)) this.result(t, 'failed', failed.get(t.id));
            else this.result(t, 'sent');
            if (!waiting[t.id]) fs.rmSync(path.join(this.root, 'tmp', 'submit', `${t.package}.blend`), { force: true });
        }
        await this.sync();
        if (e && ['network', 'strange'].includes(e.code)) return { waiting: true };
        if (e) throw e;
        return {};
    }

    // ---------- The owner's ----------

    /** A file as a new task. → {} or { need_video: true } when no original was found and nobody said to go on without */
    async addTask(file, { video = '', without = false, signal } = {}) {
        const { id, folder } = this.host.newFolder();
        try {
            const r = await this.ask(['make-task', file, folder, ...(video ? ['--video', video] : []), ...(without ? ['--without'] : [])], signal);
            if (r.need_video) { fs.rmSync(folder, { recursive: true, force: true }); return { need_video: true, guess: r.guess || '' }; }
            await this.host.addTask(id, r);
            return {};
        } catch (e) {
            fs.rmSync(folder, { recursive: true, force: true });
            throw e;
        }
    }

    async giveBack(id, notes) {
        if (!String(notes || '').trim()) throw problem('请写上要改什么。', 'Write what has to be changed.');
        this.host.giveBack(id, notes);
        const t = this.find1(id);
        if (t.mine) { await this.notes(t); this.mark(t); }
    }

    /** The accepted work, whatever kind; or, in no workspace of one's own, null: every finished shot of this PC */
    exportItems() {
        if (!this.host) return null;
        const file = path.join(this.root, 'tmp', 'export.json');
        const items = this.host.accepted();
        if (!items.length) throw problem('还没有接受的任务可以导出。', 'No task is accepted yet, so there is nothing to export.');
        writeText(file, JSON.stringify(items));
        return file;
    }

    /** For the window */
    view() {
        const base = { me: this.pc.name, role: null, tasks: [], members: [], mineBefore: !this.host && !this.member ? Host.nameOf(this.folder) : '' };
        if (this.host) {
            const { port } = this.host;
            return {
                ...base, ...this.host.view('owner'), role: 'owner', online: true, known: true, getting: [...this.getting], waiting: [],
                code: this.host.state.code.replace(/(....)/, '$1-'), address: addresses().map((a) => (port === PORT ? a.address : `${a.address}:${port}`)), searchable: Boolean(this.host.search)
            };
        }
        if (this.member) {
            const { last, state, online, error, out } = this.member;
            const shown = { ...base, name: state.name, role: 'member', online, out, error: error && { zh: error.zh, en: error.en } };
            if (out) return { ...shown, waiting: [], getting: [] }; // removed by the owner: nothing there is theirs now
            return { ...shown, ...(last || {}), known: Boolean(last), getting: [...this.getting], sending: this.sending, waiting: Object.keys(state.waiting), troubles: Object.fromEntries(Object.entries(state.waiting).filter(([, w]) => w.error).map(([id, w]) => [id, w.error])) };
        }
        return base;
    }
}

module.exports = { Session };
