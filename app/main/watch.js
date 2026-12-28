'use strict';

// What Blender is doing, told to the window as it changes: which shot is open in it, and how far a check is. Its heartbeat is one small
// file, written every three seconds

const studio = require('../studio');
const { retrySetUp } = require('./setup');
const { state, send } = require('./state');

const EVERY = 1000; // ms
const CLOSED = 5; // times: how often to look whether a Blender that an update waits for is closed

function keepWatching() {
    let before = '';
    let turn = 0;
    setInterval(() => {
        const now = studio.blenderNow(state.root);
        // one opened before this window was is no child of it: nothing else tells that it was closed
        if (state.trouble && state.trouble.code === 'blender-open' && !now.open && ++turn % CLOSED === 0 && !studio.running(state.root)) retrySetUp();
        const text = JSON.stringify(now);
        if (text === before) return;
        before = text;
        send('blender', now);
    }, EVERY).unref();
}

module.exports = { keepWatching };
