'use strict';

const { BrowserWindow, Menu, screen } = require('electron');
const path = require('path');
const studio = require('../studio');
const { sure } = require('./dialogs');
const { retrySetUp } = require('./setup');
const { state, pick, changed, choice, choose } = require('./state');
const { ground } = require('./theme');

const PAGE = path.join(__dirname, '..', 'window');
const LEAST = [900, 560]; // the smallest window in which everything has its place, at the normal text size
const ZOOMS = [1, 1.1, 1.25, 1.5];

/** The text size the person chose */
const zoom = () => (ZOOMS.includes(choice('zoom')) ? choice('zoom') : 1);

/** The page at that size. The window must not get too small for it, nor larger than the screen */
function applyZoom() {
    const { win } = state;
    if (!win || win.isDestroyed()) return;
    win.webContents.setZoomFactor(zoom());
    const now = win.getBounds();
    const { workArea: at } = screen.getDisplayMatching(now);
    const [width, height] = [Math.min(Math.round(LEAST[0] * zoom()), at.width), Math.min(Math.round(LEAST[1] * zoom()), at.height)];
    win.setMinimumSize(width, height);
    if (win.isMaximized() || (now.width >= width && now.height >= height)) return;
    const [w, h] = [Math.max(now.width, width), Math.max(now.height, height)];
    win.setBounds({ width: w, height: h, x: Math.max(at.x, Math.min(now.x, at.x + at.width - w)), y: Math.max(at.y, Math.min(now.y, at.y + at.height - h)) });
}

function setZoom(to) {
    if (!ZOOMS.includes(to)) throw new Error('no such size');
    choose({ zoom: to });
    applyZoom();
    changed();
}

/** Cut, copy and paste with the right mouse button, where there is text */
function textMenu(win, { isEditable, selectionText, editFlags: can }) {
    if (!isEditable && !selectionText.trim()) return;
    const item = (cn, en, role, enabled) => ({ label: pick(cn, en), role, enabled });
    Menu.buildFromTemplate([...(isEditable ? [item('剪切', 'Cut', 'cut', can.canCut)] : []), item('复制', 'Copy', 'copy', can.canCopy),
        ...(isEditable ? [item('粘贴', 'Paste', 'paste', can.canPaste), { type: 'separator' }, item('全选', 'Select all', 'selectAll', can.canSelectAll)] : [])]).popup({ window: win });
}

/** Blender is not asked about: it stays open without this window (studio/running.js) */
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
    const stays = state.root && studio.blenderNow(state.root).open ? pick('\n\nBlender 会继续开着，里面的工作不受影响。', '\n\nBlender stays open, and your work in it is not touched.') : '';
    sure(message, detail + stays, pick('关闭 Studio', 'Close Studio')).then((yes) => {
        if (!yes) { state.restart = false; return; }
        if (state.long) state.long.stop.abort();
        state.leaving = true;
        state.win.close();
    });
}

function openWindow() {
    const win = new BrowserWindow({
        width: 1180, height: 740, minWidth: LEAST[0], minHeight: LEAST[1], title: 'Ybtianke Studio', backgroundColor: ground(),
        webPreferences: { preload: path.join(PAGE, 'preload.js'), sandbox: true, contextIsolation: true, nodeIntegration: false }
    });
    state.win = win;
    win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
    win.webContents.on('will-navigate', (e) => e.preventDefault());
    win.webContents.on('did-finish-load', applyZoom);
    win.webContents.on('context-menu', (_, where) => textMenu(win, where));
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

module.exports = { ZOOMS, zoom, setZoom, applyZoom, openWindow, toFront };
