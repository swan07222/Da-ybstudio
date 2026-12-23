'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('studio', {
    do: (name, ...args) => ipcRenderer.invoke('do', name, ...args),
    onChanged: (fn) => ipcRenderer.on('changed', () => fn())
});
