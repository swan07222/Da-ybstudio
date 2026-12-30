"""What the side strip and the bar show of an open shot (panels_in_blender.py), with the real Blender and no window."""

import unittest

from blender_runs import BUNDLE, cases


def words(drawn):
    return [i['text'] for i in drawn if i['text'].strip()]


def button(drawn, text):
    """What the button with these words does: (operator, properties)"""
    return next(((i['do'][0], i['do'][1]) for i in drawn if 'do' in i and i['text'] == text), None)


def sign(drawn, text):
    """The sign beside these words"""
    return next(i['sign'] for i in drawn if i['text'] == text)


class Panels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = cases('panels_in_blender.py', BUNDLE.root)

    def once(self, drawn, text):
        """These words stand there exactly once, on whatever lines they were broken into"""
        self.assertEqual(' '.join(words(drawn)).count(text), 1, words(drawn))


class Requests(Panels):
    """What the reviewer asked for on a shot that was sent back"""

    def test_each_request_is_one_row(self):
        side = self.case['asked']['side']
        for text in ('Please change these:', '3. Keep the head still.', 'What the reviewer asked for'):
            self.once(side, text)
        self.once([{'text': ' '.join(words(side))}], 'the left hand goes through')
        ticks = [i for i in side if i.get('do', [''])[0] == 'm3ds.desk' and i['do'][1]['action'] == 'note_status']
        self.assertEqual(len(ticks), 3)
        self.assertEqual(self.case['asked']['title'], 'What the reviewer asked for · 3 left')

    def test_the_way_to_its_frames(self):
        side = self.case['asked']['side']
        self.assertEqual(button(side, 'Go to 12–20'), ('m3ds.desk', {'action': 'review_range', 'arg': '12,20'}))
        self.assertEqual(button(side, 'Go to 37')[1]['arg'], '37,37')  # 0:01.5 at 24 frames a second
        self.assertEqual(len([w for w in words(side) if w.startswith('Go to')]), 2)
        self.assertEqual((self.case['go']['frame'], self.case['go']['range']), (12, [12, 20]))

    def test_nothing_of_it_is_under_more(self):
        self.assertNotIn('More', words(self.case['asked']['side']))

    def test_the_fold_in_fix_has_one_heading(self):
        self.once(self.case['asked_fix']['side'], 'What the reviewer asked for · 3 left')
        self.once(self.case['asked_fold']['side'], 'What the reviewer asked for')
        self.once(self.case['asked_fold']['side'], '3. Keep the head still.')

    def test_the_tick_is_done_or_open(self):
        self.assertEqual(self.case['tick']['states'], [1, 0, 1])  # 2, "ask" of an older Studio, was open
        self.assertEqual(self.case['tick']['left'], [0, 2])
        self.assertIn('What the reviewer asked for · all done', words(self.case['all_ticked']['side']))
        self.assertIn('Final check', self.case['all_ticked']['now'])

    def test_other_frames_for_a_request(self):
        c = self.case['link']
        self.assertEqual(c['ranges'], [[12, 20], [37, 37], [7, 7]])
        self.assertIn('Link these frames', words(c['open']))
        self.assertEqual((c['kept'], c['closed']), ({'range': [5, 9]}, ''))
        self.assertIn('Go to 5–9', words(c['side']))
        self.assertNotIn('Link these frames', words(c['side']))


