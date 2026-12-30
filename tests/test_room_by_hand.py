"""Room by hand (room_in_blender.py), with the real Blender and no window."""

import tempfile
import unittest

from blender_runs import BUNDLE, cases


class Room(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix='room-', ignore_cleanup_errors=True) as folder:
            cls.cases = cases('room_in_blender.py', BUNDLE.root, folder)

    def case(self, name):
        case = self.cases[name]
        self.assertNotIn('error', case, case.get('error'))
        return case

    def test_a_thing_turns_where_it_stands(self):
        for mode in ('XYZ', 'QUATERNION'):
            c = self.case('turning')[mode]
            self.assertLess(max(c['moved'], c['dragged']), 0.002, (mode, c))
            self.assertAlmostEqual(c['turned'], 45, 3)  # once around with the button, and 80 pixels with the circle
            self.assertAlmostEqual(c['foot'], 0, 4)
        parts = self.case('turning')['parts']
        self.assertLess(
            parts['moved'], 0.002, 'a thing of parts turns where it stands, however many steps the mouse makes'
        )
        self.assertAlmostEqual(parts['turned'], 130, 3)

    def test_a_button_works_on_the_thing_that_was_chosen(self):
        c = self.case('whose_thing')
        self.assertEqual(c['the chosen one'], ['chair', False, [1.6, 0]])
        self.assertEqual(c['the problem'], ['lamp', True, [0, 0.3]])
        self.assertEqual(c['the one of the problem, chosen'], ['lamp', True, [0, 0.3]])
        clip = c['clip']
        self.assertEqual(clip['chosen on Room'][0], 'crate')
        self.assertEqual([clip['moved aside'], clip['moved out']], [['crate', False], ['人物_A_骨架', False]])
        for how in ('the one of the problem, chosen', 'nothing chosen', 'on People', 'the problem'):
            self.assertEqual(clip[how], ['table_top', '左小腿'], how)
        self.assertEqual(c['placed'], [True, False])

    def test_delete_is_for_what_hangs_on_the_pointer(self):
        for key in ('DEL', 'X'):  # ended without a place, and the table is still there
            self.assertEqual(self.case('deleting')[key], [[None], True, 'table_top'], key)

    def test_what_a_person_or_the_camera_hangs_on_is_never_taken(self):
        c = self.case('one_root')
        self.assertEqual(c['clicked'], ['table_top', 'room', ['table_top']])
        self.assertEqual(c['removed'], ['thing_gone', ['table_top']])
        self.assertEqual(c['undone'], [True, True])  # the objects, and the pose put before
        self.assertEqual(c['the root'], [None, None, None, 'holds_someone'])
        self.assertEqual(c['nothing chosen'], 'choose_thing_first')
        self.assertEqual(c['a floor with a person on it'], ['', 'holds_someone', 'people'])
        self.assertEqual(c['a person with the camera'], ['person_holds', 1])
        self.assertTrue(c['all still there'])

    def test_a_thing_moves_in_the_room_whatever_it_hangs_on(self):
        c = self.case('one_root')
        for axis, by in {'x': [1, 0, 0], 'y': [0, 1, 0], 'z': [0, 0, 1], 'turned': [0, 0, 0]}.items():
            self.assertEqual(c['moved'][axis][1:], [True], axis)
            self.assertLess(max(abs(a - b) for a, b in zip(c['moved'][axis][0], by)), 0.051, (axis, c['moved'][axis]))
        self.assertEqual(c['scaled'], [[1.3, 1.3, 1.3], True])  # and it stands where it stood
        self.assertEqual(c['copied'], [[1.3, 0, 0], 'Scene_root'])  # its width and 10 cm

    def test_a_thing_made_of_parts_is_handled_as_one(self):
        c = self.case('made_of_parts')
        chair = 'obj_08_auto_armchair_0'
        self.assertEqual(c['clicked'], [chair, 'room', True])  # and all that is seen of it is marked
        self.assertEqual(c['box'], [[0.75, 0.75, 1.188], 0.3])  # without the part that is not shown
        self.assertEqual(c['stands on it'], ['cup_1'])  # on the seat, below the top of the back
        self.assertEqual([c['turned'], c['down']], [[True, 15], ['Armchair', 30, False, 0]])
        self.assertEqual(c['scaled'], [1.3, 0.3, 0])  # it stands where it stood, and the cup on the seat
        self.assertEqual(c['down for the problem'], [[chair], True])
        self.assertEqual(
            c['copy'],
            {
                'parts': 9,
                'shown': 7,
                'one mesh for the legs': True,
                'asks its own': True,
                'where': ['Set'],
                'away': 0.85,  # its width and 10 cm
            },
        )
        self.assertEqual(c['clip'], [chair, 8, True, True])  # with the cup on it
        self.assertEqual([c['aside'], c['left inside']], [['Armchair, Cup', [chair, 'cup_1']], 0])
        self.assertEqual(c['replaced'], [True, 0])

    def test_one_step_back_after_a_change_to_a_thing_of_parts(self):
        c = self.case('made_of_parts')
        for change, moved in {
            'turned': 10,
            'carried': 11,
            'scaled': 11,
            'down': 10,
            'aside': 11,
            'replaced': 11,  # its ten objects, and the new one
            'removed': 10,
        }.items():
            objects, back = c[change + ' step']
            self.assertEqual([len(objects), back], [moved, True], (change, objects))
        self.assertEqual(c['copied step'], [[10], True])
        self.assertTrue(c['all still there'])

    def test_a_floor_with_many_things_is_measured_once(self):
        c = self.case('crowded')
        self.assertEqual([c['carried'], c['measured more than once']], [True, 0])
        self.assertEqual(c['drawn three times'], [1, 'Things on top · Cup'])
        self.assertEqual(c['and after a change'], [2, 'Things on top · '])

    def test_the_words_of_room_are_true_for_the_thing(self):
        c = self.case('made_of_parts')
        self.assertEqual(
            c['panel'],  # its name, what can be done with it, and how many circles and squares it has of six
            {
                'chair': ['Armchair', 'thing_parts', 3],
                'cup': ['Cup', 'thing_about', 6],
                'a cup that moves': ['Cup', 'thing_arrows', 0],
            },
        )
        self.assertEqual(c['names'], ['单人沙发', '杯子', 'Table leg', '地面', 'obj_3', '海报', '抽屉柜'])

    def test_the_circles_of_a_thing_wait_at_the_edge_when_its_foot_is_below_the_picture(self):
        c = self.case('near')
        self.assertLess(c['the foot'], 0)
        self.assertEqual(c['its circles'], {'move': [500, 62], 'turn': [548, 62], 'scale': [671, 471]})
        self.assertEqual(c['a line to the foot'], [True, False, False])
        sideways, back = c['carried']  # with the circle at the edge, and as if the mouse could be at the foot itself
        self.assertEqual([sideways, back], [[[0.2, 0, 0]] * 2, [[0, 0.2, 0]] * 2])
        self.assertEqual(c['over a crate nobody sees'], [0.2, 0, 0])  # it is not put on top of it
        self.assertFalse(c['out of sight'])  # nothing of the cupboard is in the picture: neither are its circles
        self.assertEqual(c['near the right edge'], [960, 912, 0])  # the circle that turns it goes to the other side


if __name__ == '__main__':
    unittest.main()
