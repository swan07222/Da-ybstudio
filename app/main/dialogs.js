'use strict';

// Windows' own dialogs and what is asked in them

const { dialog, shell } = require('electron');
const path = require('path');
const { said } = require('../common/errors');
const { state, pick } = require('./state');

const VIDEOS = ['mp4', 'mov', 'mkv', 'avi', 'm4v'];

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

async function sure(message, detail, yes) {
    const r = await dialog.showMessageBox(state.win, { type: 'question', message, detail, buttons: [yes, pick('取消', 'Cancel')], defaultId: 1, cancelId: 1, noLink: true });
    return r.response === 0;
}

async function pickVideo(from) {
    const files = await choose({ ...(from ? { defaultPath: from } : {}), properties: ['openFile'], filters: [{ name: 'Video', extensions: VIDEOS }] });
    return files ? files[0] : null;
}

/** No video of the file's own name beside it: use the one there, choose one, go on without, or not at all (null) */
async function askVideo(file, guess = '') {
    const buttons = [...(guess ? [['guess', pick(`用“${path.basename(guess)}”`, `Use “${path.basename(guess)}”`)]] : []),
        ['choose', guess ? pick('选择别的视频…', 'Choose another…') : pick('选择视频…', 'Choose video…')], ['without', pick('没有原片，继续', 'Continue without video')], ['', pick('取消', 'Cancel')]];
    const r = await dialog.showMessageBox(state.win, {
        type: 'question', noLink: true, defaultId: 0, cancelId: buttons.length - 1,
        message: guess ? pick(`“${path.basename(guess)}”是“${path.basename(file)}”的原片吗？`, `Is “${path.basename(guess)}” the original video of “${path.basename(file)}”?`) : pick(`“${path.basename(file)}”的原片视频在哪里？`, `Where is the original video of “${path.basename(file)}”?`),
        detail: pick('镜头会按原片的大小、速度和长度调整，最终检查也和它比较。没有原片也可以修改和导出，但会显示“未检查”。', 'Studio matches the shot to the video’s resolution, frame rate and duration for the final check. Without it you can still fix and export, but the work shows as “Not checked”.'),
        buttons: buttons.map(([, label]) => label)
    });
    const how = buttons[r.response][0];
    if (how === 'without') return ['--without'];
    const video = how === 'guess' ? guess : how === 'choose' ? await pickVideo(path.dirname(file)) : null;
    return video ? ['--video', video] : null;
}

/** The same file was opened before, from another place: go on with that work, or begin again */
async function askSame(file) {
    const r = await dialog.showMessageBox(state.win, {
        type: 'question', noLink: true, defaultId: 0, cancelId: 2,
        message: pick(`你以前打开过“${path.basename(file)}”。`, `You have opened “${path.basename(file)}” before.`),
        detail: pick('内容一样，只是位置不同。可以接着以前的工作做，也可以重新开始；以前的工作会保留。', 'Resume your saved work or start a new copy. Your previous work stays on this PC.'),
        buttons: [pick('接着做', 'Resume work'), pick('重新开始', 'Start new copy'), pick('取消', 'Cancel')]
    });
    return [['--continue'], ['--new'], null][r.response];
}

module.exports = { show, choose, sure, askVideo, askSame, pickVideo };
