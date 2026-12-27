"""Each text key is written once: a key in two tables, or twice in one dict literal, silently drops one of the wordings"""

import ast
from pathlib import Path
import re
import unittest

from model3d_studio import texts

ADDON = Path(texts.__file__).resolve().parents[1]


def literal_keys(file):
    """(key, line) of every string key of every dict literal in the file, one list per dict"""
    tree = ast.parse(file.read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            yield [(k.value, k.lineno) for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]


class OneWording(unittest.TestCase):
    def test_no_key_twice_in_one_dict(self):
        twice = []
        for file in sorted(ADDON.glob('texts/*.py')):
            for keys in literal_keys(file):
                seen = {}
                for key, line in keys:
                    if key in seen:
                        twice.append(f'{key} ({file.name}:{seen[key]} and :{line})')
                    seen[key] = line
        self.assertEqual(twice, [])

    def test_no_key_in_two_tables(self):
        tables = {}
        for file in sorted(ADDON.glob('texts/*.py')):
            tree = ast.parse(file.read_text(encoding='utf-8'))
            for node in tree.body:
                if (
                    isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == 'TEXTS' for t in node.targets)
                    and isinstance(node.value, ast.Dict)
                ):
                    for k in node.value.keys:
                        if isinstance(k, ast.Constant):
                            tables.setdefault(k.value, []).append(file.name)
        self.assertEqual({k: v for k, v in tables.items() if len(v) > 1}, {})

    def test_merge_raises_on_a_duplicate(self):
        with self.assertRaises(KeyError) as caught:
            texts.merge({'a': ('甲', 'A')}, {'b': ('乙', 'B')}, {'a': ('丙', 'C')})
        self.assertIn('a', str(caught.exception))
        self.assertEqual(texts.merge({'a': 1}, {'b': 2}), {'a': 1, 'b': 2})

    def test_useful_wordings_kept(self):
        texts.choose('en')
        try:
            self.assertIn('Room', texts.t('nothing_under'))
            self.assertEqual(texts.t('check_work'), 'Final check')
            self.assertNotIn('{zip}', texts.t('zip_where'))
        finally:
            texts.choose('zh')


# words of screens and buttons that are gone: a message that names one sends the tasker looking for something that is not there
RETIRED = (
    '检查我的工作',
    '快速检查',
    '完整检查',
    '卡住了？',
    '协调员',
    '组长',
    '以前的版本',
    'Check my work',
    'Quick check',
    'Full check',
    'Stuck?',
    'Team leader',
    'Earlier versions',
)


def spoken(file):
    """(text, line) of every string of a module but its docstrings"""
    tree = ast.parse(file.read_text(encoding='utf-8'))
    notes = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in notes:
            yield node.value, node.lineno


def calls(file):
    """Every call of a module: (name of the function, the node)"""
    for node in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
        if isinstance(node, ast.Call):
            f = node.func
            yield (f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ''), node


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def table(file, name):
    """A dict of literals at the top of a module, as {key: value or None}"""
    for node in ast.parse(file.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(x, ast.Name) and x.id == name for x in node.targets):
            return {literal(k): literal(v) for k, v in zip(node.value.keys, node.value.values)}
    raise KeyError(name)


class Words(unittest.TestCase):
    def test_no_retired_name(self):
        texts_ = [(text, f'{file.name}:{line}') for file in ADDON.rglob('*.py') for text, line in spoken(file)]
        texts_.append(((ADDON / 'cards.json').read_text(encoding='utf-8'), 'cards.json'))
        found = [f'{word}  {where}' for text, where in texts_ for word in RETIRED if word.lower() in text.lower()]
        self.assertEqual(found, [])

    def test_every_question_says_what_changes_and_what_is_kept(self):
        for key in [k for k in texts.TEXTS if k.startswith('ask_') and k.endswith('_go')]:
            base = key[:-3]
            self.assertIn(base, texts.TEXTS)
            zh, en = texts.TEXTS[base + '_about']
            self.assertTrue('改变：' in zh and '保留：' in zh, base)
            self.assertTrue('Changes:' in en and 'Kept:' in en, base)


