import ctypes
from functools import partial
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from model3d_studio import taskbar


class TaskbarId(unittest.TestCase):
    """Studio's windows take the desktop app's taskbar ID only when the app gave a sane one"""

    def id_for(self, value):
        with patch.dict('os.environ', {'MODEL3D_APP_ID': value}), patch.object(sys, 'platform', 'win32'):
            return taskbar.app_id()

    def test_takes_the_apps_id(self):
        self.assertEqual(self.id_for('cn.model3d.desktop'), 'cn.model3d.desktop')

    def test_refuses_odd_ids(self):
        for bad in ('', ' ', 'a b', 'x;y', 'x' * 129, 'a\\b'):
            self.assertEqual(self.id_for(bad), '', bad)

    def test_nothing_without_the_app(self):
        with patch.dict('os.environ', {}, clear=True):
            self.assertEqual(taskbar.app_id(), '')
            self.assertFalse(taskbar.claim_process())
            self.assertEqual(taskbar.claim_windows(), 0)

    def test_nothing_off_windows(self):
        with patch.dict('os.environ', {'MODEL3D_APP_ID': 'cn.model3d.desktop'}), patch.object(sys, 'platform', 'linux'):
            self.assertEqual(taskbar.app_id(), '')


class Screen:
    """Windows, as far as blinking asks: windows {handle: (process, visible, owner)}, and which one is in front"""

    def __init__(self, windows, front):
        self.windows, self.front, self.blinked = windows, front, []
        for name in ('GetForegroundWindow', 'GetWindowThreadProcessId'):  # they are given their types
            setattr(self, name, partial(getattr(self, '_' + name)))

    def _GetForegroundWindow(self):
        return self.front

    def _GetWindowThreadProcessId(self, window, pid):
        pid._obj.value = self.windows[window][0]

    def IsWindowVisible(self, window):
        return self.windows[window][1]

    def GetWindow(self, window, which):
        return self.windows[window][2]

    def EnumWindows(self, each, _):
        for window in self.windows:
            each(window, 0)

    def FlashWindowEx(self, how):
        self.blinked.append((how._obj.window, how._obj.flags))


@unittest.skipUnless(sys.platform == 'win32', 'the taskbar of Windows')
class Blinking(unittest.TestCase):
    ME, APP = os.getpid(), 4
    WINDOWS = {7: (APP, 1, None), 8: (ME, 1, 9), 9: (ME, 1, None), 10: (ME, 0, None), 11: (ME, 1, None)}

    def blink(self, front, windows=WINDOWS):
        screen = Screen(windows, front)
        with patch.object(ctypes, 'windll', SimpleNamespace(user32=screen)):
            return taskbar.flash(), screen.blinked

    def test_behind_another_program_the_button_blinks_until_it_is_in_front(self):
        self.assertEqual(self.blink(7), (True, [(9, 14)]))  # its own window, not a popup of it or a hidden one
        self.assertEqual(self.blink(None), (True, [(9, 14)]))

    def test_nothing_when_it_is_in_front_already(self):
        self.assertEqual(self.blink(8), (False, []))
        self.assertEqual(self.blink(11), (False, []))

    def test_never_an_error(self):
        self.assertEqual(self.blink(7, {7: (self.APP, 1, None)}), (False, []))  # no window yet
        self.assertEqual(self.blink(99), (False, []))  # Windows says no
        self.assertFalse(taskbar.flash())  # this test has no window

    def test_nothing_off_windows(self):
        with patch.object(sys, 'platform', 'linux'):
            self.assertEqual(self.blink(7), (False, []))


if __name__ == '__main__':
    unittest.main()
