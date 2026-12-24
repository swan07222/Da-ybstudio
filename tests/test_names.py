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


def modules():
    """{'flow.flow_app': its tree}; a folder's __init__.py is the folder's name, the add-on's own is ''"""
    out = {}
    for file in ADDON.rglob('*.py'):
        rel = file.relative_to(ADDON).with_suffix('')
        if rel.parts[0] == 'in_blender':
            continue  # programs of their own, not imported
        parts = rel.parts[:-1] if rel.name == '__init__' else rel.parts
        out['.'.join(parts)] = ast.parse(file.read_text('utf-8'))
    out['packcheck'] = ast.parse((STUDIO / 'shared/packcheck.py').read_text('utf-8'))
    return out


FOLDERS = {f.parent.name for f in ADDON.glob('*/__init__.py')}


def source(module, node):
    """The module or folder a `from ... import` names, as modules() calls it"""
    here = module.split('.') if module in FOLDERS else module.split('.')[:-1]
    here = here[: len(here) - (node.level - 1)]
    return '.'.join([x for x in here if x] + ([node.module] if node.module else []))


def imported(module, tree, trees):
    """{the name used here: the module it is}"""
    used = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.level:
            for a in n.names:
                name = '.'.join(x for x in (source(module, n), a.name) if x)
                if name in trees:
                    used[a.asname or a.name] = name
    return used


class Names(unittest.TestCase):
    def test_every_name_taken_from_a_module_is_there(self):
        trees = modules()
        have = {name: defined(tree) for name, tree in trees.items()}
        missing = set()
        for module, tree in trees.items():
            used = imported(module, tree, trees)
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and n.level:
                    base = source(module, n)
                    if base not in trees:
                        missing.add(f'{module}: {base}')
                        continue
                    for a in n.names:
                        if a.name not in have[base] and '.'.join(x for x in (base, a.name) if x) not in trees:
                            missing.add(f'{module}: {base}.{a.name}')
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

    def test_no_file_has_the_name_of_something_in_its_folder(self):
        """Importing work/preview.py would put the module where the function work.preview was"""
        trees = modules()
        for folder in FOLDERS:
            files = {name.split('.')[1] for name in trees if name.startswith(folder + '.')}
            own = {n.name for n in trees[folder].body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
            self.assertEqual(files & own, set(), folder)

    def test_no_argument_hides_the_module_that_is_meant(self):
        """def preview(work): work.camera_rest() asks the argument, not the module work"""
        trees = modules()
        tops = {
            name: {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
            | {(a.asname or a.name) for n in tree.body if isinstance(n, ast.ImportFrom) for a in n.names}
            for name, tree in trees.items()
        }
        hidden = []
        for module, tree in trees.items():
            used = imported(module, tree, trees)
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.Lambda))]:
                own = {x.arg for x in ast.walk(fn.args) if isinstance(x, ast.arg)}
                own |= {x.id for x in ast.walk(fn) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
                for n in ast.walk(fn):
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in own & set(used):
                        if n.attr in tops[used[n.value.id]]:
                            hidden.append(f'{module}:{n.lineno} {n.value.id}.{n.attr}')
        self.assertEqual(sorted(set(hidden)), [])


if __name__ == '__main__':
    unittest.main()
