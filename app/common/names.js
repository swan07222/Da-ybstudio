'use strict';

// Names of shots, people and files

/** A shot's name, which is also its folder's: p1_t001-1 */
const SHOT = /^[a-z0-9]+(?:_[a-z0-9]+)*-\d+$/;

/** What a person typed or another PC sent, on one line and without hidden characters */
const clean = (text, most = 60) => String(text || '').replace(/[\u0000-\u001f\u007f\u200b-\u200f\u2028-\u202e\u2066-\u2069]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, most);

/** A title as Windows takes it for a file's name */
const fileName = (title) => String(title).replace(/[<>:"/\\|?*]/g, '_');

module.exports = { SHOT, clean, fileName };
