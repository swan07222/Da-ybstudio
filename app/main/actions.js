'use strict';

// What the window may ask for, by name (preload.js: window.studio.do)

const { said } = require('../common/errors');
const studio = require('../studio');
const { state } = require('./state');

const ACTIONS = {
    ...require('./handlers/window'), ...require('./handlers/files'), ...require('./handlers/space'), ...require('./handlers/workspace'), ...require('./handlers/help'), ...require('./handlers/update')
};
/** They take a while: one at a time, and each can be stopped */
const LONG = new Set(['openFile', 'openWanted', 'openDropped', 'addFolder', 'export', 'exportAll', 'useVersion', 'claim', 'submit', 'addTasks', 'addTaskFolders', 'watch', 'checkPc', 'helpFile', 'replaceVideo', 'archiveShot',
    'restoreShot', 'deleteKept', 'moveFolder', 'sizes', 'clean', 'cleanZips', 'recheck', 'checkUpdate', 'goBack', 'backUp', 'openBackup']);
/** Answered also while Studio is being set up; the others wait for that */
const AT_ONCE = new Set(['state', 'workspace', 'setLang', 'cancel']);

let isReady;
const ready = new Promise((resolve) => { isReady = resolve; });

async function handle(event, name, ...args) {
    if (event.senderFrame !== state.win.webContents.mainFrame || !Object.hasOwn(ACTIONS, name)) throw new Error('not allowed');
    if (!AT_ONCE.has(name)) await ready;
    const mine = LONG.has(name) ? { name, stop: new AbortController() } : null;
    if (mine && (state.long || state.settling)) return { ok: false, zh: '请等现在的操作完成，或先取消它。', en: 'Wait for what is running now, or cancel it first.', details: state.long ? state.long.name : 'setup' };
    if (mine) state.long = mine;
    try { return await ACTIONS[name](...args); } catch (e) {
        const answer = said(e);
        if (!answer.cancelled) studio.log(state.root, name, answer.details || answer.en);
        return answer;
    } finally { if (mine) state.long = null; }
}

module.exports = { handle, isReady: () => isReady() };
