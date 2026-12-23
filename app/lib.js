'use strict';

// What the Ybtianke Studio window does, kept apart from Electron so it can be tested: set up the Studio folder
// (Documents\Ybtianke Studio) from the installer's copy of the tool, find Blender, run Studio's Python and start Blender with
// the add-on. The folder's layout is the add-on's (bundle.py) and is shared with the Ybtianke desktop app: files only.

const fs = require('fs');
const path = require('path');
const { execFile, spawn } = require('child_process');

const FOLDERS = ['jobs', 'finished', 'tmp', 'help', 'models', 'app', path.join('app', 'settings')];
/** Kept through a new version: what the person chose, and the version before */
const KEPT = new Set(['settings', 'previous']);
const BLENDER_ARGS = ['--app-template', 'Model3D', '--offline-mode', '--disable-autoexec', '--window-maximized'];
const KEEP_ENV = ['SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'PATHEXT', 'OS', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'PROCESSOR_IDENTIFIER', 'USERNAME', 'USERPROFILE', 'COMPUTERNAME', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMFILES', 'PROGRAMW6432'];

const isFile = (p) => { try { return fs.statSync(p).isFile(); } catch (_) { return false; } };
const readJson = (p) => { try { return JSON.parse(fs.readFileSync(p, 'utf8').replace(/^\uFEFF/, '')); } catch (_) { return null; } };
const numbers = (v) => String((v && v.tool) || '0').split('.').map(Number);
const newer = (a, b) => {
    const [x, y] = [numbers(a), numbers(b)];
    for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
    return (Number(a.bundleRevision) || 0) > (Number(b.bundleRevision) || 0);
};
const series = (version) => String(version || '').split('.').slice(0, 2).join('.');

/**
 * Put the installer's copy of the tool (source) into root/app when it is newer than what is there, or nothing is. A Studio
 * that updated itself past the installer's is kept. version.json goes last: a copy that was cut off is made again next time.
 */
function setup(root, source) {
    for (const d of FOLDERS) fs.mkdirSync(path.join(root, d), { recursive: true });
    const app = path.join(root, 'app');
    const want = source ? readJson(path.join(source, 'version.json')) : null;
    const have = readJson(path.join(app, 'version.json'));
    if (!want || (have && !newer(want, have))) return false;
    const names = fs.readdirSync(source).filter((n) => !KEPT.has(n) && !n.startsWith('.update-') && n !== 'version.json');
    const previous = path.join(app, 'previous');
    if (have) fs.rmSync(previous, { recursive: true, force: true });
    fs.rmSync(path.join(app, 'version.json.part'), { force: true });
    for (const name of [...names, 'version.json']) {
        const to = path.join(app, name);
        const part = path.join(app, `.update-new-${name}`);
        fs.rmSync(part, { recursive: true, force: true });
        fs.cpSync(path.join(source, name), part, { recursive: true, preserveTimestamps: true });
        if (fs.existsSync(to)) {
            if (have) { fs.mkdirSync(previous, { recursive: true }); fs.renameSync(to, path.join(previous, name)); }
            else fs.rmSync(to, { recursive: true, force: true });
        }
        fs.renameSync(part, to);
    }
    return true;
}

/**
 * The Blender to use: the one inside the tool (an older portable folder), the one chosen in app/settings/blender.txt, else the
 * usual place. It must be of the series the tool is made for. '' when there is none. Same order as bundle.py find_blender
 */
function findBlender(root, env = process.env) {
    const app = path.join(root, 'app');
    const own = path.join(app, 'blender', 'blender.exe');
    if (isFile(own)) return own;
    const want = series((readJson(path.join(app, 'version.json')) || {}).blender);
    const found = [];
    try {
        const chosen = fs.readFileSync(path.join(app, 'settings', 'blender.txt'), 'utf8').replace(/^\uFEFF/, '').trim();
        if (chosen) found.push(chosen);
    } catch (_) { /* none chosen */ }
    if (want) found.push(path.join(env.ProgramW6432 || env.ProgramFiles || 'C:\\Program Files', 'Blender Foundation', `Blender ${want}`, 'blender.exe'));
    return found.find((exe) => isFile(exe) && (!want || fs.existsSync(path.join(path.dirname(exe), want)))) || '';
}

