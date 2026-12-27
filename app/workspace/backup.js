'use strict';

// A workspace is on its owner's PC only. A copy of it in another place, and going on with such a copy on this PC or another one: the
// members' Studios find it again by the workspace's own number, without joining.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { problem, cancelled } = require('../common/errors');
const { rename } = require('../common/files');
const { fileName } = require('../common/names');
const { FILE, SHA } = require('./protocol');
const { isObject, readKept, writeJson } = require('./storage');
const { isState } = require('./tasks');
const { sha256 } = require('./transfer');

const TRIES = 3; // newer work can come in while the files are copied: then it is begun again with the list as it is now
const SPARE = 200 * 2 ** 20; // bytes left free on the disk
const TASK = /^t\d{1,9}$/;
const SENT = /^(?:[0-9a-f]{8}\/)?[a-z0-9_-]+\.(?:zip|blend)$/; // tasks.js submit

const within = (inner, outer) => { const rel = path.relative(outer.toLowerCase(), inner.toLowerCase()); return !rel || (!rel.startsWith('..') && !path.isAbsolute(rel)); };
const stamp = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}${String(d.getMinutes()).padStart(2, '0')}`;
const free = (dir) => { const s = fs.statfsSync(dir); return s.bavail * s.bsize; };

/** A folder that is not there yet */
function newPlace(folder) {
    for (let n = 1; ; n++) {
        const to = n === 1 ? folder : `${folder} (${n})`;
        if (!fs.existsSync(to)) return to;
    }
}

/** Every file the list names: [{ rel, size, sha256, task }], rel from the workspace's folder */
const filesOf = (state) => state.tasks.flatMap((t) => [
    ...t.files.map((f) => ({ rel: path.join('tasks', t.id, t.package, f.rel), size: f.size, sha256: f.sha256, task: t.title })),
    ...(t.sent ? [{ rel: path.join('sent', t.id, t.sent.file), size: t.sent.size, sha256: t.sent.sha256, task: t.title }] : [])
]);

/** Nothing in the list leads out of the workspace's folder. A backup may come from anywhere, and what its list names is copied, and removed later */
const staysIn = (state) => state.tasks.every((t) => {
    const whole = (f) => isObject(f) && Number.isSafeInteger(f.size) && SHA.test(f.sha256);
    return TASK.test(t.id) && t.files.every((f) => whole(f) && FILE.test(f.rel)) && (!t.sent || (whole(t.sent) && SENT.test(t.sent.file)));
});

/** The files of a list from one folder to another, each whole and the one the list means. → the titles of tasks with files that are not there */
async function copyFiles(state, from, to, { onPercent = () => {}, signal = undefined, space = free } = {}) {
    const files = filesOf(state);
    const total = files.reduce((n, f) => n + f.size, 0) || 1;
    if (space(to) < total + SPARE) throw problem('那个磁盘的空间不够。', 'That disk does not have enough free space.');
    const missing = new Set();
    let done = 0;
    for (const f of files) {
        if (signal && signal.aborted) throw cancelled();
        const target = path.join(to, f.rel);
        fs.mkdirSync(path.dirname(target), { recursive: true });
        try { await fs.promises.copyFile(path.join(from, f.rel), target); } catch (e) {
            if (!['ENOENT', 'ENOTDIR'].includes(e.code)) throw e;
            missing.add(f.task);
            continue;
        }
        if (await sha256(target) !== f.sha256) { fs.rmSync(target, { force: true }); missing.add(f.task); }
        done += f.size;
        onPercent(Math.min(100, Math.floor(done * 100 / total)));
    }
    return [...missing];
}

/**
 * The workspace of a host into a new folder inside to, named after it and the time. outside: the Studio folder, where a copy would be lost
 * together with it. → { folder, missing: titles of tasks whose files are gone here too }
 */
async function backUp(host, to, { outside = '', ...options } = {}) {
    if (outside && within(path.resolve(to), path.resolve(outside))) throw problem('请选择 Studio 文件夹以外的位置，最好是另一个磁盘。', 'Choose a place outside the Studio folder, best on another disk.');
    const folder = newPlace(path.join(to, `${fileName(host.state.name)} ${stamp()}`));
    const part = `${folder}.part`;
    try {
        for (let n = 1; ; n++) {
            const state = JSON.parse(JSON.stringify(host.state));
            fs.rmSync(part, { recursive: true, force: true });
            fs.mkdirSync(part, { recursive: true });
            const missing = await copyFiles(state, host.folder, part, options);
            // files that are not there now, though the list has changed since: they went because newer ones came
            if (missing.length && n < TRIES && JSON.stringify(filesOf(host.state)) !== JSON.stringify(filesOf(state))) continue;
            writeJson(path.join(part, 'state.json'), state);
            await rename(part, folder);
            return { folder, missing };
        }
    } catch (e) {
        fs.rmSync(part, { recursive: true, force: true });
        throw e;
    }
}

/** The workspace a folder holds: { folder, state }, or null. The Studio folder of another PC counts too: it is in its workspace/ */
function workspaceIn(folder) {
    for (const at of [folder, path.join(folder, 'workspace')]) {
        const state = readKept(path.join(at, 'state.json'), isState);
        if (state) return { folder: at, state };
    }
    return null;
}

/** The workspace a folder holds to where this PC keeps its own (to). One that is there is put aside under a name of its own */
async function putBack(from, to, options = {}) {
    const found = workspaceIn(from);
    if (!found) throw problem('这个文件夹里没有工作区。请选择备份出来的文件夹（里面有 state.json）。', 'There is no workspace in that folder. Choose the folder a backup made (state.json is in it).');
    if (!staysIn(found.state)) throw problem('这个备份的任务列表不对，所以没有打开。', 'The list of tasks in this backup is not right, so it was not opened.');
    if (within(path.resolve(found.folder), path.resolve(to))) throw problem('这就是这台电脑上的工作区。请用“重新打开”。', 'That is this PC’s own workspace. Use “Open again”.');
    const part = `${to}-in-${crypto.randomBytes(4).toString('hex')}`;
    try {
        fs.mkdirSync(part, { recursive: true });
        const missing = await copyFiles(found.state, found.folder, part, options);
        writeJson(path.join(part, 'state.json'), found.state);
        if (fs.existsSync(to)) await rename(to, newPlace(`${to}-before ${stamp()}`));
        await rename(part, to);
        return { name: found.state.name, missing };
    } catch (e) {
        fs.rmSync(part, { recursive: true, force: true });
        throw e;
    }
}

module.exports = { backUp, putBack, workspaceIn };
