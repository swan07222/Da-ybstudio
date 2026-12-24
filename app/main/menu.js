'use strict';

const { Menu } = require('electron');
const { pick, send } = require('./state');
const { isOn, setAutoUpdate } = require('./update');

function menu() {
    const item = (cn, en, what, accelerator) => ({ label: pick(cn, en), accelerator, click: () => send('menu', what) });
    Menu.setApplicationMenu(Menu.buildFromTemplate([
        {
            label: pick('文件(&F)', '&File'),
            submenu: [
                item('打开…', 'Open…', 'openFile', 'CmdOrCtrl+O'),
                item('打开镜头文件夹…', 'Open shot folder…', 'addFolder'),
                { type: 'separator' },
                item('导出全部已完成的…', 'Export all finished…', 'exportAll', 'CmdOrCtrl+E'),
                { type: 'separator' },
                { label: pick('退出', 'Exit'), role: 'quit' }
            ]
        },
        {
            label: pick('工作区(&W)', '&Workspace'),
            submenu: [item('创建工作区…', 'Create workspace…', 'create'), item('加入工作区…', 'Join workspace…', 'join'), { type: 'separator' }, item('离开或关闭工作区…', 'Leave or close workspace…', 'leave')]
        },
        {
            label: pick('帮助(&H)', '&Help'),
            submenu: [item('使用指南', 'Guide', 'guide', 'F1'), item('练习', 'Practice', 'practice'), { type: 'separator' }, item('检查这台电脑', 'Check this PC', 'checkPc'), item('生成求助文件', 'Make help file', 'helpFile'), { type: 'separator' }, item('完成的 ZIP 文件夹', 'Finished ZIP folder', 'finished'), item('磁盘空间…', 'Disk space…', 'space'), item('移动 Studio 文件夹…', 'Move the Studio folder…', 'folder'), { type: 'separator' }, item('检查更新', 'Check for updates', 'checkUpdate'), { label: pick('自动更新', 'Update automatically'), type: 'checkbox', checked: isOn(), click: (it) => setAutoUpdate(it.checked) }, { type: 'separator' }, item('English', '中文', 'language')]
        }
    ]));
}

module.exports = { menu };
