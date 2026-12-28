'use strict';

// New versions of Studio over the internet: a small signed notice says which installer is the newest, it is fetched in the background,
// and it is run when Studio closes. The installer has no Windows signature, so nothing of it counts until the notice carries a good
// signature of ours (the key of the offline updates, addon/model3d_studio/update.py) and the file has the size and SHA-256 the notice gives.
// release.py makes the notice. No Electron here: fetch and spawn come from outside.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { Readable } = require('stream');
const { problem, cancelled } = require('../common/errors');
const { readJson, sizeOf, writeText } = require('../common/files');
const { fetchFile, sha256 } = require('../workspace/transfer');
const { newer } = require('./setup');

/** The same keys as TRUSTED in update.py: a new one goes into both (docs/update-key-rotation.md) */
const KEYS = { '2026-1': 'c7f9f2ac4818de43b7d7923ddfeb8275c9de44e261486e0a6f8312c30422f171' };
const KIND = 'studio-installer'; // the key signs the offline updates too: one can never be taken for the other
const MOST_NOTICE = 64 * 1024;
const MOST_SIZE = 1024 ** 3;
const TRIES = 2; // an installer that was run this often and changed nothing is not run by itself again
const QUIET = 60e3; // the server says nothing for so long: given up, and gone on with later
const MOST_HOURS = 14 * 24; // a new version may take to reach every PC

const publicKey = (hex) => crypto.createPublicKey({ key: Buffer.concat([Buffer.from('302a300506032b6570032100', 'hex'), Buffer.from(hex, 'hex')]), format: 'der', type: 'spki' });
const signedBy = (keys, text, sig) => typeof text === 'string' && /^[0-9a-f]{128}$/.test(sig) && Object.values(keys).some((k) => crypto.verify(null, Buffer.from(text, 'utf8'), publicKey(k), Buffer.from(sig, 'hex')));

/** What a notice says, once it is signed and has its form. Throws for anything else */
function read(notice, keys = KEYS) {
    const { listed, sig } = notice && typeof notice === 'object' ? notice : {};
    if (!signedBy(keys, listed, sig)) throw problem('新版本的签名不对，没有使用。', 'The new version is not signed by Ybtianke, so it was not used.', { code: 'signature' });
    const r = JSON.parse(listed);
    const good = r && r.kind === KIND && r.schema === 1 && /^\d{1,4}\.\d{1,4}\.\d{1,4}$/.test(r.version) && Number.isSafeInteger(r.revision) && r.revision >= 0
        && /^[\w.-]{1,100}\.exe$/i.test(r.file) && /^[0-9a-f]{64}$/.test(r.sha256) && Number.isSafeInteger(r.size) && r.size > 0 && r.size <= MOST_SIZE && /^\d+\.\d+/.test(r.blender)
        && (r.hours === undefined || (Number.isFinite(r.hours) && r.hours >= 0 && r.hours <= MOST_HOURS && Number.isFinite(Date.parse(r.from))));
    if (!good) throw problem('新版本的说明有错误，没有使用。', 'The notice of the new version has a mistake, so it was not used.', { code: 'notice' });
    return r;
}

/** From when on a PC takes a version by itself (ms). The PCs come one after another, over the hours the notice names and in another order for
 * every version: so a mistake in it is noticed, and the next version is out, before everyone has it */
function turnOf(r, pc) {
    if (!r.hours) return 0;
    const share = parseInt(crypto.createHash('sha256').update(`${r.version}.${r.revision} ${pc}`).digest('hex').slice(0, 8), 16) / 2 ** 32;
    return Date.parse(r.from) + share * r.hours * 3600e3;
}

const asTool = (r) => ({ tool: r.version, bundleRevision: r.revision });
const series = (v) => String(v || '').split('.').slice(0, 2).join('.');

class Updates {
    /**
     * folder: where installers are kept. have: { tool, bundleRevision } of this Studio. feed: the address of the notice.
     * blender(): the version the tool here works with. pc(): this PC's own number. onChange(): what view() says is another now
     */
    constructor({ folder, have, feed, blender = () => '', pc = () => '', now = Date.now, keys = KEYS, fetch = globalThis.fetch, start = spawn, onChange = () => {}, log = () => {}, quiet = QUIET }) {
        Object.assign(this, { folder, have, feed, blender, pc, now, keys, fetch, start, onChange, log, quiet });
        this.stage = 'none'; // none, downloading, ready, stuck (ran, and changed nothing), blender (needs another Blender)
        this.found = null;
        this.percent = 0;
        this.busy = null; // the look that goes on, and whether the person asked for it
        this.asked = false;
        this.stopper = null;
    }

    view() { return { stage: this.stage, version: this.found ? this.found.version : '', percent: this.percent }; }

    set(stage, found = this.found) {
        Object.assign(this, { stage, found });
        this.onChange();
    }

    file(r = this.found) { return path.join(this.folder, r.file); }

    /** How often the installer of that version was run here */
    tries(r) {
        const t = readJson(path.join(this.folder, 'tried.json'));
        return t && t.sha256 === r.sha256 ? Number(t.times) || 0 : 0;
    }

    /** Look for a newer version and fetch it. One at a time: asked again meanwhile, the same answer. by: the person asked, who need not wait
     * for this PC's turn. → view() */
    check({ by = false } = {}) {
        if (this.busy && by && !this.asked) return this.busy.catch(() => {}).then(() => this.check({ by }));
        if (!this.busy) {
            this.asked = by;
            this.busy = this.look(by).finally(() => { this.busy = null; this.stopper = null; });
        }
        return this.busy;
    }

    stop() { if (this.stopper) this.stopper.abort(); }