class Problems(Panels):
    """One line over the cards, and only what must be fixed is counted as a problem"""

    def test_one_line_before_the_card(self):
        c = self.case['problems']
        self.assertEqual([level for _, level in c['order']], ['fail', 'fail', 'warn', 'warn'])
        said = [words(side)[:2] for side in c['sides']]  # the room for the line at the top is an empty label
        self.assertEqual([s[0] for s in said], ['Problem 1 of 2', 'Problem 2 of 2', '2 problems', '2 problems'])
        self.assertEqual(said[0][1], c['sides'][0][4]['text'])  # after it and its arrows: the card
        self.assertTrue(c['now'].startswith('2 problems left'))

    def test_the_frames_are_in_the_card(self):
        c = self.case['problems']
        fold = [i for i, x in enumerate(c['sides'][0]) if x.get('prop') == 'm3ds_fold_frames']
        blue = [i for i, x in enumerate(c['sides'][0]) if x.get('main')]
        self.assertEqual((len(fold), len(blue)), (1, 1))
        self.assertGreater(fold[0], blue[0])
        self.assertEqual([w for w in words(c['listed']) if w.isdecimal()], ['3', '4', '5'])
        self.assertEqual(c['frame'], 5)

    def test_the_final_result_counts_the_same(self):
        c = self.case['problems_final']
        self.assertEqual(words(c['side'])[0], 'Problem 1 of 2')
        self.assertEqual(sign(c['bar'], '2 Fix (2)'), 'bad')
        c = self.case['only_advice']  # a card is left: “Nothing to fix” over it would not be true
        self.assertEqual((words(c['side'])[0], sign(c['side'], 'No required fixes')), ('No required fixes', 'good'))
        self.assertEqual(sign(c['bar'], '2 Fix'), 'good')
        self.assertEqual(words(self.case['nothing_to_fix']['side'])[0], 'Nothing to fix')

    def test_the_same_words_stand_there_once(self):
        side = self.case['silent']['side']
        self.once(side, 'A video has no sound')
        self.once(side, 'Not caused by your work (1)')
        for line in ('no_audio: original 没有音轨', 'whitemodel 没有音轨', 'comparison 没有音轨'):
            self.assertIn(line, words(side))  # each on its own line under Details

    def test_comparing_with_the_video_can_be_finished(self):
        c, card = self.case['compared'], 'Compare with the video yourself'
        self.assertIn(card, words(c['before']))
        self.assertIn(card, words(c['some']))  # one pose has no answer yet
        self.assertNotIn(card, words(c['all']))
        self.assertNotIn('Look at these yourself (1)', words(c['all']))
        self.assertIn(f"You compared {c['n']} poses", words(c['all']))
        self.assertFalse(c['aside'])  # nothing left to look at: the video is not put beside the model


class CloseLook(Panels):
    """Show me: closer, but it stays plain who it is"""

    def test_the_whole_person_stays_in_view(self):
        for name, (box, point, view, frame, times, middle) in self.case['close_look']['boxes'].items():
            for k in (0, 1):
                half = view[k] / frame[k] / times / 2  # of what is seen, in the picture's own measure
                self.assertLess(middle[k] - half, min(box[k], point[k]), (name, k))
                self.assertGreater(middle[k] + half, max(box[k + 2], point[k]), (name, k))

    def test_how_much_closer(self):
        times = {k: round(v[4], 2) for k, v in self.case['close_look']['boxes'].items()}
        self.assertEqual(times['far away'], 2.2)
        self.assertTrue(1.3 < times['standing'] < 2.2, times)
        self.assertLess(times['fills it'], 1)
        self.assertLess(times['feet below it'], 0.8)  # further away: they are outside the picture

    def test_a_check_leaves_the_whole_picture(self):
        c = self.case['close_look']
        self.assertEqual(c['checked'], {'zooms': 0, 'frame': 4, 'rings': True})
        self.assertEqual((c['zooms'], c['corners']), (1, 8 * c['meshes']))
        self.assertGreater(c['meshes'], 3)  # the whole person, not only the feet

    def test_nobody_to_keep_in_view_is_the_whole_picture(self):
        (x0, y0, x1, y1), *others = self.case['close_look_box']['all']
        self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 and y1 - y0 < 1)
        self.assertEqual(others, [[0, 0, 1, 1]] * 2)  # nobody, and somebody partly behind the camera


class Task(Panels):
    """What the owner of a workspace said of a task: what to do, until when, and that it is urgent"""

    def said(self, case):
        """The words over the tools or the cards"""
        shown = words(self.case[case]['side'])
        after = (i for i, w in enumerate(shown) if w in ('Fix', 'Problem 1 of 1') or w.startswith('What the reviewer'))
        return shown[: next(after)]

    def test_what_to_do_and_until_when(self):
        self.assertEqual(self.said('task_none'), [])
        self.assertEqual(self.said('task_short'), ['To do', 'Due today', 'Slower.'])
        self.assertEqual(self.said('task_late'), [f'Urgent · Overdue {self.case["days"]["last"]}'])
        self.assertEqual(self.said('task_open')[:2], ['To do', f'Urgent · Due {self.case["days"]["next"]}'])
        self.assertTrue(' '.join(self.said('task_open')).endswith('then let it go. The head stays still.'))

    def test_a_long_one_takes_two_lines_and_one_over_the_cards(self):
        long, problem = self.said('task_long'), self.said('task_problem')
        self.assertEqual((len(long), len(problem)), (4, 3))
        self.assertTrue(long[-1].endswith(' …') and problem[-1].endswith(' …'))
        self.assertEqual(problem[1], f'Due {self.case["days"]["next"]}')
        folds = [i['prop'] for i in self.case['task_long']['side'] if i['text'] == 'To do']
        self.assertEqual(folds, ['m3ds_fold_task'])
        self.assertNotIn('prop', next(i for i in self.case['task_short']['side'] if i['text'] == 'To do'))

    def test_a_date_that_has_come_is_marked(self):
        side = {case: self.case[case]['side'] for case in ('task_short', 'task_late', 'task_problem', 'task_long')}
        marks = [
            sign(side['task_short'], 'Due today'),
            sign(side['task_late'], self.said('task_late')[0]),
            sign(side['task_problem'], f'Due {self.case["days"]["next"]}'),
            sign(side['task_long'], f'Urgent · Due {self.case["days"]["next"]}'),
        ]
        self.assertEqual(marks, ['warn', 'bad', 0, 'warn'])

    def test_work_that_was_sent_is_not_late(self):
        self.assertEqual(self.said('task_sent'), ['To do', 'Slower.'])

    def test_the_reviewers_notes_stand_there_once(self):
        """A shot of the website brings them twice: as the task's words and as requests"""
        self.assertEqual(self.said('task_again'), ['To do', 'Mind the shadow.'])
        self.assertEqual(self.said('task_same'), [])
        self.once(self.case['task_again']['side'], '3. Keep the head still.')

    def test_a_copy_to_look_at_is_no_task(self):
        self.assertNotIn('Slower.', words(self.case['task_peek']['side']))


