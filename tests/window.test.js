'use strict';

/* The words and the page of the Studio window: both languages complete, nothing named that is not there */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');

const read = (name) => fs.readFileSync(path.join(__dirname, '..', 'app', 'window', name), 'utf8');
const words = new Function(`${read('words.js')}\nreturn WORDS;`)();
const page = read('index.html');
const code = [...page.matchAll(/src="(ui\/\w+\.js)"/g)].map((m) => read(m[1])).join('\n');

test('both languages have the same words, of the same kind', () => {
    assert.deepEqual(Object.keys(words.zh).sort(), Object.keys(words.en).sort());
    for (const [key, value] of Object.entries(words.en)) {
        assert.equal(typeof words.zh[key], typeof value, key);
        if (typeof value === 'object') assert.deepEqual(Object.keys(words.zh[key]).sort(), Object.keys(value).sort(), key);
    }
});

test('every word the page and the code name is there, and none is left over', () => {
    const used = new Set([...page.matchAll(/data-t="(\w+)"/g), ...code.matchAll(/\bt\.(\w+)/g)].map((m) => m[1]));
    assert.deepEqual([...used].filter((key) => !(key in words.en)), []);
    assert.deepEqual(Object.keys(words.en).filter((key) => !used.has(key)), []);
});

test('the product has one name', () => {
    for (const text of [read('words.js'), page, code]) assert.doesNotMatch(text, /YBstudio/i);
});

test('every part the code looks up is in the page', () => {
    for (const [, id] of code.matchAll(/\$\('([\w-]+)'\)/g)) assert.match(page, new RegExp(`id="${id}"`), id);
});

test('Enter confirms a dialog: Cancel never submits', () => {
    const forms = [...page.matchAll(/<form>([\s\S]*?)<\/form>/g)];
    assert.ok(forms.length > 0);
    for (const [, form] of forms) {
        const submits = [...form.matchAll(/<button(?![^>]*type="button")[^>]*>/g)].map((m) => m[0]);
        assert.ok(submits.every((b) => b.includes('class="main"')), form);
        assert.match(form, /<button type="button" class="cancel"/);
    }
});
