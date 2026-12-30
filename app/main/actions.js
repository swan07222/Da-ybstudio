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

/** Studio's folder is copied to another place, or its tool files are exchanged: what is done meanwhile would stay behind in the old folder, or
 * start a tool that is only half there. So nothing else is done then, but for what only shows, and Cancel */
const ALONE = new Set(['moveFolder', 'goBack']);
const HARMLESS = new Set(['state', 'workspace', 'settings', 'filesWait', 'cancel']);

let isReady;
const ready = new Promise((resolve) => { isReady = resolve; });

async function handle(event, name, ...args) {
    if (event.senderFrame !== state.win.webContents.mainFrame || !Object.hasOwn(ACTIONS, name)) throw new Error('not allowed');
    if (!AT_ONCE.has(name)) await ready;
    const mine = LONG.has(name) ? { name, stop: new AbortController() } : null;
    const { long } = state;
    if (long && ALONE.has(long.name) && !HARMLESS.has(name)) return { ok: false, zh: 'Studio 的文件夹正在移动，或正在更换版本。请等完成后再试。', en: 'The Studio folder is being moved, or its version changed. Wait until that is done, then try again.', details: long.name };
    if (mine && (long || state.settling)) return { ok: false, zh: '请等现在的操作完成，或先取消它。', en: 'Wait for what is running now, or cancel it first.', details: long ? long.name : 'setup' };
    if (mine) state.long = mine;
    try { return await ACTIONS[name](...args); } catch (e) {
        const answer = said(e);
        if (!answer.cancelled) studio.log(state.root, name, answer.details || answer.en);
        return answer;
    } finally { if (mine) state.long = null; }
}

module.exports = { handle, isReady: () => isReady() };
