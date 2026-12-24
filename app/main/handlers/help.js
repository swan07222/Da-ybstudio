'use strict';

// Help, and folders shown in Windows

const { shell } = require('electron');
const path = require('path');
const studio = require('../../studio');
const { show } = require('../dialogs');
const { state, zh, ask } = require('../state');

module.exports = {
    checkPc: () => ask(['selftest']),
    async helpFile() {
        let file;
        try {
            const r = await ask(['help-file']);
            file = r.ok ? r.file : studio.plainHelp(state.root, `${r.en}\n${r.details || ''}`);
        } catch (e) {
            if (e.cancelled) throw e;
            file = studio.plainHelp(state.root, [state.trouble && state.trouble.details, e.message].filter(Boolean).join('\n'));
        }
        shell.showItemInFolder(file);
        return { ok: true, file: path.basename(file) };
    },
    folder: (which) => show(path.join(state.root, ['jobs', 'finished', 'help'].includes(which) ? which : '')),
    guide: () => show(path.join(state.root, 'app', 'guide', `guide-${zh() ? 'zh' : 'en'}.html`))
};
