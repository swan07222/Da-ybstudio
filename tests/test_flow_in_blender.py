"""A shot from opening to closing (flow_in_blender.py), with the real Blender and no window."""

import tempfile
import unittest

from blender_runs import BUNDLE, cases


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix='flow-', ignore_cleanup_errors=True) as folder:
            cls.case = cases('flow_in_blender.py', BUNDLE.root, folder)

    def test_a_cold_open_from_the_app_lands_on_the_problems(self):
        self.assertTrue(self.case['timer']['kept'])  # opening a file drops every timer that is not persistent
        c = self.case['cold_open']
        self.assertEqual((c['step'], c['quick'], c['checks'], c['trouble']), (3, True, 1, None))

    def test_a_guessed_name_is_asked_about_until_work_begins(self):
        c = self.case['guessed']
        self.assertEqual((c['goes_on'], c['step'], c['checks']), (False, 2, 0))
        self.assertEqual(self.case['confirmed']['guessed'], [])

    def test_recent_runs_one_quick_check_and_keeps_the_problem(self):
        c = self.case['recent']
        self.assertEqual((c['checks'], c['step'], c['card']), (1, 3, c['was']))
        self.assertEqual(self.case['same_card']['card'], self.case['same_card']['was'])

    def test_a_shot_that_is_open_is_shown(self):
        self.assertEqual((self.case['already_open']['step'], self.case['already_open']['checks']), (3, 0))
        self.assertEqual(self.case['not_there']['said'], self.case['not_there']['want'])

    def test_close_leaves_nothing_open(self):
        c = self.case['closed']
        self.assertEqual((c['job'], c['step'], c['people'], c['objects']), (None, 1, 0, 0))

    def test_a_protected_pose_is_refused_and_said(self):
        self.assertEqual(self.case['protected']['paste'], ['protected_motion', {}])
        self.assertEqual(self.case['protected']['drop'], ['protected_motion', {}])

    def test_the_original_camera_leaves_nothing_of_its_file(self):
        c = self.case['camera_back']
        self.assertEqual(c['said'][0], 'camera_back_done')
        self.assertEqual(c['before'], c['after'])
        self.assertEqual(c['outside'], [])  # a library left behind stops the final check

    def test_a_camera_move_stays_on_its_frame(self):
        self.assertEqual(self.case['camera_frame']['moved'], {'1': 0.0, '10': 0.3, '20': 0.0})

    def test_the_work_is_written_after_save_as(self):
        c = self.case['save_as']
        self.assertTrue(c['ok'] and c['written'])
        self.assertEqual(c['file'], 'pcase01_t001-1.blend')
        self.assertIsNone(self.case['retry']['trouble'])

    def test_people_left_as_they_were_stay_so(self):
        self.assertTrue(all(p.get('retained') for p in self.case['reopen']['people']))

    def test_back_from_the_original(self):
        c = self.case['original']
        self.assertTrue(c['looking'])
        self.assertEqual((c['before'], c['frame']), (c['after'], 7))

    def test_the_lens_shift_goes_to_zero(self):
        self.assertEqual(set(self.case['shift']['values']), {0.0})

    def test_a_comparison_can_be_left(self):
        c = self.case['compare_stop']
        self.assertEqual((c['during'], c['after']), ([True, 50], [False, 10, 9]))
        self.assertLess(c['left'], self.case['left']['count'])  # the confirmed one stays confirmed

    def test_the_walks_end(self):
        c = self.case['walks']
        self.assertEqual((c['room'][0], c['trouble']), ('room_made', None))
        self.assertTrue(c['thing'])
        self.assertIsNotNone(c['clip'])

    def test_what_hangs_on_the_pointer_is_not_saved(self):
        self.assertFalse(self.case['leave']['hanging'])
        self.assertGreater(self.case['leave']['objects'], 5)


if __name__ == '__main__':
    unittest.main()
