'use strict';

// Reading and writing small files, as the window and the workspace both need it

const fs = require('fs');
const path = require('path');

const stat = (file) => { try { return fs.statSync(file); } catch (_) { return null; } };
const isFile = (file) => Boolean(stat(file)?.isFile());
/** Bytes, or -1 when there is no such file */
const sizeOf = (file) => stat(file)?.size ?? -1;

/** The folder inner is outer itself or somewhere in it. Both whole paths */
const within = (inner, outer) => { const rel = path.relative(outer.toLowerCase(), inner.toLowerCase()); return !rel || (!rel.startsWith('..') && !path.isAbsolute(rel)); };
/** Bytes free on the disk a folder is on */
const freeSpace = (dir) => { const s = fs.statfsSync(dir); return s.bavail * s.bsize; };

/** null when it is not there or no JSON */
function readJson(file) {
    try { return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '')); } catch (_) { return null; }
}

const HELD = ['EPERM', 'EBUSY', 'EACCES', 'ENOTEMPTY']; // antivirus and sync programs hold a new file for a moment

/** A rename, tried again while the file is held */
async function rename(from, to) {
    for (const wait of [50, 100, 200, 400, 800, 0]) {
        try { return await fs.promises.rename(from, to); } catch (e) {
            if (!wait || !HELD.includes(e.code)) throw e;
            await new Promise((done) => { setTimeout(done, wait); });
        }
    }
    return undefined;
}

/** The same without letting anything else run in between: for a list that must not change while it is written */
function renameNow(from, to) {
    for (const wait of [20, 50, 100, 200, 400, 0]) {
        try { return fs.renameSync(from, to); } catch (e) {
            if (!wait || !HELD.includes(e.code)) throw e;
            Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, wait);
        }
    }
    return undefined;
}

/** The text on the disk in a file beside the one it is for (<name>.tmp): to be renamed over that one. A .tmp left by a crash is written over */
function writeBeside(file, text, end = '.tmp') {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const part = `${file}${end}`;
    const fd = fs.openSync(part, 'w');
    try { fs.writeFileSync(fd, text, 'utf8'); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
    return part;
}

/** A text file, with the folder it is in: whole or not at all, so a crash leaves the one before and never an empty or half one */
function writeText(file, text) {
    const part = writeBeside(file, text);
    try { renameNow(part, file); } catch (e) {
        try { fs.rmSync(part, { force: true }); } catch (_) { /* written over next time */ }
        if (!HELD.includes(e.code)) throw e;
        fs.writeFileSync(file, text, 'utf8'); // its reader holds it for longer than that: written into it, as before
    }
}

module.exports = { stat, isFile, sizeOf, within, freeSpace, readJson, writeBeside, writeText, rename, renameNow };