class SameWords(unittest.TestCase):
    """A shot is called the same in the Studio window and in Blender: with two names for one state people look for a difference"""

    def test_how_far_a_shot_is(self):
        js = (Path(__file__).resolve().parents[1] / 'app/window/words.js').read_text(
            'utf-8'
        )  # the built tool has no window
        found = re.findall(r"status: \{ (.*?) \}, fromReview: '(.*?)'", js)
        self.assertEqual(len(found), 2)
        for (states, fix), at in zip(found, (0, 1)):
            window = dict(re.findall(r"(\w+): '(.*?)'", states), fix=fix)
            self.assertEqual(set(window), {'new', 'working', 'problems', 'ready', 'broken', 'fix'})
            self.assertEqual({key: texts.TEXTS[key][at] for key in window}, window)


class Lists(unittest.TestCase):
    def test_every_choice_of_a_list_has_words(self):
        """Their names are made while drawing (list + '_' + choice), so a search for unused texts does not see them"""
        file, groups = ADDON / 'ui/work_buttons.py', ()
        for x in ast.parse(file.read_text('utf-8')).body:
            if isinstance(x, ast.Assign) and getattr(x.targets[0], 'id', '') == 'MODEL_GROUPS':
                groups = ast.literal_eval(x.value)
        wanted = []
        for name, node in calls(file):
            if name == '_list':
                keys = node.args[1]
                wanted += [
                    f'{literal(node.args[0])}_{key}'
                    for key in (groups if isinstance(keys, ast.Name) else ast.literal_eval(keys))
                ]
        self.assertGreater(len(wanted), 10)
        self.assertEqual([key for key in wanted if key not in texts.TEXTS], [])


class Targets(unittest.TestCase):
    """A button leads to something that is there"""

    def setUp(self):
        self.pages = set(table(ADDON / 'ui/ui_pages.py', 'PAGES'))
        self.opens = table(ADDON / 'ui/ui_parts.py', 'PAGE_OF')

    def test_every_page_is_there(self):
        wrong = []
        for file in ADDON.rglob('*.py'):
            for name, node in calls(file):
                arg = [literal(a) for a in node.args]
                if name == 'act' and len(arg) > 3 and arg[2] == 'page':
                    target = arg[3]
                elif name == 'pages' and len(node.args) > 1 and isinstance(node.args[1], ast.Tuple):
                    for key in map(literal, node.args[1].elts):
                        if key and self.opens.get(key, key) not in self.pages:
                            wrong.append(f'{key} {file.name}:{node.lineno}')
                    continue
                elif name == '_to_work' and len(arg) > 1:
                    target = arg[1]
                else:
                    continue
                if target and target not in self.pages:
                    wrong.append(f'{target} {file.name}:{node.lineno}')
        self.assertEqual(wrong + [v for v in self.opens.values() if v not in self.pages], [])

    def test_every_do_is_there_and_has_a_tip_or_a_plain_name(self):
        known, wrong = set(table(ADDON / 'ui/ui_ops.py', 'DO')), []
        for file in ADDON.glob('ui/*.py'):
            for name, node in calls(file):
                what = literal(node.args[2]) if name == 'do' and len(node.args) > 2 else None
                if what and what not in known:
                    wrong.append(f'{what} {file.name}:{node.lineno}')
        self.assertEqual(wrong, [])
        gone = [k for k in texts.TEXTS if k.startswith('tip_do_') and k[7:] not in known]
        self.assertEqual(gone, [])

    def test_every_button_of_the_desk_has_a_tip(self):
        missing = set()
        for file in ADDON.rglob('*.py'):
            for name, node in calls(file):
                action = literal(node.args[1]) if name == 'op' and len(node.args) > 1 else None
                if action and 'tip_desk_' + action not in texts.TEXTS:
                    missing.add(f'{action} {file.name}:{node.lineno}')
        self.assertEqual(sorted(missing), [])


if __name__ == '__main__':
    unittest.main()
