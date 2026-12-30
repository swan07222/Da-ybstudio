'use strict';

// Opening, exporting and changing shots

const { app, dialog, shell } = require('electron');
const fs = require('fs');
const path = require('path');
const { problem } = require('../../common/errors');
const { fileName } = require('../../common/names');
const studio = require('../../studio');
const { addAll } = require('../adding');
const { show, choose, sure, askDropped, pickVideo } = require('../dialogs');
const { OPENS, wanted, fileIn, openBlender, openFile, openWanted } = require('../opening');
const { state, pick, ask } = require('../state');
const { must, titleOf, needBlender } = require('./checked');

const KINDS = { '.zip': 'ZIP', '.blend': 'Blender', '.fbx': 'FBX (Maya)', '.ma': 'Maya ASCII', '.mb': 'Maya' };

module.exports = {
    async openFile() {
        needBlender();
        const files = await choose({ properties: ['openFile'], filters: [{ name: 'Blender, Maya, FBX, ZIP', extensions: OPENS }] });
        return files ? openFile(files[0]) : { cancelled: true };
    },
    /** The files the person right-clicked in Windows. Before that: whether there are any, and whether something else is still on */
    openWanted,
    filesWait: () => ({ any: wanted.length > 0, busy: Boolean(state.long || state.settling) }),
    /** Files and shot folders dropped on the window */
    async openDropped(paths) {
        const given = (Array.isArray(paths) ? paths : []).filter((p) => typeof p === 'string' && path.isAbsolute(p));
        const folders = given.filter((p) => fs.statSync(p, { throwIfNoEntry: false })?.isDirectory());
        const files = fileIn(['', ...given.filter((p) => !folders.includes(p))]);
        if (!files.length && !folders.length) throw problem('只能打开 .blend、.fbx、.ma、.mb、.zip 文件或镜头文件夹。', 'Only .blend, .fbx, .ma, .mb and .zip files or shot folders can be opened.');
        if (state.session.host) {
            const how = await askDropped([...folders, ...files]);
            if (!how) return { cancelled: true };
            if (how === 'tasks') return { ok: true, tasks: await addAll([...folders, ...files]) };
        }
        const added = folders.length ? await ask(['add', ...folders]) : null;
        if (!files.length || (added && !added.ok)) return added;
        wanted.push(...files);
        const opened = await openWanted();
        return added && opened.ok ? { ...added, ...opened } : opened;
    },
    async addFolder() {
        needBlender();
        const folders = await choose({ properties: ['openDirectory', 'multiSelections'] });
        return folders ? ask(['add', ...folders]) : { cancelled: true };
    },
    open: (shot, look = false) => openBlender(shot === 'practice' ? shot : must(shot), Boolean(look)),
    /** passed: the final check did, so the name may say that the shot is fixed */
    /** .zip: the finished ZIP, under its own name (zip), by which the website knows the shot */
    async export(shot, title, kind, passed = false, zip = '') {
        const name = must(shot);
        if (!KINDS[kind]) throw new Error('no such kind');
        if (state.session.unsaved({ package: name })) throw problem('这个镜头在 Blender 里有没保存的修改。请先在 Blender 里保存（Ctrl+S），再导出。', 'This shot has changes in Blender that are not saved. Save it there first (Ctrl+S), then export.');
        const r = await dialog.showSaveDialog(state.win, { defaultPath: path.join(app.getPath('documents'), kind === '.zip' ? fileName(path.basename(String(zip || `${name}.zip`), '.zip')) + kind : `${fileName(title)}${passed ? '-fixed' : '-edited'}${kind}`), filters: [{ name: KINDS[kind], extensions: [kind.slice(1)] }] });
        if (r.canceled) return { cancelled: true };
        const file = r.filePath.toLowerCase().endsWith(kind) ? r.filePath : r.filePath + kind;
        // Windows asked about the name as it was typed, not about this one
        if (file !== r.filePath && fs.existsSync(file) && !await sure(pick(`替换“${path.basename(file)}”？`, `Replace “${path.basename(file)}”?`), pick('这个文件夹里已经有同名文件。', 'A file with that name is in this folder already.'), pick('替换', 'Replace'))) return { cancelled: true };
        const out = await ask(['export', name, file]);
        if (out.ok) shell.showItemInFolder(out.file);
        return out;
    },
    /** onlyNew: what was not exported before, as it is now */
    async exportAll(kind, onlyNew = false) {
        if (kind !== 'zip' && (kind === '.zip' || !KINDS[kind])) throw new Error('no such kind');
        const items = state.session.exportItems(Boolean(onlyNew)) || (onlyNew && studio.knows(state.root, '--only-new') ? '--only-new' : '');
        const folders = await choose({ properties: ['openDirectory', 'createDirectory'] });
        if (!folders) return { cancelled: true };
        const out = await ask(['export-all', folders[0], kind, ...(items ? [items] : [])]);
        if (out.ok && out.tasks) state.session.exported(out.tasks);
        if (out.ok && out.done.length) show(folders[0]);
        return out;
    },
    /** A ZIP that cannot be unpacked, out of the list: its copy in jobs goes to the recycle bin */
    async removeZip(name) {
        const zip = String(name);
        if (path.basename(zip) !== zip || !/\.zip$/i.test(zip)) throw new Error('no such ZIP');
        const file = path.join(state.root, 'jobs', zip);
        if (fs.existsSync(file)) await shell.trashItem(file);
        return {};
    },
    async useVersion(key) {
        const name = /^[0-9a-f]{16}\/([a-z0-9_]+-\d+)$/.exec(String(key || ''));
        if (!name) throw new Error('no such version');
        const title = titleOf(name[1]);
        // removed from this PC since: nothing of one's own is replaced
        const yes = !fs.existsSync(path.join(state.root, 'jobs', name[1])) || await sure(pick(`换用“${title}”的另一个版本？`, `Use the other version of “${title}”?`), pick('你现在的工作会先备份，可以在 Blender 的“文件 > 最近的文件”里恢复。', 'Your work so far is backed up first. You can restore it in Blender under File > Recent files.'), pick('备份并换用', 'Back up and use it'));
        return yes ? ask(['use-version', name[0]]) : { cancelled: true };
    },

    /** Another original video for a shot */
    async replaceVideo(shot) {
        const name = must(shot);
        needBlender();
        const title = titleOf(name);
        const video = await pickVideo('');
        if (!video) return { cancelled: true };
        const yes = await sure(pick(`把“${title}”的原片换成“${path.basename(video)}”？`, `Use “${path.basename(video)}” as the original of “${title}”?`), pick('以前的检查结果作废，需要重新检查。', 'Replacing the video clears the previous check. Run Final check again.'), pick('更换', 'Replace video'));
        return yes ? ask(['replace-video', name, video]) : { cancelled: true };
    }
};
