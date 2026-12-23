"""Every `module.name` and `from .module import name` in the add-on names something that module has. Most of the add-on runs
only inside Blender, so a name lost when a module is split would otherwise show up as a panel that no longer draws."""

import ast
from pathlib import Path
import unittest

STUDIO = Path(__file__).resolve().parents[1]
ADDON = STUDIO / 'addon/model3d_studio'


def defined(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Store):
            out.add(n.id if isinstance(n, ast.Name) else n.attr)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out |= {(a.asname or a.name).split('.')[0] for a in n.names}
        elif isinstance(n, ast.Global):
            out |= set(n.names)
    return out


class Names(unittest.TestCase):
    def test_every_name_taken_from_a_module_is_there(self):
        trees = {f.stem: ast.parse(f.read_text('utf-8')) for f in ADDON.glob('*.py')}
        trees['packcheck'] = ast.parse((STUDIO / 'shared/packcheck.py').read_text('utf-8'))
        have = {name: defined(tree) for name, tree in trees.items()}
        missing = set()
        for module, tree in trees.items():
            used = {}
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and n.level == 1 and not n.module:
                    used.update({a.asname or a.name: a.name for a in n.names if a.name in trees})
                elif isinstance(n, ast.ImportFrom) and n.level == 1 and n.module in trees:
                    missing |= {f'{module}: {n.module}.{a.name}' for a in n.names if a.name not in have[n.module]}
            # a local variable or argument of the same name is not the module
            local = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            local |= {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
            for n in ast.walk(tree):
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and isinstance(n.ctx, ast.Load):
                    name = n.value.id
                    if name in used and name not in local and n.attr not in have[used[name]]:
                        if not n.attr.startswith('__'):
                            missing.add(f'{module}: {name}.{n.attr}')
        self.assertEqual(sorted(missing), [])


if __name__ == '__main__':
    unittest.main()
