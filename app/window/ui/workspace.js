'use strict';

// The workspace: joining one, its tasks and its members

const opened = new Set(); // tasks whose history is unfolded, kept when the list is drawn again

async function create() {
    await ask('create-box', (form) => { askName(form); form.elements.name.value = room.mineBefore || ''; }, (r) => problemOf('create', r.name, r.me));
    refreshRoom();
}

async function search() {
    const chosen = ($('found').querySelector(':checked') || {}).value;
    $('found').replaceChildren(make('p', 'dim', t.searching));
    $('search').disabled = true;
    const found = await window.studio.do('find').catch(() => []);
    $('search').disabled = false;
    const values = Array.isArray(found) ? found.map((w) => JSON.stringify({ host: w.host, port: w.port })) : [];
    const at = Math.max(values.indexOf(chosen), 0);
    $('found').replaceChildren(...(values.length ? found.map((w, i) => choice('where', values[i], `${w.name}  ·  ${w.owner}`, i === at)) : [make('p', 'dim', t.noneFound)]));
}

async function join() {
    await ask('join-box', (form) => { askName(form); search(); }, async (r) => {
        const where = r.address.trim() ? { address: r.address } : r.where ? JSON.parse(r.where) : null;
        return where ? problemOf('join', { ...where, code: r.code, me: r.me }) : t.noneFound;
    });
    refreshRoom();
}

async function submit(task) {
    const r = await act(t.submitting, 'submit', task.id);
    if (r) notice('info', r.waiting ? t.waitingNow : t.submittedNow);
}

async function giveBack(task) {
    await ask('notes-box', () => { $('notes-title').textContent = t.giveBackTitle(task.title); }, (r) => problemOf('giveBack', task.id, r.notes));
    refreshRoom();
}

async function editTask(task) {
    await ask('task-box', ({ elements }) => {
        elements.for.replaceChildren(...[['', t.anyone], ['owner', room.me], ...room.members.map((m) => [m.id, m.name])].map(option));
        elements.title.value = task.title;
        elements.for.value = task.forId || '';
        elements.due.value = task.due || '';
        elements.urgent.checked = Boolean(task.urgent);
    }, (r) => problemOf('setTask', task.id, { title: r.title, for: r.for, due: r.due, urgent: Boolean(r.urgent) }));
    refreshRoom();
}

async function addTasks() {
    const r = await act(t.adding, 'addTasks');
    if (!r) return;
    if (r.added) notice('info', t.addedTasks(r.added));
    if (r.failed.length) notice('error', r.failed.map((f) => t.addFailed(f.title, f[lang])).join('\n'));
}

const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };

/** What happened to a task, folded */
function historyOf(task) {
    if (!(task.history || []).length) return [];
    const line = (h) => make('li', '', '', make('span', '', [when(h.at), t.did[h.what] || h.what, h.by, Number.isFinite(h.score) ? t.points(h.score) : ''].filter(Boolean).join(' · ')), ...(h.notes ? [make('div', 'words', h.notes)] : []));
    const head = make('summary', '', `${t.history} (${task.history.length})`);
    head.dataset.key = `${task.id}:history`;
    const box = make('details', 'history', '', head, make('ol', '', '', ...task.history.map(line)));
    box.open = opened.has(task.id);
    box.addEventListener('toggle', () => { if (box.open) opened.add(task.id); else opened.delete(task.id); });
    return [box];
}

/** What the owner said about a task that is not finished yet: urgent, until when, for whom */
function marksOf(task) {
    if (task.status === 'accepted') return [];
    const late = task.due && task.due < today() && task.status !== 'submitted';
    const marks = [];
    if (task.urgent) marks.push(make('span', 'mark main', t.first));
    if (task.due) marks.push(make('span', `mark${late ? ' bad' : ''}`, late ? t.late(task.due) : t.due(task.due)));
    if (task.for && task.status === 'available') marks.push(make('span', 'mark', task.forMe ? t.keptForMe : t.keptFor(task.for)));
    return marks;
}

/** What is known of submitted work: [lines, tone]. Another PC only says that it passed; the owner's PC looks at the package, and can
 * check it again */
function sentAs(task, owner) {
    const { checked, score, look } = task.sent;
    if (!checked) return [[t.notChecked], 'warn'];
    const passed = (n) => (Number.isFinite(n) ? t.score(n) : t.checked);
    if (!owner || task.mine) return [[passed(score)], task.status === 'accepted' ? 'good' : ''];
    if (look && 'passed' in look) return look.passed ? [[`${t.passedHere} · ${passed(look.score)}`, look[lang]], 'good'] : [[look[lang] || t.failedHere], 'bad'];
    const said = t.reported(task.by, passed(score));
    if (!look) return [[said], ''];
    return look.whole ? [[said, look[lang] || t.whole], look[lang] ? 'warn' : ''] : [[look[lang], said], 'bad'];
}

async function recheck(task) {
    const r = await act(t.rechecking, 'recheck', task.id);
    if (r) notice(r.passed ? 'info' : 'error', r.passed ? t.recheckGood(task.title) : t.recheckBad(task.title));
}