    /** One request; onAnswer(response, alive) reads it, and calls alive() whenever something came */
    async get(url, headers, onAnswer) {
        const stop = new AbortController();
        const both = AbortSignal.any([stop.signal, this.stopper.signal]);
        let timer;
        const alive = () => { clearTimeout(timer); timer = setTimeout(() => stop.abort(), this.quiet); };
        alive();
        try { return await onAnswer(await this.fetch(url, { headers, signal: both, credentials: 'omit', cache: 'no-store' }), alive); } catch (e) {
            if (this.stopper.signal.aborted) throw cancelled();
            throw e;
        } finally { clearTimeout(timer); }
    }

    /** The newest version that was published, or null when none was yet */
    async newest() {
        const text = await this.get(this.feed, {}, async (r, alive) => {
            if (r.status === 404) return null;
            if (!r.ok) throw new Error(`${r.status} ${this.feed}`);
            const parts = [];
            let size = 0;
            for await (const block of Readable.fromWeb(r.body)) {
                alive();
                size += block.length;
                if (size > MOST_NOTICE) throw new Error('the notice is too long');
                parts.push(block);
            }
            return Buffer.concat(parts).toString('utf8');
        });
        return text === null ? null : read(JSON.parse(text), this.keys);
    }

    async look(by) {
        this.stopper = new AbortController();
        const r = await this.newest();
        if (!r || !newer(asTool(r), this.have)) {
            this.tidy();
            this.set('none', null);
            return this.view();
        }
        if (this.stage === 'ready' && this.found.sha256 === r.sha256 && sizeOf(this.file()) === r.size) return this.view();
        if (this.blender() && series(this.blender()) !== series(r.blender)) { // it would find no Blender it can use: not behind the person's back
            this.set('blender', r);
            return this.view();
        }
        this.tidy(r);
        if (!by && this.now() < turnOf(r, this.pc()) && sizeOf(this.file(r)) !== r.size) { // what the person fetched before is not left lying
            this.set('none', null);
            return this.view();
        }
        this.percent = 0;
        this.set('downloading', r);
        try { await this.download(r); } catch (e) {
            this.set('none', null);
            throw e.code === 'broken' ? problem('新版本没有完整下载。稍后会再试。', 'The new version did not arrive whole. It is tried again later.', { code: 'broken' }) : e;
        }
        this.set(this.tries(r) >= TRIES ? 'stuck' : 'ready');
        return this.view();
    }

    /** What came before the network broke is gone on with */
    async download(r) {
        let got = 0;
        const file = this.file(r);
        const open = (from, take) => this.get(new URL(r.file, this.feed).href, from ? { Range: `bytes=${from}-` } : {}, async (answer, alive) => {
            if (!answer.ok) throw new Error(`${answer.status} ${r.file}`);
            const source = Readable.fromWeb(answer.body);
            if (from && answer.status !== 206) { // the whole file again: not to be put behind the part that is here
                source.destroy();
                fs.rmSync(`${file}.part`, { force: true });
                throw problem('', '', { code: 'broken' });
            }
            source.on('data', alive);
            await take(source);
        });
        await fetchFile(open, file, r, (n) => {
            got += n;
            const percent = Math.min(100, Math.floor((got * 100) / r.size));
            if (percent === this.percent) return;
            this.percent = percent;
            this.onChange();
        });
    }

    /** Installers of other versions go; keep: the one that is wanted now */
    tidy(keep = null) {
        const names = keep ? [keep.file, `${keep.file}.part`, 'tried.json'] : [];
        for (const name of fs.existsSync(this.folder) ? fs.readdirSync(this.folder) : []) {
            if (names.includes(name) || !/(\.exe|\.part|^tried\.json)$/i.test(name)) continue;
            try { fs.rmSync(path.join(this.folder, name), { force: true }); } catch (e) { this.log('update', e.message); }
        }
    }

    /** What is left of versions this Studio is, or is past: their installers did their work. Also where updates are off and nothing is looked
     * for. By the names that release.py gives; whatever else is there stays */
    clearOld() {
        for (const name of fs.existsSync(this.folder) ? fs.readdirSync(this.folder) : []) {
            const [, version] = /^Ybtianke-Studio-Setup-(\d+\.\d+\.\d+)\.exe(?:\.part)?$/i.exec(name) || [];
            if (!version || newer({ tool: version, bundleRevision: 0 }, this.have)) continue;
            if (version === this.have.tool && !fs.existsSync(path.join(this.folder, 'tried.json'))) continue; // built again, and not run yet
            try { fs.rmSync(path.join(this.folder, name), { force: true }); } catch (e) { this.log('update', e.message); }
        }
    }

    /**
     * Run the installer without questions; Studio must end right after. again: it opens Studio when it is done. by: the person asked for
     * it, so also one that did not work before. → was it started
     */
    async install({ again = false, by = false } = {}) {
        const r = this.found;
        if (!r || !(this.stage === 'ready' || (by && this.stage === 'stuck'))) return false;
        const file = this.file();
        if (sizeOf(file) !== r.size || await sha256(file) !== r.sha256) { // changed since it was fetched
            fs.rmSync(file, { force: true });
            this.set('none', null);
            return false;
        }
        writeText(path.join(this.folder, 'tried.json'), JSON.stringify({ sha256: r.sha256, times: this.tries(r) + 1 }));
        const child = this.start(file, ['/S', '--updated', ...(again ? ['--force-run'] : [])], { detached: true, stdio: 'ignore', cwd: this.folder });
        await new Promise((resolve, reject) => { child.once('spawn', resolve); child.once('error', reject); });
        child.unref();
        return true;
    }
}

module.exports = { Updates, KEYS, readRelease: read, turnOf };
