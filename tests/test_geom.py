"""Pose, room and camera changes on scenes with one fault each (geom_in_blender.py): what has to move moves, by how much it was asked, and
nothing else does. The numbers in the comments are what the same case gave before it was corrected"""

import re
import unittest

from blender_runs import ADDON, BUNDLE, PRACTICE, cases


class Geom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = cases('geom_in_blender.py', PRACTICE)

    def made(self, name):
        c = self.case[name]
        self.assertNotIn('error', c)
        return c

    def test_a_turn_keeps_the_hips_on_their_spot(self):
        self.assertLess(self.made('turn')['drift'], 0.005)  # 0.86 m

    def test_a_nudge_on_a_frame_of_a_jump_leaves_the_jump(self):
        c = self.made('nudge')
        for was, now in zip(c['before'], c['after']):
            self.assertAlmostEqual(was, now, delta=0.005)  # the jump was put on the floor and the rest 0.28 m into it

    def test_a_person_moved_onto_a_platform_goes_up(self):
        c = self.made('step_up')
        self.assertAlmostEqual(c['up'], 0.2, delta=0.01)
        self.assertAlmostEqual(c['before'], c['after'], delta=0.01)

    def test_a_thing_is_put_on_the_top_of_a_slab(self):
        c = self.made('put_down')
        self.assertAlmostEqual(c['sunk'], 0.04, delta=0.001)  # 0.0: through the slab
        self.assertAlmostEqual(c['above'], 0.04, delta=0.001)

    def test_the_spans_of_a_camera_change(self):
        for name in ('camera_spans', 'arrow_spans'):
            c = self.made(name)
            moved = {span: {int(f): v for f, v in c[span]['moved'].items()} for span in ('here', 'near', 'whole')}
            with self.subTest(name):
                for span in moved:
                    self.assertAlmostEqual(moved[span][12], 0.3, delta=1e-3)
                self.assertLess(max(v for f, v in moved['here'].items() if f >= 24), 1e-3)  # 0.28 m on frame 36
                self.assertLess(max(v for f, v in moved['near'].items() if f >= 25), 2e-3)
                near = [moved['near'][f] for f in range(12, 26)]
                self.assertEqual(near, sorted(near, reverse=True))
                self.assertLess(max(a - b for a, b in zip(near, near[1:])), 0.05)  # no step like a jump
                self.assertLess(max(abs(v - 0.3) for v in moved['whole'].values()), 2e-3)  # 0.11 m
        c = self.made('camera_spans')
        for span in ('here', 'near', 'whole'):
            self.assertEqual(c[span]['playhead'], 12)
        self.assertEqual(c['whole']['kinds'], ['BEZIER'])  # ['LINEAR']
        self.assertEqual(c['here']['kinds'], ['BEZIER'])
        for span in ('here', 'near', 'whole'):
            self.assertLess(self.made('arrow_spans')[span]['left'], 1e-4)  # cancelled
            self.assertEqual(self.made('arrow_spans')[span]['actions'], 0)

    def test_a_change_saved_after_the_playhead_has_moved(self):
        c = self.made('camera_later')
        for span in ('whole', 'here'):
            self.assertEqual(c[span]['playhead'], 40)
            for got, want in zip(c[span]['here'], (0, 0, 0.2)):
                self.assertAlmostEqual(got, want, delta=1e-3)
        self.assertAlmostEqual(c['whole']['far'], 0.2, delta=2e-3)

    def test_the_playhead_moved_before_a_camera_change_was_saved(self):
        c = self.made('scrub_after_edit')
        for span in ('here', 'near', 'whole'):
            with self.subTest(span):
                self.assertEqual(c[span]['playhead'], 40)
                for got, want in zip(c[span]['here'], (0, 0, 0.2)):
                    self.assertAlmostEqual(got, want, delta=1e-3)
        # on this frame alone the way to the next key goes along; away from it, nothing
        self.assertLess(c['near']['at_playhead'], 2e-3)
        self.assertAlmostEqual(c['whole']['at_playhead'], 0.2, delta=2e-3)

    def test_a_tilt_turns_every_frame_where_it_stands(self):
        c = self.made('camera_tilt')
        self.assertLess(c['moved'], 1e-3)  # 0.44 m at the far end
        for tilt in c['tilts']:
            self.assertAlmostEqual(tilt, 5, delta=0.01)

    def test_a_turn_written_with_the_other_sign_is_not_a_spin(self):
        c = self.made('camera_two_signs')
        self.assertIsNone(c['why'])
        self.assertLess(c['most'], 5)  # 115 degrees in one frame

    def test_the_span_a_correction_begins_with(self):
        c = self.made('camera_first_span')
        self.assertEqual((c['few'], c['dense']), ('here', 'near'))

    def test_a_match_that_does_not_fit_is_refused(self):
        c = self.made('match_check')
        self.assertEqual(c['wrong'], 'dots_wrong')  # True
        self.assertLess(c['moved'], 1e-6)
        self.assertIs(c['right'], True)

    def test_one_action_for_two_things(self):
        c = self.made('two_with_one_action')
        self.assertAlmostEqual(c['one'], 1, delta=1e-3)
        self.assertLess(c['two'], 1e-6)  # 1 m

    def test_the_floor_fix_goes_round_a_protected_pose(self):
        c = self.made('protected_pose')  # refused as a whole
        self.assertIsNone(c['why'])
        self.assertLess(abs(c['kept']), 1e-3)
        self.assertLess(abs(c['far']), 0.01)
        self.assertLess(c['steps'], 0.03)
        self.assertEqual(c['notes'], [['note_protected', {'n': 1}]])

    def test_a_jump_is_not_a_fault_unless_asked(self):
        c = self.made('jump_or_fault')
        self.assertGreater(c['shot']['jump'], 0.35)
        self.assertLess(abs(c['shot']['hang']), 0.01)
        self.assertEqual(c['shot']['notes'], [['note_jumps', {'n': 1}]])
        self.assertGreater(c['near']['jump'], 0.35)
        self.assertLess(abs(c['near']['hang']), 0.01)
        self.assertLess(abs(c['asked']['jump']), 0.02)
        self.assertGreater(c['asked']['hang'], 0.05)

    def test_a_walk_joins_what_is_before_and_after(self):
        c = self.made('walk')
        self.assertIsNone(c['why'])
        self.assertLess(max(c['start'], c['end']), 0.2)  # 0.52 m in one frame after the walk

    def test_a_head_that_jumps_alone(self):
        c = self.made('head_alone')
        self.assertIsNone(c['why'])
        self.assertGreater(c['before'], 0.1)
        self.assertLess(c['after'], c['before'] / 2)
        self.assertLess(c['hand'], 1e-3)

    def test_a_pin_out_of_reach_is_said(self):
        c = self.made('pin_reach')
        self.assertIsNone(c['why'])
        self.assertEqual(c['notes'][0][0], 'note_reach')
        self.assertGreater(c['notes'][0][1]['a'], 10)

    def test_a_thing_leaves_the_way_that_is_free(self):
        c = self.made('thing_out')
        for name in ('free', 'wall', 'closed'):
            self.assertIsNone(c[name]['why'], name)
            self.assertEqual(c[name]['inside'], 0, name)
        self.assertEqual(c['free']['notes'], [])
        self.assertGreater(c['free']['by'][0], 0.05)
        self.assertEqual(c['wall']['notes'], [])
        self.assertLess(c['wall']['by'][0], 0.05)
        self.assertEqual(c['closed']['notes'][0][0], 'note_hits')

    def test_the_clipping_search_in_steps(self):
        c = self.made('clip_steps')
        self.assertEqual([x[0] for x in c['seen']], [0, 1, 2, 3, 4])
        self.assertEqual(c['stopped'], 7)
        self.assertGreater(c['frames'], 1)
        self.assertEqual(c['one'], [1])

    def test_what_stands_on_a_thing_goes_along(self):
        c = self.made('carry')
        self.assertEqual(c['move']['table'], [1.0, 0.5, 0.0])
        self.assertLess(c['move']['apart'], 1e-4)
        self.assertGreater(c['turn']['turned'], 5)  # a thing that keeps its turn as a quaternion did not turn
        self.assertLess(c['turn']['apart'], 1e-4)
        self.assertAlmostEqual(c['+z']['lamp'][2], 0.2, delta=1e-3)
        self.assertLess(abs(c['+z']['gap']), 1e-3)
        self.assertEqual(c['alone']['lamp'], [0, 0, 0])
        self.assertEqual(c['cancel']['table'] + c['cancel']['lamp'], [0] * 6)

    def test_shift_and_depth_while_dragging(self):
        c = self.made('fine_drag')
        self.assertLess(c['jump'], 1e-4)  # 8 cm back
        self.assertAlmostEqual(c['on'], 0.01, delta=1e-3)
        for bone, y in c['deep'].items():
            self.assertGreater(y, 0.01, bone)

    def test_the_slope_that_carries_is_the_checkers(self):
        geom = next(BUNDLE.app.rglob('qc/geom.py')).read_text('utf-8')
        ours = (ADDON / 'model3d_studio/scene/ground.py').read_text('utf-8')  # it needs Blender to be imported
        flat = float(re.search(r'^FLAT = ([\d.]+)', ours, re.M).group(1))
        self.assertEqual(flat, float(re.search(r'^SUPPORT_MIN_NZ\s*=\s*([\d.]+)', geom, re.M).group(1)))


if __name__ == '__main__':
    unittest.main()
