'use strict';

// Studio's Python (studio.py), run with Blender's own, and what it may know of this PC

const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFile } = require('child_process');
const { cancelled } = require('../common/errors');
const { findBlender, noBlender, pythonOf } = require('./blender');

const KEEP_ENV = ['SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'PATHEXT', 'OS', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'PROCESSOR_IDENTIFIER', 'USERNAME', 'USERPROFILE', 'COMPUTERNAME', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMFILES', 'PROGRAMW6432'];

/** What Maya needs of the person's own surroundings (its licence, its settings); the tool gives it to Maya only */
const MAYA_ENV = /^(?:PROGRAMDATA|ALLUSERSPROFILE|COMMONPROGRAMFILES.*|COMMONPROGRAMW6432|MAYA_.*|ADSK.*|PATH|TEMP|TMP)$/i;
const mayaEnv = (base) => JSON.stringify(Object.fromEntries(Object.entries(base).filter(([k]) => MAYA_ENV.test(k))));

/** Nothing of this PC's own Python or Blender settings */
function toolEnv(root, base = process.env) {
    const env = {};
    for (const [k, v] of Object.entries(base)) if (KEEP_ENV.includes(k.toUpperCase())) env[k] = v;
    const windows = base.SystemRoot || 'C:\\Windows';
    return { ...env, PATH: `${windows}\\System32;${windows}`, TEMP: path.join(root, 'tmp'), TMP: path.join(root, 'tmp'), PYTHONUTF8: '1', PYTHONNOUSERSITE: '1', PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8', YB_MAYA_ENV: mayaEnv(base) };
}

/** studio.py with Blender's Python: its standard output, when it ends. onLine: each whole line as it comes. signal: stops it. low: it and
 * what it starts run only while the PC has nothing better to do */
function studioPy(root, args, { timeout = 60 * 60e3, onLine = null, signal = undefined, low = false } = {}) {
    if (signal && signal.aborted) return Promise.reject(cancelled());
    const python = pythonOf(findBlender(root));
    if (!python) return Promise.reject(noBlender());
    return new Promise((resolve, reject) => {
        const proc = execFile(python, ['-s', path.join(root, 'app', 'studio.py'), ...args], { cwd: root, env: toolEnv(root), timeout, windowsHide: true, maxBuffer: 16 * 1024 * 1024, encoding: 'utf8', signal, killSignal: 'SIGKILL' }, (err, stdout, stderr) => {
            if (err && signal && signal.aborted) reject(cancelled());
            else if (err) reject(Object.assign(new Error(String(stderr || err.message).slice(-2000)), { code: err.killed ? 'timeout' : 'tool' }));
            else resolve(String(stdout));
        });
        if (low && proc.pid) { try { os.setPriority(proc.pid, os.constants.priority.PRIORITY_BELOW_NORMAL); } catch (_) { /* it has ended already */ } }
        if (onLine && proc.stdout) {
            let rest = '';
            proc.stdout.on('data', (text) => {
                const lines = (rest + text).split(/\r?\n/);
                rest = lines.pop();
                lines.forEach(onLine);
            });
        }
    });
}

/** A `studio.py window …` command: its last line, in JSON. onPercent: how far it is, from the lines before it */
async function ask(root, args, { onPercent = null, ...options } = {}) {
    const onLine = onPercent && ((line) => {
        try {
            const { percent } = JSON.parse(line);
            if (Number.isFinite(percent)) onPercent(percent);
        } catch (_) { /* not a line for us */ }
    });
    const out = await studioPy(root, ['window', ...args], { ...options, onLine });
    try { return JSON.parse(out.trim().split(/\r?\n/).pop()); } catch (_) {
        throw Object.assign(new Error(`no answer: ${out.slice(-2000)}`), { code: 'tool' });
    }
}

/** The tool that is in place has that command: it is an older one when the person went back to the version before */
const knows = (root, word) => { try { return fs.readFileSync(path.join(root, 'app', 'studio.py'), 'utf8').includes(`'${word}'`); } catch (_) { return false; } };

module.exports = { toolEnv, ask, knows };
