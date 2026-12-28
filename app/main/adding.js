'use strict';

// Files, ZIPs and folders as tasks of the workspace

const fs = require('fs');
const path = require('path');
const { problem, said } = require('../common/errors');
const studio = require('../studio');
const { askVideo } = require('./dialogs');
const { state, percent, signal } = require('./state');

const isFolder = (p) => Boolean(fs.statSync(p, { throwIfNoEntry: false })?.isDirectory());

/** One after another; one that fails keeps no other back. → { ok, added, turned: their videos were stored sideways, same: titles of tasks
 * that were made from one of these files before, failed: [{ title, zh, en }] } */
async function addAll(paths) {
    const { session } = state;
    const stop = signal();
    const packed = paths.filter((p) => isFolder(p) || /\.zip$/i.test(p));
    if (packed.length && !studio.knows(state.root, 'unpack-tasks')) throw problem('这台电脑用的是 Studio 以前的版本，它不能把 ZIP 和文件夹变成任务。请在“帮助”里换回较新的版本。', 'This PC uses the earlier version of Studio, which cannot turn ZIPs and folders into tasks. Change back to the newer one in Help.');
    const inside = packed.length ? await session.unpack(packed, stop) : { files: [], failed: [], done() {} };
    const out = { ok: true, added: 0, turned: 0, same: [], failed: [...inside.failed] };
    const files = [...paths.filter((p) => !packed.includes(p)), ...inside.files];
    try {
        for (const [n, file] of files.entries()) {
            percent(Math.floor(n * 100 / files.length));
            try {
                let r = await session.addTask(file, { signal: stop });
                if (r.need_video) {
                    const how = await askVideo(file, r);
                    if (!how) continue;
                    r = await session.addTask(file, { ...(how[1] ? { video: how[1] } : { without: true }), signal: stop });
                }
                out.added++;
                if (r.turned) out.turned++;
                if (r.same && !out.same.includes(r.same)) out.same.push(r.same);
            } catch (e) {
                if (e.cancelled) return out.added || out.failed.length ? out : { cancelled: true };
                out.failed.push({ title: path.basename(file), ...said(e) });
            }
        }
        return out;
    } finally { inside.done(); }
}

module.exports = { addAll };
