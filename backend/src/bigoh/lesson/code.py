"""Static analysis of an approach's `class Solution` code.

This only parses the code with `ast`; it never executes it. Executing solution
code happens only inside the sandbox.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass(frozen=True)
class SolutionInfo:
    methods: dict[str, tuple[str, ...]]
    """Method name → parameter names (without `self`), for every method of Solution."""

    statement_lines: frozenset[int]
    """1-based lines that start a statement inside a Solution method.

    These are the lines that produce `line` events under sys.settrace, so they are
    the only lines a beat may anchor to.
    """

    names: frozenset[str]
    """Every variable or parameter name used anywhere in the code."""


class SolutionCodeError(ValueError):
    pass


def analyze_solution(code: str) -> SolutionInfo:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise SolutionCodeError(f"code does not parse: {e.msg} (line {e.lineno})") from e

    solution = next(
        (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Solution"),
        None,
    )
    if solution is None:
        raise SolutionCodeError("code must define `class Solution` at the top level")

    methods: dict[str, tuple[str, ...]] = {}
    lines: set[int] = set()
    for node in solution.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        params = [a.arg for a in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)]
        methods[node.name] = tuple(params[1:])  # drop self
        for stmt in node.body:
            lines.update(n.lineno for n in ast.walk(stmt) if isinstance(n, ast.stmt))

    if not methods:
        raise SolutionCodeError("class Solution has no methods")

    names: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.arg):
            names.add(n.arg)

    return SolutionInfo(methods=methods, statement_lines=frozenset(lines), names=frozenset(names))


def entry_method(code: str, example_keys: list[str] | tuple[str, ...]) -> str:
    """The Solution method whose parameters are exactly the example's keys."""
    want = sorted(example_keys)
    for name, params in analyze_solution(code).methods.items():
        if sorted(params) == want:
            return name
    raise SolutionCodeError(f"no Solution method takes exactly {want}")
