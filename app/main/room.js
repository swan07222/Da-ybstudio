'use strict';

// The workspace in the main process: opened at the start, and what it says passed on to the window and to Windows

const { app, Notification, powerSaveBlocker } = require('electron');
const { said } = require('../common/errors');
const studio = require('../studio');
const { Session } = require('../workspace/session');
const { state, LONG, send, percent, pick } = require('./state');
const { toFront } = require('./window');

let awake = null; // the PC is kept from sleeping while others need this workspace

/** Something about the workspace changed: the others need this PC awake while it is open */
function workspaceChanged() {
    const hosting = Boolean(state.session && state.session.host);
    if (hosting && awake === null) awake = powerSaveBlocker.start('prevent-app-suspension');
    else if (!hosting && awake !== null) { powerSaveBlocker.stop(awake); awake = null; }
    send('workspace');
}

/** Work came in or came back: said in Windows too, for the person is mostly in Blender */
function news(n) {
    const { win } = state;
    if (win.isDestroyed()) return;
    if (win.isFocused()) { send('said', { zh: n.zh, en: n.en, details: '', news: true }); return; }
    win.flashFrame(true);
    if (!Notification.isSupported()) return;
    const note = new Notification({ title: 'Ybtianke Studio', body: pick(n.zh, n.en) });
    note.on('click', () => { toFront(win); });
    note.show();
}

/** The workspace of this PC as it was left. What keeps it from opening is said in the window */
async function openWorkspace() {
    try { await state.session.start(); } catch (e) {
        studio.log(state.root, 'workspace', e.message);
        state.roomTrouble = said(e);
    }
    workspaceChanged();
}

const newSession = () => new Session(state.root, {
    // only what the person started has a signal, and shows how far it is
    ask: (args, onPercent, stop) => studio.ask(state.root, args, { ...LONG, onPercent: stop ? onPercent : null, signal: stop }),
    onChange: workspaceChanged, onPercent: percent, onNews: news,
    onSaid: (e) => { studio.log(state.root, 'workspace', e.details || e.en); send('said', { zh: e.zh, en: e.en, details: e.details || '' }); },
    ...(!app.isPackaged && process.env.YBSTUDIO_PORT ? { port: Number(process.env.YBSTUDIO_PORT) } : {})
});

module.exports = { newSession, openWorkspace };
