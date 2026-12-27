'use strict';

// Files the person opens, and Blender opened on them

const fs = require('fs');
const path = require('path');
const { said } = require('../common/errors');
const studio = require('../studio');
const { askVideo, askSame } = require('./dialogs');
const { retrySetUp } = require('./setup');
const { state, send, ask } = require('./state');

const OPENS = ['blend', 'fbx', 'ma', 'mb', 'zip'];
const wanted = []; // files given on the command line ("Open with Ybtianke Studio"), until the window takes them

/** The file named in a command line */
const fileIn = (argv, cwd) => argv.slice(1).filter((a) => !a.startsWith('-')).map((a) => path.resolve(cwd || '.', a)).filter((f) => OPENS.includes(path.extname(f).slice(1).toLowerCase()) && fs.existsSync(f));

/** look: only to be looked at, for work that was submitted */
const openBlender = (shot, look = false) => studio.openBlender(state.root, shot, {
    look,
    onExit: (failed) => {
        if (failed) studio.log(state.root, 'Blender ended by itself');
        send('ended', failed);
        retrySetUp();
    }
});

/** Take a file in, asking what only the person knows. start: then open it in Blender */
async function openFile(file, start = true) {
    const how = [];
    for (let asked = 0; asked < 3; asked++) {
        const r = await ask(['open-file', file, ...how]);
        const more = r.ok && r.need_video ? await askVideo(file, r.guess) : r.ok && r.same ? await askSame(file, r) : undefined;
        if (more === null) return { cancelled: true };
        if (more) { how.push(...more); continue; }
        return r.ok && r.package && start ? { ...r, blender: openBlender(r.package) } : r;
    }
    throw new Error('asked too often');
}

/** Every file that waits: all are taken in, the first is opened in Blender */
async function openWanted() {
    const files = wanted.splice(0);
    if (!files.length) return { cancelled: true };
    let first = null;
    let opened = 0;
    let turned = false;
    const answer = () => ({ ...first, opened, ...(turned ? { turned } : {}) });
    for (const file of files) {
        let r;
        try { r = await openFile(file, !opened); } catch (e) {
            if (e.cancelled) return first && first.ok ? answer() : { cancelled: true }; // stopped: the rest too
            r = said(e);
        }
        turned ||= Boolean(r.turned);
        if (r.ok) opened++;
        else if (!r.cancelled && files.length > 1) send('said', { zh: `${path.basename(file)}：${r.zh}`, en: `${path.basename(file)}: ${r.en}`, details: r.details || '' });
        if (!first || (r.ok && !first.ok)) first = r;
    }
    return first.ok ? answer() : first;
}

module.exports = { OPENS, wanted, fileIn, openBlender, openFile, openWanted };
