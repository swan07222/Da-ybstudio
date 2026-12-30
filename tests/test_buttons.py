"""Each button of Work calls the function of its name, with its argument as that takes it, and no other name calls anything."""

import unittest

from blender_runs import cases

ALONE = """save_pose copy_pose paste_pose feet_here feet_range sit_here hold_pose smooth_range smooth_jitter drop_pose remove_person
make_room drop_thing copy_thing next_thing save_camera add_camera use_lines start_lines preview_swap preview_keep preview_drop
preview_wider quick_check full_result compare_next compare_back compare_go_on compare_stop clip_measure clip_thing thing_down""".split()
WORDS = """page pin unpin mirror_pose compare_fix ready_pose use_camera fix looking go_back preview_frame clip_person nudge_person
turn_person camera_back""".split()
NUMBERS = {'shift': 3, 'goto': 3, 'turn_thing': 3.0}
NONE = 'step', 'window', 'tell', 'preview', 'no_such_button', ''


class Buttons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = cases('buttons_in_blender.py')

    def test_each_calls_its_own_function(self):
        want = {name: [[name]] for name in ALONE}
        want |= {name: [[name, '3']] for name in WORDS}
        want |= {name: [[name, number]] for name, number in NUMBERS.items()}
        self.assertEqual(len(want), 50)
        got = {name: self.case['press ' + name] for name in want}
        self.assertEqual({name: x['called'] for name, x in got.items()}, want)
        self.assertEqual({name for name, x in got.items() if x['done'] != ['FINISHED']}, set())
        for name in NUMBERS:
            self.assertIs(type(got[name]['called'][0][1]), type(NUMBERS[name]), name)

    def test_nothing_else_can_be_called(self):
        for name in NONE:
            self.assertEqual(
                (self.case['press ' + name]['called'], self.case['press ' + name]['done']), ([], ['CANCELLED']), name
            )


if __name__ == '__main__':
    unittest.main()
