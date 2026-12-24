'use strict';

// Asking the main process for something, and what is said about it above the page

let acting = null; // the long thing that runs now: { text, percent, stopped }. Only long things wait for each other

/** kind 'info', 'news' or 'error'. News and errors stay until they are closed; a newer info takes the place of the one before. key: to take it away */
function notice(kind, text, details = '', key = '') {
    if (!text) return;
    for (const el of [...$('notices').children]) if ((key && el.dataset.key === key) || (kind === 'info' && el.classList.contains('info') && el.dataset.key !== 'list') || el.dataset.text === text) el.remove();
    const el = make('div', `notice ${kind}`, '', make('div', '', '', make('span', 'text', text)));
    if (kind !== 'info') el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    Object.assign(el.dataset, { text, key });
    if (details) el.firstChild.append(make('details', '', '', make('summary', '', t.details), make('pre', '', details)));
    el.append(button(t.close, () => el.remove(), 'quiet'));
    $('notices').prepend(el);
}
const unsay = (key) => { for (const el of [...$('notices').children]) if (el.dataset.key === key) el.remove(); };
const wrong = (r) => (r && r.ok === false ? r[lang] || r.en || t.failed : '');

/** These change no shot on this PC, so the list of shots, which takes a run of Studio's Python, is not read again after them */
const NO_SHOT = new Set(['setName', 'rename', 'accept', 'release', 'removeTask', 'removeMember', 'showSent', 'leave', 'giveUp', 'addTasks', 'watch', 'recheck', 'export', 'exportAll', 'checkPc', 'helpFile']);
async function lookAgain(name) {
    if (NO_SHOT.has(name)) await refreshRoom();
    else await refresh();
}

/** Run one thing, saying what went wrong in the person's language */
async function run(name, ...args) {
    try {
        const r = await window.studio.do(name, ...args);
        if (wrong(r)) notice('error', wrong(r), r.details);
        return r;
    } catch (e) {
        notice('error', t.failed, e.message);
        return null;
    }
}
const worked = (r) => (r === null || (r && (r.ok === false || r.cancelled)) ? null : r || {});

/** A long thing: said above, with how far it is and a way to stop it. → its answer, or null when it did not work */
async function act(text, name, ...args) {
    if (acting) { notice('info', t.busyNow); return null; }
    const mine = { text, percent: null, stopped: false };
    acting = mine;
    lock();
    setTimeout(busyLine, 250); // what is done at once needs no line
    const r = await run(name, ...args);
    acting = null;
    busyLine();
    if (mine.stopped && r && r.cancelled) notice('info', t.stopped);
    lock();
    lookAgain(name);
    return worked(r);
}

/** A thing that is done at once, also while a long one runs */
async function quick(name, ...args) {
    const r = worked(await run(name, ...args));
    await lookAgain(name);
    return r;
}

function busyLine() {
    $('busy').hidden = !acting;
    if (!acting) return;
    $('busy-text').textContent = acting.stopped ? t.stopping : [acting.text, acting.percent === null ? '' : `${acting.percent}%`].filter(Boolean).join(' ');
    $('progress').hidden = acting.percent === null || acting.stopped;
    $('progress').value = acting.percent ?? 0;
    $('stop').disabled = acting.stopped;
}

const lock = () => { for (const b of document.querySelectorAll('nav button, main button, aside button, #menu button')) b.disabled = b.dataset.off === '1' || Boolean(files.setup) || (Boolean(acting) && b.classList.contains('long')); };

/** For a dialog: what went wrong with one thing, '' when it worked */
async function problemOf(name, ...args) {
    try { return wrong(await window.studio.do(name, ...args)); } catch (_) { return t.failed; }
}
