"""Compare public graph methods in the installed wheel and its type stub."""
import ast
from importlib.resources import files
import abmseed

stub = ast.parse(files('abmseed').joinpath('__init__.pyi').read_text())
classes = {node.name: node for node in stub.body if isinstance(node, ast.ClassDef)}
for name in ('Graph', 'DirectedGraph'):
    cls = classes[name]
    typed = {node.name for node in cls.body if isinstance(node, ast.FunctionDef) and not node.name.startswith('_')}
    actual = {name for name in dir(getattr(abmseed, name)) if not name.startswith('_')}
    assert typed == actual, (name, typed, actual)
print('Python graph stub names match runtime')
