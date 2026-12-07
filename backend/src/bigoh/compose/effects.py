"""Line effects: what a line *looks at*, which a state diff can't show.

`if need in seen:` changes no variable, so diffing snapshots never shows the
lookup that makes Two Sum work. This module reads the code's AST (it never runs
it) and finds, per line, membership tests against bound maps/sets and
subscript reads of bound arrays. The composer evaluates them against the
snapshot at that line, so hits, misses and indices still come from execution.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any

from bigoh.lesson import Binding
from bigoh.trace.diff import is_map, is_set, map_items, set_items


@dataclass(frozen=True)
class Lookup:
    container: str  # bound hashmap or set
    key: str | int  # a bound variable name, or a constant
    key_is_var: bool
    negated: bool  # `not in`


@dataclass(frozen=True)
class Read:
    array: str  # bound array or string
    index_var: str | None  # bound variable used as the index, or None for a constant
    offset: int  # arr[i + 1] → offset 1; arr[3] → index_var None, offset 3


Effect = Lookup | Read


def line_effects(code: str, bindings: list[Binding]) -> dict[int, list[Effect]]:
    """Effects of each 1-based line. Compound statements only contribute their header."""
    views = {b.var: b.view for b in bindings}
    effects: dict[int, list[Effect]] = {}
    for stmt in ast.walk(ast.parse(code)):
        if not isinstance(stmt, ast.stmt):
            continue
        for node in _header_nodes(stmt):
            for sub in ast.walk(node):
                eff = _effect(sub, views)
                if eff is not None and eff not in effects.setdefault(stmt.lineno, []):
                    effects[stmt.lineno].append(eff)
    return effects


def _header_nodes(stmt: ast.stmt) -> list[ast.AST]:
    """The parts of a statement that run on its own line (not nested bodies)."""
    match stmt:
        case ast.If() | ast.While():
            return [stmt.test]
        case ast.For():
            return [stmt.iter]
        case ast.FunctionDef() | ast.ClassDef() | ast.AsyncFunctionDef():
            return []
        case ast.With():
            return [item.context_expr for item in stmt.items]
        case ast.Try():
            return []
        case _:
            return [stmt]


def _effect(node: ast.AST, views: dict[str, str]) -> Effect | None:
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op, right = node.ops[0], node.comparators[0]
        if (
            isinstance(op, (ast.In, ast.NotIn))
            and isinstance(right, ast.Name)
            and views.get(right.id) in ("hashmap", "set")
        ):
            left = node.left
            if isinstance(left, ast.Name):
                return Lookup(right.id, left.id, True, isinstance(op, ast.NotIn))
            if isinstance(left, ast.Constant) and isinstance(left.value, (int, str)):
                return Lookup(right.id, left.value, False, isinstance(op, ast.NotIn))
    if (
        isinstance(node, ast.Subscript)
        and isinstance(node.ctx, ast.Load)  # writes show up as CellSet ops instead
        and isinstance(node.value, ast.Name)
        and views.get(node.value.id) in ("array", "string")
    ):
        return _read(node.value.id, node.slice)
    return None


def _read(array: str, index: ast.expr) -> Read | None:
    if isinstance(index, ast.Name):
        return Read(array, index.id, 0)
    if isinstance(index, ast.Constant) and isinstance(index.value, int):
        return Read(array, None, index.value)
    if (
        isinstance(index, ast.BinOp)
        and isinstance(index.left, ast.Name)
        and isinstance(index.right, ast.Constant)
        and isinstance(index.right.value, int)
        and isinstance(index.op, (ast.Add, ast.Sub))
    ):
        sign = 1 if isinstance(index.op, ast.Add) else -1
        return Read(array, index.left.id, sign * index.right.value)
    return None


def resolve_read(read: Read, snapshot: dict[str, Any]) -> int | None:
    """The concrete index a Read touches in this snapshot, if it's knowable and in range."""
    if read.index_var is None:
        idx = read.offset
    else:
        base = snapshot.get(read.index_var)
        if not isinstance(base, int) or isinstance(base, bool):
            return None
        idx = base + read.offset
    seq = snapshot.get(read.array)
    if not isinstance(seq, (list, str)):
        return None
    return idx if 0 <= idx < len(seq) else None  # pyright: ignore[reportUnknownArgumentType]


def resolve_lookup(lookup: Lookup, snapshot: dict[str, Any]) -> tuple[Any, bool] | None:
    """(key, hit) for this snapshot, or None if the key isn't a recorded variable."""
    if lookup.key_is_var:
        if lookup.key not in snapshot:
            return None
        key = snapshot[lookup.key]  # pyright: ignore[reportArgumentType]
    else:
        key = lookup.key
    container = snapshot.get(lookup.container)
    if is_map(container):
        keys = [k for k, _ in map_items(container)]
    elif is_set(container):
        keys = set_items(container)
    else:
        return None
    return key, key in keys
