'use strict';

// Which Blender this Studio uses, and the Python inside it

const fs = require('fs');
const path = require('path');
const { isFile, readJson, writeText } = require('../common/files');

const chosenFile = (root) => path.join(root, 'app', 'settings', 'blender.txt');

/** The Blender series the tool is made for: '5.3' */
const seriesOf = (root) => String((readJson(path.join(root, 'app', 'version.json')) || {}).blender || '').split('.').slice(0, 2).join('.');

/** That blender.exe is there and, when the tool names a series, is of it */
const fits = (exe, series) => isFile(exe) && (!series || fs.existsSync(path.join(path.dirname(exe), series)));

/**
 * The Blender to use: the one inside the tool (an older portable folder), the one chosen in app/settings/blender.txt, else the
 * usual place. It must be of the series the tool is made for. '' when there is none. Same order as bundle.py find_blender
 */
function findBlender(root, env = process.env) {
    const own = path.join(root, 'app', 'blender', 'blender.exe');
    if (isFile(own)) return own;
    const series = seriesOf(root);
    const found = [];
    try {
        const chosen = fs.readFileSync(chosenFile(root), 'utf8').replace(/^\uFEFF/, '').trim();
        if (chosen) found.push(chosen);
    } catch (_) { /* none chosen */ }
    if (series) found.push(path.join(env.ProgramW6432 || env.ProgramFiles || 'C:\\Program Files', 'Blender Foundation', `Blender ${series}`, 'blender.exe'));
    return found.find((exe) => fits(exe, series)) || '';
}

/** Where the makers of Blender have the installer of the version the tool is made for */
function blenderPage(root) {
    const version = String((readJson(path.join(root, 'app', 'version.json')) || {}).blender || '');
    const [, series] = /^(\d{1,2}\.\d{1,2})\.\d{1,3}$/.exec(version) || [];
    return series ? `https://download.blender.org/release/Blender${series}/blender-${version}-windows-x64.msi` : 'https://www.blender.org/download/';
}

const noBlender = () => Object.assign(new Error('Blender is not installed'), { code: 'no-blender' });

/** Remember the Blender the person picked → true when it is one this Studio can use */
function chooseBlender(root, exe) {
    if (path.basename(exe).toLowerCase() !== 'blender.exe' || !fits(exe, seriesOf(root))) return false;
    writeText(chosenFile(root), exe);
    return true;
}

/** The python.exe inside that Blender, '' when there is none */
function pythonOf(blender) {
    if (!blender) return '';
    const dir = path.dirname(blender);
    for (const d of fs.readdirSync(dir).sort()) {
        const p = path.join(dir, d, 'python', 'bin', 'python.exe');
        if (/^\d/.test(d) && isFile(p)) return p;
    }
    return '';
}

module.exports = { findBlender, blenderPage, noBlender, chooseBlender, pythonOf };
