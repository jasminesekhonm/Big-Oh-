"""Turn two trace snapshots into semantic operations the composer can animate.

Snapshots use the recorder's encoding: maps are {"__map__": [[k, v], ...]} and
sets are {"__set__": [...]}. Which operations a change becomes depends on the
binding's view: the same list change is a CellSet on an array and a Push on a stack.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

from bigoh.lesson import Binding

_MISSING: Any = object()


@dataclass(frozen=True)
class Bind:
    """A bound variable first appears (or reappears) with this value."""

    var: str
    value: Any


@dataclass(frozen=True)
class Unbind:
    var: str


@dataclass(frozen=True)
class Rebind:
    """The value changed in a way no finer operation describes."""

    var: str
    value: Any


@dataclass(frozen=True)
class PointerMove:
    var: str
    frm: int
    to: int


@dataclass(frozen=True)
class ScalarSet:
    var: str
    value: Any


@dataclass(frozen=True)
class CellSet:
    var: str
    index: int | tuple[int, int]
    value: Any


@dataclass(frozen=True)
class Swap:
    var: str
    i: int
    j: int


@dataclass(frozen=True)
class MapPut:
    """Also used for set additions, with value None."""

    var: str
    key: Any
    value: Any


@dataclass(frozen=True)
class MapDel:
    var: str
    key: Any


@dataclass(frozen=True)
class Push:
    var: str
    value: Any


@dataclass(frozen=True)
class Pop:
    var: str
    front: bool = False  # True for a queue's popleft


Op = (
    Bind | Unbind | Rebind | PointerMove | ScalarSet | CellSet | Swap | MapPut | MapDel | Push | Pop
)


def map_items(v: Any) -> list[tuple[Any, Any]]:
    """Items of an encoded map, in insertion order. Keys that are lists become tuples."""
    return [(_hashable(k), val) for k, val in v["__map__"]]


def set_items(v: Any) -> list[Any]:
    return [_hashable(k) for k in v["__set__"]]


def is_map(v: Any) -> bool:
    return isinstance(v, dict) and "__map__" in v


def is_set(v: Any) -> bool:
    return isinstance(v, dict) and "__set__" in v


def _is_index(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _hashable(k: Any) -> Any:
    if isinstance(k, list):
        return tuple(_hashable(x) for x in cast(list[Any], k))
    return k


def diff(prev: dict[str, Any], nxt: dict[str, Any], bindings: list[Binding]) -> list[Op]:
    ops: list[Op] = []
    for b in bindings:
        a = prev.get(b.var, _MISSING)
        c = nxt.get(b.var, _MISSING)
        if a == c:
            continue
        if a is _MISSING:
            ops.append(Bind(b.var, c))
        elif c is _MISSING:
            ops.append(Unbind(b.var))
        else:
            ops.extend(_changed(b, a, c))
    return ops


def _changed(b: Binding, a: Any, c: Any) -> list[Op]:
    v = b.var
    match b.view:
        case "pointer":
            if _is_index(a) and _is_index(c):
                return [PointerMove(v, a, c)]
            return [Rebind(v, c)]
        case "scalar":
            return [ScalarSet(v, c)]
        case "array" | "string":
            return _sequence(v, a, c)
        case "stack" | "queue":
            return _stack(v, a, c)
        case "hashmap" if is_map(a) and is_map(c):
            return _map(v, dict(map_items(a)), dict(map_items(c)))
        case "set" if is_set(a) and is_set(c):
            return _set(v, set_items(a), set_items(c))
        case "grid":
            return _grid(v, a, c)
        case _:
            return [Rebind(v, c)]


def _sequence(v: str, a: Any, c: Any) -> list[Op]:
    if not (isinstance(a, (list, str)) and isinstance(c, (list, str))):
        return [Rebind(v, c)]
    old, new = cast(Sequence[Any], a), cast(Sequence[Any], c)
    if len(old) == len(new):
        changed = [i for i in range(len(old)) if old[i] != new[i]]
        if len(changed) == 2:
            i, j = changed
            if old[i] == new[j] and old[j] == new[i]:
                return [Swap(v, i, j)]
        return [CellSet(v, i, new[i]) for i in changed]
    if len(new) > len(old) and new[: len(old)] == old:
        return [Push(v, x) for x in new[len(old) :]]
    return [Rebind(v, c)]


def _stack(v: str, a: Any, c: Any) -> list[Op]:
    if not (isinstance(a, list) and isinstance(c, list)):
        return [Rebind(v, c)]
    old, new = cast(list[Any], a), cast(list[Any], c)
    if len(new) > len(old) and new[: len(old)] == old:
        return [Push(v, x) for x in new[len(old) :]]
    if len(new) < len(old) and old[: len(new)] == new:
        return [Pop(v) for _ in range(len(old) - len(new))]
    if len(new) < len(old) and old[len(old) - len(new) :] == new:
        return [Pop(v, front=True) for _ in range(len(old) - len(new))]
    return [Rebind(v, c)]


def _map(v: str, a: dict[Any, Any], c: dict[Any, Any]) -> list[Op]:
    ops: list[Op] = [MapPut(v, k, val) for k, val in c.items() if k not in a or a[k] != val]
    ops += [MapDel(v, k) for k in a if k not in c]
    return ops


def _set(v: str, old: list[Any], new: list[Any]) -> list[Op]:
    ops: list[Op] = [MapPut(v, k, None) for k in new if k not in old]
    ops += [MapDel(v, k) for k in old if k not in new]
    return ops


def _rows(x: Any) -> list[list[Any]] | None:
    if not isinstance(x, list):
        return None
    rows = cast(list[Any], x)
    return cast(list[list[Any]], rows) if all(isinstance(r, list) for r in rows) else None


def _grid(v: str, a: Any, c: Any) -> list[Op]:
    old, new = _rows(a), _rows(c)
    if (
        old is None
        or new is None
        or len(old) != len(new)
        or any(len(ro) != len(rn) for ro, rn in zip(old, new, strict=True))
    ):
        return [Rebind(v, c)]
    return [
        CellSet(v, (r, col), new[r][col])
        for r in range(len(old))
        for col in range(len(old[r]))
        if old[r][col] != new[r][col]
    ]
