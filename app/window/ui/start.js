'use strict';

// What the menu, the buttons and the keys do

const toggleLanguage = () => run('setLang', lang === 'zh' ? 'en' : 'zh'); // said back as a change, which draws it

let taking = false;
/** Files opened from Windows wait for the dialog or the long thing that is on; none is ever let go */
async function openWanted() {
    if (taking) return;
    taking = true;
    for (;;) {
        while (acting || files.setup || document.querySelector('dialog[open]')) await new Promise((r) => { setTimeout(r, 200); });
        const r = await act(t.opening, 'openWanted');
        if (!r) break;
        taken(r);
    }
    taking = false;
}

const MENU = {
    openFile: async () => taken(await act(t.opening, 'openFile')),
    openWanted,
    addFolder: async () => taken(await act(t.opening, 'addFolder')),
    exportAll,
    create: () => (room.role ? null : create()),
    join: () => (room.role && !room.out ? null : join()),
    leave: () => (room.role ? quick('leave') : null),
    guide: () => run('guide'),
    practice: () => openShot('practice'),
    finished: () => run('folder', 'finished'),
    space,
    folder: moveFolder,
    language: toggleLanguage,
    async checkPc() {
        const r = await act(t.pcCheck, 'checkPc');
        if (!r) return;
        const bad = r.bad.some((b) => !b.warn);
        notice(bad ? 'error' : 'info', [bad ? '' : t.fine, ...r.bad.map((b) => `${b[lang]} ${b[`do_${lang}`]}`)].filter(Boolean).join('\n'), r.bad.map((b) => b.details).filter(Boolean).join('\n'));
    },
    async checkUpdate() {
        const r = await act(t.updateLooking, 'checkUpdate');
        if (r && r.stage === 'none') notice('info', t.updateNone);
        refresh();
    },
    async helpFile() {
        const r = await act(t.helping, 'helpFile');
        if (r) notice('info', t.helped(r.file));
    }
};

for (const el of document.querySelectorAll('[data-icon]:not([data-t])')) el.prepend(icon(el.dataset.icon));
for (const el of document.querySelectorAll('.learn button')) el.append(icon('arrow'));
for (const b of document.querySelectorAll('[data-action]')) b.addEventListener('click', MENU[b.dataset.action]);
$('add').addEventListener('click', addTasks);
$('update-now').addEventListener('click', () => run('restartUpdate'));
$('open').addEventListener('click', MENU.openFile);
$('create').addEventListener('click', create);
$('join').addEventListener('click', join);
$('leave').addEventListener('click', MENU.leave);
$('search').addEventListener('click', search);
$('export-all').addEventListener('click', exportAll);
$('language').addEventListener('click', toggleLanguage);
$('move').addEventListener('click', moveFolder);
$('onedrive-later').addEventListener('click', () => { localStorage.setItem('onedrive', 'later'); draw(); });
$('stop').addEventListener('click', () => { if (acting) { acting.stopped = true; busyLine(); run('cancel'); } });
$('find').addEventListener('input', drawList);
$('sort').addEventListener('change', drawList);
/** A name that was cleared is not taken: the one before is shown again */
for (const [id, name, now] of [['me', 'setName', () => room.me], ['room', 'rename', () => room.name]]) {
    $(id).addEventListener('change', () => { if ($(id).value.trim()) quick(name, $(id).value); else $(id).value = now() || ''; });
}
for (const id of ['me', 'room']) $(id).addEventListener('keydown', (e) => { if (e.key === 'Enter') e.target.blur(); });
$('choose').addEventListener('click', async () => {
    const r = await window.studio.do('chooseBlender').catch(() => ({ ok: false }));
    if (r && r.ok === false) notice('error', r[lang] || t.wrongBlender, r.details, 'chosen');
    else if (r && r.ok) unsay('chosen');
    refresh();
});
$('menu').addEventListener('keydown', (e) => {
    const all = [...$('menu').querySelectorAll('button:not(:disabled)')];
    if (e.key === 'Escape') {
        e.preventDefault();
        const trigger = document.querySelector('button[aria-expanded="true"]');
        $('menu').hidePopover();
        trigger?.focus();
        return;
    }
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (step && all.length) { e.preventDefault(); all[(all.indexOf(document.activeElement) + step + all.length) % all.length].focus(); }
});
addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === 'f' && !$('tools').hidden && !document.querySelector('dialog[open]')) {
        e.preventDefault();
        $('find').focus();
        $('find').select();
    }
});
// Files dropped on the window are opened like those of the Open button. Nothing dropped may ever replace the page
let over = 0;
const dragsFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
const free = () => !acting && !files.setup && Boolean(files.blender) && !document.querySelector('dialog[open]');
const showDrop = (on) => { if (!on) over = 0; $('drop').hidden = !on; };
addEventListener('dragenter', (e) => { if (dragsFiles(e)) { e.preventDefault(); over++; showDrop(free()); } });
addEventListener('dragleave', (e) => { if (dragsFiles(e) && --over <= 0) showDrop(false); });
addEventListener('dragover', (e) => { if (dragsFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = free() ? 'copy' : 'none'; } });
addEventListener('drop', async (e) => {
    e.preventDefault();
    showDrop(false);
    const dropped = [...(e.dataTransfer?.files || [])];
    if (dropped.length && free()) taken(await act(t.opening, 'openDropped', dropped.map(window.studio.pathOf)));
});
addEventListener('pointerdown', () => { pressing = true; });
for (const end of ['pointerup', 'pointercancel', 'blur']) addEventListener(end, () => { setTimeout(() => { if (pressing) { pressing = false; redraw(); } }); });
document.querySelector('main').addEventListener('scroll', () => { if ($('menu').matches(':popover-open')) $('menu').hidePopover(); });

window.studio.onChanged(refresh);
window.studio.onUpdate((view) => { files.update = view; drawUpdate(); });
window.studio.onWorkspace(refreshRoom);
window.studio.onMenu((what) => {
    if (!Object.hasOwn(MENU, what)) return;
    if (what === 'openWanted' || !document.querySelector('dialog[open]')) MENU[what]();
});
window.studio.onSaid((e) => notice(e.news ? 'news' : 'error', e[lang] || e.en, e.details));
window.studio.onPercent((n) => { if (acting) { acting.percent = n; busyLine(); } });
window.studio.onEnded((failed) => {
    unsay('blender');
    if (failed) notice('error', t.ended);
    refresh();
});
refresh().then(openWanted);
