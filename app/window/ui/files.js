'use strict';

// What can be done with the shots on this PC

let maya = null; // known once an export asks
let opening = null; // { shot, asked, old, timers }: the shot Blender was asked to open, until it says that it has, or why not

const titleOf = (name) => (name === 'practice' ? t.practice : (files.shots.find((s) => s.package === name) || {}).title || name);
/** Blender has that shot open; a practice has no name there */
const isOpen = (name, now = files.now || {}) => (name === 'practice' ? Boolean(now.open && !now.shot && ['prepare', 'work'].includes(now.step)) : now.shot === name || now.look === name);

function notOpening() {
    if (opening) opening.timers.forEach(clearTimeout);
    opening = null;
}

/** Blender was started, or asked, to open a shot. That takes a while, so it is said until Blender has it */
function started(r, shot) {
    if (!r) return;
    notOpening();
    const { error } = files.now || {}; // may still be about what was asked before: it counts when it stays
    opening = { shot, asked: r === 'asked' || r.blender === 'asked', old: error ? error.en : '', timers: [setTimeout(() => { opening.old = ''; nowOpen(); }, 10e3), setTimeout(() => { notOpening(); drawOpening(); }, 120e3)] };
    nowOpen();
}

/** The shot that was waited for is open now, or Blender says why it is not */
function nowOpen() {
    const { error } = files.now || {};
    if (opening && isOpen(opening.shot)) {
        const { shot } = opening;
        notOpening();
        notice('info', () => t.isOpen(titleOf(shot)), '', 'blender');
    } else if (opening && error && error.en !== opening.old) {
        notOpening();
        notice('error', () => error[lang], '', 'blender');
    }
    drawOpening();
}

/** What became of opened files and folders */
function taken(r) {
    if (!r) return;
    if (r.tasks) { addedTasks(r.tasks); return; }
    const parts = () => [[t.newer, r.versions], [t.there, r.there], [t.skipped, r.skipped]].map(([words, names]) => (names && names.length ? words(names.join(', ')) : ''));
    notice('info', () => [r.opened > 1 ? t.openedMany(r.opened) : '', r.added && r.added.length && !r.blender ? t.added(r.added.length) : '', ...parts(), r.turned ? t.turned(1) : ''].filter(Boolean).join('\n'));
    if (r.blender) started(r, r.package);
}

const openShot = async (shot, look = false) => started(await quick('open', shot, look), shot);

/** Which kind of file: Maya's own only when Maya is on this PC. fresh: [how many were not exported before, of how many] → { kind, fresh } */
async function askKind(title, zip, [some, all] = [0, 0]) {
    if (maya === null) { const r = await run('maya'); if (typeof r === 'boolean') maya = r; } // not told: asked again next time
    const kinds = [...(zip ? [['zip', t.zip]] : []), ['.blend', t.blend], ['.fbx', t.fbx], ...(maya ? [['.ma', t.ma], ['.mb', t.mb]] : [])];
    const r = await ask('kind-box', () => {
        $('kind-title').textContent = title;
        $('kinds').replaceChildren(...kinds.map(([value, label], i) => choice('kind', value, label, i === 0)));
        $('maya-help').hidden = Boolean(maya);
        $('fresh-part').hidden = !some || some === all;
        $('fresh-part').querySelector('input').checked = Boolean(some);
        $('fresh-text').textContent = t.fresh(some, all);
    });
    return r && { kind: r.kind, fresh: Boolean(r.fresh) && some !== all };
}

/** The final check passed on the shot as it is */
const passed = (shot) => shot.status === 'ready' && Boolean(shot.video);
/** Nothing is left to do before an export: the check passed, or there is no original video to check it against */
const finished = (shot) => passed(shot) || (!shot.video && !['new', 'broken'].includes(shot.status));

async function exportOne(shot) {
    const how = await askKind(t.exportTitle(shot.title), Boolean(shot.zip));
    const r = how && await act(() => t.exporting, 'export', shot.package, shot.title, ...(how.kind === 'zip' ? ['.zip', true, shot.zip] : [how.kind, passed(shot)]));
    if (r) notice('info', () => t.exported(r.file));
}

/** What "Export all finished" would export, and what of it was not exported before: the accepted tasks of one's own workspace, else the
 * finished shots of this PC */
function toExport() {
    const all = room.role === 'owner' ? room.tasks.filter((x) => x.status === 'accepted') : files.shots.filter((s) => 'exported' in s);
    return { all: all.length, some: all.filter((x) => !x.exported).length };
}

