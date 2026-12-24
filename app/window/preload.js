'use strict';

const { contextBridge, ipcRenderer } = require('electron');

const on = (what) => (fn) => ipcRenderer.on(what, (_, value) => fn(value));

contextBridge.exposeInMainWorld('studio', {
    do: (name, ...args) => ipcRenderer.invoke('do', name, ...args),
    onChanged: on('changed'),
    onWorkspace: on('workspace'),
    onPercent: on('percent'),
    onEnded: on('ended'),
    onSaid: on('said'),
    onMenu: on('menu')
});
