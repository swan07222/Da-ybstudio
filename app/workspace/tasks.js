'use strict';

// The tasks of a workspace, on the owner's PC. It alone decides who has a task, so two people never get the same one. The list is
// workspace/state.json; the files of the tasks are in workspace/tasks, the finished work in workspace/sent.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { problem } = require('../common/errors');
const { freeSpace, renameNow } = require('../common/files');
const { SHOT, clean } = require('../common/names');
const { DAY, SHA, WRONG, about, going } = require('./protocol');
const { isObject, readKept, writeJson } = require('./storage');
const { receive, listFiles } = require('./transfer');

const LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // no 0 O 1 I L
const AWAY = 15e3; // ms without a word from a member: shown as away
const MOST_WORDS = 5000; // of what the owner writes about a task
const MOST_BYTES = 64 * 2 ** 30;
const GONE = ['ENOENT', 'ENOTDIR'];

const newCode = () => Array.from({ length: 8 }, () => LETTERS[crypto.randomInt(LETTERS.length)]).join('');
/** The list has the shape that is needed here */
const isState = (s) => isObject(s) && [s.id, s.name, s.code].every((v) => typeof v === 'string') && isObject(s.owner) && isObject(s.members)
    && Array.isArray(s.tasks) && s.tasks.every((t) => isObject(t) && typeof t.id === 'string' && SHOT.test(t.package) && Array.isArray(t.files)) && Number.isSafeInteger(s.next);
const words = (text) => String(text || '').trim().slice(0, MOST_WORDS);
/** Nobody has it any more: anyone can claim it */
const free = (t) => Object.assign(t, { status: 'available', by: null });

class Tasks {
    /** folder: <root>/workspace. onChange(): something the owner's window shows changed */
    constructor(folder, { onChange = () => {}, onNews = () => {}, now = Date.now } = {}) {
        this.folder = folder;
        this.file = path.join(folder, 'state.json');
        this.onChange = onChange;
        this.onNews = onNews; // work came in: worth telling the owner, whatever they are doing
        this.now = now;
        this.seen = new Map(); // member id -> { at, doing }
        this.state = readKept(this.file, isState);
        this.saved = JSON.stringify(this.state);
    }

    static exists(folder) { return fs.existsSync(path.join(folder, 'state.json')) || fs.existsSync(path.join(folder, 'state.json.bak')); }

    /** The name of the workspace kept in folder, '' when there is none */
    static nameOf(folder) { return (readKept(path.join(folder, 'state.json'), isState) || {}).name || ''; }

    create(name, owner) {
        // files of a workspace whose list is lost stay where they are: new tasks get numbers after theirs
        const there = ['tasks', 'sent'].flatMap((d) => { try { return fs.readdirSync(path.join(this.folder, d)); } catch (_) { return []; } });
        const next = Math.max(0, ...there.map((n) => Number((/^t(\d{1,9})$/.exec(n) || [])[1] || 0))) + 1;
        this.state = { schema: 1, id: crypto.randomUUID(), name: clean(name) || 'Workspace', owner: { name: clean(owner) }, code: newCode(), members: {}, tasks: [], next };
        this.save();
    }

    /** What could not be written did not happen: the others must never be told of something that a restart forgets */
    save() {
        try { writeJson(this.file, this.state); } catch (e) {
            this.state = JSON.parse(this.saved);
            throw Object.assign(WRONG.disk(), { details: e.message });
        }
        this.saved = JSON.stringify(this.state);
        this.onChange();
    }

    // ---------- What the owner does ----------

    task(id) {
        const t = this.state.tasks.find((x) => x.id === id);
        if (!t) throw WRONG.gone();
        return t;
    }

    rename({ name, owner }) {
        if (name !== undefined && clean(name)) this.state.name = clean(name);
        if (owner !== undefined && clean(owner)) this.state.owner.name = clean(owner);
        this.save();
    }

    changeCode() { this.state.code = newCode(); this.save(); }

    /** A folder for one new task; files.make_task fills it, then addTask() takes it into the list */
    newFolder() {
        const id = `t${this.state.next}`;
        this.state.next += 1;
        this.save();
        const folder = path.join(this.folder, 'tasks', id);
        fs.rmSync(folder, { recursive: true, force: true });
        fs.mkdirSync(folder, { recursive: true });
        return { id, folder };
    }

