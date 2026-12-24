"""The guide says what is on the screen: a name in quotes is a text of the add-on or of the window, names that were given up are
gone, and the pages are the ones guide-src/make_guide.py makes. Needs no Blender."""

import ast
import html
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / 'guide'
# In quotes, but not a text of ours: Windows' own words and our words that are put together in installer.nsh
OTHER = {'显示更多选项', 'Show more options'}
# Button and page names of earlier versions, and other words for the owner and the coordinator
RETIRED = [
    'Quick check',
    'Check my work',
    'full check',
    'Earlier versions',
    'Precision',
    'YBstudio',
    'Model3D Studio',
    'Start Ybtianke',
    'Choose page',
    'Copy to USB',
    'Stuck?',
    'team leader',
    'unencrypted',
    '快速检查',
    '检查我的工作',
    '完整检查',
    '以前的版本',
    '卡住了',
    '优盘',
    'U 盘',
    '组长',
    '协调员',
    '不加密',
]
QUOTED = re.compile('“([^”]+)”')


def generator():
    spec = importlib.util.spec_from_file_location('make_guide', ROOT / 'guide-src/make_guide.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def screen_words():
    """Every text of the add-on, the window, its menus and its installer. Read as source, so that Electron is not needed"""
    words = set()
    for file in (ROOT / 'addon/model3d_studio').glob('texts/*.py'):
        for node in ast.walk(ast.parse(file.read_text('utf-8'))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                words.add(plain(node.value))
    for file in (p for p in (ROOT / 'app').rglob('*') if p.suffix in {'.js', '.html', '.nsh'}):
        text = file.read_text('utf-8')
        for one in re.findall(r"'((?:[^'\\\n]|\\.)*)'|\"([^\"\n]*)\"|>([^<>\n]+)<", text):
            words.add(plain(next(filter(None, one), '').replace("\\'", "'")))
    return words


def plain(text):
    """Without the menu letter and the dots of a menu item: 文件(&F) and &File are the names people read"""
    return re.sub(r'\(&\w\)|&(?=\w)', '', text).strip().rstrip('…').strip()


class Guide(unittest.TestCase):
    def setUp(self):
        self.make = generator()

    def said(self):
        for zh, en, items in self.make.SECTIONS:
            for text in (zh, en, *(t for _, *both in items for t in both)):
                yield text

    def test_quoted_names_are_on_the_screen(self):
        known = screen_words() | OTHER | {t for zh, en, _ in self.make.SECTIONS for t in (zh, en)}
        missing = sorted(
            {
                q
                for text in self.said()
                for q in QUOTED.findall(text)
                if any(plain(p) not in known for p in q.split(' > '))
            }
        )
        self.assertEqual(missing, [])

    def test_both_languages_quote_the_same_number_of_names(self):
        uneven = [
            en
            for *_, items in self.make.SECTIONS
            for _, zh, en in items
            if len(QUOTED.findall(zh)) != len(QUOTED.findall(en))
        ]
        self.assertEqual(uneven, [])

    def test_retired_names_are_gone(self):
        for name in ('guide-zh.html', 'guide-en.html'):
            text = re.sub(r'<[^>]+>', ' ', (GUIDE / name).read_text('utf-8'))
            self.assertEqual([w for w in RETIRED if w.lower() in html.unescape(text).lower()], [], name)

    def test_the_pages_are_the_generated_ones(self):
        """After a change of SECTIONS or of the version: python guide-src/make_guide.py"""
        for lang in ('zh', 'en'):
            self.assertEqual((GUIDE / f'guide-{lang}.html').read_text('utf-8'), self.make.page(lang), lang)

    def test_every_picture_is_there(self):
        for lang in ('zh', 'en'):
            for src in re.findall(r'src="([^"]+)"', (GUIDE / f'guide-{lang}.html').read_text('utf-8')):
                self.assertTrue((GUIDE / src).is_file(), src)


if __name__ == '__main__':
    unittest.main()
