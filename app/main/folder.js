'use strict';

// Where the Studio folder is: in Documents, or where the person moved it to

const { app, dialog } = require('electron');
const fs = require('fs');
const path = require('path');
const { readJson } = require('../common/files');
const { state, pick } = require('./state');

const NAME = 'Ybtianke Studio';

/** Where the person moved the Studio folder to; else Documents, where the desktop app looks too */
const place = () => path.join(app.getPath('userData'), 'folder.json');

async function findRoot() {
    // YBSTUDIO_DOCUMENTS stands in for Documents, for tests only
    if (!app.isPackaged && process.env.YBSTUDIO_DOCUMENTS) return path.join(process.env.YBSTUDIO_DOCUMENTS, NAME);
    const usual = path.join(app.getPath('documents'), NAME);
    const chosen = (readJson(place()) || {}).root;
    while (chosen && !fs.existsSync(path.join(chosen, 'app'))) { // on a drive that is not there: a new empty folder would look like lost work
        const r = await dialog.showMessageBox(state.win, {
            type: 'warning', title: NAME, noLink: true, defaultId: 0, cancelId: 2, message: pick('找不到 Studio 文件夹。', 'Studio couldn’t find its folder.'),
            detail: `${chosen}\n\n${pick('如果它在移动硬盘上，请接上后重试。', 'If it is on an external drive, connect it and try again.')}`,
            buttons: [pick('重试', 'Try again'), pick('改用“文档”里的', 'Use the one in Documents'), pick('退出', 'Exit')]
        });
        if (r.response === 1) return usual;
        if (r.response === 2) return '';
    }
    return chosen || usual;
}

module.exports = { NAME, place, findRoot };
