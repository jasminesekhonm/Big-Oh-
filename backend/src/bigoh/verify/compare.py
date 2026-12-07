"""Output equality under a lesson's compare mode. Pure."""

from __future__ import annotations

import json
import math
from typing import Any, Literal

Mode = Literal["exact", "unordered", "float", "checker"]
FLOAT_TOL = 1e-5


def equal(a: Any, b: Any, mode: Mode) -> bool:
    if mode == "unordered" and isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and sorted(map(_key, a)) == sorted(map(_key, b))  # pyright: ignore[reportUnknownArgumentType]
    return _eq(a, b, FLOAT_TOL if mode == "float" else 0.0)


def _eq(a: Any, b: Any, tol: float) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b  # True must not equal 1
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if tol == 0.0:
            return a == b
        return math.isclose(a, b, rel_tol=tol, abs_tol=tol)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_eq(x, y, tol) for x, y in zip(a, b, strict=True))  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k], tol) for k in a)  # pyright: ignore[reportUnknownVariableType]
    return type(a) is type(b) and bool(a == b)  # pyright: ignore[reportUnknownArgumentType]


def _key(x: Any) -> str:
    """A total order for mixed JSON values (sorting [[1,2],[0,3]] or ["b","a"])."""
    return json.dumps(x, sort_keys=True)
