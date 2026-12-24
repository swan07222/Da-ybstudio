'use strict';

// Ybtianke Studio's own window: open a Blender or Maya file, fix it in Blender, export it; and the local workspace, where an owner
// shares tasks with others on the same network. The 3D fixing itself happens in Blender through the model3d_studio add-on, which
// this window starts. Nothing here uses the internet.
//
//   main/       this process: the window, its menu, and what the window may ask for (handlers/)
//   window/     the page, sandboxed; it reaches this process only through preload.js
//   studio/     the Studio folder and the tool in it: setting up, Blender, studio.py. No Electron
//   workspace/  the shared tasks over the local network. No Electron
//   common/     small things all of them use

const { app, dialog, ipcMain } = require('electron');
const { handle, isReady } = require('./actions');
const { findRoot } = require('./folder');
const { menu } = require('./menu');
const { wanted, fileIn } = require('./opening');
const { newSession, openWorkspace } = require('./room');
const { setUp } = require('./setup');
const { state, send, changed, loadLanguage } = require('./state');
const { openWindow, toFront } = require('./window');

async function start() {
    ipcMain.handle('do', handle);
    menu();
    openWindow();
    state.root = await findRoot();
    if (!state.root) { state.leaving = true; app.quit(); return; }
    loadLanguage();
    menu();
    await setUp();
    state.session = newSession();
    isReady();
    changed();
    await openWorkspace();
    if (state.roomTrouble) changed();
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
    app.setAppUserModelId('cn.model3d.studio'); // Windows shows no notification without it
    wanted.push(...fileIn(process.argv, process.cwd()));
    app.on('second-instance', (_, argv, cwd) => {
        wanted.push(...fileIn(argv, cwd));
        if (!state.win || state.win.isDestroyed()) return; // taken when the window has loaded
        toFront(state.win);
        if (wanted.length) send('menu', 'openWanted');
    });
    app.whenReady().then(start).catch((e) => { dialog.showErrorBox('Ybtianke Studio', e.message); app.exit(1); });
    app.on('window-all-closed', () => { if (state.session) state.session.stop().catch(() => {}).finally(() => app.quit()); else app.quit(); });
}
