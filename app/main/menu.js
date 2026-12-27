'use strict';

const { Menu } = require('electron');
const studio = require('../studio');
const { state, pick, send } = require('./state');
const { ZOOMS, zoom, setZoom } = require('./window');

/** The menu of the window. Drawn again when the language changes, or the version there is to go back to */
function menu() {
    const before = state.root ? studio.before(state.root) : null;
    const larger = (by) => () => setZoom(ZOOMS[ZOOMS.indexOf(zoom()) + by] || zoom());
    const item = (cn, en, what, accelerator) => ({ label: pick(cn, en), accelerator, click: () => send('menu', what) });
    Menu.setApplicationMenu(Menu.buildFromTemplate([
        {
            label: pick('文件(&F)', '&File'),
            submenu: [
                item('打开…', 'Open…', 'openFile', 'CmdOrCtrl+O'),
                item('添加镜头文件夹…', 'Add shot folder…', 'addFolder'),
                { type: 'separator' },
                item('导出全部已完成的…', 'Export all finished…', 'exportAll', 'CmdOrCtrl+E'),
                { type: 'separator' },
                item('设置…', 'Settings…', 'settings', 'CmdOrCtrl+,'),
                { type: 'separator' },
                { label: pick('退出', 'Exit'), click: () => { if (state.win && !state.win.isDestroyed()) state.win.close(); } } // as the X: a new version that waits goes in, and the workspace is closed
            ]
        },
        {
            label: pick('工作区(&W)', '&Workspace'),
            submenu: [item('创建工作区…', 'Create workspace…', 'create'), item('加入工作区…', 'Join workspace…', 'join'), { type: 'separator' },
                item('添加任务…', 'Add tasks…', 'addTasks'), item('从文件夹添加任务…', 'Add tasks from a folder…', 'addTaskFolders'), { type: 'separator' },
                item('备份工作区…', 'Back up workspace…', 'backUp'), item('从备份打开工作区…', 'Open a workspace from a backup…', 'openBackup'), { type: 'separator' },
                item('离开或关闭工作区…', 'Leave or close workspace…', 'leave')]
        },
        {
            label: pick('查看(&V)', '&View'),
            submenu: [
                { label: pick('放大文字', 'Larger text'), accelerator: 'CmdOrCtrl+=', click: larger(1) }, { label: pick('缩小文字', 'Smaller text'), accelerator: 'CmdOrCtrl+-', click: larger(-1) },
                { label: pick('正常大小', 'Normal size'), accelerator: 'CmdOrCtrl+0', click: () => setZoom(1) },
                ...[['CmdOrCtrl+Plus', 1], ['CmdOrCtrl+numadd', 1], ['CmdOrCtrl+numsub', -1]].map(([accelerator, by]) => ({ label: '', accelerator, visible: false, click: larger(by) }))
            ]
        },
        {
            label: pick('帮助(&H)', '&Help'),
            submenu: [item('使用指南', 'Guide', 'guide', 'F1'), item('练习', 'Practice', 'practice'), { type: 'separator' }, item('检查这台电脑', 'Check this PC', 'checkPc'), item('生成求助文件', 'Make help file', 'helpFile'), { type: 'separator' }, item('完成的 ZIP 文件夹', 'Finished ZIP folder', 'finished'), item('磁盘空间…', 'Disk space…', 'space'), { type: 'separator' }, item('检查更新', 'Check for updates', 'checkUpdate'), ...(before ? [before.newer ? item(`重新使用 ${before.tool} 版…`, `Use ${before.tool} again…`, 'goBack') : item(`回到 ${before.tool} 版…`, `Go back to ${before.tool}…`, 'goBack')] : [])]
        }
    ]));
}

module.exports = { menu };
