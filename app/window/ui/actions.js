'use strict';

// Asking the main process for something, and what is said about it above the page

let acting = null; // the long thing that runs now: { say, percent, stopped, alone }. Only long things wait for each other

const notices = () => [...$('notices').children, ...$('toasts').children];

/**
 * say(): the words, asked for again when the language changes. kind 'news' and 'error' stay above the page until they are closed. 'info' is
 * shown at the bottom, moves nothing, and goes by itself once there was time to read it; a newer one takes its place. key: to take it away
 */
function notice(kind, say, details = '', key = '') {
    const text = say();
    if (!text) return;
    for (const el of notices()) if ((key && el.dataset.key === key) || (kind === 'info' && el.classList.contains('info')) || el.dataset.text === text) el.remove();
    const el = make('div', `notice ${kind}`, '', make('div', '', '', make('span', 'text', text)));
    if (kind !== 'info') el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
    Object.assign(el.dataset, { text, key });
    el.say = say;
    if (details) el.firstChild.append(make('details', '', '', make('summary', '', t.details), make('pre', '', details)));
    el.append(button(t.close, () => el.remove(), 'quiet close'));
    if (kind !== 'info') { $('notices').prepend(el); return; }
    let timer;
    const goes = (ms) => { clearTimeout(timer); timer = setTimeout(() => el.remove(), ms); };
    for (const over of ['mouseenter', 'focusin']) el.addEventListener(over, () => clearTimeout(timer));
    for (const off of ['mouseleave', 'focusout']) el.addEventListener(off, () => goes(3000));
    // it is read by someone who looks: while another program is in front, it waits
    const start = () => goes(6000 + 70 * text.length);
    if (document.hasFocus()) start(); else addEventListener('focus', start, { once: true });
    $('toasts').append(el);
}
const unsay = (key) => { for (const el of notices()) if (el.dataset.key === key) el.remove(); };

/** What is said now, in the language that was just chosen */
function sayAgain() {
    for (const el of notices()) {
        el.dataset.text = el.say();
        el.querySelector('.text').textContent = el.dataset.text;
        el.querySelector('.close').textContent = t.close;
        const more = el.querySelector('summary');
        if (more) more.textContent = t.details;
    }
}
const wrong = (r) => (r && r.ok === false ? r[lang] || r.en || t.failed : '');

/** These change no shot on this PC, so the list of shots, which takes a run of Studio's Python, is not read again after them */
const NO_SHOT = new Set(['setName', 'rename', 'accept', 'release', 'removeTask', 'removeMember', 'showSent', 'leave', 'giveUp', 'addTasks', 'addTaskFolders', 'watch', 'recheck', 'export', 'checkPc', 'helpFile', 'backUp', 'copyInvitation']);
async function lookAgain(name) {
    if (NO_SHOT.has(name)) await refreshRoom();
    else await refresh();
}

/** Run one thing, saying what went wrong in the person's language */
async function run(name, ...args) {
    try {
        const r = await window.studio.do(name, ...args);
        if (wrong(r)) notice('error', () => wrong(r), r.details);
        return r;
    } catch (e) {
        notice('error', () => t.failed, e.message);
        return null;
    }
}
const worked = (r) => (r === null || (r && (r.ok === false || r.cancelled)) ? null : r || {});

/** A long thing: said above (say(): the words), with how far it is and a way to stop it. → its answer, or null when it did not work */
async function act(say, name, ...args) {
    if (acting) { notice('info', () => t.busyNow); return null; }
    const mine = { say, percent: null, stopped: false, alone: ['moveFolder', 'goBack'].includes(name) }; // alone: nothing else meanwhile (main/actions.js)
    acting = mine;
    lock();
    setTimeout(busyLine, 250); // what is done at once needs no line
    const r = await run(name, ...args);
    acting = null;
    busyLine();
    if (mine.stopped && r && r.cancelled) notice('info', () => t.stopped);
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
    $('busy-text').textContent = acting.stopped ? t.stopping : [acting.say(), acting.percent === null ? '' : `${acting.percent}%`].filter(Boolean).join(' ');
    $('progress').hidden = acting.percent === null || acting.stopped;
    $('progress').value = acting.percent ?? 0;
    $('stop').disabled = acting.stopped;
}

const lock = () => { for (const b of document.querySelectorAll('nav button, main button, aside button, #menu button')) b.disabled = b.dataset.off === '1' || Boolean(files.setup) || (Boolean(acting) && (acting.alone || b.classList.contains('long'))); };

/** For a dialog: what went wrong with one thing, '' when it worked */
async function problemOf(name, ...args) {
    try { return wrong(await window.studio.do(name, ...args)); } catch (_) { return t.failed; }
}
