'use strict';

// What Studio in Blender says about itself every few seconds (the add-on's status.py): { pid, at, shot, busy, progress, unsaved, … }

const path = require('path');
const { readJson } = require('../common/files');

const FRESH = 15e3; // ms: an older one counts for nothing

const heartbeatFile = (root) => path.join(root, 'tmp', 'studio-status.json');

/** null when Blender is not open on this Studio, or does not answer */
function heartbeat(root) {
    const said = readJson(heartbeatFile(root));
    return said && Math.abs(Date.now() - Date.parse(said.at)) <= FRESH ? said : null;
}

module.exports = { heartbeatFile, heartbeat };