/** Remember the Blender the person picked → true when it is one this Studio can use */
function chooseBlender(root, exe) {
    const want = series((readJson(path.join(root, 'app', 'version.json')) || {}).blender);
    if (path.basename(exe).toLowerCase() !== 'blender.exe' || !isFile(exe) || (want && !fs.existsSync(path.join(path.dirname(exe), want)))) return false;
    fs.mkdirSync(path.join(root, 'app', 'settings'), { recursive: true });
    fs.writeFileSync(path.join(root, 'app', 'settings', 'blender.txt'), exe, 'utf8');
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

/** Nothing of this PC's own Python or Blender settings */
function toolEnv(root, base = process.env) {
    const env = {};
    for (const [k, v] of Object.entries(base)) if (KEEP_ENV.includes(k.toUpperCase())) env[k] = v;
    const windows = base.SystemRoot || 'C:\\Windows';
    return { ...env, PATH: `${windows}\\System32;${windows}`, TEMP: path.join(root, 'tmp'), TMP: path.join(root, 'tmp'), PYTHONUTF8: '1', PYTHONNOUSERSITE: '1', PYTHONDONTWRITEBYTECODE: '1', PYTHONIOENCODING: 'utf-8' };
}

/** studio.py with Blender's Python: its standard output, when it ends */
function studioPy(root, args, { timeout = 60 * 60e3, run = execFile } = {}) {
    const python = pythonOf(findBlender(root));
    if (!python) return Promise.reject(Object.assign(new Error('Blender is not installed'), { code: 'no-blender' }));
    return new Promise((resolve, reject) => {
        run(python, ['-s', path.join(root, 'app', 'studio.py'), ...args], { cwd: root, env: toolEnv(root), timeout, windowsHide: true, maxBuffer: 16 * 1024 * 1024, encoding: 'utf8' }, (err, stdout, stderr) => {
            if (err && err.code !== 1) reject(new Error(String(stderr || err.message).slice(-2000)));
            else resolve(String(stdout));
        });
    });
}

/** A `studio.py window …` command: its one line of JSON */
async function ask(root, args, options) {
    const out = await studioPy(root, ['window', ...args], options);
    return JSON.parse(out.trim().split(/\r?\n/).pop());
}

/** The Blender this window started is still running */
let child = null;
const running = () => Boolean(child && child.exitCode === null && !child.killed);

/**
 * Open Blender with the add-on, on a shot ('' the shot list, 'practice' the practice shot). Already open: the request in
 * app/settings/open.json moves it to the shot. → 'started' or 'asked'
 */
function openBlender(root, shot = '', { start = spawn, onExit = () => {} } = {}) {
    const blender = findBlender(root);
    if (!blender) throw Object.assign(new Error('Blender is not installed'), { code: 'no-blender' });
    const settings = path.join(root, 'app', 'settings');
    fs.mkdirSync(settings, { recursive: true });
    if (shot) fs.writeFileSync(path.join(settings, 'open.json'), JSON.stringify({ package: shot }), 'utf8');
    if (running()) return 'asked';
    const env = { ...toolEnv(root), BLENDER_SYSTEM_SCRIPTS: path.join(root, 'app', 'scripts'), BLENDER_USER_RESOURCES: path.join(settings, 'blender') };
    child = start(blender, BLENDER_ARGS, { cwd: root, env, stdio: 'ignore', windowsHide: false });
    child.on('exit', () => { child = null; onExit(); });
    child.on('error', () => { child = null; onExit(); });
    return 'started';
}

module.exports = { setup, findBlender, chooseBlender, pythonOf, toolEnv, studioPy, ask, openBlender, running, newer };
