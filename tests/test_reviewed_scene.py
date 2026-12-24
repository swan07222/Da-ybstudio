"""Faults in the scene tools found by the review of 2026-12-24 (reviewed_in_blender.py): a change to one limb or one stretch of frames moved
others, a discarded move stayed, the camera spun or lost its zoom, and things were taken for body parts"""

import unittest

from blender_runs import PRACTICE, cases


class Scene(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = cases('reviewed_in_blender.py', PRACTICE)

    def test_every_case_ran(self):
        self.assertEqual({k: v['where'] for k, v in self.case.items() if k.startswith('ERROR')}, {})

    def test_a_pinned_foot_leaves_the_arms(self):
        self.assertLess(self.case['pin_others']['off'], 1e-4)

    def test_a_pin_may_begin_right_after_a_cut(self):
        self.assertEqual((self.case['pin_cut']['cuts'], self.case['pin_cut']['result']), ([20], 'ok'))

    def test_a_person_on_another_rig_goes_back(self):
        c = self.case['back']
        self.assertGreater(c['moved'], 0.4)
        self.assertLess(c['left'], 1e-5)

    def test_the_camera_does_not_spin(self):
        c = self.case['spin']
        self.assertEqual(c['result'], 'ok')
        self.assertLess(c['outside'], 1e-3)
        self.assertLess(c['step'], 0.1)

    def test_the_zoom_comes_back(self):
        self.assertEqual(self.case['zoom']['seen'], [31.0, 54.0, 78.0])

    def test_a_camera_without_keys_is_still(self):
        self.assertEqual((self.case['emptied']['curves'], self.case['emptied']['moving']), (0, False))
        self.assertFalse(self.case['emptied_before']['moving'])

    def test_a_turn_stays_in_its_frames(self):
        c = self.case['turn']
        self.assertEqual(c['cuts'], [30])
        self.assertLess(max(c['early'], c['later']), 1e-3)
        self.assertGreater(c['here'], 0.05)

    def test_a_protected_pose_stays(self):
        self.assertEqual(self.case['protected']['said'], 'protected_motion')
        self.assertLess(self.case['protected']['off'], 1e-5)

    def test_a_turn_saved_late_does_not_spin(self):
        self.assertLess(self.case['late']['off'], 0.05)  # a spin is 2; a new straight key alone moves it 0.02

    def test_a_cup_is_held_and_a_hat_is_worn(self):
        c = self.case['cup']
        self.assertEqual((c['cup'], c['hat'], c['holds']), (False, True, True))

    def test_two_people_under_one_object(self):
        c = self.case['two']
        self.assertEqual((c['names'], c['kinds']), (['人物_A', '人物_B'], ['standard'] * 2))
        self.assertEqual(c['meshes'][0], c['meshes'][1])

    def test_what_hangs_on_a_thing_stays(self):
        c = self.case['children']
        self.assertLess(c['off'], 1e-4)
        self.assertEqual((c['parent'], c['copied']), ('new', 2))

    def test_things_that_lie_or_have_their_origin_elsewhere(self):
        x, y, z = self.case['lying']['at']
        self.assertLess(max(abs(x - 5), abs(y - 5), abs(z)), 1e-4)
        self.assertEqual(self.case['lying']['on'], ['vase'])

    def test_no_walk_for_somebody_who_is_carried(self):
        self.assertEqual(self.case['walk']['said'], 'walk_carried')


if __name__ == '__main__':
    unittest.main()
