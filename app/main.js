'use strict';

// Ybtianke Studio's own window: the shots on this PC, adding them, fixing them in Blender and handing them in. It works with no
// network at all. The 3D fixing itself happens in Blender through the model3d_studio add-on, which this window starts.

const { app, BrowserWindow, dialog, ipcMain, shell } = require('electron');
const path = require('path');
const lib = require('./lib');

const source = app.isPackaged ? path.join(process.resourcesPath, 'studio', 'app') : process.env.YBSTUDIO_APP || '';
let win = null;
let root = '';
let trouble = null;

const changed = () => { if (win && !win.isDestroyed()) win.webContents.send('changed'); };
const zh = () => app.getLocale().toLowerCase().startsWith('zh');

const handlers = {
    async state() {
        const blender = lib.findBlender(root);
        const out = { lang: zh() ? 'zh' : 'en', root, blender, running: lib.running(), shots: [], errors: [], drives: [], trouble };
        if (!blender) return out;
        try {
            const r = await lib.ask(root, ['state']);
            if (!r.ok) return { ...out, trouble: r };
            return { ...out, shots: r.shots, errors: r.errors, drives: r.drives };
        } catch (e) {
            return { ...out, trouble: { zh: '读不出镜头列表。', en: 'The shot list could not be read.', details: e.message } };
        }
    },
    async chooseBlender() {
        const r = await dialog.showOpenDialog(win, { properties: ['openFile'], filters: [{ name: 'blender.exe', extensions: ['exe'] }] });
        if (r.canceled) return { cancelled: true };
        return { ok: lib.chooseBlender(root, r.filePaths[0]) };
    },
    async add(kind) {
        const folders = kind === 'folder';
        const r = await dialog.showOpenDialog(win, {
            properties: folders ? ['openDirectory', 'multiSelections'] : ['openFile', 'multiSelections'],
            ...(folders ? {} : { filters: [{ name: 'ZIP', extensions: ['zip'] }] })
        });
        if (r.canceled) return { cancelled: true };
        return lib.ask(root, ['add', ...r.filePaths]);
    },
    open: (shot) => {
        const name = String(shot || '');
        if (name && !/^[a-z0-9]+(?:_[a-z0-9]+)*-\d+$/.test(name) && name !== 'practice') throw new Error('no such shot');
        return lib.openBlender(root, name, { onExit: changed });
    },
    handIn: (drive) => {
        if (!/^[A-Z]:\\?$/i.test(String(drive || ''))) throw new Error('not a drive');
        return lib.ask(root, ['hand-in', String(drive).slice(0, 2)], { timeout: 8 * 60 * 60e3 });
    },
    folder: (which) => shell.openPath(path.join(root, ['jobs', 'finished', 'help'].includes(which) ? which : '')),
    guide: () => shell.openPath(path.join(root, 'app', 'guide', `guide-${zh() ? 'zh' : 'en'}.html`))
};

if (!app.requestSingleInstanceLock()) app.quit();
else {
    app.on('second-instance', () => { if (win) { win.restore(); win.focus(); } });
    app.whenReady().then(() => {
        // the folder the desktop app uses too; YBSTUDIO_DOCUMENTS stands in for Documents, for tests only
        root = path.join((!app.isPackaged && process.env.YBSTUDIO_DOCUMENTS) || app.getPath('documents'), 'Ybtianke Studio');
        try { lib.setup(root, source); } catch (e) {
            trouble = { zh: '工具没有装好。请关闭 Blender 后重新打开。', en: 'The tool could not be set up. Close Blender and open this again.', details: e.message };
        }
        ipcMain.handle('do', (event, name, ...args) => {
            if (event.senderFrame !== win.webContents.mainFrame || !Object.hasOwn(handlers, name)) throw new Error('not allowed');
            return handlers[name](...args);
        });
        win = new BrowserWindow({
            width: 900, height: 640, minWidth: 640, minHeight: 480, title: 'Ybtianke Studio', autoHideMenuBar: true,
            webPreferences: { preload: path.join(__dirname, 'preload.js'), sandbox: true, contextIsolation: true, nodeIntegration: false }
        });
        win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
        win.webContents.on('will-navigate', (e) => e.preventDefault());
        win.on('focus', changed);
        win.loadFile(path.join(__dirname, 'index.html'));
    });
    app.on('window-all-closed', () => app.quit());
}
