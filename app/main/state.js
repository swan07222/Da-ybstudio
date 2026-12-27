'use strict';

// What the main process knows while it runs, and the few things every part of it needs: the person's language, telling the window

const { app } = require('electron');
const path = require('path');
const { readJson, writeText } = require('../common/files');
const studio = require('../studio');

const state = {
    win: null,
    root: '', // the Studio folder
    lang: '', // the person's choice, else Windows' own
    session: null, // the workspace; null while Studio is being set up
    trouble: null, // why Studio could not be set up
    roomTrouble: null, // the workspace could not open at the start; opened by hand, it is over
    long: null, // { name, stop }: what the person asked for that takes a while; one at a time, and it can be stopped
    restart: false, // Studio closes to install its new version, and opens again
    ending: false, // Windows shuts down
    settling: false, // the tool's files are being put in place
    drawMenu: () => {}, // the menu again (menu.js), for those it needs itself
    leaving: false // no question holds the window up any more
};

const LONG = { timeout: 8 * 60 * 60e3 };

const send = (what, value) => { if (state.win && !state.win.isDestroyed()) state.win.webContents.send(what, value); };
const changed = () => send('changed');
const zh = () => (state.lang ? state.lang === 'zh' : app.getLocale().toLowerCase().startsWith('zh'));
const pick = (cn, en) => (zh() ? cn : en);

const choices = () => path.join(state.root, 'app', 'settings', 'window.json');
const choice = (name) => (state.root ? (readJson(choices()) || {})[name] : undefined);
const choose = (values) => { if (state.root) writeText(choices(), JSON.stringify({ ...readJson(choices()), ...values })); };
const loadLanguage = () => { state.lang = choice('lang') || ''; };
function chooseLanguage(code) {
    state.lang = code;
    choose({ lang: code });
}

const signal = () => (state.long ? state.long.stop.signal : undefined);
const percent = (n) => { if (state.long) send('percent', n); };
/** A `studio.py window` command that may take long, for the long thing the person asked for */
const ask = (args) => studio.ask(state.root, args, { ...LONG, onPercent: percent, signal: signal() });

module.exports = { state, LONG, send, changed, zh, pick, choice, choose, loadLanguage, chooseLanguage, signal, percent, ask };
