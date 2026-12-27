'use strict';

// File > Settings. Every change counts at once; there is nothing to confirm

async function settings() {
    const now = worked(await run('settings'));
    if (!now) return;
    await ask('settings-box', (form) => {
        const { me, zoom, lang: language, autoUpdate, checkSent } = form.elements;
        const change = async (...what) => problemIn(form, await problemOf(...what));
        zoom.replaceChildren(...now.zooms.map((z) => option([String(z), `${Math.round(z * 100)} %`])));
        me.value = room.me;
        zoom.value = String(now.zoom);
        language.value = lang;
        autoUpdate.checked = now.autoUpdate;
        checkSent.checked = now.checkSent;
        $('folder-path').textContent = now.root;
        me.onchange = async () => { if (me.value.trim()) await change('setName', me.value); await refreshRoom(); me.value = room.me; }; // a cleared name is not taken
        zoom.onchange = () => change('setSetting', 'zoom', Number(zoom.value));
        language.onchange = () => change('setLang', language.value);
        autoUpdate.onchange = () => change('setSetting', 'autoUpdate', autoUpdate.checked);
        checkSent.onchange = () => change('setSetting', 'checkSent', checkSent.checked);
        $('show-folder').onclick = () => run('folder');
        $('move-folder').onclick = () => { $('settings-box').close(); moveFolder(); };
    });
}
