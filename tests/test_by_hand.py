"""Fixing by hand (by_hand_in_blender.py), with the real Blender and no window."""

import tempfile
import unittest

from blender_runs import BUNDLE, cases


class ByHand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix='hand-', ignore_cleanup_errors=True) as folder:
            cls.cases = cases('by_hand_in_blender.py', BUNDLE.root, folder)

    def case(self, name):
        case = self.cases[name]
        self.assertNotIn('error', case, case.get('error'))
        return case

    def test_hold_keeps_the_pose_of_the_frame_it_names(self):
        for frame, held in self.case('hold')['held'].items():
            self.assertEqual(held, [int(frame)] * 3, frame)

    def test_a_click_chooses_again_after_the_camera_was_matched_to_lines(self):
        c = self.case('lines')
        self.assertEqual((c['during'], c['shown']), ([['PASS_THROUGH'], 'hint_lines'], 'framing'))
        self.assertEqual(c['kept'], ['fix_kept', 'hint_camera', 'FINISHED', 'table_top'])
        self.assertEqual(c['left'], ['hint_camera', 'FINISHED', 'table_top'])

    def test_the_range_and_the_playhead_come_back_when_a_change_is_not_kept(self):
        c = self.case('ranges')
        for what, tries in c['tries'].items():
            typed, *after = tries
            self.assertEqual([x for x in after if len(x) == 3], [typed] * 2, what)
            shown = [x for x in after if len(x) == 4]
            self.assertEqual(shown, [shown[0]] * len(shown), what)
            self.assertEqual(shown[0][:2], typed[:2], what)
        self.assertEqual(
            c['fix'][0][:2], c['changed']
        )  # which frames the fix of a problem changed, not what was typed before
        self.assertEqual((c['fix'][1], c['kept']), ([3, 9, 7], c['changed']))

    def test_nothing_is_kept_on_a_frame_outside_the_shot(self):
        c = self.case('outside')
        for what, answer in c['refused'].items():
            self.assertEqual(answer, False if 'can be dragged' in what else ['outside_shot', True, True], what)
        self.assertEqual(c['pages'], {'hold': [48, 48], 'smooth': [48, 48], 'walk': [1, 48]})
        self.assertEqual(c['still'], [None, 0.4])
        self.assertEqual(c['taken away'], ['pose_gone', True])

    def test_going_through_the_frames_is_no_step_for_undo(self):
        c = self.case('steps')
        self.assertEqual(c['edited'], [25, True, False])
        self.assertEqual(c['undone'], [25, False, True])  # one Ctrl+Z, and what is looked at stays
        self.assertEqual(c['told'], ['pose_put', None])  # “The pose is now at frame 20.” is no longer so
        self.assertEqual(c['redo is still there'], [28, False, True])
        self.assertEqual(c['done again'], [28, True, False])
        self.assertEqual((c['ends'], c['back into the shot']), ([48, 1, 48, 1], 48))

    def test_undo_at_once_takes_back_the_last_camera_number_alone(self):
        for kind, c in self.case('number').items():
            if kind != 'case':
                self.assertEqual(
                    c,
                    {
                        'only the last': True,
                        'and it stays': True,
                        'done again': 0.1,
                        'the one before': True,
                        'the pose stays': True,
                        'nothing to do again': 0.1,
                    },
                    kind,
                )

    def test_the_tools_go_on_with_the_problem_that_was_open(self):
        c = self.case('in_hand')
        self.assertEqual(c['in the list'], [10, [29, 43]])
        self.assertEqual(c['by hand'], c['in the list'])
        self.assertEqual(c['a frame that is right'], [None, [29, 43]])
        wrong = c['off the floor']
        whole = {'feet': [wrong[0], wrong[-1]], 'pin': [34, 38], 'smooth': [34, 38], 'hold': [34, 38], 'walk': [1, 48]}
        self.assertEqual(c['offered'], whole)
        self.assertEqual(c['and after These frames'], [])
        self.assertEqual(c['a jump'], {'smooth': [13, 27]})
        # N: the note, somebody else, the first, the jump and back
        self.assertEqual(c['N'], [[2, 41, 0], [3, 30, 1], [0, 35, 0], [1, 20, 0], [0, 35, 0]])
        # another problem: its worst frame; the one worked on: the frame of the click; a frame without a problem: nothing
        self.assertEqual(c['clicks'], [[0, 35], [0, 35], [2, 41], [2, 41]])
        self.assertEqual(c['From and To of a note taken'], [[40, 41], [40, 41]])
        self.assertEqual(c['and of the one before, on the open page'], ['pin', 13, 27])
        self.assertEqual(c['another person'], [[23, 37], {'pin': [23, 37]}])
        self.assertEqual(c['another person without a problem'], [[1, 48], {'pin': [24, 36]}])
        self.assertEqual(c['the same note'], [34, 47])
        self.assertEqual(c['a note nobody opened'], [[1, 48], {'pin': [24, 36]}])
        self.assertTrue(c['compared from the page Place'])

    def test_a_pose_is_saved_on_the_frame_it_was_taken_on_while_the_frames_play(self):
        c = self.case('playing')
        self.assertEqual(c['taken on'], [13, 13])
        self.assertEqual([c['told'], c['saved on']], [['pose_saved', {'n': 13}], [13]])
        self.assertEqual([c['moved there'], c['plays']], [True, False])

    def test_a_pinned_hand_is_seen_and_can_be_let_go(self):
        c = self.case('pins')
        sign, button = 'Left hand pinned here', ['unpin', 'hand_ik.L', 'Unpin Left hand']
        self.assertEqual(c['on its frame'], [sign, False, button])
        self.assertEqual(c['on another'], [sign, True, button])  # with a line to where it goes back to
        self.assertEqual(c['dragged'], [False, 'pin_stays', 0])
        self.assertEqual(c['turned'], [True, 'pose_saved', 0])  # its elbow may turn
        self.assertEqual(
            [c['nudged'], c['it says']], ['pin_stays', ['Left hand is pinned in place. Unpin it to move it.']]
        )
        self.assertEqual(c['of another person'], [False])
        self.assertEqual(c['let go'], [False, [True, 'pose_saved']])

    def test_a_camera_is_chosen_up_to_the_next_cut(self):
        c = self.case('cuts')
        self.assertEqual(c['without cuts'], ['camera_chosen', {}])
        before = [[1, 'Camera'], [24, 'Camera_B'], [40, 'Camera']]
        self.assertEqual([c['before'], c['undone']], [before, before])
        self.assertEqual(c['chosen'], [['camera_chosen_cut', {'a': 1, 'b': 23}], [[1, 'Camera_C'], *before[1:]]])
        told, used, new = c['added']
        self.assertEqual([told, used], [['camera_chosen_cut', {'a': 24, 'b': 39}], [before[0], [24, new], before[2]]])
        self.assertEqual(c['the last'], [['camera_chosen_cut', {'a': 40, 'b': 48}], [before[0], [24, new]]])

    def test_earlier_and_later_say_that_there_is_no_pose(self):
        c = self.case('earlier')
        self.assertEqual(c['no pose'], ['no_pose_here', None, None, False, True])
        self.assertEqual(c['a pose'], [None, None, 'timing', True, False])

    def test_what_was_noted_while_comparing_is_done_when_the_pose_matches(self):
        c = self.case('notes')
        self.assertEqual(c['differs'], [[0], None])  # and no problem is worked on
        self.assertEqual(c['and again'], [3, True])
        self.assertEqual([kind for _, kind in c['it matches']], ['bookmark'])
        self.assertEqual(c['the next two'], ['bookmark', 'uncertain', 'adjust'])
        self.assertEqual(c['all match'], ['all_seen', c['it matches'], 0])

    def test_the_circles_are_small_on_a_small_person(self):
        c = self.case('small')
        for person, radius in (('large', 14), ('half as high', 7.4), ('tiny', 6.3)):  # 14 px on everybody before
            self.assertAlmostEqual(c[person]['radius'], radius, delta=0.2)
            self.assertEqual(c[person]['drawn'], 9, person)  # and not 12: only the elbow of the chosen hand
            self.assertEqual(c[person]['another is taken at'], [], person)
            self.assertGreater(c[person]['room'], 100, person)  # px: small as they are, each can be pressed
            self.assertEqual(c[person]['name'], 'over' if person == 'large' else 'right', person)
        self.assertEqual(c['near the right edge'], 'left')

    def test_an_elbow_or_knee_has_its_circle_near_the_pointer_or_when_it_is_chosen(self):
        away, near, away_again, *chosen = self.case('small')['joints']
        self.assertEqual([away[0], near, away_again], [[], [['forearm.R'], True], [[], True]])
        self.assertEqual(chosen, [['shin.L'], ['forearm.R']])

    def test_the_circle_of_the_whole_person_waits_at_the_edge_when_the_feet_are_below_the_picture(self):
        c = self.case('feet_below')
        self.assertLess(c['its own spot'], -300)
        self.assertEqual((c['the circle'][1], c['a line']), (62, True))
        for edge, foot in c['carried']:
            self.assertEqual(edge, foot)
            self.assertGreater(max(map(abs, edge)), 0.05)
        self.assertEqual(c['the feet are in the picture'], [True, 0, True])
        self.assertFalse(c['out of sight'])  # no circle for somebody nobody sees

    def test_with_camera_cuts_the_video_is_behind_every_camera_they_name(self):
        c = self.case('behind')
        video = [['M3DS original', 0.7]]
        self.assertEqual(c['shown'], [video, video, []])  # nobody looks through the third one
        self.assertEqual(c['saved'], [True, [video, video, []]])
        self.assertEqual(c['in the file'], [])

    def test_the_video_beside_the_camera_view_keeps_its_size_over_a_save_and_an_undo(self):
        c = self.case('beside')
        for key in ('shown', 'undone', 'done again'):
            self.assertEqual(c[key], ['M3DS original', 0.25])
        self.assertEqual(c['saved'], [True, 'M3DS original', 0.25])
        self.assertEqual(c['closer, saved'], [True, 'M3DS original', 0.6])
        # without Side by side an image editor is the tasker's own, in Blender's full window
        self.assertEqual(c['one view, saved'], [True, 'a picture of their own', 0.4])
        self.assertEqual(c['one view, undone'], ['a picture of their own', 0.4])

    def test_the_list_of_keys_is_there_in_every_picture_once_it_was_asked_for(self):
        c = self.case('keys_card')
        for name, card in c['cards'].items():
            with self.subTest(name):
                self.assertTrue(card['in the picture'])
                self.assertTrue(card['in the card'])
                if 'its room' in name:  # Ctrl and Alt are for the circles of a person
                    self.assertEqual(card['rows'], [k for k in c['all'] if k not in c['of the circles']])
                elif 'side by side' in name:
                    self.assertEqual(card['rows'][:5], c['of the circles'])
                else:
                    self.assertEqual(card['rows'], c['all'])


if __name__ == '__main__':
    unittest.main()
