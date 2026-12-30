'use strict';

// What the window shows, and its settings

const { shell } = require('electron');
const { said } = require('../../common/errors');
const studio = require('../../studio');
const { choose } = require('../dialogs');
const { menu } = require('../menu');
const { setUp } = require('../setup');
const { theme, setTheme, applyTheme } = require('../theme');
const { isOn, setAutoUpdate, stopLooking, updateView } = require('../update');
const { state, changed, zh, choice, choose: keep, chooseLanguage, ask } = require('../state');
const { ZOOMS, zoom, setZoom } = require('../window');

/** What Settings change here; the name, the language and the folder have actions of their own */
const SETTINGS = {
    zoom: (value) => setZoom(Number(value)),
    theme: setTheme,
    autoUpdate: (value) => setAutoUpdate(Boolean(value)),
    async checkSent(value) {
        keep({ checkSent: Boolean(value) });
        if (!value) await state.session.stopChecking();
    }
};

module.exports = {
    async state() {
        applyTheme(); // it may have been changed in Blender
        const out = { lang: zh() ? 'zh' : 'en', blender: '', shots: [], versions: [], errors: [], trouble: state.trouble || state.roomTrouble, setup: !state.session, root: state.root, now: {}, oneDrive: false, update: updateView() };
        if (!state.session) return out;
        const blender = studio.findBlender(state.root);
        Object.assign(out, { blender, now: studio.blenderNow(state.root), oneDrive: studio.inOneDrive(state.root) });
        if (!blender) return out;
        try {
            const r = await studio.ask(state.root, ['state']);
            if (!r.ok) return { ...out, trouble: r };
            return { ...out, shots: r.shots, versions: r.versions, errors: r.errors };
        } catch (e) {
            return { ...out, trouble: said(e) };
        }
    },
    workspace: () => (state.session ? state.session.view() : { role: null, tasks: [], members: [], me: '', waiting: [], getting: [] }),
    cancel() { if (state.long && state.long.name === 'checkUpdate') stopLooking(); if (state.long) state.long.stop.abort(); return {}; },
    setLang(code) {
        if (!['zh', 'en'].includes(code)) throw new Error('no such language');
        chooseLanguage(code);
        menu();
        changed();
        return {};
    },
    settings: () => ({ zoom: zoom(), zooms: ZOOMS, theme: theme(), autoUpdate: isOn(), checkSent: choice('checkSent') !== false, root: state.root }),
    async setSetting(name, value) {
        if (!Object.hasOwn(SETTINGS, name)) throw new Error('no such setting');
        await SETTINGS[name](value);
        return {};
    },
    maya: async () => (await ask(['maya'])).maya,
    /** The installer of the right Blender, from its makers, in the person's own browser */
    async getBlender() { await shell.openExternal(studio.blenderPage(state.root)); return {}; },
    async chooseBlender() {
        const files = await choose({ properties: ['openFile'], filters: [{ name: 'blender.exe', extensions: ['exe'] }] });
        if (!files) return { cancelled: true };
        const ok = studio.chooseBlender(state.root, files[0]);
        if (ok && state.trouble && !state.settling && !state.long) await setUp(); // an update that was cut off is put right with Blender's own Python
        return { ok };
    }
};
