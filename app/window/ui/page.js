'use strict';

// What the page knows, and how its parts are made. The scripts of ui/ share one scope and are loaded in the order of index.html:
// modules are not allowed from file://

/* global WORDS, icon */

const $ = (id) => document.getElementById(id);
let t = WORDS.en;
let lang = 'en';
let files = { shots: [], versions: [], errors: [], blender: 'unknown' }; // the shots on this PC
let room = { role: null, tasks: [], members: [], me: '' }; // the workspace

function make(tag, className, text, ...inside) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    el.append(...inside);
    return el;
}

/** key: what the button is, so that it keeps the focus when it is drawn again. long: waits while another long thing runs */
function button(label, press, className = '', { key = '', long = false, off = false } = {}) {
    const b = make('button', [className, long ? 'long' : ''].filter(Boolean).join(' '), label);
    b.type = 'button';
    if (key) b.dataset.key = key;
    if (off) b.dataset.off = '1';
    b.addEventListener('click', press);
    return b;
}

const choice = (name, value, label, checked) => {
    const input = make('input');
    Object.assign(input, { type: 'radio', name, value, checked });
    return make('label', 'pick', '', input, make('span', '', label));
};
const option = ([value, label]) => { const o = make('option', '', label); o.value = value; return o; };

const size = (n) => (n < 1e9 ? t.mb1(n < 1e7 ? (n / 1e6).toFixed(1) : Math.round(n / 1e6)) : t.gb((n / 1e9).toFixed(1)));
const when = (at) => {
    const d = new Date(typeof at === 'number' && at < 1e12 ? at * 1000 : at);
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleString(lang === 'zh' ? 'zh-CN' : 'en-GB', { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
};

/** What is wrong with a dialog's form, above its buttons; '' nothing */
function problemIn(form, text) {
    const problem = form.querySelector('.problem');
    if (problem) { problem.textContent = text; problem.hidden = !text; }
}

/** A row of a list: a shot, a task. key: what it is, to be found again; open: what a double click on it does */
function row(title, lines, tone, buttons, marks = [], below = [], { key = '', open = null } = {}) {
    const symbol = tone === 'good' ? 'check' : tone ? 'warning' : 'cube';
    const badge = make('span', `badge ${tone}`, '', icon(symbol));
    const about = make('div', 'about', '', make('div', 'name', title, ' ', ...marks),
        make('div', `what ${tone}`, lines.filter(Boolean).join('\n')), ...below);
    const item = make('div', 'row', '', badge, about, make('div', 'buttons', '', ...buttons));
    item.setAttribute('role', 'group');
    item.setAttribute('aria-label', title);
    if (key) item.dataset.row = key;
    if (open) {
        item.addEventListener('dblclick', (e) => {
            if (e.target.closest('button, summary, .history, .todo')) return;
            getSelection().removeAllRanges(); // the double click chose a word
            open();
        });
    }
    return item;
}

function group(title, rows, ...head) {
    return make('section', 'group', '', make('div', 'line', '', make('h2', '', title, make('span', 'n', String(rows.length))), ...head), ...rows);
}

function empty(title, text, ...inside) { return make('div', 'empty', '', make('h2', '', title), make('p', 'dim', text), ...inside); }
