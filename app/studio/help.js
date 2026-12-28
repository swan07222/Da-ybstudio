'use strict';

// The window's own log, and a help file in plain text for when Studio's Python cannot make the full one

const fs = require('fs');
const os = require('os');
const path = require('path');
const { readJson, sizeOf, writeText } = require('../common/files');
const { findBlender } = require('./blender');

/** Tool files that are missing or have another size than version.json says, at most 50 */
function damaged(root) {
    const app = path.join(root, 'app');
    const version = readJson(path.join(app, 'version.json'));
    if (!version) return ['version.json'];
    const size = (rel) => sizeOf(path.join(app, rel));
    const inside = sizeOf(path.join(app, 'blender')) >= 0; // an update lists Blender's files, which only the portable folder has
    const ours = (list) => Object.fromEntries(Object.entries(list || {}).filter(([rel]) => inside || !rel.startsWith('blender/')));
    return [...Object.entries(ours(version.sizes)).filter(([rel, n]) => size(rel) !== n).map(([rel]) => rel),
        ...Object.keys(ours(version.sha256)).filter((rel) => size(rel) < 0)].slice(0, 50);
}

const LOG_BYTES = 256 * 1024;
const logFile = (root) => path.join(root, 'tmp', 'window.log'); // the help file takes every log in tmp/

/** One line in this window's own log. It never fails, and never grows past two files of LOG_BYTES */
function log(root, what, details = '') {
    try {
        const file = logFile(root);
        if (sizeOf(file) > LOG_BYTES) fs.renameSync(file, file.replace(/\.log$/, '-before.log'));
        fs.appendFileSync(file, `${new Date().toISOString()}  ${what}  ${String(details).replace(/\s*\n\s*/g, ' | ').slice(0, 1500)}\n`, 'utf8');
    } catch (_) { /* a log is never worth a failure */ }
}

function logTail(root, lines = 40) {
    try { return fs.readFileSync(logFile(root), 'utf8').trim().split('\n').slice(-lines).join('\n'); } catch (_) { return 'none'; }
}

/** A help file in plain text, for when Studio's Python cannot make the full one (no Blender, damaged files). No personal names */
function plainHelp(root, problem, now = new Date()) {
    const version = readJson(path.join(root, 'app', 'version.json')) || {};
    const user = os.userInfo().username;
    let text = [
        `Ybtianke Studio help file, made ${now.toISOString()}`,
        `tool ${version.tool || '?'}.${version.bundleRevision || 0}, checker ${version.qc || '?'}, Windows ${os.release()}`,
        `Blender: ${findBlender(root) || 'not found'}`,
        `damaged or missing tool files: ${damaged(root).join(', ') || 'none'}`,
        '', 'Why the full help file could not be made:', problem, '', 'The last lines of the window\'s log:', logTail(root), ''
    ].join('\n');
    for (const [name, word] of [[root, '<tool folder>'], [os.homedir(), '<home>']]) {
        for (const form of [name, name.replaceAll('\\', '/'), name.replaceAll('\\', '\\\\')]) text = text.replaceAll(form, word);
    }
    if (user.length > 2 && !/^(user|admin|administrator)$/i.test(user)) text = text.replaceAll(user, '<user>');
    const two = (n) => String(n).padStart(2, '0');
    const at = `${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}${two(now.getHours())}${two(now.getMinutes())}${two(now.getSeconds())}`; // the time on this PC's clock
    const file = path.join(root, 'help', `studio-help-${at}.txt`);
    writeText(file, text);
    return file;
}

module.exports = { log, plainHelp };
