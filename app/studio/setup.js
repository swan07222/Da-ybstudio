'use strict';

// Set up the Studio folder (Documents\Ybtianke Studio) from the installer's copy of the tool. The folder's layout is the add-on's
// (bundle.py) and is shared with the Ybtianke desktop app: files only.

const fs = require('fs');
const path = require('path');
const { execFile } = require('child_process');
const { readJson, rename, stat, writeText } = require('../common/files');
const { problem } = require('../common/errors');
const { findBlender, pythonOf } = require('./blender');
const { running } = require('./running');
const { toolEnv } = require('./tool');

const FOLDERS = ['jobs', 'finished', 'tmp', 'help', 'models', 'app', path.join('app', 'settings')];
/** Kept through a new version: what the person chose, and the version before */
const KEPT = new Set(['settings', 'previous']);
const numbers = (v) => String((v && v.tool) || '0').split('.').map(Number);
const revision = (v) => Number(v.bundleRevision) || 0;
const newer = (a, b) => {
    const [x, y] = [numbers(a), numbers(b)];
    for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
    return revision(a) > revision(b);
};

const remove = (what) => fs.promises.rm(what, { recursive: true, force: true });

/** Tool files that are missing or are not the installer's: other size, or written at another time (copies keep the time) */
function broken(app, source, version) {
    return [...Object.keys(version.sizes || {}), ...Object.keys(version.sha256 || {})].filter((rel) => {
        const [good, here] = [stat(path.join(source, rel)), stat(path.join(app, rel))];
        return good && (!here || here.size !== good.size || Math.abs(here.mtimeMs - good.mtimeMs) > 2000);
    });
}

const HALF = '.update-old-previous'; // there while the parts are exchanged; it holds the version before the one before

/** An exchange that was cut off (a power cut, a file in use): every part goes back to where it was */
async function undoHalf(app) {
    const half = path.join(app, HALF);
    if (!fs.existsSync(half)) return;
    const previous = path.join(app, 'previous');
    for (const name of fs.existsSync(previous) ? fs.readdirSync(previous) : []) {
        await remove(path.join(app, name));
        await rename(path.join(previous, name), path.join(app, name));
    }
    await remove(previous);
    if (fs.readdirSync(half).length) await rename(half, previous);
    else fs.rmdirSync(half);
}

/** An update made by Studio itself that was cut off: its own recover.py puts it right → false when it could not */
async function recover(root, run) {
    const python = pythonOf(findBlender(root));
    if (!python) return false;
    return new Promise((resolve) => {
        run(python, ['-I', path.join(root, 'app', 'recover.py')], { cwd: root, env: toolEnv(root), timeout: 120e3, windowsHide: true }, (error) => resolve(!error));
    });
}

/** The same version is there: only what is damaged is copied again */
async function repair(app, source, files) {
    for (const rel of files) {
        const to = path.join(app, rel);
        fs.mkdirSync(path.dirname(to), { recursive: true });
        await fs.promises.cp(path.join(source, rel), `${to}.part`, { preserveTimestamps: true });
        await rename(`${to}.part`, to);
    }
}

/** Every part of the tool copied beside the old one, then exchanged. keep: the old one goes to app/previous */
async function exchange(app, source, keep) {
    const names = [...fs.readdirSync(source).filter((n) => !KEPT.has(n) && !n.startsWith('.update-') && n !== 'version.json'), 'version.json'];
    const part = (name) => path.join(app, `.update-new-${name}`);
    const previous = path.join(app, 'previous');
    const half = path.join(app, HALF);
    try {
        for (const name of names) {
            await remove(part(name));
            await fs.promises.cp(path.join(source, name), part(name), { recursive: true, preserveTimestamps: true });
        }
        if (keep) {
            if (fs.existsSync(previous)) await rename(previous, half);
            else fs.mkdirSync(half);
            fs.mkdirSync(previous, { recursive: true });
        }
        try {
            for (const name of names) {
                const to = path.join(app, name);
                if (keep && fs.existsSync(to)) await rename(to, path.join(previous, name));
                else await remove(to);
                await rename(part(name), to);
            }
        } catch (e) {
            if (keep) await undoHalf(app).catch(() => {}); // else at the next start
            throw e;
        }
        await remove(half);
    } finally {
        for (const name of names) await remove(part(name)).catch(() => {});
    }
}

