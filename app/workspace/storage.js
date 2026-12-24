'use strict';

// Files of the workspace that must never be half written: state.json, workspace.json, pc.json

const fs = require('fs');
const path = require('path');
const { readJson, renameNow } = require('../common/files');

const isObject = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
/** A file written by writeJson, or the version before when that one is damaged. good(value): it has the shape its reader needs */
const readKept = (file, good = isObject) => [file, `${file}.bak`].map(readJson).find((v) => good(v)) || null;

/** Whole or not at all, and the version before kept as .bak */
function writeJson(file, value) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const part = `${file}.part`;
    const fd = fs.openSync(part, 'w');
    try { fs.writeSync(fd, JSON.stringify(value, null, 1)); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
    try { fs.copyFileSync(file, `${file}.bak`); } catch (_) { /* the first one */ }
    renameNow(part, file);
}

module.exports = { isObject, readKept, writeJson };
