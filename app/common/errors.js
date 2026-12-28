'use strict';

// Errors that say in both languages what went wrong, and what the window is told about any error

/** more: { code, details } */
const problem = (zh, en, more = {}) => Object.assign(new Error(en), { zh, en, ...more });

/** The person stopped it: no error to them */
const cancelled = () => Object.assign(new Error('cancelled'), { code: 'cancelled', cancelled: true });

const WORDS = {
    'no-blender': ['没有找到 Blender。请先安装或选择 Blender。', 'Blender was not found. Install or choose Blender first.'],
    'blender-open': ['Studio 有新版本要装好，但 Blender 还开着。请保存并关闭 Blender，之后会自动装好。', 'A new version of Studio waits to be put in place, but Blender is open. Save and close Blender; it then goes on by itself.'],
    timeout: ['工具太久没有回应，已停止。请重试。', 'The tool took too long and was stopped. Try again.'],
    tool: ['Studio 的工具文件出错了。请保存并关闭 Blender，再关闭并重新打开 Studio，它会自动修复；仍不行就重新安装。镜头和工作不会丢失。', 'Studio\'s own tool files failed. Save and close Blender, then close Studio and open it again: it repairs them. If that fails, install it again. Your shots and work are kept.']
};
const OTHER = ['操作没有完成。请重试；仍不行就生成求助文件发给分发人员。', 'That did not work. Try again; if it still fails, make a help file and send it to your coordinator.'];

/** What the window is told about an error: { ok: false, zh, en, details }, or { cancelled: true } */
function said(error) {
    if (error.cancelled || error.code === 'cancelled') return { cancelled: true };
    if (error.zh) return { ok: false, zh: error.zh, en: error.en, details: error.details || '' };
    const [zh, en] = WORDS[error.code] || OTHER;
    return { ok: false, zh, en, details: String(error.message || error) };
}

module.exports = { problem, cancelled, said };