class Looking(Panels):
    """The saved work of a shot, open read only: submitted work can still be looked at"""

    def test_it_says_what_it_is_and_the_way_back(self):
        c = self.case['looking']
        self.assertEqual(words(c['side']), ['Read-only copy · Kitchen 4', 'Back to recent files'])
        self.assertEqual(button(c['side'], 'Back to recent files'), ('m3ds.desk', {'action': 'back', 'arg': ''}))
        self.assertTrue(c['now'].startswith('This is only to look at'))
        self.assertIn('m3ds_view', [i.get('prop') for i in c['bar']])  # it can be seen from every side
        self.assertEqual(c['unknown'], 'p9')  # a copy sent for review of a shot that is not here
        self.assertEqual(self.case['no_look']['now'], 'Open a file or choose a recent shot.')


class Pages(Panels):
    """The pages of Fix, the score, and the end of a practice"""

    def test_one_line_before_the_first_button_of_people(self):
        side, tip = self.case['fix_pages']['people'], self.case['fix_pages']['tip']
        first = next(i for i, x in enumerate(side) if x['text'] == 'Save this pose')
        name = next(i for i, x in enumerate(side) if x['text'] == 'Man')
        self.assertEqual(words(side[name + 1 : first]), ['Drag a blue circle in the picture.'])
        self.assertIn('for this person only', tip)

    def test_one_blue_button(self):
        for page, main in {
            **dict.fromkeys(('people', 'room', 'camera'), 'Final check'),
            'no camera': 'Choose camera',
        }.items():
            self.assertEqual([i['text'] for i in self.case['fix_pages'][page] if i.get('main')], [main], page)

    def test_from_and_to_can_be_taken_from_the_picture(self):
        c = self.case['ends']
        for page, side in c['pages'].items():
            beside = [
                (side[i - 1].get('prop'), x['do'][0], x['do'][1])
                for i, x in enumerate(side)
                if x['text'] == 'Use this frame'
            ]
            expected = [(f'm3ds_{end}', 'm3ds.desk', {'action': 'use_frame', 'arg': end}) for end in ('from', 'to')]
            self.assertEqual(beside, expected, page)
        self.assertEqual(c['taken'], [[5, 17], [12, 17], [12, 20], [12, c['last']]])
        self.assertTrue(all(c['tip']))

    def test_hold_says_whose_pose_is_held(self):
        """Who goes to the last frame, to take it for To, has another pose in the picture then: the page says that this one is held"""
        self.once(self.case['ends']['hold'], 'The pose in the picture, frame 17, stays')

    def test_every_camera_number_says_its_unit(self):
        said, signs = self.case['camera_numbers'], {'zh': ('（°）', '（米）', '（毫米）'), 'en': ('(°)', '(m)', '(mm)')}
        for code, (turn, metres, zoom) in signs.items():
            ends = {'deg': turn, 'm': metres, 'mm': zoom}
            self.assertEqual(list(said[code]), ['m3ds_cam_' + key for key in said['units']])
            for key, unit in said['units'].items():
                self.assertTrue(said[code]['m3ds_cam_' + key].endswith(ends[unit]), said[code])

    def test_the_names_of_the_score_have_room(self):
        self.assertEqual([i['columns'] for i in self.case['score']['side'] if 'columns' in i], [1])
        self.assertEqual([i['columns'] for i in self.case['score']['wide'] if 'columns' in i], [2])
        self.once(self.case['score']['side'], 'Scene and camera')

    def test_a_new_line_in_a_text_is_one_on_the_screen(self):
        self.assertEqual(self.case['lines']['broken'], ['first line', '第二行'])

    def test_a_line_never_ends_on_an_opening_mark_or_begins_with_a_closing_one(self):
        for code in ('zh', 'en'):
            said = [line for lines in self.case['lines'][code] for line in lines]
            self.assertTrue(any('“' in line for line in said))
            self.assertEqual([x for x in said if x.endswith('“') or x[0] in '”。，.,'], [], code)

    def test_well_done_is_said_once(self):
        c = self.case['practice_over']
        self.assertEqual(c['now'], 'Well done! Now choose a real shot.')
        self.assertNotIn('Well done', ' '.join(words(c['side'])))


