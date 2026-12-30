import json
from pathlib import Path
from built_tool import TOOL as BUILT_TOOL
import re
import unittest

from model3d_studio import cards

HERE = Path(__file__).resolve().parent
QC = BUILT_TOOL / 'app/skills/white-model-script-qc/scripts'
RAW = json.loads((HERE / 'sample/practice.qc.json').read_text('utf-8'))


def ids_in_checker():
    found = set()
    for file in QC.rglob('*.py'):
        if file.name in ('self_test.py', 'vlm.py', 'catalog.py', 'store.py'):
            continue
        text = file.read_text('utf-8')
        found |= set(re.findall(r'"id":\s*"([a-z][a-z0-9_]+)"', text)) | set(
            re.findall(r'\b(?:fail|warn)\("([a-z][a-z0-9_]+)"', text)
        )
        found |= set(re.findall(r'"([a-z_]+)":\s*"D[1-4]"', text)) | set(re.findall(r'\("(footage_[a-z]+)",', text)) - {
            'footage_person'
        }  # a field, not a finding
    return found


class Cards(unittest.TestCase):
    def test_new_issue_at_the_same_count(self):
        from dataclasses import replace

        original = cards.cards(RAW)[0]
        other = replace(original, who='Another person')
        self.assertEqual(cards.new_findings([original], [other]), [other])
        self.assertEqual(cards.new_findings([original], [original]), [])
        self.assertEqual(cards.new_findings([original], [original, original]), [original])
        self.assertEqual(
            cards.new_findings([replace(original, level='warn')], [replace(original, level='fail')])[0].level, 'fail'
        )

    @staticmethod
    def turned(*turns, count=None):
        """The cards of a report in which one person's limbs turn too fast: (part, frame, degrees), the worst first"""
        rows = [{'part': p, 'frame': f, 'deg': d} for p, f, d in turns]
        motion = {'jumps': [], 'snaps': [], 'turns': rows, 'turn_count': count or len(rows)}
        return cards.cards(
            {
                'findings': [{'id': 'limb_turn', 'level': 'fail', 'msg': 'p ...'}] if rows else [],
                'layers': {'geometry': {'characters': {'p': {'motion': motion}}}},
            }
        )

    def test_an_older_place_behind_the_repaired_one_is_not_new(self):
        before = self.turned(('左小臂', 9, 90), ('右小臂', 20, 80))
        after = self.turned(('右小臂', 20, 80))
        self.assertEqual(after[0].part, '右小臂')
        self.assertEqual(cards.new_findings(before, after), [])
        self.assertIsNone(cards.same_problem(before[0], after), 'the left forearm is repaired')

    def test_a_new_place_is_new_in_front_and_behind(self):
        before = self.turned(('左小臂', 9, 90))
        front, behind = self.turned(('右小腿', 9, 99)), self.turned(('左小臂', 9, 90), ('右小腿', 9, 70))
        self.assertEqual(cards.new_findings(before, front), front)
        self.assertEqual(cards.new_findings(before, behind), behind)
        self.assertEqual(cards.new_findings([], before), before)

    def test_the_same_problem_behind_a_worse_one(self):
        before = self.turned(('左小臂', 9, 90), ('右小臂', 20, 80))
        after = self.turned(('右小臂', 20, 80), ('左小臂', 9, 70))
        self.assertIs(cards.same_problem(before[0], after), after[0])
        self.assertEqual(cards.new_findings(before, after), [])

    def test_a_list_that_was_cut_short_blames_no_repair(self):
        before = self.turned(('左小臂', 9, 90), count=12)
        self.assertEqual(cards.new_findings(before, self.turned(('右小臂', 20, 80))), [])

    def test_a_joint_is_new_only_when_it_opened_further(self):
        def report(joint, **gaps):
            person = {
                'joints': {
                    'worst': {'joint': joint, 'excess_m': gaps[joint], 'frame': 5},
                    'joints': {k: {'max_excess_m': v} for k, v in gaps.items()},
                }
            }
            return cards.cards(
                {
                    'findings': [{'id': 'joint_gap', 'level': 'fail', 'msg': 'p ...'}],
                    'layers': {'geometry': {'characters': {'p': person}}},
                }
            )

        before = report('a', a=0.2, b=0.1)
        self.assertEqual(cards.new_findings(before, report('b', a=0.0, b=0.1)), [])
        self.assertEqual(len(cards.new_findings(before, report('b', a=0.0, b=0.15))), 1)

    def test_the_camera_shift_has_its_own_repair_and_words(self):
        made = cards.card({'id': 'shift_without_logo_crop', 'level': 'fail', 'msg': 'x'}, {})
        self.assertEqual((made.fix, made.frame), ('camera_shift', None))
        self.assertIn('shift', made.why[1])

    def test_a_failure_is_never_called_a_warning(self):
        for name in cards.DATA['cards']:
            made = cards.card({'id': name, 'level': 'fail', 'msg': 'x'}, {})
            said = ' '.join(pair[1] for pair in (made.text, made.why, *made.do))
            self.assertNotIn('does not stop the shot', said, name)
        warned = cards.card({'id': 'penetration', 'level': 'warn', 'msg': 'x'}, {})
        self.assertIn('does not stop the shot', warned.why[1])

    def test_the_words_for_a_failure_are_complete_in_both_languages(self):
        for entry in cards.DATA['shared'].values():
            for pair in [entry['why_fail'], *entry['do_fail']] if 'why_fail' in entry else []:
                self.assertTrue(re.search(r'[一-鿿]', pair[0]) and not re.search(r'[一-鿿]', pair[1]), pair)

    @unittest.skipUnless(QC.is_dir(), "needs the built tool: the client's checker is not in this repository")
    def test_every_finding_of_the_checker_has_a_card(self):
        ids = ids_in_checker()
        self.assertGreater(len(ids), 75)
        self.assertEqual(sorted(ids - set(cards.DATA['cards'])), [], 'finding ids without a card')
        self.assertEqual(sorted(set(cards.DATA['cards']) - ids), [], 'cards for ids the checker does not have')

    def test_every_card_is_complete_in_both_languages(self):
        for name, entry in {**cards.DATA['cards'], 'fallback': cards.DATA['fallback']}.items():
            words = {**cards.DATA['shared'].get(entry.get('same'), {}), **entry}
            self.assertIn(words['group'], cards.GROUPS, name)
            for pair in (words['title'], words['why'], *words['do'], *([words['what']] if 'what' in words else [])):
                self.assertEqual(len(pair), 2, name)
                self.assertTrue(re.search(r'[一-鿿]', pair[0]), f'{name}: {pair[0]}')
                self.assertTrue(pair[1] and not re.search(r'[一-鿿]', pair[1]), f'{name}: {pair[1]}')

    def test_the_same_words_are_shown_once(self):
        silent = [
            {'id': 'no_audio', 'level': level, 'msg': f'{name} 没有音轨'}
            for name, level in (('original', 'warn'), ('whitemodel', 'fail'), ('comparison', 'warn'))
        ]
        other = {'id': 'letterbox', 'level': 'warn', 'msg': 'original 有黑边'}
        (card, second), reports = cards.cards({'findings': [*silent, other]}), {'findings': silent}
        self.assertEqual((card.id, card.level, second.id), ('no_audio', 'fail', 'letterbox'))
        self.assertEqual(sorted(card.message.split('\n')), sorted(f['msg'] for f in silent))  # all under Details
        self.assertEqual(cards.new_findings(cards.cards(reports), cards.cards(reports)), [])

    def test_a_thing_is_called_what_the_screen_calls_it(self):
        there = [{'object': 'obj_09_auto_chair_0_leg0', 'height_above_floor_m': 0.05}]
        raw = {
            'findings': [{'id': 'object_floating', 'level': 'warn', 'msg': '...'}],
            'layers': {'geometry': {'static_objects': {'floating': there}}},
        }
        made = cards.cards(raw, called=lambda name: ['椅子', 'Chair'])[0]
        self.assertEqual(
            [made.object, made.text[0][:4], made.text[1][:8]], ['obj_09_auto_chair_0_leg0', '椅子 离', 'Chair is']
        )
        self.assertTrue(cards.cards(raw)[0].text[1].startswith('obj_09'))  # nobody here to ask

    def test_the_same_words_about_two_people_stay_two_cards(self):
        jump = {'jump_count': 1, 'jumps': [], 'snaps': [], 'turns': []}
        raw = {
            'findings': [{'id': 'person_jump', 'level': 'fail', 'msg': f'{who} jumps'} for who in ('a', 'b')],
            'layers': {'geometry': {'characters': {'a': {'motion': jump}, 'b': {'motion': jump}}}},
        }
        self.assertEqual([c.who for c in cards.cards(raw)], ['a', 'b'])

    def test_no_two_findings_have_the_same_words(self):
        """Else the same words could stand on two cards of one check"""
        said = {}
        for name, entry in cards.DATA['cards'].items():
            words = {**cards.DATA['shared'].get(entry.get('same'), {}), **entry}
            said.setdefault((words['title'][1], words['why'][1]), []).append(name)
        self.assertEqual([names for names in said.values() if len(names) > 1], [])

    def test_real_report_of_the_practice_shot(self):
        made = cards.cards(RAW, {'人物_A': 'Man in the red coat'})
        self.assertEqual(
            [(c.id, c.group) for c in made], [('contact', 'you'), ('floating', 'you'), ('alignment_unverified', 'eyes')]
        )
        first = made[0]
        self.assertEqual(
            (first.who, first.frame, first.frames, first.score_part, first.fix),
            ('人物_A', 38, [34, 35, 36, 37, 38], 'D2', 'feet_on_floor'),
        )
        self.assertIn('Man in the red coat is 10.4 cm above the floor', first.text[1])
        self.assertIn('34-38', first.text[1])
        self.assertEqual(cards.score(RAW), ([('D1', 5.0), ('D2', 2.0), ('D3', 5.0), ('D4', 4.0)], 2.0))

    def test_failures_first_then_what_costs_the_most_and_none_is_tucked_away(self):
        def find(name, level):
            return {'id': name, 'level': level, 'msg': name}

        raw = {
            'findings': [
                find('shot_cut', 'warn'),
                find('alignment_unverified', 'warn'),
                find('person_jump', 'warn'),
                find('limb_snap', 'warn'),
                find('scene_missing', 'fail'),
            ],
            'dimensions': {
                'D1': {'score': 4.0, 'findings': ['person_jump']},
                'D2': {'score': 2.0, 'findings': ['limb_snap']},
            },
        }
        made = cards.cards(raw)
        self.assertEqual(
            [c.id for c in made], ['scene_missing', 'limb_snap', 'person_jump', 'alignment_unverified', 'shot_cut']
        )
        self.assertEqual([cards.section(c) for c in made], ['fix', 'fix', 'fix', 'look', 'other'])
        self.assertEqual([cards.points_lost(c, raw) for c in made[1:3]], [3.0, 1.0])
        self.assertEqual(cards.points_lost(made[0], raw), 0.0, 'a card with no part of the score costs nothing')

    def test_places_come_from_the_fields(self):
        person = {
            'motion': {
                'jumps': [{'frame': 25, 'step_m': 1.2}],
                'snaps': [{'part': '左小臂', 'frame': 9, 'deg': 80}],
                'turns': [],
            },
            'foot_slide': {'worst': {'part': '左脚', 'frames': [3, 6]}},
            'penetration': {'worst': {'part': '头', 'object': 'wall', 'frame': 7}},
        }
        raw = {
            'layers': {
                'geometry': {
                    'characters': {'p': person},
                    'camera': {'jumps': [{'frame': 12, 'step_m': 0.8, 'step_deg': 3, 'camera': 'Cam'}]},
                }
            }
        }

        def make(i):
            return cards.card({'id': i, 'level': 'fail', 'msg': 'p ...'}, raw)

        self.assertEqual(
            (make('person_jump').frame, make('limb_snap').part, make('foot_slide').frames), (25, '左小臂', [3, 4, 5, 6])
        )
        self.assertIn('left forearm', make('limb_snap').text[1])
        self.assertEqual((make('penetration').object, make('penetration').frame), ('wall', 7))
        self.assertEqual((make('camera_jump').object, make('camera_jump').frame), ('Cam', 12))

    def test_unknown_or_changed_findings_are_never_hidden(self):
        made = cards.cards(
            {
                'findings': [
                    {'id': 'brand_new', 'level': 'warn', 'msg': 'xyz'},
                    {'id': 'contact', 'level': 'fail', 'msg': 'abc'},
                    {'id': 'odd', 'level': 'severe', 'msg': 'q'},
                ]
            }
        )
        self.assertEqual({c.id: c.text[1] for c in made}, {'brand_new': 'xyz', 'contact': 'abc', 'odd': 'q'})

    def test_frames_text(self):
        self.assertEqual(cards.frames_text([38, 37, 36, 12]), '12, 36-38')


if __name__ == '__main__':
    unittest.main()
