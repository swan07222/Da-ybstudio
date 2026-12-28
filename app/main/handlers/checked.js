'use strict';

// What the window names is checked before it becomes a file's name or a command's argument

const path = require('path');
const { readJson } = require('../../common/files');
const { SHOT } = require('../../common/names');
const studio = require('../../studio');
const { state } = require('../state');

const must = (shot) => { if (!SHOT.test(String(shot || ''))) throw new Error('no such shot'); return String(shot); };
const id = (value) => { if (!/^[A-Za-z0-9]{1,40}$/.test(String(value || ''))) throw new Error('no such task'); return String(value); };
const key = (value) => { if (!/^[^-\s][^\r\n]{0,200}$/.test(String(value || ''))) throw new Error('no such copy'); return String(value); };

/** What the person calls a shot, never its folder's name when it has a title. folder: in jobs/; also one kept in .previous or .incoming */
const titleOf = (...folder) => (readJson(path.join(state.root, 'jobs', ...folder, 'job.json')) || {}).title || folder.at(-1);
/** Nothing can be opened, added or looked at without Blender: said before the person chooses a file for nothing */
const needBlender = () => { if (!studio.findBlender(state.root)) throw studio.noBlender(); };

module.exports = { must, id, key, titleOf, needBlender };
