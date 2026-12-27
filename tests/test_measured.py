"""Tools that moved the wrong thing, or by the wrong amount, or left the person where they were and said it worked; found by the review of
2026-12-26 (measured_in_blender.py). The numbers in the comments are what the same case gave before it was corrected"""

import unittest

from blender_runs import PRACTICE, cases


class Measured(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = cases('measured_in_blender.py', PRACTICE)

    def made(self, name):
        c = self.case[name]
        self.assertNotIn('error', c)
        return c

    def test_the_top_of_a_floor_carries_and_not_its_underside(self):
        c = self.made('carried')
        for floor in ('slab', 'slab on the ground'):
            for cm in (4, 7.5, 13.5, 30):
                self.assertAlmostEqual(c[f'{floor} {cm}'], 0, delta=1e-3, msg=f'{floor} {cm}')  # -0.1 from 7.5 cm on
        self.assertAlmostEqual(
            c['turned over'], 0, delta=1e-3
        )  # a sheet that faces down is a floor, and nearer than the valley
        self.assertAlmostEqual(c['car'], 0.2, delta=1e-3)  # who sits in a closed box stands on its floor
        self.assertAlmostEqual(c['car from high up'], 0.2, delta=1e-3)
        self.assertAlmostEqual(c['box on a floor'], 0, delta=1e-3)  # a small thing the foot is in does not lift anybody
        self.assertAlmostEqual(c['in a platform'], 0.12, delta=1e-3)  # 0
        self.assertAlmostEqual(c['on the floor'], 0, delta=1e-3)  # who stands stays
        self.assertAlmostEqual(c['mat on a slab'], 0.05, delta=1e-3)  # -0.1

    def test_somebody_sunk_into_the_floor_comes_up_to_its_top(self):
        for name, c in self.made('sunk').items():
            if name == 'case':
                continue
            with self.subTest(name):
                self.assertIsNone(c['why'])  # nothing_off, 7 cm deep
                self.assertLess(max(abs(z) for z in c['low']), 0.004)  # -0.1, and "The body is on the floor"

    def test_who_needs_nothing_does_not_stop_the_fix_for_several_people(self):
        c = self.made('several')
        for name, left_out, moved in (
            ('jumps and floats', ['only_jumps'], (0, 1)),  # only_jumps, and nobody was put right
            ('floats and stands', ['nothing_off'], (1, 0)),  # nothing_off
        ):
            with self.subTest(name):
                self.assertEqual((c[name]['why'], c[name]['left_out']), (None, left_out))
                for person, moves in enumerate(moved):
                    self.assertEqual(c[name]['frames'][person], 48 * moves)
                    if moves:
                        self.assertLess(c[name]['low'][person], 0.02)
                        self.assertAlmostEqual(c[name]['moved'][person], 0.2, delta=0.02)
                    else:
                        self.assertLess(c[name]['moved'][person], 1e-5)
        self.assertEqual(c['jumps and stands']['why'], 'only_jumps')
        self.assertEqual(c['stands']['why'], 'nothing_off')

    def test_nobody_jumps_where_the_floor_ends(self):
        c = self.made('edge_of_the_floor')

        def close(name, first, last, height):
            """The feet are at this height from one frame to another"""
            self.assertIsNone(c[name]['why'], name)
            for f in range(first, last + 1):
                self.assertAlmostEqual(c[name]['low'][f - 1], height, delta=0.004, msg=f'{name} {f}')

        close('ends', 1, 48, 0)  # 0.44 from frame 27 on: up again in one frame
        close('begins', 1, 48, 0)
        close('goes on higher', 1, 16, 0)
        close('goes on higher', 35, 48, 0.2)
        close('goes on where they are', 1, 16, 0)
        close('goes on where they are', 35, 48, 0.44)
        for name in ('goes on higher', 'goes on where they are'):
            low = c[name]['low']
            self.assertLess(max(abs(b - a) for a, b in zip(low, low[1:])), 0.05, name)  # 0.44
        close('ends before a cut', 1, 40, 0)
        close('ends before a cut', 41, 48, 0.44)  # another picture: as it was
        close('ends, a range chosen', 20, 40, 0)
        close('ends, a range chosen', 41, 48, 0.44)
        self.assertEqual(c['ends']['notes'], {'note_no_floor': {'n': 22}})

    def test_a_camera_jump_is_spread_until_the_checker_lets_it_pass(self):
        c = self.made('camera_jumps')
        for name, size in (
            ('a zoom to the double', 6),  # 14 % in a frame, over 4 frames on each side
            ('a zoom to the half', 6),  # 13 %
            ('a zoom to the half, orthographic', 6),
            ('3 m', 4),
            ('4.5 m', 6),  # 0.64 m
            ('8 m and 100 degrees', 9),
            ('3 m, always fast', 4),
            ('smoother still', 9),
        ):
            with self.subTest(name):
                self.assertEqual((c[name]['why'], c[name]['size']), (None, size))
                self.assertLess(c[name]['metres'], 1.8 if name.endswith('fast') else 0.5)
                self.assertLess(c[name]['degrees'], 10)
                self.assertLess(c[name]['zoom'], 0.1)

    def test_shaking_is_flattened_up_to_a_cut_and_not_over_it(self):
        for name, c in self.made('shaking').items():
            if name == 'case':
                continue
            with self.subTest(name):
                self.assertLess(c['off'], 0.0035)  # 11 cm beside the cut, 13 with "Smoother still"
                self.assertLess(c['inside'], 0.001)  # of 3 mm
                self.assertLess(c['outside'], 0.0005)

    def test_two_moves_close_together_do_not_add_up(self):
        for name, c in self.made('out_of_a_cabinet').items():
            if name == 'case':
                continue
            with self.subTest(name):
                self.assertEqual((c['why'], c['left']), (None, []))
                moved = list(c['moved'].values())
                self.assertAlmostEqual(c['says'], max(moved), delta=0.2)  # said 36 cm, and 55 and 63 cm were moved
                self.assertLess(max(moved), 38)
                self.assertLess(max(abs(b - a) for a, b in zip(moved, moved[1:])), 5)  # and nobody jumps

    def test_a_pose_saved_between_others_changes_nothing_else(self):
        for name, c in self.made('among').items():
            if name == 'case':
                continue
            with self.subTest(name):
                self.assertLess(c['off'], 0.001)  # even 34 cm, by angles 90 cm

    def test_a_person_turned_goes_the_way_they_went(self):
        for name, c in self.made('turned').items():
            if name == 'case':
                continue
            with self.subTest(name):
                self.assertLess(c['off'], 0.001)  # 12 cm between two even keys

    def test_somebody_who_spins_does_not_spin_back(self):
        c = self.made('more_than_half_a_round')
        for name, turns, most in (
            ('more', 450, 12),  # 90, and 57 degrees back in one frame
            ('kept', 450, 91),  # they come to the pose in one frame, as asked
            ('moved', 450, 12),
            ('round', 450, 12),
            ('round from 30', 630, 60),  # half a round more
        ):
            with self.subTest(name):
                self.assertEqual(c[name]['was'], [450, 10.5])
                self.assertAlmostEqual(c[name]['now'][0], turns, delta=0.5)
                self.assertLess(abs(c[name]['now'][1]), most)

    def test_a_rig_that_turns_by_angles_is_made_ready(self):
        c = self.made('angles')
        self.assertEqual(c['ready'], [True, False])  # the second time nothing is left to do
        self.assertLess(c['off'], 0.001)
        self.assertEqual((c['modes'], c['left']), (['QUATERNION'], []))
        self.assertEqual(c['hold'], 'made')  # protected_motion

    def test_smooth_changes_nothing_beside_it(self):
        c = self.made('evened')
        self.assertEqual({why for name, why in c.items() if name != 'case'}, {None})  # protected_motion, each time

    def test_a_walk_ends_at_the_cut(self):
        for name, c in self.made('walked').items():
            if name == 'case':
                continue
            with self.subTest(name):
                cut = name.split()[1]
                self.assertIsNone(c['why'])  # a protected pose of the next shot was in the way
                self.assertEqual(c['frames'], [10, 48 if cut == 'None' else int(cut) - 1])
                self.assertLess(c['before'], 0.001)
                self.assertLess(c['there'], 0.05)
                self.assertLess(c['later'], 0.001)  # 7 cm, moving softly
                self.assertLess(c['stays'], 0.001)
                self.assertLess(c['after'], 0.001)  # 1.5 to 2.8 m

    def test_the_feet_of_somebody_kept_as_they_came_go_to_the_click(self):
        c = self.made('feet_clicked')
        for which in ('whole', 'here'):
            with self.subTest(which):
                self.assertEqual(c[which]['whys'], [None])
                self.assertGreater(c[which]['was'], 2)
                self.assertLess(c[which]['off'], 0.001)  # 1.6 m: as far as they are from where their rig stands

    def test_what_could_not_be_measured_is_not_called_clear(self):
        c = self.made('not_closed')
        for name, says, out in (
            ('closed', 'goes into', None),
            ('beside', 'is not inside', 'nothing_inside'),
            ('open', 'could not be measured', 'no_closed'),  # "is not inside", and nothing_inside
        ):
            with self.subTest(name):
                self.assertIn(says, c[name]['says'])
                self.assertEqual(c[name]['out'], out)

    def test_keys_between_the_frames_do_not_pull_anybody_back(self):
        c = self.made('keys_between_frames')
        self.assertLess(c['nothing']['off'], 0.001)
        for name in ('feet', 'feet, a range', 'moved'):
            with self.subTest(name):
                self.assertEqual(c[name]['whys'], [None, None])
                self.assertLess(c[name]['off'], 0.001)  # 4 cm in the air, and 52 cm from the place chosen

    def test_the_faces_of_a_thing_that_stands_still_are_not_worked_on_for_every_frame(self):
        c = self.made('faces_kept')
        self.assertIsNone(c['kept']['why'])
        self.assertEqual([c['kept'][x] for x in ('cm', 'at')], [c['anew'][x] for x in ('cm', 'at')])
        self.assertGreater(c['anew']['worked'], 96)  # twice a frame, and the way out
        self.assertLess(c['kept']['worked'], 48)  # 121: as often as for a thing that moves


if __name__ == '__main__':
    unittest.main()
