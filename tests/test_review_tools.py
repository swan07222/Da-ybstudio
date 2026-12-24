import unittest
from types import SimpleNamespace as Row

from model3d_studio.scene import review_tools as tools


class Review(unittest.TestCase):
    def test_order_bounds_priority_wrap(self):
        cards = [Row(frame=5, frames=[2, 80], level='warn'), Row(frame=2, frames=[-1, 3], level='fail')]
        points = tools.timeline(cards, 1, 10)
        self.assertEqual(points, [(2, 1), (3, 1), (5, 0)])
        self.assertEqual(tools.next_point(points, 5, 1), (2, 1))
        self.assertEqual(tools.next_point(points, 2, -1), (5, 0))
        self.assertIsNone(tools.next_point([], 1, 1))

    def test_review_frames(self):
        self.assertEqual(tools.note_range('Fix frames 4–7', 1, 20), (4, 7))
        self.assertEqual(tools.note_range('第 8 至 10 帧', 1, 20), (8, 10))
        for note in ('12 people', 'frame 21', 'frames 9-1'):
            self.assertIsNone(tools.note_range(note, 1, 20))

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
            self.assertEqual(tools.note_range(note, 1, 100), frames, note)

    def test_note_key_follows_the_words(self):
        key = tools.note_key('Fix the left hand')
        self.assertRegex(key, r'^n[0-9a-f]{12}$')
        self.assertEqual(key, tools.note_key('  fix the  left hand '))
        self.assertNotEqual(key, tools.note_key('Fix the right hand'))

    def test_batch_uses_unique_identified_actors(self):
        m = Row(
            people=[Row(object='a'), Row(object='b')],
            cards=[Row(fix='feet_on_floor', who=n) for n in ['a', 'b', 'a', 'c']],
        )
        self.assertEqual(tools.floor_actors(m), ['a', 'b'])

    def test_motion_ranges_break_at_cuts_and_drop_isolated_drift(self):
        runs = tools.MotionRanges()
        for frame in (1, 2, 4, 5, 6):
            runs.observe('slide', 'L', frame, frame)
            if frame == 4:
                runs.boundary()
        runs.observe('sink', 'R', 7, 3)
        runs.boundary()
        self.assertEqual(runs.best, [(6, 5, 6, 'slide', 'L'), (3, 7, 7, 'sink', 'R'), (2, 1, 2, 'slide', 'L')])

    def test_long_scans_bound_the_number_of_ranges(self):
        runs = tools.MotionRanges()
        for f in range(0, 10000, 2):
            runs.observe('sink', 'R', f, f)
        runs.boundary()
        self.assertEqual([v for v, *_ in runs.best], list(range(9998, 9986, -2)))