class Left(Panels):
    """The reviewer's requests are work: they count, and the end asks about them"""

    def test_they_are_named_when_only_they_are_left(self):
        for case in ('asked', 'asked_fix', 'asked_finish'):
            self.assertEqual(
                self.case[case]['now'],
                '3 reviewer requests left. Tick each one when it is done, then press “Final check”.',
                case,
            )
        self.assertFalse(any(i.get('main') for i in self.case['asked']['side']))  # Final check would not settle it

    def test_they_count_with_the_problems(self):
        self.assertEqual(self.case['both']['left'], [1, 3])
        self.assertTrue(self.case['both']['now'].startswith('1 problem and 3 reviewer requests left:'))
        self.assertTrue(self.case['both_fix']['now'].startswith('1 problem and 3 reviewer requests left.'))
        self.assertIn('4 left to fix', words(self.case['both_fix']['side']))

    def test_fix_has_its_tick_only_when_nothing_is_left(self):
        c = self.case['asked_bar']
        self.assertEqual((sign(c['bar'], '1 Identify'), sign(c['bar'], '2 Fix (3)')), ('good', 'warn'))
        self.assertIn('2 (3)', words(c['narrow']))
        self.assertEqual(c['tip'], '3 left to fix')

    def test_the_end_asks_while_a_request_is_open(self):
        c = self.case['question']
        self.assertEqual([a['title'] for a in c['asked']], ['Not ticked yet: 3 reviewer requests'] * 3)
        self.assertEqual([a['confirm_text'] for a in c['asked'][:2]], ['Check anyway', 'Submit anyway'])
        self.assertEqual(c['ran'], ['guide'])
        self.assertTrue(c['opened'])  # not now: the requests are shown

    def test_no_question_without_one(self):
        self.assertEqual(
            (self.case['no_question']['asked'], self.case['no_question']['ran']), ([], ['check', 'submit'])
        )

    def test_the_list_says_what_is_open(self):
        side = ' '.join(words(self.case['recent']['side']))
        self.assertIn('2 reviewer requests: 2. At 0:01.5 the feet slide.', side)


class Messages(Panels):
    """What the person must not miss"""

    def said(self, case):
        return ' '.join(words(self.case[case]['side']))

    def test_the_video_warnings_reach_fix_but_not_the_page_of_a_tool(self):
        for text in ('About the video', 'stored sideways', 'The starter has 40 frames, the video 48.'):
            self.assertIn(text, self.said('warn_fix'))
        self.assertNotIn('About the video', self.said('warn_page'))

    def test_an_earlier_save_is_said_until_it_is_closed(self):
        self.assertIn('so an earlier save took its place', self.said('recovered'))
        self.assertEqual(
            button(self.case['recovered']['side'], 'Close this message'), ('m3ds.do', {'what': 'close_recovered'})
        )
        self.assertNotIn('An earlier save was opened', self.said('recovered_closed'))
        self.assertEqual(self.case['recovered_closed']['kept'], '')

    def test_identify_says_why_the_tasker_is_back(self):
        self.assertIn('Studio filled in some names itself.', self.said('said_identify'))

    def test_work_changed_since_it_was_sent_can_be_sent_again(self):
        self.assertIn('Changed since you submitted', self.said('changed'))
        again = next(i for i in self.case['changed']['side'] if i.get('text') == 'Submit again')
        self.assertTrue(again['main'])
        self.assertEqual(self.case['changed']['now'], 'Changed since you submitted: press “Submit again”.')

    def test_changed_work_that_is_no_task_any_more_names_no_button_that_is_not_there(self):
        self.assertIn('ask the owner to return the task', self.said('changed_ask'))
        self.assertNotIn('Submit again', [i.get('text') for i in self.case['changed_ask']['side']])
        self.assertNotIn('Submit again', self.case['changed_ask']['now'])


if __name__ == '__main__':
    unittest.main()
