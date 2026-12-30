'use strict';

// What the menu, the buttons and the keys do

const toggleLanguage = () => run('setLang', lang === 'zh' ? 'en' : 'zh'); // said back as a change, which draws it

let taking = false;
/** Files opened from Windows wait for the dialog or the long thing that is on; none is ever let go, also when the one before did not open */
async function openWanted() {
    if (taking) return;
    taking = true;
    for (;;) {
        const wait = await window.studio.do('filesWait').catch(() => null);
        if (!wait || !wait.any) break;
        if (wait.busy || acting || files.setup || document.querySelector('dialog[open]')) await new Promise((r) => { setTimeout(r, 200); });
        else taken(await act(() => t.opening, 'openWanted'));
    }
    taking = false;
}

const MENU = {
    openFile: async () => taken(await act(() => t.opening, 'openFile')),
    openWanted,
    addFolder: async () => taken(await act(() => t.opening, 'addFolder')),
    exportAll,
    settings,
    create: () => (room.role ? notice('info', () => t.leaveFirst) : create()),
    join: () => (room.role && !room.out ? notice('info', () => t.leaveFirst) : join()),
    leave: () => (room.role ? leave() : notice('info', () => t.noRoom)),
    addTasks: () => (room.role === 'owner' ? addTasks() : notice('info', () => t.onlyOwner)),
    addTaskFolders: () => (room.role === 'owner' ? addTasks('addTaskFolders') : notice('info', () => t.onlyOwner)),
    backUp: () => (room.role === 'owner' ? backUp() : notice('info', () => t.onlyOwner)),
    openBackup: () => (room.role ? notice('info', () => t.leaveFirst) : openBackup()),
    guide: () => run('guide'),
    practice: () => openShot('practice'),
    finished: () => run('folder', 'finished'),
    space,
    folder: moveFolder,
    async checkPc() {
        const r = await act(() => t.pcCheck, 'checkPc');
        if (!r) return;
        const bad = r.bad.some((b) => !b.warn);
        // what has to be put right on this PC takes more time to read and do than a passing message has
        notice(bad ? 'error' : r.bad.length ? 'news' : 'info', () => [bad ? '' : t.fine, ...r.bad.map((b) => `${b[lang]} ${b[`do_${lang}`]}`)].filter(Boolean).join('\n'), r.bad.map((b) => b.details).filter(Boolean).join('\n'));
    },
    async checkUpdate() {
        const r = await act(() => t.updateLooking, 'checkUpdate');
        if (r && r.stage === 'none') notice('info', () => t.updateNone);
        refresh();
    },
    async goBack() {
        const r = await act(() => t.goingBack, 'goBack');
        if (r) notice('news', () => t.wentBack(r.version));
    },
    async helpFile() {
        const r = await act(() => t.helping, 'helpFile');
        if (r) notice('news', () => t.helped(r.file));
    }
};

for (const el of document.querySelectorAll('[data-icon]:not([data-t])')) el.prepend(icon(el.dataset.icon));
for (const el of document.querySelectorAll('.learn button')) el.append(icon('arrow'));
for (const b of document.querySelectorAll('[data-action]')) b.addEventListener('click', MENU[b.dataset.action]);
$('add').addEventListener('click', () => addTasks());
$('settings').addEventListener('click', settings);
$('theme').addEventListener('click', () => run('setSetting', 'theme', light.matches ? 'dark' : 'light'));
$('copy-invite').addEventListener('click', async () => { if (await quick('copyInvitation')) notice('info', () => t.copied); });
$('get-blender').addEventListener('click', async () => { if (await run('getBlender')) notice('news', () => t.gettingBlender, '', 'chosen'); });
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
    if (r && r.ok === false) notice('error', () => r[lang] || t.wrongBlender, r.details, 'chosen');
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
    if (dropped.length && free()) taken(await act(() => t.opening, 'openDropped', dropped.map(window.studio.pathOf)));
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
window.studio.onSaid((e) => notice(e.news ? 'news' : 'error', () => e[lang] || e.en, e.details, e.about ? `task:${e.about.id}:${e.about.status}` : ''));
window.studio.onPercent((n) => { if (acting) { acting.percent = n; busyLine(); } });
window.studio.onEnded((failed) => {
    notOpening();
    drawOpening();
    if (failed) notice('error', () => t.ended, '', 'blender');
    refresh();
});
window.studio.onBlender((now) => {
    const before = files.now || {};
    files.now = now;
    nowOpen();
    redraw();
    if (before.busy !== now.busy || before.shot !== now.shot || before.open !== now.open) refresh(); // where the shots stand may be another now
});
refresh().then(openWanted);
