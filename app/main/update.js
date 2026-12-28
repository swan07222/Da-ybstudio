'use strict';

// Studio keeps itself up to date: looked for a little after the start and every few hours, fetched in the background, installed when the
// window is closed (or at once, with "Restart now"). Settings have the switch; off, Studio asks the internet for nothing by itself

const { app, net } = require('electron');
const path = require('path');
const { readJson } = require('../common/files');
const studio = require('../studio');
const { state, send, choice, choose } = require('./state');
const { bundleRevision, updates } = require('../../package.json');

const FIRST = 15e3;
const EVERY = 6 * 60 * 60e3;

// from the source there is nothing to install: only with an address of one's own, for a trial
const feed = app.isPackaged ? updates : process.env.YBSTUDIO_FEED || '';
let made = null;
const engine = () => {
    made ||= new studio.Updates({
        folder: path.join(app.getPath('userData'), 'update'),
        have: { tool: app.getVersion(), bundleRevision },
        feed,
        blender: () => (readJson(path.join(state.root, 'app', 'version.json')) || {}).blender,
        pc: () => (readJson(path.join(state.root, 'app', 'settings', 'pc.json')) || {}).id || '',
        fetch: (...args) => net.fetch(...args), // through the proxy Windows is set to
        onChange: () => send('update', updateView()), // not a change of the shots: they are not read again for it
        log: (what, text) => studio.log(state.root, what, text)
    });
    return made;
};

const isOn = () => choice('autoUpdate') !== false;
/** auto: it is installed when Studio is closed; else only when the person says so */
const updateView = () => ({ ...(made ? made.view() : { stage: 'none', version: '', percent: 0 }), auto: isOn() });

/** By itself: no network, or a server that is down, is nothing the person has to hear of */
async function lookQuietly() {
    if (!feed || !isOn()) return;
    try { await engine().check(); } catch (e) { if (!e.cancelled) studio.log(state.root, 'update', e.stack || e.message); }
}

function keepUpToDate() {
    if (feed) engine().clearOld();
    setTimeout(lookQuietly, FIRST).unref();
    setInterval(lookQuietly, EVERY).unref();
}

function setAutoUpdate(on) {
    choose({ autoUpdate: Boolean(on) });
    if (on) lookQuietly(); else if (made) made.stop();
    send('update', updateView());
}

/** The person asked. → view(), or null when this Studio has nowhere to look */
const lookNow = async () => (feed ? engine().check({ by: true }) : null);
const stopLooking = () => { if (made) made.stop(); };

/** Studio is closing. A Windows that shuts down is not held up */
async function installOnClose() {
    if (!made || state.ending || !(isOn() || state.restart)) return;
    let started = false;
    try { started = await made.install({ again: state.restart, by: state.restart }); } catch (e) { studio.log(state.root, 'update', e.stack || e.message); }
    if (state.restart && !started) app.relaunch(); // it was to come back
}

module.exports = { keepUpToDate, isOn, setAutoUpdate, lookNow, stopLooking, updateView, installOnClose };
