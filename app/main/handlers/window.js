'use strict';

// What the window shows, and its settings

const { said } = require('../../common/errors');
const studio = require('../../studio');
const { choose } = require('../dialogs');
const { menu } = require('../menu');
const { setUp } = require('../setup');
const { stopLooking, updateView } = require('../update');
const { state, changed, zh, chooseLanguage, ask } = require('../state');

module.exports = {
    async state() {
        const out = { lang: zh() ? 'zh' : 'en', blender: '', shots: [], versions: [], errors: [], trouble: state.trouble || state.roomTrouble, setup: !state.session, root: state.root, blenderOpen: false, oneDrive: false, update: updateView() };
        if (!state.session) return out;
        const blender = studio.findBlender(state.root);
        Object.assign(out, { blender, blenderOpen: studio.looksOpen(state.root), oneDrive: studio.inOneDrive(state.root) });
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
    maya: async () => (await ask(['maya'])).maya,
    async chooseBlender() {
        const files = await choose({ properties: ['openFile'], filters: [{ name: 'blender.exe', extensions: ['exe'] }] });
        if (!files) return { cancelled: true };
        const ok = studio.chooseBlender(state.root, files[0]);
        if (ok && state.trouble && !state.settling && !state.long) await setUp(); // an update that was cut off is put right with Blender's own Python
        return { ok };
    }
};
