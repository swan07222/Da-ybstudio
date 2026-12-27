'use strict';

// Dialogs, and the small menu of a row

/** Ask in a dialog → its form's values, or null when it was cancelled. send(values) → what is wrong: then the dialog stays, with what was typed */
function ask(id, prepare = () => {}, send = async () => '') {
    const box = $(id);
    const form = box.querySelector('form');
    const say = (text) => problemIn(form, text);
    let answer = null;
    let sending = false;
    form.reset();
    say('');
    prepare(form);
    form.onsubmit = async (e) => {
        e.preventDefault();
        if (sending) return;
        const values = Object.fromEntries(new FormData(form));
        const held = document.activeElement;
        sending = true;
        say('');
        for (const b of form.querySelectorAll('menu button')) b.disabled = true;
        const bad = await send(values);
        sending = false;
        for (const b of form.querySelectorAll('menu button')) b.disabled = false;
        if (bad) { say(bad); if (held && box.contains(held)) held.focus(); return; }
        answer = values;
        box.close();
    };
    box.oncancel = (e) => { if (sending) e.preventDefault(); };
    form.querySelector('.cancel').onclick = () => box.close();
    box.showModal();
    return new Promise((resolve) => { box.addEventListener('close', () => resolve(answer), { once: true }); });
}

/** The person's name is asked in the dialog itself, when they have none yet */
function askName(form) {
    form.elements.me.closest('label').hidden = Boolean(room.me);
    form.elements.me.required = !room.me;
}

/** The small menu of a row: [[words, what it does, long, what to know about it, it cannot be done now]] */
function more(key, items) {
    if (!items.length) return [];
    const b = button(t.more, () => {
        const menu = $('menu');
        menu.replaceChildren(...items.map(([label, what, long, note = '', off = false]) => {
            const item = button('', () => { menu.hidePopover(); what(); }, 'quiet', { long, off });
            item.append(make('span', '', label, ...(note ? [make('small', '', note)] : [])));
            item.setAttribute('role', 'menuitem');
            if ([t.remove, t.removeShot, t.giveUp, t.release].includes(label)) item.classList.add('danger');
            return item;
        }));
        lock();
        menu.showPopover({ source: b });
        b.setAttribute('aria-expanded', 'true');
        menu.onbeforetoggle = (event) => {
            if (event.newState === 'closed') b.setAttribute('aria-expanded', 'false');
        };
        const at = b.getBoundingClientRect();
        const { width, height } = menu.getBoundingClientRect();
        menu.style.left = `${Math.max(8, at.right - width)}px`;
        menu.style.top = `${at.bottom + height + 8 > innerHeight ? Math.max(8, at.top - height - 4) : at.bottom + 4}px`;
        const go = menu.querySelector('button:not(:disabled)');
        if (go) go.focus();
    }, '', { key: `${key}:more` });
    b.append(icon('down'));
    b.setAttribute('aria-haspopup', 'menu');
    b.setAttribute('aria-controls', 'menu');
    b.setAttribute('aria-expanded', 'false');
    return [b];
}
