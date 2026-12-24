'use strict';

// The list: searched, sorted and drawn

const wanted = () => $('find').value.trim().toLowerCase();
const matches = (...words) => words.filter(Boolean).join(' ').toLowerCase().includes(wanted());
function sorted(list, name, first) {
    const how = $('sort').value;
    if (how === 'name') return [...list].sort((a, b) => name(a).localeCompare(name(b), lang === 'zh' ? 'zh-CN' : 'en', { numeric: true }));
    if (how === 'new' && first) return [...list].reverse();
    return first ? [...list].sort(first) : list;
}
const urgency = (a, b) => Number(Boolean(b.urgent)) - Number(Boolean(a.urgent)) || Number(Boolean(b.forMe)) - Number(Boolean(a.forMe)) || (a.due || '9').localeCompare(b.due || '9');

/** The orders that make sense here; what was chosen stays */
function orders() {
    const list = room.role && !room.out ? [['first', t.sortFirst], ['new', t.sortNew], ['name', t.sortName]] : [['first', t.sortWork], ['name', t.sortName]];
    const now = $('sort').value;
    const text = JSON.stringify(list);
    if ($('sort').dataset.list === text) return;
    $('sort').dataset.list = text;
    $('sort').replaceChildren(...list.map(option));
    if (list.some(([value]) => value === now)) $('sort').value = now;
}

function list() {
    if (files.setup) return [empty(t.settingUp, t.settingUpHelp, make('div', 'spin'))];
    const found = [...(room.role ? tasksPart() : []), ...filesPart()];
    if (wanted() && !found.some((el) => el.querySelector('.row'))) return [...decisions(), ...found, make('p', 'hint', `${t.noMatch($('find').value.trim())} `, button(t.clear, () => { $('find').value = ''; drawList(); $('find').focus(); }))];
    return [...decisions(), ...found];
}
