'use strict';

// Disk space, and the Studio folder in another place

const { app } = require('electron');
const fs = require('fs');
const path = require('path');
const { problem } = require('../../common/errors');
const { writeText } = require('../../common/files');
const studio = require('../../studio');
const { choose, sure, at: timeOf } = require('../dialogs');
const { NAME, place } = require('../folder');
const { state, pick, percent, signal, ask } = require('../state');
const { must, key, titleOf } = require('./checked');

const alone = () => pick('注意：Ybtianke 桌面应用只看“文档”里的 Studio 文件夹。如果你也用桌面应用，请不要移动。', 'Note: the Ybtianke desktop app only looks in the Studio folder in Documents. If you use that app too, do not move it.');

const sureToUse = (to) => sure(pick('那里已经有一个 Studio 文件夹。改用它？', 'There is a Studio folder there already. Use that one?'),
    [to, pick('Studio 会重新启动。现在的文件夹不会复制过去，会原样保留。', 'Studio starts again. Nothing is copied from the present folder, which is left as it is.'), alone()].join('\n\n'), pick('改用它', 'Use it'));

const sureToCopy = (to) => sure(pick('把 Studio 的全部文件复制到这里？', 'Copy all Studio files to this folder?'),
    [to, pick('复制并核对后，Studio 会重新启动。旧文件夹会保留，确认没问题后你可以自己删除。', 'When everything is copied and checked, Studio starts again. The old folder is left; delete it yourself once all is well.'), alone()].join('\n\n'), pick('复制并使用', 'Copy and use it'));

module.exports = {
    sizes: () => ask(['sizes']),
    async archiveShot(shot) {
        const name = must(shot);
        const title = titleOf(name);
        return await sure(pick(`把“${title}”移出列表？`, `Remove “${title}” from the list?`), pick('它和你的工作会保留，可以在“帮助 > 磁盘空间”恢复或彻底删除。', 'Studio keeps a backup with your edits. Restore or permanently delete it under Help > Disk space.'), pick('移出', 'Remove')) ? ask(['archive-shot', name]) : { cancelled: true };
    },
    restoreShot: (which) => ask(['restore-shot', key(which)]),
    async deleteKept(which) {
        const name = key(which);
        const place = ['.previous', '.incoming'].map((at) => [at, ...name.split('/')]).find((at) => fs.existsSync(path.join(state.root, 'jobs', ...at)));
        const title = place ? titleOf(...place) : name.split('/').at(-1);
        const time = place ? timeOf(fs.statSync(path.join(state.root, 'jobs', place[0], place[1])).mtimeMs) : '';
        return await sure(pick(`彻底删除“${title}”的这个备份？`, `Permanently delete this backup of “${title}”?`), pick(`${time}\n不能恢复，里面的工作也会一起删除。`, `${time}\nThis deletes the backup and all its edits. This cannot be undone.`).trim(), pick('彻底删除', 'Delete permanently')) ? ask(['delete-kept', name]) : { cancelled: true };
    },
    clean: () => ask(['clean']),
    /** ZIPs in jobs/ whose shots are all in the list. The person may have no other copy of them, so they are asked */
    async cleanZips() {
        return await sure(pick('删除已解压的 ZIP？', 'Delete the ZIPs that were unpacked?'), pick('里面的镜头已经在列表里，不受影响。ZIP 不能恢复。', 'Their shots are in your list already and are not affected. The ZIPs cannot be restored.'), pick('删除', 'Delete')) ? ask(['clean-zips']) : { cancelled: true };
    },
    /** The Studio folder to another place: copied, checked, then used; the old one stays until the person deletes it */
    async moveFolder() {
        const { session } = state;
        if ((session.view().waiting || []).length) throw problem('还有完成的作品没有送到。请等它送到后再移动。', 'Finished work is still waiting to be sent. Move the folder once it has arrived.'); // it is sent from tmp/, which is not copied
        const at = await choose({ properties: ['openDirectory', 'createDirectory'], title: pick('Studio 文件夹放在哪里？', 'Where should the Studio folder be?') });
        if (!at) return { cancelled: true };
        const to = path.basename(at[0]) === NAME ? at[0] : path.join(at[0], NAME);
        if (path.resolve(to).toLowerCase() === path.resolve(state.root).toLowerCase()) throw problem('Studio 文件夹已经在这里。', 'The Studio folder is here already.');
        studio.shortEnough(to);
        const used = fs.existsSync(path.join(to, 'app', 'version.json')); // a Studio folder already: only gone over to
        if (!await (used ? sureToUse(to) : sureToCopy(to))) return { cancelled: true };
        const closed = () => { if (studio.running(state.root)) throw problem('请先保存并关闭 Blender。', 'Save and close Blender first.'); };
        closed();
        await session.stop();
        try {
            if (!used) await studio.copyFolder(state.root, to, { onPercent: percent, signal: signal(), last: closed }); // opened from elsewhere meanwhile: what is saved there would stay behind
            writeText(place(), JSON.stringify({ root: to }));
        } catch (e) {
            await session.start().catch((err) => studio.log(state.root, 'workspace', err.message));
            throw e;
        }
        state.leaving = true;
        app.relaunch();
        app.quit();
        return { ok: true };
    }
};
