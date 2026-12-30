"""Load a boundary method without importing LibreOffice's unavailable native Python modules."""

import ast
import functools
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


@functools.cache
def _parsed(path: str) -> ast.Module:
    """The source at `path`, parsed once: parsing `uno_list.py` takes about 50 ms, and tests load
    from it for each of thousands of simulated lists. Callers must not change the tree."""
    return ast.parse((ROOT / path).read_text(encoding="utf-8"))


def method(path: str, owner: str, name: str, namespace: dict[str, Any]) -> Any:
    tree = _parsed(path)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
    node = next(
        node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, "exec"), namespace)
    return namespace[name]


def source_class(path: str, name: str, namespace: dict[str, Any]) -> Any:
    """Load a whole module-level class the same way, with its globals supplied in `namespace`."""
    tree = _parsed(path)
    node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, "exec"), namespace)
    return namespace[name]


def function(path: str, name: str, namespace: dict[str, Any]) -> Any:
    """Load a module-level function the same way, with its globals supplied in `namespace`."""
    tree = _parsed(path)
    node = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, "exec"), namespace)
    return namespace[name]


def constant(path: str, name: str) -> Any:
    """The literal value of a module-level assignment, such as a calibration's time limits."""
    tree = _parsed(path)
    node = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    )
    return ast.literal_eval(node.value)


# `com.sun.star.datatransfer.dnd.DNDConstants`, as LibreOffice's IDL defines them.
DND_CONSTANTS = {
    "ACTION_NONE": 0,
    "ACTION_COPY": 1,
    "ACTION_MOVE": 2,
    "ACTION_COPY_OR_MOVE": 3,
    "ACTION_LINK": 4,
    "ACTION_DEFAULT": -128,
}


def dnd_constant(path: str, name: str) -> int:
    """A module-level assignment built from `DNDConstants`, evaluated with the IDL's values."""
    tree = _parsed(path)
    node = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
    )
    prefix = "com.sun.star.datatransfer.dnd.DNDConstants."

    def by_name(full: str) -> int:
        assert full.startswith(prefix), full
        return DND_CONSTANTS[full.removeprefix(prefix)]

    def cast(kind: object, value: object) -> object:
        return value

    namespace: dict[str, object] = {
        "cast": cast,
        "uno": SimpleNamespace(getConstantByName=by_name),
    }
    return eval(compile(ast.Expression(node.value), path, "eval"), namespace)
