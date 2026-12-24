'use strict';

const { BrowserWindow } = require('electron');
const path = require('path');
const { sure } = require('./dialogs');
const { retrySetUp } = require('./setup');
const { state, pick, changed } = require('./state');

const PAGE = path.join(__dirname, '..', 'window');

function closing(e) {
    if (state.leaving) return;
    const v = state.session ? state.session.view() : { members: [] };
    const others = v.role === 'owner' && v.members.some((m) => m.here);
    if (!state.long && !others && !(v.waiting || []).length) return;
    e.preventDefault();
    const [message, detail] = state.long
        ? [pick('还有事情没有做完。', 'Something is still running.'), pick('现在关闭会停止它。已经保存的工作不会丢失。', 'Closing now stops it. Work that is saved is kept.')]
        : others ? [pick('有人正在你的工作区里。', 'Others are in your workspace.'), pick('关闭 Studio 后，他们不能领取或提交，直到你再打开。他们的工作不会丢失。', 'While Studio is closed they cannot claim or submit. Their work is not lost; it is sent when you open Studio again.')]
            : [pick('还有完成的作品没有送到。', 'Finished work has not been sent yet.'), pick('下次打开 Studio 时会再发送。', 'It is sent the next time you open Studio.')];
    sure(message, detail, pick('关闭 Studio', 'Close Studio')).then((yes) => {
        if (!yes) { state.restart = false; return; }
        if (state.long) state.long.stop.abort();
        state.leaving = true;
        state.win.close();
    });
}

function openWindow() {
    const win = new BrowserWindow({
        width: 1180, height: 740, minWidth: 900, minHeight: 560, title: 'Ybtianke Studio', backgroundColor: '#101319',
        webPreferences: { preload: path.join(PAGE, 'preload.js'), sandbox: true, contextIsolation: true, nodeIntegration: false }
    });
    state.win = win;
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    win.webContents.on('will-navigate', (e) => e.preventDefault());
    win.on('focus', () => { win.flashFrame(false); changed(); retrySetUp(); });
    win.on('close', closing);
    win.on('query-session-end', () => { state.leaving = state.ending = true; }); // Windows shuts down: no question may hold it up
    win.loadFile(path.join(PAGE, 'index.html'));
}

/** The window to the person, when it is still there */
function toFront(win) {
    if (win.isDestroyed()) return;
    if (win.isMinimized()) win.restore();
    win.focus();
}

module.exports = { openWindow, toFront };