    /** instructions: what is to be done, when the file itself says so (a shot of the website brings its reviewer's notes). source: the sha256 of
     * the file it was made from. → the title of a task made from the same file, '' when there is none: it may be meant, so both stay */
    async addTask(id, { package: name, title, video, instructions = '', source = '' }) {
        if (!SHOT.test(name)) throw WRONG.gone();
        if (this.state.tasks.some((t) => t.package === name)) {
            fs.rmSync(path.join(this.folder, 'tasks', id), { recursive: true, force: true });
            throw problem('这个文件已经是任务了。', 'That file is a task here already.', { code: 'there' });
        }
        const files = await listFiles(path.join(this.folder, 'tasks', id, name));
        const same = source && this.state.tasks.find((t) => t.source === source);
        this.state.tasks.push({ id, package: name, ...(source ? { source } : {}), title: clean(title, 100) || name, video: Boolean(video), files, status: 'available', by: null, for: null, due: '', urgent: false, instructions: words(instructions), notes: '', round: 0, sent: null, history: [] });
        this.save();
        return same ? same.title : '';
    }

    /** What the owner says about a task: its title, what is to be done, who it is kept for ('' anyone), until when (YYYY-MM-DD) and whether it
     * goes first */
    setTask(id, { title, instructions, for: who, due, urgent }) {
        const t = this.task(id);
        if (title !== undefined && clean(title, 100)) t.title = clean(title, 100);
        if (instructions !== undefined) t.instructions = words(instructions);
        if (who !== undefined) t.for = who === 'owner' || Object.hasOwn(this.state.members, String(who)) ? String(who) : null;
        if (due !== undefined) t.due = DAY.test(String(due)) ? String(due) : '';
        if (urgent !== undefined) t.urgent = Boolean(urgent);
        this.save();
    }

    /** What happened to a task, for whoever works on it next: { at, what, by, notes, score } */
    note(t, what, by, more = {}) { t.history = [...(t.history || []), { at: this.now(), what, by: this.who(by), ...more }].slice(-50); }

    removeTask(id) {
        this.task(id);
        this.state.tasks = this.state.tasks.filter((t) => t.id !== id);
        this.save();
        // someone may be reading it: then the folder stays behind, in nobody's way
        try { fs.rmSync(path.join(this.folder, 'tasks', id), { recursive: true, force: true, maxRetries: 3 }); } catch (_) { /* above */ }
    }

    /** Take a task away from who has it: anyone can claim it again, and what is still to change goes with it. Finished work already sent
     * is kept until new work comes */
    release(id) {
        const t = this.task(id);
        if (t.status === 'accepted') throw WRONG.notYours();
        this.note(t, 'released', t.by);
        free(t);
        this.save();
    }

    accept(id) {
        const t = this.task(id);
        if (t.status !== 'submitted') throw WRONG.gone();
        t.status = 'accepted';
        this.note(t, 'accepted', 'owner');
        this.save();
    }

    giveBack(id, notes) {
        const t = this.task(id);
        if (!['submitted', 'accepted'].includes(t.status)) throw WRONG.gone();
        const said = words(notes);
        const there = t.by === 'owner' || Object.hasOwn(this.state.members, t.by || '');
        this.note(t, 'returned', 'owner', { notes: said });
        // whoever made it has left the workspace: anyone can go on with it
        Object.assign(t, { status: there ? 'returned' : 'available', by: there ? t.by : null, notes: said, round: t.round + 1 });
        this.save();
    }

    removeMember(id) {
        for (const t of this.state.tasks) {
            if (t.for === id) t.for = null;
            if (t.by === id && going(t)) free(t);
        }
        const m = this.state.members[id];
        if (m) this.state.removed = Object.fromEntries([...Object.entries(this.state.removed || {}).filter(([k]) => k !== id), [id, m.token]].slice(-200));
        delete this.state.members[id];
        this.seen.delete(id);
        this.save();
    }

    /** The accepted work, for "Export all finished": [{ task, title, file, sha256 }]. onlyNew: without what was exported as it is now */
    accepted(onlyNew = false) {
        return this.state.tasks.filter((t) => t.status === 'accepted' && t.sent && !(onlyNew && this.wasExported(t))).map((t) => ({ task: t.id, title: t.title, file: this.sentFile(t), sha256: t.sent.sha256 }));
    }

