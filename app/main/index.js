'use strict';

// Ybtianke Studio's own window: open a Blender or Maya file, fix it in Blender, export it; and the local workspace, where an owner
// shares tasks with others on the same network. The 3D fixing itself happens in Blender through the model3d_studio add-on, which
// this window starts. Only the search for a new version (update.js) uses the internet, and Settings switch it off.
//
//   main/       this process: the window, its menu, and what the window may ask for (handlers/)
//   window/     the page, sandboxed; it reaches this process only through preload.js
//   studio/     the Studio folder and the tool in it: setting up, Blender, studio.py. No Electron
//   workspace/  the shared tasks over the local network. No Electron
//   common/     small things all of them use

const { app, dialog, ipcMain, nativeTheme } = require('electron');
const { handle, isReady } = require('./actions');
const { findRoot } = require('./folder');
const { menu } = require('./menu');
const { wanted, fileIn } = require('./opening');
const { newSession, openWorkspace } = require('./room');
const { setUp } = require('./setup');
const { state, send, changed, loadLanguage } = require('./state');
const { applyTheme } = require('./theme');
const { installOnClose, keepUpToDate } = require('./update');
const { keepWatching } = require('./watch');
const { applyZoom, openWindow, toFront } = require('./window');

async function start() {
    applyTheme();
    nativeTheme.on('updated', applyTheme); // Windows went dark or light
    ipcMain.handle('do', handle);
    state.drawMenu = menu;
    menu();
    openWindow();
    state.root = await findRoot();
    if (!state.root) { state.leaving = true; app.quit(); return; }
    loadLanguage();
    applyTheme();
    applyZoom();
    menu();
    await setUp();
    menu(); // with the version there is to go back to now
    state.session = newSession();
    isReady();
    changed();
    await openWorkspace();
    if (state.roomTrouble) changed();
    keepWatching();
    keepUpToDate();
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
    app.on('window-all-closed', async () => {
        if (state.session) await state.session.stop().catch(() => {});
        await installOnClose();
        app.quit();
    });
}