/** One task as a row: what it is, and what this person can do with it now */
function taskRow(task) {
    const shot = files.shots.find((s) => s.package === task.package);
    const owner = room.role === 'owner';
    const taskGoing = ['claimed', 'returned'].includes(task.status);
    const waiting = (room.waiting || []).includes(task.id);
    const trouble = (room.troubles || {})[task.id];
    const ready = shot && (task.video ? shot.status === 'ready' : shot.status !== 'broken' && shot.status !== 'new');
    const lines = [];
    const buttons = [];
    const menu = [];
    const key = (what) => ({ key: `${task.id}:${what}` });
    const get = (label) => button(label, async () => started(await act(t.claiming, 'claim', task.id)), shot || task.status === 'available' ? '' : 'main', { ...key('claim'), long: true, off: !room.online });
    let tone = '';
    if (task.status === 'available') {
        lines.push([size(task.size), task.video ? '' : t.notChecked].filter(Boolean).join(' · '));
        if (task.lost) { lines.push(owner ? t.lostHere : t.lostThere); tone = 'warn'; }
        if (!task.for || task.forMe) buttons.push(get(t.claim)); // also when its files were lost: they may be back
    } else if (!task.mine) lines.push(t.by(task.by));
    if (task.mine && taskGoing) {
        const giveUp = [t.giveUp, () => quick('giveUp', task.id)];
        if (waiting) {
            lines.push(room.sending && room.sending.id === task.id ? t.sending(room.sending.percent) : trouble ? t.sendTrouble(trouble[lang] || trouble.en) : t.waiting);
            if (trouble) tone = 'warn';
        } else if (!shot) lines.push((room.getting || []).includes(task.id) ? t.gettingIt : '');
        else lines.push(task.video ? [t.status[shot.status], shot.status === 'ready' ? '' : t.needCheck].filter(Boolean).join(' · ') : t.notChecked);
        if (shot) {
            buttons.push(button(t.fix, () => openShot(task.package), task.status === 'returned' && !ready ? 'main' : '', key('open')));
            if (!waiting || trouble) buttons.push(button(waiting ? t.sendAgain : t.submit, () => submit(task), ready && !waiting ? 'main' : '', { ...key('submit'), long: true, off: !ready }));
            menu.push([t.export, () => exportOne(shot), true], giveUp);
        } else buttons.push(get(t.getAgain), button(giveUp[0], giveUp[1], '', key('giveUp')));
    }
    if (task.sent && ['submitted', 'accepted'].includes(task.status)) {
        const [said, how] = sentAs(task, owner);
        lines.push(...said);
        tone = how;
    }
    if (task.notes) { lines.push(t.notes(task.notes)); tone = 'warn'; }
    if (owner) {
        if (['submitted', 'accepted'].includes(task.status) && task.sent) {
            const { checked } = task.sent;
            buttons.push(button(checked ? t.watch : t.show, () => (checked ? act(t.preparing, 'watch', task.id) : quick('showSent', task.id)), '', { ...key('watch'), long: checked }));
            buttons.push(button(t.giveBack, () => giveBack(task), '', key('return')));
        }
        if (task.status === 'submitted') buttons.push(button(t.accept, () => quick('accept', task.id), tone === 'bad' ? '' : 'main', key('accept')));
        if (['submitted', 'accepted'].includes(task.status) && task.sent?.checked) menu.push([t.recheck, () => recheck(task), true]);
        menu.push([t.edit, () => editTask(task)]);
        if (taskGoing && !task.mine) menu.push([t.release, () => quick('release', task.id)]);
        if (['available', 'accepted'].includes(task.status)) menu.push([t.remove, () => quick('removeTask', task.id)]);
    }
    return row(task.title, lines, tone, [...buttons, ...more(task.id, menu)], marksOf(task), historyOf(task));
}

function tasksPart() {
    if (room.out) return [empty(t.outTitle(room.name), t.outHelp, make('div', 'both', '', button(t.joinAgain, join, 'main', { key: 'out:join' }), button(t.leaveIt, () => quick('leave'), '', { key: 'out:leave' })))];
    const owner = room.role === 'owner';
    if (!owner && !room.known) return [empty(t.offlineFirst, t.offlineFirstHelp)];
    if (!room.tasks.length) return [empty(t.noTasks, owner ? t.noTasksOwner : t.noTasksMember)];
    const shown = sorted(room.tasks.filter((x) => matches(x.title, x.package, x.by, x.for)), (x) => x.title, urgency);
    const of = (test) => shown.filter(test).map(taskRow);
    const submitted = [t.submitted, of((x) => x.status === 'submitted')];
    const groups = [ // first what waits for this person: work to look at for the owner, their own for everyone else
        ...(owner ? [submitted] : []),
        [t.returned, of((x) => x.status === 'returned')],
        [t.mine, of((x) => x.mine && x.status === 'claimed')],
        [t.available, of((x) => x.status === 'available')],
        ...(owner ? [] : [submitted]),
        [t.others, of((x) => !x.mine && x.status === 'claimed')],
        [t.accepted, of((x) => x.status === 'accepted')]
    ];
    return [...(owner || room.online ? [] : [make('p', 'hint', t.offlineHelp)]), ...groups.filter(([, rows]) => rows.length).map(([title, rows]) => group(title, rows))];
}

function memberRow(m, i) {
    const d = m.doing;
    const what = !m.here ? t.away : d && d.task ? t.doing(d.task) + (d.busy === 'check' ? t.checking(d.progress === null ? '' : ` ${Math.round(d.progress * 100)}%`) : '') : d && d.blender ? t.inBlender : t.idle;
    const li = make('li', m.here ? '' : 'away', '', make('div', 'about', '', make('div', 'name', '', make('span', 'dot'), m.name), make('div', 'what', what)));
    if (room.role === 'owner') {
        const remove = button(t.removeMember, () => quick('removeMember', m.id), 'quiet', { key: `member:${m.id || i}` });
        remove.setAttribute('aria-label', `${t.removeMember} ${m.name}`);
        li.append(remove);
    }
    return li;
}
