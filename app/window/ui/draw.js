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
    $('room-part').hidden = !inside;
    $('room').disabled = !owner;
    $('link').textContent = !inside ? '' : owner ? t.onlineOwner : room.online ? t.onlineMember : (room.error && room.error[lang]) || t.offline;
    $('link').className = !inside ? '' : owner || room.online ? 'good' : 'bad';
    $('workspace-actions').hidden = out;
    $('no-room').hidden = Boolean(role);
    $('create').replaceChildren(icon('plus'), room.mineBefore ? t.reopen(room.mineBefore) : t.create);
    $('leave').hidden = !inside;
    $('leave').replaceChildren(icon('leave'), owner ? t.closeIt : t.leaveIt);
    const recent = files.shots.filter((s) => s.status !== 'broken').slice(0, 8);
    $('recent').replaceChildren(...recent.map((s) => {
        const b = button('', () => openShot(s.package), '', { key: `recent:${s.package}` });
        b.append(icon('cube'), make('span', '', s.title));
        b.title = `${s.title} · ${t.status[s.status]}`;
        return make('li', '', '', b);
    }));
    $('no-recent').hidden = recent.length > 0;
}

/** On the right: the workspace's code and its members */
function drawSide() {
    const owner = room.role === 'owner';
    $('side').hidden = !room.role || Boolean(room.out);
    $('invite').hidden = !owner;
    $('export-all').hidden = !owner;
    $('export-all').dataset.off = room.tasks.some((x) => x.status === 'accepted') ? '' : '1';
    if (owner) {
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
    $('blender-open').hidden = !files.blenderOpen;
    $('welcome').hidden = !home;
    $('support').hidden = home;
    $('title-line').hidden = setup;
    $('title').textContent = role && !out ? t.tasks : t.myFiles;
    $('add').hidden = role !== 'owner' || out;
    $('open').hidden = emptyLibrary;
    $('open').classList.toggle('main', $('add').hidden);
    for (const b of [$('add'), $('open'), ...document.querySelectorAll('[data-action="practice"], [data-action="addFolder"]')]) b.dataset.off = off;
    $('onedrive').hidden = !files.oneDrive || setup || localStorage.getItem('onedrive') === 'later';
    orders();
    const searchable = files.shots.length || (!out && room.tasks.length);
    if (!searchable) $('find').value = '';
    $('tools').hidden = setup || !searchable;
}

/** A new version of Studio: on its way, or ready to be put in */
function drawUpdate() {
    const { stage, version, percent } = files.update || {};
    $('update').hidden = !stage || stage === 'none';
    $('update-text').textContent = { downloading: t.updateComing(version, percent), ready: t.updateReady(version), stuck: t.updateStuck(version), blender: t.updateBlender(version) }[stage] || '';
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
const draw = () => keepingPlace(() => { drawPlace(); drawUpdate(); drawSide(); drawMain(); putList(); });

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

function speak(code) {
    lang = code;
    t = WORDS[lang];
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    for (const el of document.querySelectorAll('[data-t]')) {
        el.textContent = t[el.dataset.t];
        if (el.dataset.icon) el.prepend(icon(el.dataset.icon));
    }
    $('progress').setAttribute('aria-label', t.progress);
    $('found').setAttribute('aria-label', t.found);
    $('find').placeholder = t.find;
    $('find').setAttribute('aria-label', t.find);
    $('find').title = `${t.find} (Ctrl+F)`;
    busyLine();
}

let reading = false; // the shots are being read
let again = false; // and must be read once more after that

async function refreshRoom() {
    const r = await window.studio.do('workspace').catch(() => null);
    if (!r || !Array.isArray(r.tasks)) return;
    const mine = (x) => JSON.stringify(x.tasks.filter((y) => y.mine).map((y) => [y.id, y.status]));
    const news = mine(r) !== mine(room);
    if (room.role !== r.role || room.out !== r.out) $('find').value = '';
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
        if (s.lang !== lang || !drawn) speak(s.lang);
        if (s.trouble) {
            const waits = s.trouble.code === 'blender-open'; // nothing is wrong: an update waits until Blender closes
            notice(waits ? 'info' : 'error', waits ? t.goesOn : s.trouble[lang], waits ? '' : s.trouble.details, 'list');
            // not read: the list stays as it was
            files = s.shots.length || !files.shots.length ? s : { ...files, setup: s.setup, blender: s.blender };
        } else {
            unsay('list');
            files = s;
        }
        await refreshRoom();
        redraw();
    }
    if (again) refresh();
}