async function exportAll() {
    const { some, all } = toExport();
    if (!all) { notice('info', () => t.nothingFinished); return; }
    const how = await askKind(t.exportAllTitle, true, [some, all]);
    const r = how && await act(() => t.exporting, 'exportAll', how.kind, how.fresh);
    if (!r) return;
    if (r.done.length || !r.failed.length) notice('info', () => (r.done.length ? t.exportedAll(r.done.length) : t.nothingFinished));
    if (r.failed.length) notice('error', () => r.failed.map((f) => t.exportFailed(f.title, f[lang])).join('\n'));
}

async function useVersion(v) { if (await act(() => t.changing, 'useVersion', v.key)) notice('info', () => (v.own === false ? t.versionAdded : t.changedTo)(v.package)); }
async function replaceVideo(shot) {
    const r = await act(() => t.changingVideo, 'replaceVideo', shot.package);
    if (r) notice('info', () => [t.videoChanged, r.turned ? t.turned(1) : ''].filter(Boolean).join('\n'));
}
async function removeShot(shot) { if (await act(() => t.removing, 'archiveShot', shot.package)) notice('info', () => t.removedShot(shot.title)); }
const moveFolder = () => act(() => t.moving, 'moveFolder');

/** What there is to say of a shot: where it stands, what to do first, that Blender checks it now */
function aboutShot(s) {
    const { now = {} } = files;
    const broken = s.status === 'broken';
    const stands = [t.status[s.status], s.fix ? t.fromReview : '', s.video || broken ? '' : t.notChecked, s.status === 'problems' && Number.isFinite(s.score) ? t.points(s.score) : '', s.exported ? t.wasExported : ''];
    return [stands.filter(Boolean).join(' · '), now.shot === s.package && now.busy === 'check' ? t.checkingIn(now.progress || 0) : s.first ? t.firstOf(s.first[lang === 'zh' ? 0 : 1], s.more) : '', s[lang]];
}

/** In no workspace: the shot worked on last, whose button is the one to press now */
const nextShot = () => (room.role ? null : files.shots.find((s) => s.status !== 'broken' && !s.exported) || null);

/** The shots on this PC; in a workspace those that are no task of this person */
function filesPart() {
    const mine = new Set(room.out ? [] : room.tasks.filter((x) => x.mine).map((x) => x.package));
    const own = files.shots.filter((s) => !mine.has(s.package));
    if (!own.length) return [];
    const shown = sorted(own.filter((s) => matches(s.title, s.package, t.status[s.status])), (s) => s.title);
    if (!shown.length) return [];
    const next = nextShot();
    const shotRow = (s) => {
        const bad = s.status === 'broken';
        const done = finished(s);
        const key = (what) => ({ key: `${s.package}:${what}` });
        const tone = bad ? 'bad' : s.status === 'problems' ? 'warn' : passed(s) ? 'good' : '';
        const toOpen = s === next && !passed(s);
        const buttons = bad ? [] : [button(t.fix, () => openShot(s.package), toOpen ? 'main' : '', key('open')), ...(done ? [button(t.export, () => exportOne(s), s === next && !toOpen && !s.exported ? 'main' : '', { ...key('export'), long: true })] : [])];
        const menu = [...(bad || done ? [] : [[t.export, () => exportOne(s), true, s.status === 'new' ? t.exportNothing : t.exportEarly, s.status === 'new']]), ...(bad || !s.video ? [] : [[t.changeVideo, () => replaceVideo(s), true]]), [t.removeShot, () => removeShot(s), true]];
        return row(s.title, aboutShot(s), tone, [...buttons, ...more(s.package, menu)], [], [], { key: s.package, open: bad ? null : () => openShot(s.package) });
    };
    const { all } = toExport();
    const bulk = button(t.exportAll(all), exportAll, 'quiet', { key: 'export-all', long: true, off: !all });
    bulk.prepend(icon('export'));
    return [group(room.role ? t.myFiles : t.shots, shown.map(shotRow), ...(room.role === 'owner' ? [] : [bulk]))];
}

/** Shots that need a decision; while something is searched for, those that match */
function decisions() {
    return [...files.versions.filter((v) => matches(v.package)).map((v) => row(v.package, [[v.own === false ? t.versionAlone : t.version, v.fix ? t.fromReview : ''].filter(Boolean).join(' · '), v.notes, v[lang], v.linked ? t.linked : ''], 'warn', v.linked || v[lang] ? [] : [button(v.own === false ? t.addVersion : t.useVersion, () => useVersion(v), 'main', { key: `${v.key}:use`, long: true })])),
        ...files.errors.filter((e) => matches(e.zip)).map((e) => row(e.zip, [e[lang]], 'bad', [button(t.remove, () => quick('removeZip', e.zip), '', { key: `${e.zip}:remove` })]))];
}