    wasExported(t) { return Boolean(t.sent && t.exported && t.exported.sha256 === t.sent.sha256); }

    /** These items of accepted() are where the owner wanted them: another export would only make a second copy */
    exported(items) {
        for (const { task, sha256 } of items) {
            const t = this.state.tasks.find((x) => x.id === task);
            if (t) t.exported = { at: this.now(), sha256 };
        }
        if (items.length) this.save();
    }

    /** Work of others that is whole, and that only their PC says passed: this one's own checker is still to look at it */
    toCheck() { return this.state.tasks.filter((t) => t.status === 'submitted' && t.by !== 'owner' && t.sent && t.sent.checked && t.sent.look && t.sent.look.whole && !('passed' in t.sent.look)); }

    /** What this PC found in work that came in (received.py): that it passed is until then only what the other PC says. sha256: of what was
     * looked at, for newer work may have come meanwhile */
    looked(id, sha256, look) {
        const t = this.state.tasks.find((x) => x.id === id);
        if (!t || !t.sent || t.sent.sha256 !== sha256) return;
        const text = (v) => String(v || '').slice(0, 500);
        t.sent.look = { whole: Boolean(look.whole), video: text(look.video), zh: text(look.zh), en: text(look.en), ...('passed' in look ? { passed: Boolean(look.passed), score: Number.isFinite(look.score) ? look.score : null } : {}) };
        this.save();
    }

    /** The original video a task was handed out with */
    videoSha(t) { return (t.files.find((f) => f.rel.startsWith('target/')) || {}).sha256 || ''; }

    sentFile(t) { return path.join(this.folder, 'sent', t.id, t.sent.file); }

    // ---------- What anyone with a task does: the owner here, the members through answer() ----------

    who(id) { return id === 'owner' ? this.state.owner.name : (this.state.members[id] || {}).name || ''; }

    claim(id, who) {
        const t = this.task(id);
        const again = t.by === who && going(t);
        if (!again && t.status !== 'available') throw WRONG.taken(this.who(t.by));
        if (!again && t.for && t.for !== who) throw WRONG.kept(this.who(t.for));
        if (!this.whole(t)) throw this.lost(t, who); // whoever claims comes for the files
        if (t.lost) { delete t.lost; if (again) this.save(); }
        if (again) return t;
        this.note(t, 'claimed', who);
        Object.assign(t, { status: 'claimed', by: who, claimed: this.now() });
        this.save();
        return t;
    }

    /** Every file of a task is where it was put, and as big */
    whole(t) {
        return t.files.every((f) => {
            try { return fs.statSync(path.join(this.folder, 'tasks', t.id, t.package, f.rel)).size === f.size; } catch (e) { return !GONE.includes(e.code); }
        });
    }

    /** The files who came for are gone: the task is free again, for nothing can be done with it, and the owner hears which one it is.
     * `lost` is only a mark beside a status every Studio knows. → the error to say */
    lost(t, who) {
        const first = !t.lost;
        const had = t.by === who && going(t);
        if (had) {
            this.note(t, 'lost', who);
            free(t);
        }
        t.lost = true;
        if (first || had) this.save();
        const name = this.who(who);
        if (first && who !== 'owner') this.onNews({ zh: `“${t.title}”的文件在这台电脑上丢失或损坏了，${name} 没能拿到。请删除这个任务，再重新添加。`, en: `The files of “${t.title}” are missing or damaged on this PC, so ${name} could not get them. Remove the task and add it again.`, about: about(t) });
        return WRONG.lost();
    }

    giveUp(id, who) {
        const t = this.task(id);
        if (t.by !== who || !going(t)) throw WRONG.notYours();
        this.note(t, 'gave-up', who);
        free(t);
        this.save();
    }

    /** round: how often the task had been returned when this work was made ready (a Studio before 0.9.1 does not say) */
    maySubmit(id, who, sha, round) {
        const t = this.task(id);
        // it came already, and the answer was lost. What the owner said of it since still stands
        const came = t.by === who && t.sent && t.sent.sha256 === sha;
        if (came && (t.status === 'submitted' || t.status === 'accepted' || (Number.isSafeInteger(round) && round < t.round))) return null;
        if (t.by !== who || !going(t)) throw WRONG.notYours();
        return t;
    }

