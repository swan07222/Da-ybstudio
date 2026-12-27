'use strict';

// What the owner's PC and the members' agree on: the ports, the keys, the words for what goes wrong, and what each believes of the other.
//
// The traffic is encrypted (TLS) with a key both sides know: the join code's for joining, each member's own from then on. So both sides
// prove who they are, and a PC that only pretends to be the owner's learns nothing.

const crypto = require('crypto');
const { problem } = require('../common/errors');
const { SHOT, clean } = require('../common/names');
const { isObject } = require('./storage');

const PORT = 47810; // the first ports tried for the workspace (host.js); UDP PORT - 1 answers the search
const PROTOCOL = 2;
const HEADER = 'x-ybstudio';
const TLS = { ciphers: 'ECDHE-PSK-CHACHA20-POLY1305', minVersion: 'TLSv1.2', maxVersion: 'TLSv1.2' }; // keys, no certificates (Node and Electron both have it)
const JOIN = 'join'; // who asks to join, before the TLS key says which member it is
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const FILE = /^(?:start\.blend|job\.json|target\/original\.[a-z0-9]{2,5})$/;
const SHA = /^[0-9a-f]{64}$/;

const wrong = (code, zh, en) => () => problem(zh, en, { code });
const WRONG = {
    lost: wrong('lost', '负责人的电脑上这个任务的文件丢失或损坏了。请负责人删除这个任务，再重新添加。', 'The files of this task are missing or damaged on the owner\'s PC. Ask the owner to remove the task and add it again.'),
    code: wrong('code', '加入码不对，或者试错太多次了。请向负责人核对，等一分钟再试。', 'That join code is wrong, or it was tried too often. Ask the owner for it and wait a minute.'),
    strange: wrong('strange', '那个地址上的电脑不认识这台电脑。请确认负责人的 Studio 开着；仍不行就重新加入。', 'The PC at that address does not know this one. Check that the owner\'s Studio is open; if it stays like this, join again.'),
    kept: (name) => problem(`这个任务留给${name ? ` ${name}` : '别人'}。`, `This task is kept for ${name || 'someone else'}.`, { code: 'kept' }),
    unchecked: wrong('unchecked', '这个任务要先通过最终检查才能提交。', 'This task has to pass its final check before it is submitted.'),
    disk: wrong('disk', '工作区的文件写不进去，所以没有改变。请重试。', 'The workspace could not be saved, so nothing was changed. Try again.'),
    out: wrong('out', '你已不在这个工作区里。请重新加入。', 'You are no longer in this workspace. Join it again.'),
    taken: (name) => problem(`这个任务已被${name ? ` ${name} ` : '别人'}领取。`, `${name || 'Someone else'} has this task already.`, { code: 'taken' }),
    gone: wrong('gone', '这个任务已经不在了。', 'That task is not there any more.'),
    notYours: wrong('not-yours', '这个任务现在不是你的。', 'This task is not yours now.'),
    broken: wrong('broken', '文件没有传完整。会再试一次。', 'The file did not arrive whole. It is sent again.'),
    network: wrong('network', '连不上工作区。请确认负责人的 Studio 开着，两台电脑在同一个网络。', 'The workspace cannot be reached. Check that the owner\'s Studio is open and both PCs are on the same network.'),
    full: wrong('full', '负责人的电脑磁盘空间不够。', 'The owner\'s PC does not have enough free disk space.'),
    version: wrong('version', '两台电脑的 Studio 版本不同。请更新到同一版本。', 'The two PCs have different Studio versions. Update both to the same one.'),
    unchanged: wrong('unchanged', '退回后还没有保存过修改，所以没有提交。如果确实不用改，请在 Studio 窗口里点“完成并提交”。', 'Nothing was saved since this task was returned, so it was not submitted. If nothing has to change, use “Finish and submit” in the Studio window.'),
    busy: wrong('busy', '没有空闲的网络端口，工作区打不开。请关闭另一个 Studio。', 'No network port is free, so the workspace cannot open. Close the other Studio.')
};

/** What someone has claimed and is still to do */
const going = (t) => ['claimed', 'returned'].includes(t.status);
/** What a piece of news is about: the task as it stood. Once it went on, that news is old */
const about = (t) => ({ id: t.id, status: t.status });

const digest = (text) => crypto.createHash('sha256').update(String(text)).digest('hex');
/** The key a join code stands for. Slow on purpose: a code cannot be guessed from what was heard on the network */
const codeKey = (code) => crypto.scryptSync(String(code || '').toUpperCase().replace(/[^A-Z0-9]/g, ''), 'ybstudio workspace', 32);

/** What a member is doing, cut down to what may be shown */
const doing = (d) => (d && typeof d === 'object' ? {
    task: typeof d.task === 'string' ? d.task.slice(0, 40) : null,
    busy: typeof d.busy === 'string' ? d.busy.slice(0, 20) : null,
    progress: Number.isFinite(d.progress) ? Math.min(Math.max(d.progress, 0), 1) : null,
    blender: Boolean(d.blender)
} : null);

/**
 * What the owner's PC said about the workspace, cut down to what this PC uses: a task's id and package become file names here, so only
 * those that can be one of ours count. null: it is no workspace at all
 */
function heard(last) {
    if (!isObject(last) || !Array.isArray(last.tasks)) return null;
    const text = (v, most) => (typeof v === 'string' ? v.slice(0, most) : '');
    const tasks = last.tasks.filter((t) => isObject(t) && /^t\d{1,9}$/.test(t.id) && SHOT.test(t.package)).map((t) => ({
        ...t, title: clean(t.title, 100) || t.package, by: clean(t.by), for: clean(t.for), due: DAY.test(t.due) ? t.due : '', instructions: text(t.instructions, 5000), notes: text(t.notes, 5000),
        sent: isObject(t.sent) ? t.sent : null, history: Array.isArray(t.history) ? t.history.filter(isObject).slice(-50).map((h) => ({ ...h, by: clean(h.by), what: text(h.what, 40), notes: text(h.notes, 5000) })) : []
    }));
    const members = (Array.isArray(last.members) ? last.members : []).filter(isObject).map((m) => ({ ...m, name: clean(m.name, 40), doing: isObject(m.doing) ? { ...doing(m.doing), task: text(m.doing.task, 100) || null } : null }));
    return { id: text(last.id, 40), name: clean(last.name), owner: clean(last.owner), tasks, members };
}

module.exports = { PORT, PROTOCOL, HEADER, TLS, JOIN, DAY, FILE, SHA, WRONG, about, going, digest, codeKey, doing, heard };
