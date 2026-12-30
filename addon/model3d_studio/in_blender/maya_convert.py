"""Maya's own Python (mayapy) that turns a Maya scene into FBX and back, for conversion.py: mayapy maya_convert.py to-fbx|from-fbx SOURCE TARGET
Answers with one line: STUDIO {...}. Script nodes of the scene never run."""

import json
import os
import sys


class NotStarted(Exception):
    """Maya itself (its licence, its FBX plug-in) is the trouble, not the file"""


def main(mode, source, target):
    try:
        import maya.standalone

        maya.standalone.initialize(name='python')
        from maya import cmds, mel

        cmds.loadPlugin('fbxmaya', quiet=True)
    except Exception as exc:
        raise NotStarted('%s: %s' % (type(exc).__name__, exc))
    source, target = source.replace('\\', '/'), target.replace('\\', '/')
    if mode == 'to-fbx':
        cmds.file(source, open=True, force=True, ignoreVersion=True, prompt=False, executeScriptNodes=False)
        start, end = cmds.playbackOptions(q=True, min=True), cmds.playbackOptions(q=True, max=True)
        mel.eval('FBXResetExport')
        # controls, constraints and IK do not exist in FBX: their movement is written on the joints and objects themselves
        mel.eval('FBXExportBakeComplexAnimation -v true')
        mel.eval('FBXExportBakeComplexStart -v %d' % start)
        mel.eval('FBXExportBakeComplexEnd -v %d' % end)
        mel.eval('FBXExportCameras -v true')
        mel.eval('FBXExport -f "%s"' % target)
    else:
        cmds.file(new=True, force=True)
        mel.eval('FBXResetImport')
        mel.eval('FBXImport -f "%s"' % source)
        cmds.file(rename=target)
        cmds.file(save=True, force=True, type='mayaAscii' if target.lower().endswith('.ma') else 'mayaBinary')
    if not os.path.isfile(target):
        raise RuntimeError('nothing was written')


if __name__ == '__main__':
    try:
        main(*sys.argv[1:4])
        print('STUDIO ' + json.dumps({'saved': True}))
    except Exception as exc:  # noqa: BLE001 - told to Studio
        print('%s: %s' % (type(exc).__name__, exc))
        print('STUDIO ' + json.dumps({'error': 'maya' if isinstance(exc, NotStarted) else 'failed'}))
    sys.stdout.flush()
    os._exit(0)  # Maya often hangs or crashes while it closes; the file is written
