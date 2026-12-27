"""The reviewer's words as requests: one for each line, when it is about, and what is still open"""

from types import SimpleNamespace as Row
import unittest

from model3d_studio import notes


class When(unittest.TestCase):
    def test_frames(self):
        self.assertEqual(notes.note_range('Fix frames 4–7', 1, 20), (4, 7))
        self.assertEqual(notes.note_range('第 8 至 10 帧', 1, 20), (8, 10))
        for note in ('12 people', 'frame 21', 'frames 9-1'):
            self.assertIsNone(notes.note_range(note, 1, 20))

    def test_a_number_is_a_frame_only_with_the_word(self):
        for note, frames in (
            ('第2个人的左手不对', None),
            ('第3点：脚浮空', None),
            ('第 12 到 20 帧脚滑', (12, 20)),
            ('12-20帧', (12, 20)),
            ('第12帧到第20帧', (12, 20)),
            ('第2个人在 45 帧抖动', (45, 45)),
            ('第3帧，12个人', (3, 3)),
            ('帧 12-20', (12, 20)),
            ('抽帧 2个人', None),
            ('frames 30 to 40', (30, 40)),
            ('frame 5: top hat', (5, 5)),
            ('frame 210, then frame 8', (8, 8)),
        ):
            self.assertEqual(notes.note_range(note, 1, 100), frames, note)

    def test_note_key_follows_the_words(self):
        key = notes.note_key('Fix the left hand')
        self.assertRegex(key, r'^n[0-9a-f]{12}$')
        self.assertEqual(key, notes.note_key('  fix the  left hand '))
        self.assertNotEqual(key, notes.note_key('Fix the right hand'))

    def test_frames_go_before_everything(self):
        for words, frames in (
            ('Fix frames 4–7', (4, 7)),
            ('第 8 至 10 帧', (8, 10)),
            ('第2个人在 45 帧抖动', (45, 45)),
            ('12 people', None),
            ('frame 121', None),
        ):
            self.assertEqual(notes.note_range(words, 1, 120), frames, words)

    def test_times_as_a_video_player_shows_them(self):
        """24 frames a second: 0:01.5 is the 37th frame, as the picture in Blender says beside it (Frame 37 / 48 · 1.50 s)"""
        for words, frames in (
            ('Left foot floats at 0:01.5', (37, 37)),
            ('At 0:01.50 the hand slips', (37, 37)),
            ('0:01.5-0:01.75 foot slides', (37, 43)),
            ('from 00:00:02 to 00:00:03 the head shakes', (49, 73)),
            ('左脚在 0:01.5 浮空', (37, 37)),
            ('0：01.5 左脚浮空', (37, 37)),
            ('1.5 s: hand off the table', (37, 37)),
            ('at 1.5 seconds', (37, 37)),
            ('第 1.5 秒左脚浮空', (37, 37)),
            ('第2秒到第3秒手抖', (49, 73)),
            ('2-3秒手抖', (49, 73)),
            ('from 2 to 3 seconds', (49, 73)),
            ('seconds 2 to 3', (49, 73)),
        ):
            self.assertEqual(notes.note_range(words, 1, 120, 24), frames, words)

    def test_a_whole_second_is_all_of_it(self):
        self.assertEqual(notes.note_range('at 0:01 the foot floats', 1, 120, 24), (25, 48))
        self.assertEqual(notes.note_range('第2秒手抖', 1, 120, 24), (49, 72))
        self.assertEqual(
            notes.note_range('at 0:02 it ends', 1, 48, 24), (48, 48)
        )  # the player's time on the last picture

    def test_how_long_is_not_when(self):
        for words in ('Hold the pose for 2 seconds', 'for about 1.5 s', '手停留2秒', '保持 2 秒', 'every 2 s'):
            self.assertIsNone(notes.note_range(words, 1, 120, 24), words)

    def test_what_is_no_time_or_not_in_the_shot(self):
        for words in (
            'ratio 16:9',
            'at 0:09 the foot floats',
            '3 steps',
            '第2个人',
            '1:75',
            'version 1.5',
            'at 0:03-0:01',
        ):
            self.assertIsNone(notes.note_range(words, 1, 120, 24), words)
        self.assertIsNone(notes.note_range('at 0:01.5', 1, 120))  # without a speed only frames count

    def test_a_frame_goes_before_a_time_and_odd_speeds_and_starts_fit(self):
        self.assertEqual(notes.note_range('0:01 (frame 40)', 1, 120, 24), (40, 40))
        self.assertEqual(notes.note_range('at 1.0 s', 101, 220, 24), (125, 125))
        self.assertEqual(notes.note_range('at 1.001 s', 1, 120, 24000 / 1001), (25, 25))


class Requests(unittest.TestCase):
    TEXT = 'Please change:\n\n Left foot floats (frame 12). \nHand must hold the edge.\n---\nKeep the rest.'

    def test_one_for_each_line_that_asks(self):
        found = notes.requests(self.TEXT)
        self.assertEqual(
            [r['text'] for r in found], ['Left foot floats (frame 12).', 'Hand must hold the edge.', 'Keep the rest.']
        )
        self.assertEqual(notes.left(found), 3)
        self.assertEqual(notes.requests(''), [])
        self.assertEqual(notes.requests(None), [])

    def test_what_was_marked(self):
        key = notes.note_key('Hand must hold the edge.')
        marks = {key: {'status': 1, 'range': [30, 34]}, notes.note_key('Keep the rest.'): {'status': 2}}
        found = notes.requests(self.TEXT, marks)
        self.assertEqual([r['done'] for r in found], [False, True, False])  # "ask", of an older Studio, is not done
        self.assertEqual(found[1]['range'], (30, 34))
        self.assertEqual(notes.left(found), 2)
        for bad in ({key: 'x'}, {key: {'range': [1]}}, {key: {'range': ['a', 2]}}, {key: None}):
            self.assertIsNone(notes.requests(self.TEXT, bad)[1]['range'])

    def test_only_of_a_shot_that_was_sent_back(self):
        job = Row(notes='Do this', state={}, fix=False)
        self.assertEqual(notes.of_shot(job), [])
        job.fix = True
        self.assertEqual(notes.left(notes.of_shot(job)), 1)

    def test_a_request_that_comes_again_is_open_again(self):
        edge, rest = notes.note_key('Hand must hold the edge.'), notes.note_key('Keep the rest.')
        marks = {edge: {'status': 1, 'range': [30, 34]}, rest: {'status': 1}}
        now = notes.asked_again(marks, 'Hand must hold  the EDGE.\nSomething else')
        self.assertEqual(now, {edge: {'range': [30, 34]}, rest: {'status': 1}})
        self.assertEqual(notes.asked_again(None, 'x'), {})


if __name__ == '__main__':
    unittest.main()
