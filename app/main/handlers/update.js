'use strict';

// New versions of Studio

const { problem } = require('../../common/errors');
const studio = require('../../studio');
const { sure } = require('../dialogs');
const { menu } = require('../menu');
const { state, changed, pick } = require('../state');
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
    /** Close, install, open again. What closing asks (work not sent, others in the workspace) is asked here too. Blender stays open */
    async restartUpdate() {
        if (!['ready', 'stuck'].includes(updateView().stage)) return { cancelled: true };
        if (studio.blenderNow(state.root).open && !await sure(pick('Blender 还开着。', 'Blender is still open.'), pick('Studio 会重启并更新，Blender 会继续开着，里面的工作不受影响。之后请保存并关闭 Blender，更新才会全部完成。', 'Studio restarts and updates. Blender stays open, and your work in it is not touched. Save and close Blender afterwards to finish the update.'), pick('重启并更新', 'Restart and update'))) return { cancelled: true };
        state.restart = true;
        state.win.close();
        return {};
    },
    /** The version before, which stays on this PC: when the new one does not work. This window itself stays as it is */
    async goBack() {
        const was = studio.before(state.root);
        if (!was) throw problem('没有可以回去的版本。', 'There is no earlier version to go back to.');
        if (!await sure(pick(`改用 Studio 工具 ${was.tool} 版？`, `Use version ${was.tool} of Studio’s tool?`), pick('镜头、工作和设置都会保留。现在的版本也留在这台电脑上，可以用同样的方法换回来。更新的版本出来后会照常安装。', 'Your shots, work and settings are kept. The present version stays on this PC too, and you can change back in the same way. A newer version is installed as usual when it is out.'), pick('改用', 'Use it'))) return { cancelled: true };
        state.settling = true;
        try {
            await state.session.stopChecking();
            await studio.goBack(state.root);
            state.trouble = null;
        } finally {
            state.settling = false;
            menu();
            changed();
        }
        return { ok: true, version: was.tool };
    }
};
