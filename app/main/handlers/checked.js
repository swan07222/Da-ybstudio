'use strict';

// What the window names is checked before it becomes a file's name or a command's argument

const { SHOT } = require('../../common/names');

const must = (shot) => { if (!SHOT.test(String(shot || ''))) throw new Error('no such shot'); return String(shot); };
const id = (value) => { if (!/^[A-Za-z0-9]{1,40}$/.test(String(value || ''))) throw new Error('no such task'); return String(value); };
const key = (value) => { if (!/^[^-\s][^\r\n]{0,200}$/.test(String(value || ''))) throw new Error('no such copy'); return String(value); };

module.exports = { must, id, key };
