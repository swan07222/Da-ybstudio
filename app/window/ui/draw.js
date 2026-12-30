'use strict';

// Drawing the page, and hearing what there is to draw

function set(input, value) { if (document.activeElement !== input) input.value = value || ''; }

/** At the top and on the left: who and where this is */
function drawPlace() {
    const { role } = room;
    const out = Boolean(room.out);
    const inside = Boolean(role) && !out;
    const owner = role === 'owner';
    set($('me'), room.me);
    set($('room'), room.name);
    $('me-part').hidden = !inside;
    $('room-part').hidden = !inside;
    $('room').disabled = !owner;
    $('link').textContent = !inside ? '' : owner ? t.onlineOwner : room.online ? t.onlineMember : (room.error && room.error[lang]) || t.offline;
    $('link').className = !inside ? '' : owner || room.online ? 'good' : 'bad';
    $('workspace-actions').hidden = out;
    $('no-room').hidden = Boolean(role);
    $('create').replaceChildren(icon('plus'), room.mineBefore ? t.reopen(room.mineBefore) : t.create);
    $('leave').hidden = !inside;
    $('leave').replaceChildren(icon('leave'), owner ? t.closeIt : t.leaveIt);
    const waits = whatWaits();
    $('waiting').replaceChildren(...waits.map(([key, title, why, name]) => {
        const b = button('', () => goTo(key), '', { key: `waits:${key}` });
        b.append(icon(name), make('span', '', '', make('span', '', title), make('small', '', why)));
        b.title = `${title} · ${why}`;
        return make('li', '', '', b);
    }));
    $('waiting-part').hidden = !waits.length;
}

/** What waits for this person: [[the row to go to, its title, why, its symbol]]. Work to look at first, then what was sent back */
function whatWaits() {
    const { role, out } = room;
    const inside = role && !out ? room.tasks : [];
    const mine = inside.filter((x) => x.mine && ['claimed', 'returned'].includes(x.status) && !(room.waiting || []).includes(x.id));
    const shotOf = (x) => files.shots.find((s) => s.package === x.package) || {};
    const toSend = (x) => { const s = shotOf(x); return x.video && s.status === 'ready' && !s.asReturned; };
    const others = files.shots.filter((s) => s.status !== 'broken' && !inside.some((x) => x.mine && x.package === s.package));
    return [
        ...(role === 'owner' ? inside.filter((x) => x.status === 'submitted') : []).map((x) => [x.id, x.title, t.toLookAt, 'team']),
        ...mine.filter((x) => x.status === 'returned' && !toSend(x)).map((x) => [x.id, x.title, t.fromReview, 'warning']),
        ...mine.filter(toSend).map((x) => [x.id, x.title, t.toSubmit, 'check']),
        ...others.filter((s) => s.fix && s.status !== 'ready').map((s) => [s.package, s.title, t.fromReview, 'warning']),
        ...others.filter((s) => s.exported === false).map((s) => [s.package, s.title, t.toExport, 'export'])
    ];
}

/** To the row of something, also when a search hides it */
function goTo(key) {
    const find = () => [...document.querySelectorAll('[data-row]')].find((el) => el.dataset.row === key);
    if (!find()) { $('find').value = ''; drawList(); }
    const at = find();
    if (!at) return;
    at.scrollIntoView({ block: 'center' });
    at.classList.add('shown');
    setTimeout(() => at.classList.remove('shown'), 1600);
    const b = at.querySelector('.buttons button:not(:disabled)');
    if (b) b.focus({ preventScroll: true });
}

/** On the right: the workspace's code and its members */
function drawSide() {
    const owner = room.role === 'owner';
    $('side').hidden = !room.role || Boolean(room.out);
    $('invite').hidden = !owner;
    $('export-all').hidden = !owner;
    if (owner) {
        const { all } = toExport();
        $('export-all').dataset.off = all ? '' : '1';
        $('export-all').textContent = t.exportAll(all);
        $('export-all').title = all ? '' : t.nothingFinished;
        $('code').textContent = room.code;
        $('address').textContent = (room.address || []).slice(0, 2).join('\n');
        $('invite-help').textContent = [t.inviteHelp, room.searchable ? '' : t.noSearch, room.members.length ? '' : t.firewall].filter(Boolean).join(' ');
    }
    $('members').replaceChildren(...room.members.map(memberRow));
    $('no-members').hidden = room.members.length > 0;
}

/** In the middle, above the list: what to do first, and the buttons that need Blender */
function drawMain() {
    const { role } = room;
    const out = Boolean(room.out);
    const setup = Boolean(files.setup);
    const off = files.blender ? '' : '1';
    const emptyLibrary = !role && !setup && !files.shots.length && !files.errors.length && !files.versions.length;
    const home = emptyLibrary && Boolean(files.blender);
    $('blender').classList.toggle('stage', emptyLibrary);
    $('blender').classList.toggle('card', !emptyLibrary);
    $('blender').hidden = Boolean(files.blender) || setup;
    const { open, shot, look } = files.now || {};
    $('blender-open').hidden = !open;
    $('blender-open').textContent = shot || look ? t.blenderHas(titleOf(shot || look)) : t.blenderOpen;
    $('blender-stays').hidden = !open;
    $('welcome').hidden = !home;
    $('support').hidden = home;
    $('title-line').hidden = setup;
    $('title').textContent = role && !out ? t.tasks : t.myFiles;
    $('add').hidden = role !== 'owner' || out;
    $('open').hidden = emptyLibrary;
    $('open').classList.toggle('main', $('add').hidden && !nextShot()); // else a row has the button to press now
    for (const b of [$('add'), $('open'), ...document.querySelectorAll('[data-action="practice"], [data-action="addFolder"]')]) b.dataset.off = off;
    $('onedrive').hidden = !files.oneDrive || setup || localStorage.getItem('onedrive') === 'later';
    orders();
    const searchable = files.shots.length || (!out && room.tasks.length);
    if (!searchable) $('find').value = '';
    $('tools').hidden = setup || !searchable;
}

