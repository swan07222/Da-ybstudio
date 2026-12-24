'use strict';

// Where the Studio folder may be, and taking it to another place

const fs = require('fs');
const path = require('path');
const { problem, cancelled } = require('../common/errors');

const within = (inner, outer) => { const rel = path.relative(outer.toLowerCase(), inner.toLowerCase()); return !rel || (!rel.startsWith('..') && !path.isAbsolute(rel)); };

/** The folder is one that OneDrive copies to the internet: it holds and uploads videos and work while Studio uses them */
const inOneDrive = (root, env = process.env) => ['OneDrive', 'OneDriveConsumer', 'OneDriveCommercial'].some((k) => env[k] && within(path.resolve(root), path.resolve(env[k])));

const LONGEST_ROOT = 100; // as in addon/model3d_studio/selftest.py: below a longer one Blender's checker runs into Windows' limit of 260

/** Say no to a place for the Studio folder where Studio would not start */
function shortEnough(root) {
    const { length } = path.resolve(root);
    if (length > LONGEST_ROOT) throw problem(`这个位置的路径太长（最多 ${LONGEST_ROOT} 个字符）。请选择较短的位置，例如 D:\\Ybtianke。没有移动任何文件。`, `The path of that place is too long (at most ${LONGEST_ROOT} characters). Choose a shorter one, for example D:\\Ybtianke. Nothing was moved.`, { details: `${length} > ${LONGEST_ROOT}: ${root}` });
}

const NOT_MOVED = new Set(['tmp', path.join('app', 'settings', 'blender-pid.json')]);

/**
 * Copy the whole Studio folder to another place and check it: every file there, of the same size. The old one is not touched, and what was
 * copied is taken away again when it could not be finished. to: a folder that is empty or not there yet
 */
async function copyFolder(from, to, { onPercent = () => {}, signal = undefined, free = (dir) => { const s = fs.statfsSync(dir); return s.bavail * s.bsize; } } = {}) {
    if (within(to, from) || within(from, to)) throw problem('请选择现在的 Studio 文件夹以外的位置。', 'Choose a place outside the present Studio folder.');
    if (fs.existsSync(to) && fs.readdirSync(to).length) throw problem('那里已经有一个不是空的文件夹。', 'There is a folder there already that is not empty.');
    const files = [];
    const walk = (rel) => {
        for (const e of fs.readdirSync(path.join(from, rel), { withFileTypes: true })) {
            const at = path.join(rel, e.name);
            if (NOT_MOVED.has(at)) continue;
            if (e.isDirectory()) walk(at);
            else if (e.isFile()) files.push({ rel: at, size: fs.statSync(path.join(from, at)).size });
        }
    };
    walk('');
    const total = files.reduce((n, f) => n + f.size, 0);
    const there = fs.existsSync(to);
    fs.mkdirSync(to, { recursive: true });
    try {
        if (free(to) < total + 2 ** 30) throw problem('那个磁盘的空间不够。', 'That disk does not have enough free space.');
        let done = 0;
        for (const f of files) {
            if (signal && signal.aborted) throw cancelled();
            const target = path.join(to, f.rel);
            fs.mkdirSync(path.dirname(target), { recursive: true });
            await fs.promises.copyFile(path.join(from, f.rel), target); // Windows keeps the time, which the last check goes by
            if (fs.statSync(target).size !== f.size || fs.statSync(path.join(from, f.rel)).size !== f.size) throw new Error(`${f.rel} is not whole`);
            done += f.size;
            onPercent(total ? Math.floor(done * 100 / total) : 100);
        }
    } catch (e) {
        for (const n of fs.readdirSync(to)) await fs.promises.rm(path.join(to, n), { recursive: true, force: true }).catch(() => {});
        if (!there) fs.rmSync(to, { recursive: true, force: true });
        throw e;
    }
    return files.length;
}

module.exports = { LONGEST_ROOT, inOneDrive, shortEnough, copyFolder };