    /** Finished work in, from a stream. meta: { size, sha256, checked, score, name, round }. → it came before, and was returned since */
    async submit(id, who, stream, meta) {
        const t = this.maySubmit(id, who, meta.sha256, meta.round);
        if (!t) { stream.resume(); return this.task(id).status === 'returned'; }
        const score = Number.isFinite(meta.score) ? meta.score : null;
        const kind = meta.checked ? '.zip' : '.blend';
        const wanted = [t.package + kind, `${t.package}-repair${kind}`];
        const file = wanted.includes(meta.name) ? meta.name : wanted[0];
        if (!SHA.test(meta.sha256) || !Number.isSafeInteger(meta.size) || meta.size <= 0 || meta.size > MOST_BYTES) throw WRONG.broken();
        if (t.video && !meta.checked) throw WRONG.unchecked();
        const folder = path.join(this.folder, 'sent', t.id);
        fs.mkdirSync(folder, { recursive: true });
        if (freeSpace(folder) < meta.size + 200 * 2 ** 20) throw WRONG.full();
        const inbox = path.join(folder, `.in-${crypto.randomBytes(4).toString('hex')}`);
        let top = ''; // what this submission adds to the folder, and its file there
        let place = '';
        try {
            await receive(stream, inbox, meta.size, meta.sha256, () => { const s = this.seen.get(who); if (s) s.at = this.now(); });
            if (this.maySubmit(id, who, meta.sha256, meta.round) !== t) return false; // released, or sent twice, while it came
            // never over the one before, which the list names until this one is in it: that name taken, it gets a folder of its own
            top = fs.existsSync(path.join(folder, file)) ? path.basename(inbox).slice('.in-'.length) : file;
            place = top === file ? file : `${top}/${file}`;
            fs.mkdirSync(path.dirname(path.join(folder, place)), { recursive: true });
            renameNow(inbox, path.join(folder, place));
            this.note(t, 'submitted', who, { score });
            Object.assign(t, { status: 'submitted', notes: '', sent: { file: place, by: this.who(who), size: meta.size, sha256: meta.sha256, checked: Boolean(meta.checked), score, at: this.now() } });
            this.save();
        } catch (e) {
            if (top) fs.rmSync(path.join(folder, top), { recursive: true, force: true });
            throw e;
        } finally { fs.rmSync(inbox, { force: true }); }
        for (const old of fs.readdirSync(folder)) {
            if (old === top || old.startsWith('.in-')) continue;
            // being watched, perhaps: it goes when the next one comes
            try { fs.rmSync(path.join(folder, old), { recursive: true, force: true }); } catch (_) { /* above */ }
        }
        if (who !== 'owner') this.onNews({ zh: `${this.who(who)} 提交了“${t.title}”。`, en: `${this.who(who)} submitted “${t.title}”.`, about: about(t) });
        return false;
    }

    // ---------- What is shown ----------

    view(who) {
        const { state } = this;
        const all = who === 'owner';
        return {
            id: state.id,
            name: state.name,
            owner: state.owner.name,
            tasks: state.tasks.map((t) => ({
                id: t.id, package: t.package, title: t.title, video: t.video, status: t.status, mine: t.by === who, by: this.who(t.by) || (t.by && t.sent && t.sent.by) || '', round: t.round,
                size: t.files.reduce((n, f) => n + f.size, 0),
                for: this.who(t.for), forMe: t.for === who, due: t.due || '', urgent: Boolean(t.urgent), instructions: t.instructions || '', lost: Boolean(t.lost),
                ...(all ? { forId: t.for || '', ...(this.wasExported(t) ? { exported: t.exported.at } : {}) } : {}),
                ...(all || t.by === who ? { notes: t.notes, history: t.history || [], sent: t.sent && { checked: t.sent.checked, score: t.sent.score, at: t.sent.at, sha256: t.sent.sha256, ...(all && t.sent.look ? { look: t.sent.look } : {}) } } : {})
            })),
            members: Object.entries(state.members).map(([id, m]) => {
                const seen = this.seen.get(id);
                const here = Boolean(seen && this.now() - seen.at < AWAY);
                const task = here && seen.doing && state.tasks.find((t) => t.id === seen.doing.task);
                return { ...(all ? { id } : {}), name: m.name, me: id === who, here, doing: here && seen.doing ? { ...seen.doing, task: task ? task.title : null } : null };
            })
        };
    }
}

module.exports = { Tasks, GONE, isState };
