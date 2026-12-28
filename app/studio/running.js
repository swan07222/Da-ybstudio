'use strict';

// Starting Blender with the add-on, and knowing whether it is open: one Blender for one Studio folder

const fs = require('fs');
const path = require('path');
const { execFileSync, spawn } = require('child_process');
const { readJson, writeText } = require('../common/files');
const { findBlender, noBlender } = require('./blender');
const { heartbeatFile, heartbeat } = require('./heartbeat');
const { toolEnv } = require('./tool');

const BLENDER_ARGS = ['--app-template', 'Model3D', '--offline-mode', '--disable-autoexec', '--window-maximized'];

const pidFile = (root) => path.join(root, 'app', 'settings', 'blender-pid.json');

let child = null; // the Blender this window started
const mine = () => Boolean(child && child.exitCode === null && !child.killed);

/** That process is there and is a Blender: Windows gives the number of an ended process to another program */
function isBlender(pid) {
    if (!Number.isInteger(pid) || pid <= 0) return false;
    try { process.kill(pid, 0); } catch (e) { if (e.code !== 'EPERM') return false; }
    try {
        const list = path.join(process.env.SystemRoot || 'C:\\Windows', 'System32', 'tasklist.exe');
        return /^"blender\.exe"/im.test(execFileSync(list, ['/FI', `PID eq ${pid}`, '/FO', 'CSV', '/NH'], { encoding: 'utf8', windowsHide: true, timeout: 10e3 }));
    } catch (_) { return true; } // it is there, and what it is cannot be told: a second Blender is the worse mistake
}

/**
 * Blender is open on this Studio: the one this window started, or one from before the window was closed (its number in
 * app/settings/blender-pid.json) or started by the desktop app or the .bat (Studio's heartbeat, tmp/studio-status.json)
 */
function running(root, check = isBlender) {
    if (mine()) return true;
    return [...new Set([pidFile(root), heartbeatFile(root)].map((file) => (readJson(file) || {}).pid))].some((pid) => check(pid));
}

/** What Blender does now, as cheaply as it can be told: for the window's list, not for a decision. shot: the one that is open in it (the
 * practice has no name); look: open only to be looked at; step: status.py; error: why no shot is open, in Blender's words */
function blenderNow(root) {
    const said = heartbeat(root) || {};
    const name = (v) => (typeof v === 'string' && v ? v : null);
    const [busy, shot, look] = [said.busy, said.shot, said.look].map(name);
    const { zh, en } = (!shot && !look && said.error) || {};
    return { open: mine() || Boolean(said.at), shot, look, step: name(said.step), busy, progress: busy && Number.isFinite(said.progress) ? Math.floor(said.progress * 100) : null, error: name(zh) && name(en) ? { zh, en } : null };
}

/**
 * Open Blender with the add-on, on a shot ('' the shot list, 'practice' the practice shot). Already open: the request in
 * app/settings/open.json moves it to the shot. look: only to look at it, nothing of it can be changed. → 'started' or 'asked'.
 * onExit(failed): it ended; failed: not by being closed
 */
function openBlender(root, shot = '', { look = false, start = spawn, onExit = () => {}, check = isBlender } = {}) {
    const blender = findBlender(root);
    if (!blender) throw noBlender();
    const settings = path.join(root, 'app', 'settings');
    if (shot) writeText(path.join(settings, 'open.json'), JSON.stringify({ package: shot, ...(look ? { look: true } : {}) }));
    if (running(root, check)) return 'asked';
    const env = { ...toolEnv(root), BLENDER_SYSTEM_SCRIPTS: path.join(root, 'app', 'scripts'), BLENDER_USER_RESOURCES: path.join(settings, 'blender') };
    // detached: Windows would end Blender together with this window (closed, updated or crashed), and the unsaved work in it
    child = start(blender, BLENDER_ARGS, { cwd: root, env, stdio: 'ignore', windowsHide: false, detached: true });
    child.unref();
    const [pid, beat, number] = [pidFile(root), heartbeatFile(root), child.pid];
    try { if (number) writeText(pid, JSON.stringify({ pid: number })); } catch (_) { /* the heartbeat tells it soon */ }
    const ended = (failed) => {
        child = null;
        try { fs.rmSync(pid, { force: true }); } catch (_) { /* a number that is no Blender counts for nothing */ }
        // one that crashed leaves what it said last: a shot opened again at once would seem to be open already
        try { if (number && (readJson(beat) || {}).pid === number) fs.rmSync(beat, { force: true }); } catch (_) { /* it is old soon */ }
        onExit(failed);
    };
    child.on('exit', (code) => ended(code !== 0));
    child.on('error', () => ended(true));
    return 'started';
}

module.exports = { running, blenderNow, openBlender };