/**
 * Put the installer's copy of the tool (source) into root/app when it is newer than what is there, or nothing is. A Studio
 * that updated itself past the installer's is kept, and so is one the person went back to (settings/stay.json). The same version: only
 * its damaged files are put right. Everything is copied first and exchanged at the end, so a full disk or a cut leaves the old one whole.
 */
async function setup(root, source, { check = undefined, run = execFile } = {}) {
    for (const d of FOLDERS) fs.mkdirSync(path.join(root, d), { recursive: true });
    const app = path.join(root, 'app');
    const want = source ? readJson(path.join(source, 'version.json')) : null;
    const closed = () => {
        if (running(root, check)) throw Object.assign(new Error('Blender is open'), { code: 'blender-open' });
    };
    let whole = false; // copy everything again, whatever is there
    if (fs.existsSync(path.join(app, '.update-journal'))) {
        closed();
        if (!await recover(root, run)) {
            if (!want) return false;
            for (const name of ['.update-journal', '.update-old', '.update-new', '.update-spare']) await remove(path.join(app, name));
            whole = true;
        }
    }
    if (fs.existsSync(path.join(app, HALF))) { closed(); await undoHalf(app); }
    if (!want) return false;
    const have = whole ? null : readJson(path.join(app, 'version.json'));
    if (have && !newer(want, have)) {
        if (newer(have, want)) return false;
        // another build under the same number (a test build): its files would not fit the list of the one that is there
        if (JSON.stringify(have.sha256) !== JSON.stringify(want.sha256)) {
            closed();
            await exchange(app, source, false);
            return true;
        }
        const bad = broken(app, source, want);
        if (bad.length) closed();
        await repair(app, source, bad);
        return bad.length > 0;
    }
    const { not } = readJson(path.join(app, 'settings', 'stay.json')) || {};
    if (have && not && not.tool === want.tool && revision(not) === revision(want)) return false;
    closed();
    await exchange(app, source, Boolean(have));
    return true;
}

/** The version before, which every new one leaves in app/previous, when it is whole and works with the same Blender: { tool,
 * bundleRevision, newer: it is the newer of the two (the person went back once) }, or null */
function before(root) {
    const app = path.join(root, 'app');
    const at = path.join(app, 'previous');
    const [have, was] = [app, at].map((dir) => readJson(path.join(dir, 'version.json')));
    if (!have || !was || !was.tool || was.blender !== have.blender) return null;
    const there = (rel) => Boolean(stat(path.join(at, rel)));
    // an update of Studio's own keeps only the parts it changed: Blender and FFmpeg stay where they are
    const listed = [...Object.keys(was.sha256 || {}), ...Object.keys(was.sizes || {})].filter((rel) => there(rel.split('/')[0]));
    const whole = ['addon', 'studio.py', ...listed].every(there) && Object.entries(was.sizes || {}).every(([rel, size]) => !there(rel) || stat(path.join(at, rel)).size === size);
    return whole ? { tool: was.tool, bundleRevision: revision(was), newer: newer(was, have) } : null;
}

/** Change the tool for the version before, which the present one becomes. Nothing of the tool itself is run: it may be what is broken */
async function goBack(root, { check = undefined } = {}) {
    if (!before(root)) throw problem('没有可以回去的版本。', 'There is no earlier version to go back to.');
    if (running(root, check)) throw problem('请先保存并关闭 Blender。', 'Save and close Blender first.');
    const app = path.join(root, 'app');
    const leaving = readJson(path.join(app, 'version.json'));
    await exchange(app, path.join(app, 'previous'), true);
    // as update.py go_back: the version left is not put in again at the next start
    writeText(path.join(app, 'settings', 'stay.json'), JSON.stringify({ not: { tool: leaving.tool, bundleRevision: revision(leaving) } }));
    return readJson(path.join(app, 'version.json')).tool;
}

module.exports = { newer, setup, before, goBack };
