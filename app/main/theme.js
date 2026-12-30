'use strict';

// Dark or light. One choice for the window and for Blender, kept in window.json: the add-on reads it there, and can change it too

const { nativeTheme } = require('electron');
const { state, choice, choose } = require('./state');

const THEMES = ['dark', 'light', 'system'];
const theme = () => (THEMES.includes(choice('theme')) ? choice('theme') : 'dark');
/** What the page has behind it (--bg in style.css): seen while the window opens or grows */
const ground = () => (nativeTheme.shouldUseDarkColors ? '#121212' : '#f3f3f3');

/** The page, the title bar, the menu and Windows' own boxes. The page follows by itself (prefers-color-scheme) */
function applyTheme() {
    if (nativeTheme.themeSource !== theme()) nativeTheme.themeSource = theme();
    if (state.win && !state.win.isDestroyed()) state.win.setBackgroundColor(ground());
}

function setTheme(to) {
    if (!THEMES.includes(to)) throw new Error('no such theme');
    choose({ theme: to });
    applyTheme();
}

module.exports = { theme, ground, setTheme, applyTheme };
