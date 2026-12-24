'use strict';

// One question of a member's PC to the owner's

const fs = require('fs');
const https = require('https');
const { pipeline } = require('stream/promises');
const { problem, cancelled } = require('../common/errors');
const { HEADER, JOIN, PROTOCOL, TLS, WRONG, digest } = require('./protocol');

/** One question to the owner's PC → its answer. send: a file to stream there. onReply(res): the answer is a file */
function call({ host, port, token, key }, method, where, { json, file, size, onReply, signal, timeout = 15e3, onBytes = () => {} } = {}) {
    return new Promise((resolve, reject) => {
        const data = json === undefined ? null : Buffer.from(JSON.stringify(json));
        const identity = token ? token.split('.')[0] : JOIN;
        const psk = key || Buffer.from(digest(token.split('.')[1]), 'hex'); // the owner's PC keeps this digest of the member's key
        const req = https.request({
            ...TLS, agent: false, pskCallback: () => ({ psk, identity }), checkServerIdentity: () => undefined,
            host, port, method, path: where, timeout, signal,
            headers: { [HEADER]: PROTOCOL, ...(token ? { authorization: `Bearer ${token}` } : {}), 'content-length': file ? size : data ? data.length : 0 }
        });
        let answered = false;
        let reached = false; // there is a PC at that address
        let known = false; // and it has the same key
        req.on('socket', (s) => { s.on('connect', () => { reached = true; }); s.on('secureConnect', () => { known = true; }); });
        const trouble = (e) => {
            if (signal && signal.aborted) return cancelled();
            if (e && e.zh) return e;
            if (!reached || known || (e && e.message === 'timeout')) return WRONG.network();
            return token ? WRONG.strange() : WRONG.code();
        };
        const fail = (e) => { if (!answered) reject(trouble(e)); };
        req.on('timeout', () => req.destroy(new Error('timeout')));
        req.on('error', fail);
        req.on('response', (res) => {
            answered = true;
            res.on('error', (e) => reject(trouble(e)));
            if (onReply && res.statusCode === 200) return onReply(res).then(resolve, (e) => reject(trouble(e)));
            let text = '';
            res.setEncoding('utf8');
            res.on('data', (part) => { if (text.length < 5e6) text += part; });
            res.on('end', () => {
                let value = null;
                try { value = JSON.parse(text); } catch (_) { /* not a Studio */ }
                if (!value) return reject(WRONG.network());
                if (res.statusCode === 200) return resolve(value);
                return reject(problem(String(value.zh), String(value.en), { code: String(value.code) }));
            });
            return undefined;
        });
        if (!file) return req.end(data || undefined);
        const stream = fs.createReadStream(file);
        stream.on('data', (block) => onBytes(block.length));
        return pipeline(stream, req).catch(() => { setTimeout(() => fail(), 1000); }); // the owner's PC may say why first
    });
}

module.exports = { call };
