'use strict';

// The Studio folder and the tool in it, kept apart from Electron so that it can be tested

module.exports = { ...require('./blender'), ...require('./folder'), ...require('./help'), ...require('./release'), ...require('./running'), ...require('./setup'), ...require('./tool') };
