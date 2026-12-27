'use strict';

// Putting the installer's copy of the tool into the Studio folder

const { app } = require('electron');
const path = require('path');
const { said } = require('../common/errors');
const studio = require('../studio');
const { state, changed } = require('./state');

const source = app.isPackaged ? path.join(process.resourcesPath, 'studio', 'app') : process.env.YBSTUDIO_APP || '';

async function setUp() {
    state.settling = true;
    try {
        if (state.session) await state.session.stopChecking(); // it uses the very files that are exchanged
        await studio.setup(state.root, source);
        state.trouble = null;
    } catch (e) {
        studio.log(state.root, 'setup', e.stack || e.message);
        state.trouble = e.code === 'blender-open' ? { ...said(e), code: e.code } : { zh: '工具没有装好。请关闭 Blender 后重新打开；磁盘也要有空间。', en: 'The tool could not be set up. Close Blender and open this again; the disk needs free space too.', details: e.message };
    } finally { state.settling = false; }
}

/** A new version that waits because Blender was open goes in as soon as it can */
async function retrySetUp() {
    if (state.settling || state.long || !state.session || !state.trouble || state.trouble.code !== 'blender-open') return;
    await setUp();
    state.drawMenu(); // another version is the one before now
    changed();
}

module.exports = { setUp, retrySetUp };
