'use strict';

// Files on their way over the network: whole, and as they were meant (size and sha256), or not at all

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { pipeline } = require('stream/promises');
const { renameNow, sizeOf } = require('../common/files');
const { FILE, SHA, WRONG } = require('./protocol');

async function sha256(file) {
    const hash = crypto.createHash('sha256');
    for await (const block of fs.createReadStream(file)) hash.update(block);
    return hash.digest('hex');
}

/** For a pipeline: every block goes to onBlock, and more than size bytes is an error. from: what is there already */
const counted = (size, onBlock, from = 0) => async function* count(source) {
    let got = from;
    for await (const block of source) {
        got += block.length;
        if (got > size) throw WRONG.broken();
        onBlock(block);
        yield block;
    }
};

/** A stream to a file */
async function receive(stream, file, size, sha, onBytes = () => {}) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    const part = `${file}.${crypto.randomBytes(4).toString('hex')}.part`;
    const hash = crypto.createHash('sha256');
    try {
        await pipeline(stream, counted(size, (block) => { hash.update(block); onBytes(block.length); }), fs.createWriteStream(part));
        if (sizeOf(part) !== size || hash.digest('hex') !== sha) throw WRONG.broken();
        renameNow(part, file);
    } finally { fs.rmSync(part, { force: true }); }
}

/** One file of a task to a place. What came before the network broke is kept beside it and gone on with. open(from, take): the rest as a stream */
async function fetchFile(open, file, { size, sha256: sha }, onBytes) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    if (sizeOf(file) === size && await sha256(file) === sha) { onBytes(size); return; }
    const part = `${file}.part`;
    if (sizeOf(part) > size) fs.rmSync(part, { force: true });
    const from = Math.max(sizeOf(part), 0);
    onBytes(from);
    if (from < size || from === 0) {
        await open(from, (stream) => pipeline(stream, counted(size, (block) => onBytes(block.length), from), fs.createWriteStream(part, { flags: from ? 'a' : 'w' })));
    }
    if (sizeOf(part) !== size || await sha256(part) !== sha) { fs.rmSync(part, { force: true }); throw WRONG.broken(); }
    renameNow(part, file);
}

/** The files of a task's folder that others get: no work of anyone, nothing else that happens to lie there */
async function listFiles(folder) {
    const out = [];
    const target = path.join(folder, 'target');
    const names = ['start.blend', 'job.json', ...(fs.existsSync(target) ? fs.readdirSync(target).map((n) => `target/${n}`) : [])];
    for (const rel of names) {
        const file = path.join(folder, rel);
        if (FILE.test(rel) && fs.existsSync(file)) out.push({ rel, size: fs.statSync(file).size, sha256: await sha256(file) });
    }
    return out;
}

/** The list of files the owner's PC gave can be fetched: nothing in it leads out of the shot's folder */
const canFetch = (files) => Array.isArray(files) && files.length > 0 && files.every((f) => FILE.test(f.rel) && Number.isSafeInteger(f.size) && SHA.test(f.sha256));

module.exports = { sha256, receive, fetchFile, listFiles, canFetch };
