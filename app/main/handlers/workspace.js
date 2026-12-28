'use strict';

// The workspace: what its owner and its members do

const { clipboard, shell } = require('electron');
const path = require('path');
const { problem } = require('../../common/errors');
const { clean } = require('../../common/names');
const { addAll } = require('../adding');
const { choose, sure, show } = require('../dialogs');
const { OPENS, openBlender } = require('../opening');
const { state, pick, signal, ask } = require('../state');
const { id, needBlender } = require('./checked');

const own = () => { if (!state.session.host) throw new Error('not the owner'); return state.session.host; };
const joined = () => { if (!state.session.host && !state.session.member) throw new Error('no workspace'); return state.session; };

/** The name typed in the dialog, when this person had none yet: said there when it is empty */
async function takeName(me) {
    if (me) await state.session.setName(me);
    if (!state.session.pc.name) throw problem('请写上你的名字。', 'Write your name.');
}

module.exports = {
    setName: (name) => state.session.setName(name),
    async create(name, me = '') {
        await takeName(me);
        if (!clean(name)) throw problem('请写上工作区的名称。', 'Write a name for the workspace.');
        await state.session.create(name);
        state.roomTrouble = null;
        return {};
    },
    find: () => state.session.find(),
    async join(how) {
        await takeName(how && how.me);
        await state.session.join(how || {});
        state.roomTrouble = null;
        return {};
    },
    rename(name) { own().rename({ name }); return {}; },
    setTask(task, change) { own().setTask(id(task), change || {}); return {}; },
    /** What someone needs to join, to be sent to them: in the clipboard */
    copyInvitation() {
        own();
        const { name, code, address } = state.session.view();
        const [zhAt, enAt] = address.length ? [`列表里没有它时，再输入地址 ${address[0]}。`, ` If it is not in the list, type the address ${address[0]} too.`] : ['', ''];
        clipboard.writeText(pick(`请加入我的 Ybtianke Studio 工作区“${name}”：打开 Studio，点“加入工作区”，输入加入码 ${code}。${zhAt}`, `Join my Ybtianke Studio workspace “${name}”: open Studio, choose “Join workspace” and type the join code ${code}.${enAt}`));
        return {};
    },
    async leave() {
        if (state.session.host) {
            if (await sure(pick('关闭工作区？', 'Close the workspace?'), pick('其他人将看不到它。任务和成员会保留，可以再打开。', 'The others can no longer reach it. Its tasks and members are kept, and you can open it again.'), pick('关闭', 'Close workspace'))) await state.session.closeWorkspace();
        } else if (state.session.member && await sure(pick('离开工作区？', 'Leave the workspace?'), pick('你领取的任务会让给别人。你电脑上的文件会保留。', 'Other members can claim your tasks. Your local files stay on this PC.'), pick('离开', 'Leave'))) return state.session.leave();
        return {};
    },
    async backUp() {
        own();
        const to = await choose({ properties: ['openDirectory', 'createDirectory'], title: pick('备份放在哪里？最好是另一个磁盘。', 'Where should the backup go? Best on another disk.') });
        if (!to) return { cancelled: true };
        const { folder, missing } = await state.session.backUp(to[0], signal());
        shell.showItemInFolder(folder);
        return { ok: true, folder: path.basename(folder), missing };
    },
    /** Go on with a backup, on this PC. */
    async openBackup() {
        if (state.session.host || state.session.member) throw problem('请先离开现在的工作区。', 'Leave the workspace you are in first.');
        state.session.needName();
        const from = await choose({ properties: ['openDirectory'], title: pick('选择备份出来的文件夹', 'Choose the folder a backup made') });
        if (!from) return { cancelled: true };
        if (!await sure(pick('在这台电脑上打开这个工作区？', 'Open this workspace on this PC?'), pick('你会成为负责人，成员的 Studio 会自己找到它。同一个工作区只能在一台电脑上打开：请先在原来的电脑上关闭它。这台电脑上以前的工作区会放到一边，不会删除。', 'You become its owner, and the members’ Studios find it by themselves. Have it open on one PC only: close it on the other PC first. A workspace this PC had before is put aside, not deleted.'), pick('打开', 'Open'))) return { cancelled: true };
        const { missing } = await state.session.openCopy(from[0], signal());
        state.roomTrouble = null;
        return { ok: true, missing };
    },
    async claim(task) { return { ok: true, blender: openBlender(await joined().claim(id(task), signal())) }; },
    async giveUp(task) {
        if (!await sure(pick('不做这个任务了？', 'Release this task?'), pick('别人就可以领取它。你电脑上的文件会保留。', 'Someone else can then claim it. The files on your PC are kept.'), pick('让给别人', 'Release task'))) return { cancelled: true };
        await joined().giveUp(id(task));
        return {};
    },
    async submit(task) {
        const send = (how) => joined().submit(id(task), { signal: signal(), ...how });
        try { return { ok: true, ...await send() }; } catch (e) {
            if (e.code !== 'unchanged') throw e;
        }
        if (!await sure(pick('没有修改就再次提交？', 'Submit it again without changes?'), pick('退回后这个镜头还没有保存过修改。负责人会收到和上次一样的作品。', 'Nothing was saved in this shot since it was returned. The owner gets the same work as before.'), pick('仍然提交', 'Submit anyway'))) return { cancelled: true };
        return { ok: true, ...await send({ again: true }) };
    },
    async addTasks() {
        own();
        needBlender();
        const files = await choose({ properties: ['openFile', 'multiSelections'], filters: [{ name: 'Blender, Maya, FBX, ZIP', extensions: OPENS }] });
        return files ? addAll(files) : { cancelled: true };
    },
    /** Shot folders, folders of them, and folders of scene files. Windows' dialog shows either files or folders */
    async addTaskFolders() {
        own();
        needBlender();
        const folders = await choose({ properties: ['openDirectory', 'multiSelections'] });
        return folders ? addAll(folders) : { cancelled: true };
    },
    async removeTask(task) {
        const t = own().task(id(task));
        if (!await sure(pick(`删除任务“${t.title}”？`, `Remove the task “${t.title}”?`), pick('它的文件会从工作区删除。已经提交的作品会保留在 workspace 文件夹里。', 'Its files are removed from the workspace. Work already submitted stays in the workspace folder.'), pick('删除', 'Remove'))) return { cancelled: true };
        own().removeTask(t.id);
        return {};
    },
    async release(task) {
        const t = own().task(id(task));
        if (!await sure(pick(`把“${t.title}”让给别人？`, `Free “${t.title}” for others?`), pick('现在做它的人就不能再提交了。', 'The current assignee will no longer be able to submit this task.'), pick('释放', 'Release task'))) return { cancelled: true };
        own().release(t.id);
        return {};
    },
    async recheck(task) { own(); return { ok: true, passed: (await state.session.recheck(id(task), signal())).passed }; },
    accept(task) { own().accept(id(task)); return {}; },
    async giveBack(task, notes) { own(); await state.session.giveBack(id(task), notes); return {}; },
    async watch(task) {
        const host = own();
        const t = host.task(id(task));
        const file = t.sent && host.sentFile(t);
        if (!file) throw new Error('nothing was submitted');
        if (!t.sent.checked) { shell.showItemInFolder(file); return {}; }
        const r = await ask(['comparison', file, path.join(state.root, 'tmp', `watch-${t.id}.mp4`)]);
        return r.ok ? show(r.file) : r;
    },
    showSent(task) { const t = own().task(id(task)); if (t.sent) shell.showItemInFolder(own().sentFile(t)); return {}; },
    async removeMember(member) {
        const m = own().state.members[String(member)];
        if (!m) return {};
        if (!await sure(pick(`移除 ${m.name}？`, `Remove ${m.name}?`), pick('这个人的任务会让给别人。加入码也会更换，请把新的发给大家。', 'Their tasks become free for others. The join code changes too; give the new one to people who still have to join.'), pick('移除', 'Remove'))) return { cancelled: true };
        own().removeMember(String(member));
        own().changeCode();
        return {};
    }
};
