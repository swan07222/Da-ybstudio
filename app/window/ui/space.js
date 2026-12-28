'use strict';

// Help > Disk space

/** How much every shot takes, and what may go. main.js asks before anything is deleted for good */
async function space() {
    if (acting) { notice('info', () => t.busyNow); return; }
    if (!files.blender) { notice('error', () => t.blenderHelp, '', 'chosen'); return; } // the sizes are read with Blender's Python
    const list = $('space-list');
    const say = (text) => problemIn($('space-box'), text);
    const load = async () => {
        list.replaceChildren(make('p', 'dim', t.reading));
        const r = await window.studio.do('sizes').catch(() => ({ ok: false }));
        if (wrong(r)) { list.replaceChildren(); say(wrong(r)); return; }
        const does = (label, name, ...args) => button(label, async () => {
            for (const b of list.querySelectorAll('button')) b.disabled = true;
            const bad = await problemOf(name, ...args);
            await load();
            if (bad) say(bad); else if (list.childElementCount) say('');
        }, ['deleteKept', 'cleanZips'].includes(name) ? 'danger' : '');
        const line = (name, what, ...buttons) => make('div', 'row', '', make('div', 'about', '', make('div', 'name', name), make('div', 'what', what)), make('div', 'buttons', '', ...buttons));
        const shots = Object.entries(r.shots || {}).sort((a, b) => b[1] - a[1]);
        const kept = (r.kept || []).filter((k) => !k.waiting);
        const waiting = (r.kept || []).filter((k) => k.waiting); // versions that came for a shot that is here: nothing to restore
        const sum = (rows) => rows.reduce((n, k) => n + k.bytes, 0);
        const part = (label, bytes, rows) => make('section', 'group', '', make('div', 'line', '', make('h2', '', label, make('span', 'n', t.total(size(bytes))))), ...(rows.length ? rows : [make('p', 'dim none', t.nothingKept)]));
        list.replaceChildren(
            ...(waiting.length ? [part(t.spaceWaiting, sum(waiting), waiting.map((k) => line(k.title || titleOf(k.package), `${size(k.bytes)} · ${when(k.time)}`, does(t.useVersion, 'useVersion', k.key), does(t.erase, 'deleteKept', k.key))))] : []),
            part(t.spaceKept, sum(kept), kept.map((k) => line(k.title || titleOf(k.package), `${size(k.bytes)} · ${when(k.time)}`, does(t.restore, 'restoreShot', k.key), does(t.erase, 'deleteKept', k.key)))),
            part(t.spaceLeft, r.leftovers || 0, r.leftovers ? [line(size(r.leftovers), '', does(t.cleanUp, 'clean'))] : []),
            ...(r.zips ? [part(t.spaceZips, r.zips, [line(size(r.zips), t.spaceZipsHelp, does(t.erase, 'cleanZips'))])] : []),
            part(t.spaceShots, shots.reduce((n, [, b]) => n + b, 0), shots.map(([name, bytes]) => line(titleOf(name), size(bytes), does(t.removeShot, 'archiveShot', name))))
        );
    };
    await ask('space-box', load);
    refresh();
}
