'use strict';

// Windows' own dialogs and what is asked in them

const { dialog, shell } = require('electron');
const path = require('path');
const { said } = require('../common/errors');
const { state, zh, pick } = require('./state');

const VIDEOS = ['mp4', 'mov', 'mkv', 'avi', 'm4v'];

/** A time (ms) as the person reads it */
const at = (time) => new Date(time).toLocaleString(zh() ? 'zh-CN' : 'en-GB', { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });

/** Open a file or folder in Windows; what went wrong is said, not lost */
async function show(target) {
    const problem = await shell.openPath(target);
    return problem ? said(new Error(problem)) : { ok: true };
}

/** Files or folders the person chose, or null */
async function choose(options) {
    const r = await dialog.showOpenDialog(state.win, options);
    return r.canceled ? null : r.filePaths;
}

/** Windows' own message box, with the name of the program over it (else it is the name in package.json) */
const say = (options) => dialog.showMessageBox(state.win, { title: 'Ybtianke Studio', noLink: true, ...options });

async function sure(message, detail, yes) {
    const r = await say({ type: 'question', message, detail, buttons: [yes, pick('取消', 'Cancel')], defaultId: 1, cancelId: 1 });
    return r.response === 0;
}

async function pickVideo(from) {
    const files = await choose({ ...(from ? { defaultPath: from } : {}), properties: ['openFile'], filters: [{ name: 'Video', extensions: VIDEOS }] });
    return files ? files[0] : null;
}

/** No video of the file's own name beside it, or one that cannot be opened (bad): use the one there, choose one, go on without, or not at
 * all (null) */
async function askVideo(file, { guess = '', bad = '' } = {}) {
    const buttons = [...(guess ? [['guess', pick(`用“${path.basename(guess)}”`, `Use “${path.basename(guess)}”`)]] : []),
        ['choose', guess ? pick('选择别的视频…', 'Choose another…') : pick('选择视频…', 'Choose video…')], ['without', pick('没有原片，继续', 'Continue without video')], ['', pick('取消', 'Cancel')]];
    const r = await say({
        type: 'question', defaultId: 0, cancelId: buttons.length - 1,
        message: guess ? pick(`“${path.basename(guess)}”是“${path.basename(file)}”的原片吗？`, `Is “${path.basename(guess)}” the original video of “${path.basename(file)}”?`) : pick(`“${path.basename(file)}”的原片视频在哪里？`, `Where is the original video of “${path.basename(file)}”?`),
        detail: (bad ? pick(`旁边的“${path.basename(bad)}”不能作为视频打开：文件是空的或已损坏。\n\n`, `“${path.basename(bad)}” beside it cannot be opened as a video: it is empty or damaged.\n\n`) : '') + pick('镜头会按原片的大小、速度和长度调整，最终检查也和它比较。没有原片也可以修改和导出，但会显示“未检查”。', 'Studio matches the shot to the video’s resolution, frame rate and duration for the final check. Without it you can still fix and export, but the work shows as “Not checked”.'),
        buttons: buttons.map(([, label]) => label)
    });
    const how = buttons[r.response][0];
    if (how === 'without') return ['--without'];
    const video = how === 'guess' ? guess : how === 'choose' ? await pickVideo(path.dirname(file)) : null;
    return video ? ['--video', video] : null;
}

/** A file with the same content was opened before, from another place and perhaps under another name: go on with that work (title, and time:
 * when it was last worked on, in seconds), or begin again */
async function askSame(file, { title = '', time = 0 } = {}) {
    const name = path.basename(file);
    const shot = title || name;
    const last = time ? at(time * 1000) : '';
    const r = await say({
        type: 'question', defaultId: 0, cancelId: 2,
        message: pick(`“${name}”和你打开过的镜头“${shot}”是同一个文件。`, `“${name}” is the same file as your shot “${shot}”.`),
        detail: pick(`${last ? `“${shot}”上次编辑：${last}。` : ''}可以接着做，也可以重新开始；以前的工作会保留。`, `${last ? `“${shot}” was last worked on ${last}. ` : ''}Resume that work or start a new copy. Your previous work stays on this PC.`),
        buttons: [pick('接着做', 'Resume work'), pick('重新开始', 'Start new copy'), pick('取消', 'Cancel')]
    });
    return [['--continue'], ['--new'], null][r.response];
}

/** Files dropped on the window of someone who has a workspace of their own → 'tasks', 'open', or null */
async function askDropped(files) {
    const [one] = files;
    const what = files.length === 1 ? pick(`“${path.basename(one)}”`, `“${path.basename(one)}”`) : pick(`这 ${files.length} 个文件`, `these ${files.length} files`);
    const r = await say({
        type: 'question', defaultId: 0, cancelId: 2, message: pick(`要怎样使用${what}？`, `What should happen with ${what}?`),
        detail: pick('添加为任务：工作区的成员可以领取。自己打开：放进你的镜头列表。', 'Add as tasks: members of your workspace can claim them. Open here: they go into your own list of shots.'),
        buttons: [pick('添加为任务', 'Add as tasks'), pick('自己打开', 'Open here'), pick('取消', 'Cancel')]
    });
    return ['tasks', 'open', null][r.response];
}

module.exports = { at, show, choose, sure, askVideo, askSame, askDropped, pickVideo };
