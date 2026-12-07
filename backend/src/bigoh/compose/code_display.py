"""Presentation-only rewrites of solution code. Line numbers never change."""

from __future__ import annotations

import ast


def compact_signatures(code: str) -> str:
    """Drop type annotations from one-line `def` signatures.

    LeetCode signatures (`def twoSum(self, nums: list[int], target: int) -> list[int]:`)
    are the widest line by far and would shrink the whole code panel. Only plain
    positional parameters are rewritten; anything else is left exactly as written.
    """
    lines = code.split("\n")
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, ast.FunctionDef):
            continue
        args = node.args
        if args.posonlyargs or args.vararg or args.kwonlyargs or args.kwarg or args.defaults:
            continue
        if node.decorator_list or not node.body or node.body[0].lineno == node.lineno:
            continue
        line = lines[node.lineno - 1]
        if not line.rstrip().endswith(":") or any(a.lineno != node.lineno for a in args.args):
            continue  # multi-line signature or a trailing comment: leave it alone
        indent = line[: len(line) - len(line.lstrip())]
        params = ", ".join(a.arg for a in args.args)
        lines[node.lineno - 1] = f"{indent}def {node.name}({params}):"
    return "\n".join(lines)
