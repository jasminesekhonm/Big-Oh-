"""Build primitives for bindings and place them so nothing moves for the whole trace.

The whole trace is known before anything is drawn, so each slot is sized by
building a probe primitive from the largest value its variable ever takes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast

import numpy as np
from manim import UL, VGroup

from bigoh.lesson import Binding
from bigoh.trace.diff import is_map, is_set, map_items, set_items
from bigoh.visuals.array import ArrayView
from bigoh.visuals.grid import GridView
from bigoh.visuals.hashmap import HashMapView, SetView
from bigoh.visuals.pointer import TIER_OFFSET, Lane, PointerView
from bigoh.visuals.scalar import ScalarView
from bigoh.visuals.text import Value

POINTER_MARGIN = 0.95  # room for a pointer lane above or below an array
GAP = 0.5


@dataclass(frozen=True)
class Region:
    left: float
    right: float
    top: float
    bottom: float

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.top - self.bottom


@dataclass(frozen=True)
class Slot:
    corner: np.ndarray  # upper-left corner of the view (pointer margins excluded)
    scale: float


def display(value: Any) -> Value:
    """An encoded trace value as something a ScalarView can print."""
    if isinstance(value, (int, float, str, bool)) or value is None:
        return value
    if is_map(value):
        inner = ", ".join(f"{k}: {v}" for k, v in map_items(value))
        return "{" + inner + "}"
    if is_set(value):
        return "{" + ", ".join(str(k) for k in set_items(value)) + "}"
    if isinstance(value, dict) and "__repr__" in value:
        return str(cast(dict[str, Any], value)["__repr__"])
    return str(cast(object, value))


SUPPORTED_VIEWS: tuple[str, ...] = (
    "array",
    "string",
    "pointer",
    "hashmap",
    "set",
    "grid",
    "scalar",
)
"""Binding views the composer can draw today (the planner may use only these)."""


def make_view(b: Binding, value: Any) -> VGroup:
    """The primitive for a non-pointer binding holding `value`."""
    label = b.label or b.var
    match b.view:
        case "array" if isinstance(value, list):
            return ArrayView([display(v) for v in cast(list[Any], value)], label=label)
        case "string" if isinstance(value, str):
            return ArrayView(list(value), label=label)
        case "hashmap" if is_map(value):
            return HashMapView({k: display(v) for k, v in map_items(value)}, label=label)
        case "set" if is_set(value):
            return SetView(list(set_items(value)), label=label)
        case "grid" if _is_grid(value):
            rows = cast(list[list[Any]], value)
            return GridView([[display(x) for x in r] for r in rows], label=label)
        case _:
            return ScalarView(label, display(value), mono_label=b.label is None)


def _is_grid(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    return all(isinstance(r, list) for r in cast(list[Any], value))


def pointer_lanes(bindings: Sequence[Binding]) -> dict[str, Lane]:
    """Pointers into one array get their own lanes: below, above, outer below, outer
    above. Only a fifth pointer shares a lane (and may overlap another's label)."""
    order: tuple[Lane, ...] = (0, 1, 2, 3)
    lanes: dict[str, Lane] = {}
    count: dict[str, int] = {}
    for b in bindings:
        if b.view == "pointer" and b.of is not None:
            n = count.get(b.of, 0)
            lanes[b.var] = order[n % len(order)]
            count[b.of] = n + 1
    return lanes


def largest_value(b: Binding, snapshots: Sequence[dict[str, Any]]) -> Any:
    values = [s[b.var] for s in snapshots if b.var in s]
    if not values:
        return None

    def size(v: Any) -> int:
        if is_map(v):
            return len(v["__map__"])
        if is_set(v):
            return len(v["__set__"])
        if isinstance(v, (list, str)):
            return len(v)  # pyright: ignore[reportUnknownArgumentType]
        return len(str(display(v)))

    return max(values, key=size)


def natural_width(bindings: Sequence[Binding], snapshots: Sequence[dict[str, Any]]) -> float:
    """Width the data needs at full size (before any scaling to fit a region)."""
    big = Region(-1e3, 1e3, 1e3, -1e3)
    slots = plan_layout(bindings, snapshots, big)
    if not slots:
        return 0.0
    views = [
        place(make_view(b, largest_value(b, snapshots)), slots[b.var])
        for b in bindings
        if b.var in slots
    ]
    return VGroup(*views).width


def plan_layout(
    bindings: Sequence[Binding], snapshots: Sequence[dict[str, Any]], region: Region
) -> dict[str, Slot]:
    """Slots for every non-pointer binding: sequences on top, tables and scalars below."""
    lanes = pointer_lanes(bindings)
    has_lane = {(b.of, lanes[b.var]) for b in bindings if b.view == "pointer" and b.of is not None}

    top_band: list[tuple[str, float, float, float]] = []  # var, width, height, top margin
    bottom_band: list[tuple[str, float, float]] = []
    scalars: list[tuple[str, float, float]] = []
    for b in bindings:
        if b.view == "pointer":
            continue
        probe = make_view(b, largest_value(b, snapshots))
        w, h = probe.width, probe.height
        if b.view in ("array", "string", "grid"):
            above = POINTER_MARGIN if (b.var, 1) in has_lane else 0.0
            below = POINTER_MARGIN if (b.var, 0) in has_lane else 0.0
            above += TIER_OFFSET if (b.var, 3) in has_lane else 0.0
            below += TIER_OFFSET if (b.var, 2) in has_lane else 0.0
            top_band.append((b.var, w, h + above + below, above))
        elif isinstance(probe, ScalarView):
            scalars.append((b.var, w, h))
        else:
            bottom_band.append((b.var, w, h))

    # Natural size of the arrangement.
    top_w = max((w for _, w, _, _ in top_band), default=0.0)
    top_h = sum(h for _, _, h, _ in top_band) + GAP * max(len(top_band) - 1, 0)
    scalar_w = max((w for _, w, _ in scalars), default=0.0)
    scalar_h = sum(h for _, _, h in scalars) + 0.3 * max(len(scalars) - 1, 0)
    columns = ([scalar_w] if scalars else []) + [w for _, w, _ in bottom_band]
    bottom_w = sum(columns) + GAP * max(len(columns) - 1, 0)
    bottom_h = max([scalar_h, *(h for _, _, h in bottom_band)], default=0.0)
    total_w = max(top_w, bottom_w, 1e-6)
    total_h = top_h + (GAP if top_band and (scalars or bottom_band) else 0.0) + bottom_h
    scale = min(1.0, region.width / total_w, region.height / max(total_h, 1e-6))

    slots: dict[str, Slot] = {}
    # Center the whole arrangement in the region.
    x0 = region.left + (region.width - total_w * scale) / 2
    y = region.top - (region.height - total_h * scale) / 2
    for var, _, h, above in top_band:
        slots[var] = Slot(np.array([x0, y - above * scale, 0.0]), scale)
        y -= (h + GAP) * scale
    if not top_band:
        y += GAP * scale
    x = x0
    sy = y
    for var, _, h in scalars:
        slots[var] = Slot(np.array([x, sy, 0.0]), scale)
        sy -= (h + 0.3) * scale
    if scalars:
        x += (scalar_w + GAP) * scale
    for var, w, _ in bottom_band:
        slots[var] = Slot(np.array([x, y, 0.0]), scale)
        x += (w + GAP) * scale
    return slots


def place(view: VGroup, slot: Slot) -> VGroup:
    if slot.scale < 1:
        view.scale(slot.scale)
    return view.move_to(slot.corner, aligned_edge=UL)


def make_pointer(b: Binding, array: ArrayView, value: Any, lane: Lane) -> PointerView | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    index = max(-1, min(value, array.size))  # keep runaway indices next to the array
    return PointerView(array, index, label=b.var, lane=lane)
