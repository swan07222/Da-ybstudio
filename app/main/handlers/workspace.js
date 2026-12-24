'use strict';

// The workspace: what its owner and its members do

const { shell } = require('electron');
const path = require('path');
const { said } = require('../../common/errors');
const { choose, sure, askVideo, show } = require('../dialogs');
const { OPENS, openBlender } = require('../opening');
const { state, pick, percent, signal, ask } = require('../state');
const { id } = require('./checked');

const own = () => { if (!state.session.host) throw new Error('not the owner'); return state.session.host; };
const joined = () => { if (!state.session.host && !state.session.member) throw new Error('no workspace'); return state.session; };

module.exports = {
    setName: (name) => state.session.setName(name),
    async create(name, me = '') { if (me) await state.session.setName(me); await state.session.create(name); state.roomTrouble = null; return {}; },
    find: () => state.session.find(),
    async join(how) { if (how && how.me) await state.session.setName(how.me); await state.session.join(how || {}); state.roomTrouble = null; return {}; },
    rename(name) { own().rename({ name }); return {}; },
    setTask(task, change) { own().setTask(id(task), change || {}); return {}; },
    async leave() {
        if (state.session.host) {
            if (await sure(pick('关闭工作区？', 'Close the workspace?'), pick('其他人将看不到它。任务和成员会保留，可以再打开。', 'The others can no longer reach it. Its tasks and members are kept, and you can open it again.'), pick('关闭', 'Close workspace'))) await state.session.closeWorkspace();
        } else if (state.session.member && await sure(pick('离开工作区？', 'Leave the workspace?'), pick('你领取的任务会让给别人。你电脑上的文件会保留。', 'Other members can claim your tasks. Your local files stay on this PC.'), pick('离开', 'Leave'))) await state.session.leave();
        return {};
    },
    async claim(task) { return { ok: true, blender: openBlender(await joined().claim(id(task), signal())) }; },
    async giveUp(task) {
        if (!await sure(pick('不做这个任务了？', 'Release this task?'), pick('别人就可以领取它。你电脑上的文件会保留。', 'Someone else can then claim it. The files on your PC are kept.'), pick('让给别人', 'Release task'))) return { cancelled: true };
        await joined().giveUp(id(task));
        return {};
    },
    async submit(task) { return { ok: true, ...await joined().submit(id(task), { signal: signal() }) }; },
    async addTasks() {
        own();
        const files = await choose({ properties: ['openFile', 'multiSelections'], filters: [{ name: 'Blender, Maya, FBX', extensions: OPENS.filter((x) => x !== 'zip') }] });
        if (!files) return { cancelled: true };
        const out = { ok: true, added: 0, failed: [] };
        for (const [n, file] of files.entries()) {
            percent(Math.floor(n * 100 / files.length));
            try {
                let r = await state.session.addTask(file, { signal: signal() });
                if (r.need_video) {
                    const how = await askVideo(file, r.guess);
                    if (!how) continue;
                    r = await state.session.addTask(file, { ...(how[1] ? { video: how[1] } : { without: true }), signal: signal() });
                }
                out.added++;
            } catch (e) {
                if (e.cancelled) return out.added || out.failed.length ? out : { cancelled: true };
                out.failed.push({ title: path.basename(file), ...said(e) });
            }
        }
        return out;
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
