'use strict';

// Finding a workspace: a question to everyone on the local network ("which workspaces are there?") by UDP. The owner's PC answers with
// its name only.

const dgram = require('dgram');
const os = require('os');
const { problem } = require('../common/errors');
const { clean } = require('../common/names');
const { PORT, PROTOCOL } = require('./protocol');

const PRIVATE = /^(?:192\.168\.|10\.|172\.(?:1[6-9]|2\d|3[01])\.)/;
/** This PC's addresses on the local network, without a VPN's or a virtual machine's (of no use to the others) unless every is asked */
function addresses(every = false) {
    const all = Object.entries(os.networkInterfaces()).flatMap(([name, list]) => list.filter((a) => a.family === 'IPv4' && !a.internal && !a.address.startsWith('169.254.')).map((a) => ({ ...a, virtual: !PRIVATE.test(a.address) || /virtual|vmware|vbox|hyper-v|vethernet|wsl|docker|tailscale|zerotier/i.test(name) })));
    const real = all.filter((a) => !a.virtual);
    return real.length && !every ? real : all;
}

const broadcast = ({ address, netmask }) => {
    const mask = netmask.split('.').map(Number);
    return address.split('.').map((n, i) => (Number(n) & mask[i]) | (~mask[i] & 255)).join('.');
};

/** The workspaces on this network → [{ id, name, owner, host, port }]. every: one that several PCs or addresses answer for, from each */
function find({ wait = 1500, port = PORT, to = null, every = false } = {}) {
    return new Promise((resolve) => {
        const found = new Map();
        const socket = dgram.createSocket('udp4');
        const done = () => { try { socket.close(); } catch (_) { /* closed */ } resolve([...found.values()]); };
        socket.on('error', done);
        socket.on('message', (text, from) => {
            let w = null;
            try { w = JSON.parse(text); } catch (_) { return; }
            if (!w || w.ybstudio !== PROTOCOL || typeof w.id !== 'string' || !Number.isInteger(w.port) || w.port < 1 || w.port > 65535 || found.size > 50) return;
            const key = every ? `${w.id} ${from.address}:${w.port}` : w.id;
            if (found.has(key)) return;
            found.set(key, { id: w.id.slice(0, 40), name: clean(w.name), owner: clean(w.owner), host: from.address, port: w.port });
        });
        socket.bind(0, () => {
            socket.setBroadcast(true);
            const ask = Buffer.from(JSON.stringify({ ybstudio: PROTOCOL, find: true }));
            const send = () => { for (const a of to || new Set(['255.255.255.255', ...addresses(true).map(broadcast)])) socket.send(ask, port - 1, a, () => {}); };
            send();
            setTimeout(send, wait / 3);
            setTimeout(done, wait);
        });
    });
}

/**
 * Answer that question for a workspace. about(): what is said of it. onClosed(): it hears nothing any more, or never did because the
 * port is taken; the others can still join by address. → { socket, ready }
 */
function answerSearches(port, about, onClosed) {
    const socket = dgram.createSocket({ type: 'udp4', reuseAddr: true });
    socket.on('error', () => { try { socket.close(); } catch (_) { /* closed */ } onClosed(); });
    socket.on('message', (text, from) => {
        let q = null;
        try { q = JSON.parse(text); } catch (_) { return; }
        if (!q || q.ybstudio !== PROTOCOL || q.find !== true) return;
        socket.send(JSON.stringify({ ybstudio: PROTOCOL, ...about() }), from.port, from.address, () => {});
    });
    const ready = new Promise((resolve) => { socket.once('error', resolve); socket.bind(port, () => resolve()); });
    return { socket, ready };
}

/** "192.168.1.5" or "192.168.1.5:47811", as the owner reads it out → { host, port } */
function readAddress(text) {
    const m = /^\s*([A-Za-z0-9.-]{1,100})(?::(\d{1,5}))?\s*$/.exec(String(text || ''));
    const port = m && m[2] ? Number(m[2]) : PORT;
    if (!m || port < 1 || port > 65535) throw problem('请输入负责人窗口里显示的地址，例如 192.168.1.5。', 'Type the address shown in the owner\'s window, for example 192.168.1.5.', { code: 'address' });
    return { host: m[1], port };
}

module.exports = { addresses, find, answerSearches, readAddress };
