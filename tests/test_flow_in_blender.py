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

    def test_a_sideways_video_is_told_on_prepare(self):
        c = self.case['sideways']
        self.assertEqual((c['said'], c['trouble']), ([['video_sideways'], ['video_upright']], None))
        self.assertEqual(c['wide'], [True, False], 'the shot of the ZIP as the packer measures it, the file upright')
        self.assertLess(*c['of_the_video'])

    def test_a_rig_that_turns_by_angles_is_made_ready_when_it_is_opened(self):
        c = self.case['by_angles']
        self.assertEqual((c['opened'], c['back']), (['QUATERNION', 22.9], ['QUATERNION', 22.9]))
        self.assertTrue(c['unsaved'])

    def test_the_everyday_mirror_is_the_whole_person(self):
        c = self.case['mirror']
        self.assertTrue({'foot_ik.L', 'foot_ik.R'} <= set(c['everyday']), c)
        self.assertFalse({'foot_ik.L', 'foot_ik.R'} & set(c['part']), c)

    def test_the_pinned_limb_is_named_and_let_go(self):
        c = self.case['pin']
        self.assertEqual(c['said'], ['pin_holds', {'limb': 'hand_ik.L'}])
        self.assertEqual((c['after'], c['pins']), ('pose_mirrored', 0))

    def test_the_final_check_asks_about_a_few_poses(self):
        c = self.case['asked']
        self.assertTrue(c['few'] and c['again'])
        self.assertEqual((len(c['many']), c['many'][0], c['many'][-1]), (12, c['first'], c['last']))

    def test_a_comparison_goes_on_after_a_change(self):
        c = self.case['go_on']
        left, tab, step = c['left']
        self.assertEqual((left['at'], left['of'], tab, step), (2, len(c['todo']), 'room', 3))
        self.assertEqual(c['on'], c['todo'][1:])
        self.assertIsNone(c['over'])

    def test_there_is_one_side_by_side(self):
        c = self.case['views']
        self.assertEqual((c['beside'], c['lines'], c['over']), (['beside', 0], ['lines', False], ['over', 60]))

    def test_no_final_check_while_a_problem_is_left(self):
        c = self.case['check_key']
        self.assertEqual((c['left'], c['none']), ('quick_check', 'check_work'))

    def test_a_locked_step_says_the_true_reason(self):
        self.assertNotEqual(self.case['locked']['why'], self.case['locked']['names'])

    def test_notes_that_come_while_the_shot_is_open_are_shown(self):
        c = self.case['notes']
        self.assertEqual(
            (c['first'], c['then'], c['news'], c['said']), ('', 'Hand clips', [True, False], 'sent_back_now')
        )
        self.assertEqual(c['mark'], {'range': [1, 2]})  # it was ticked, and is asked for again

    def test_an_old_export_is_not_told_of_for_ever(self):
        self.assertEqual(self.case['exported']['now'], '')

    def test_a_made_up_name_is_looked_at_before_the_final_check(self):
        c = self.case['made_up']
        self.assertEqual((c['step'], c['said'], c['compare']), (2, 'names_guessed', False))

    def test_what_hangs_on_the_pointer_is_not_saved(self):
        self.assertFalse(self.case['leave']['hanging'])
        self.assertGreater(self.case['leave']['objects'], 5)


if __name__ == '__main__':
    unittest.main()
