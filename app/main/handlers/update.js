'use strict';

// New versions of Studio

const { problem } = require('../../common/errors');
const { state } = require('../state');
const { lookNow, updateView } = require('../update');

module.exports = {
    async checkUpdate() {
        let r;
        try { r = await lookNow(); } catch (e) {
            if (e.zh || e.cancelled) throw e;
            throw problem('没有连上更新服务器。请检查网络，稍后再试。', 'The update server could not be reached. Check the internet connection and try again later.', { details: String(e.message || e) });
        }
        if (!r) throw problem('这个 Studio 不能自动更新。', 'This Studio cannot update itself.');
        return r;
    },
    /** Close, install, open again. What closing asks (work not sent, others in the workspace) is asked here too */
    restartUpdate() {
        if (!['ready', 'stuck'].includes(updateView().stage)) return { cancelled: true };
        state.restart = true;
        state.win.close();
        return {};
    }
};
