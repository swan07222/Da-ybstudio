'use strict';

// What Blender is doing, told to the window as it changes: which shot is open in it, and how far a check is. Its heartbeat is one small
// file, written every three seconds

const studio = require('../studio');
const { state, send } = require('./state');

const EVERY = 1000; // ms

function keepWatching() {
    let before = '';
    setInterval(() => {
        const now = studio.blenderNow(state.root);
        const text = JSON.stringify(now);
        if (text === before) return;
        before = text;
        send('blender', now);
    }, EVERY).unref();
}

module.exports = { keepWatching };