/** Blender starts, or opens the shot it was asked for */
function drawOpening() {
    $('opening').hidden = !opening;
    if (opening) $('opening-text').textContent = [t.openingIt(titleOf(opening.shot)), opening.asked ? t.asked : ''].filter(Boolean).join(' ');
}

/** A new version of Studio: on its way, or ready to be put in */
function drawUpdate() {
    const { stage, version, percent, auto, looked } = files.update || {};
    $('update-about').textContent = [t.updateEvery, looked ? t.updateLooked(when(looked)) : ''].filter(Boolean).join(' '); // in Settings
    $('update').hidden = !stage || stage === 'none';
    $('update-text').textContent = { downloading: t.updateComing(version, percent), ready: t.updateReady(version, auto !== false), stuck: t.updateStuck(version), blender: t.updateBlender(version) }[stage] || '';
    $('update-now').hidden = !['ready', 'stuck'].includes(stage);
}

/** Draw again what parts() draws, without losing the place in the list or the button that has the focus */
function keepingPlace(parts) {
    const held = document.activeElement && document.activeElement.dataset.key;
    const main = document.querySelector('main');
    const at = main.scrollTop;
    parts();
    lock();
    main.scrollTop = at;
    if (held && document.activeElement === document.body) {
        const b = [...document.querySelectorAll('[data-key]')].find((el) => el.dataset.key === held);
        if (b) b.focus({ preventScroll: true });
    }
}

const putList = () => $('list').replaceChildren(...list());
/** Only the list: something was searched for, or it has another order */
const drawList = () => keepingPlace(putList);
const draw = () => keepingPlace(() => { drawPlace(); drawOpening(); drawUpdate(); drawSide(); drawMain(); putList(); });

let drawn = '';
let pressing = false;
/** Drawn only when something changed, and not under a pressed button: the press must not fall on one that was just replaced */
function redraw() {
    if (pressing) return;
    const now = JSON.stringify([files, room, lang]);
    if (now === drawn) return;
    drawn = now;
    draw();
}

let spoken = ''; // the language the fixed words of the page are in
function speak(code) {
    lang = code;
    spoken = code;
    t = WORDS[lang];
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const el of document.querySelectorAll('[data-t]')) {
        el.textContent = t[el.dataset.t];
        if (el.dataset.icon) el.prepend(icon(el.dataset.icon));
    }
    for (const id of ['progress', 'opening-bar']) $(id).setAttribute('aria-label', t.progress);
    drawTheme();
    $('settings').title = `${t.settings} (Ctrl+,)`;
    $('found').setAttribute('aria-label', t.found);
    $('find').placeholder = t.find;
    $('find').setAttribute('aria-label', t.find);
    $('find').title = `${t.find} (Ctrl+F)`;
    busyLine();
    sayAgain();
}

let reading = false; // the shots are being read
let again = false; // and must be read once more after that

/** What was said about a task (“was returned”) goes when that task went on (it was submitted again) */
function oldNews(before, now) {
    for (const el of notices()) {
        const [what, id, status] = el.dataset.key.split(':');
        const stands = (r) => r.tasks.some((x) => x.id === id && x.status === status);
        if (what === 'task' && stands(before) && !stands(now)) el.remove();
    }
}

async function refreshRoom() {
    const r = await window.studio.do('workspace').catch(() => null);
    if (!r || !Array.isArray(r.tasks)) return;
    const mine = (x) => JSON.stringify(x.tasks.filter((y) => y.mine).map((y) => [y.id, y.status]));
    const news = mine(r) !== mine(room);
    if (room.role !== r.role || room.out !== r.out) $('find').value = '';
    oldNews(room, r);
    room = r;
    redraw();
    if (news) refresh(); // a task came or went: its shot on this PC did too
}

async function refresh() {
    if (reading) { again = true; return; }
    reading = true;
    again = false;
    const s = await run('state');
    reading = false;
    if (s && s.shots) {
        if (s.lang !== spoken) speak(s.lang); // also the first time: the workspace may have been drawn before
        if (s.trouble) {
            const waits = s.trouble.code === 'blender-open'; // nothing is wrong: an update waits until Blender closes
            notice(waits ? 'news' : 'error', () => (waits ? t.goesOn : s.trouble[lang]), waits ? '' : s.trouble.details, 'list');
            // not read: the list stays as it was
            files = s.shots.length || !files.shots.length ? s : { ...files, setup: s.setup, blender: s.blender, now: s.now };
        } else {
            unsay('list');
            files = s;
        }
        await refreshRoom();
        redraw();
    }
    if (again) refresh();
}
