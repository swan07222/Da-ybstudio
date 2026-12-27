'use strict';

const { contextBridge, ipcRenderer, webUtils } = require('electron');

const on = (what) => (fn) => ipcRenderer.on(what, (_, value) => fn(value));

contextBridge.exposeInMainWorld('studio', {
    do: (name, ...args) => ipcRenderer.invoke('do', name, ...args),
    pathOf: (file) => webUtils.getPathForFile(file), // where a dropped file is; '' when it is no file of this PC
    onChanged: on('changed'),
    onUpdate: on('update'),
    onWorkspace: on('workspace'),
    onPercent: on('percent'),
    onEnded: on('ended'),
    onBlender: on('blender'),
    onSaid: on('said'),
    onMenu: on('menu')
});
