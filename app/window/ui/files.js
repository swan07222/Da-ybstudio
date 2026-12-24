'use strict';

// What can be done with the shots on this PC

let maya = null; // known once an export asks

const started = (r) => { if (r) notice('info', r.blender === 'asked' || r === 'asked' ? t.asked : t.starting, '', 'blender'); };

function taken(r) {
    if (!r) return;
    const parts = [[t.newer, r.versions], [t.there, r.there], [t.skipped, r.skipped]];
    const said = [r.opened > 1 ? t.openedMany(r.opened) : '', r.added && r.added.length && !r.blender ? t.added(r.added.length) : '', ...parts.map(([words, names]) => (names && names.length ? words(names.join(', ')) : ''))].filter(Boolean).join('\n');
    if (said) notice('info', said);
    else if (r.blender) started(r);
}

const openShot = async (shot) => started(await quick('open', shot));

/** Which kind of file: Maya's own only when Maya is on this PC */
async function askKind(title, zip) {
    if (maya === null) { const r = await run('maya'); if (typeof r === 'boolean') maya = r; } // not told: asked again next time
    const kinds = [...(zip ? [['zip', t.zip]] : []), ['.blend', t.blend], ['.fbx', t.fbx], ...(maya ? [['.ma', t.ma], ['.mb', t.mb]] : [])];
    const r = await ask('kind-box', () => {
        $('kind-title').textContent = title;
        $('kinds').replaceChildren(...kinds.map(([value, label], i) => choice('kind', value, label, i === 0)));
        $('maya-help').hidden = Boolean(maya);
    });
    return r && r.kind;
}

async function exportOne(shot) {
    const kind = await askKind(t.exportTitle(shot.title), false);
    const r = kind && await act(t.exporting, 'export', shot.package, shot.title, kind);
    if (r) notice('info', t.exported(r.file));
}

async function exportAll() {
    const kind = await askKind(t.exportAllTitle, true);
    const r = kind && await act(t.exporting, 'exportAll', kind);
    if (!r) return;
    if (r.done.length || !r.failed.length) notice('info', r.done.length ? t.exportedAll(r.done.length) : t.nothingFinished);
    if (r.failed.length) notice('error', r.failed.map((f) => t.exportFailed(f.title, f[lang])).join('\n'));
}

async function useVersion(v) { if (await act(t.changing, 'useVersion', v.key)) notice('info', t.changedTo(v.package)); }
async function replaceVideo(shot) { if (await act(t.changingVideo, 'replaceVideo', shot.package)) notice('info', t.videoChanged); }
async function removeShot(shot) { if (await act(t.removing, 'archiveShot', shot.package)) notice('info', t.removedShot(shot.title)); }
const moveFolder = () => act(t.moving, 'moveFolder');

/** The shots on this PC; in a workspace those that are no task of this person */
function filesPart() {
    const mine = new Set(room.out ? [] : room.tasks.filter((x) => x.mine).map((x) => x.package));
    const own = files.shots.filter((s) => !mine.has(s.package));
    if (!own.length) return [];
    const shown = sorted(own.filter((s) => matches(s.title, s.package, t.status[s.status])), (s) => s.title);
    if (!shown.length) return [];
    const shotRow = (s) => {
        const bad = s.status === 'broken';
        const key = (what) => ({ key: `${s.package}:${what}` });
        const tone = bad ? 'bad' : s.status === 'problems' ? 'warn' : s.status === 'ready' && s.video ? 'good' : '';
        const buttons = bad ? [] : [button(t.export, () => exportOne(s), '', { ...key('export'), long: true }), button(t.fix, () => openShot(s.package), room.role ? '' : 'main', key('open'))];
        const menu = [...(bad || !s.video ? [] : [[t.changeVideo, () => replaceVideo(s), true]]), [t.removeShot, () => removeShot(s), true]];
        return row(s.title, [[t.status[s.status], s.fix ? t.fromReview : '', s.video || bad ? '' : t.notChecked].filter(Boolean).join(' · '), s[lang]], tone, [...buttons, ...more(s.package, menu)]);
    };
    const bulk = button(t.exportAll, exportAll, 'quiet', { key: 'export-all', long: true });
    bulk.prepend(icon('export'));
    return [group(room.role ? t.myFiles : t.shots, shown.map(shotRow), ...(room.role === 'owner' ? [] : [bulk]))];
}

/** Shots that need a decision, whatever else is shown */
function decisions() {
    return [...files.versions.map((v) => row(v.package, [[t.version, v.fix ? t.fromReview : ''].filter(Boolean).join(' · '), v.notes, v[lang], v.linked ? t.linked : ''], 'warn', v.linked || v[lang] ? [] : [button(t.useVersion, () => useVersion(v), 'main', { key: `${v.key}:use`, long: true })])),
        ...files.errors.map((e) => row(e.zip, [e[lang]], 'bad', [button(t.remove, () => quick('removeZip', e.zip), '', { key: `${e.zip}:remove` })]))];
}
