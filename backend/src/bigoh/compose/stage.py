"""The data side of an approach's trace: primitives, kept in sync with snapshots."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from manim import Animation, FadeIn, FadeOut, VGroup

from bigoh.compose.effects import Lookup, Read, line_effects, resolve_lookup, resolve_read
from bigoh.compose.layout import (
    Region,
    Slot,
    display,
    make_pointer,
    make_view,
    place,
    plan_layout,
    pointer_lanes,
)
from bigoh.lesson import Approach, Binding
from bigoh.trace.diff import (
    Bind,
    CellSet,
    MapDel,
    MapPut,
    Op,
    PointerMove,
    Rebind,
    ScalarSet,
    Swap,
    Unbind,
    diff,
)
from bigoh.visuals import theme
from bigoh.visuals.array import ArrayView
from bigoh.visuals.grid import GridView
from bigoh.visuals.hashmap import HashMapView, SetView
from bigoh.visuals.pointer import PointerView
from bigoh.visuals.scalar import ScalarView


class Stage:
    """Owns one approach's primitives. Methods return animations; the scene plays them.

    `vars` is the snapshot currently on screen. Every state change goes through
    transition(), so the picture always matches a real recorded snapshot.
    """

    def __init__(self, approach: Approach, snapshots: Sequence[dict[str, Any]], region: Region):
        self.bindings: list[Binding] = list(approach.bindings)
        self.by_var = {b.var: b for b in self.bindings}
        self.slots: dict[str, Slot] = plan_layout(self.bindings, snapshots, region)
        self.lanes = pointer_lanes(self.bindings)
        self.effects = line_effects(approach.code, self.bindings)
        self.views: dict[str, VGroup] = {}
        self.vars: dict[str, Any] = {}
        self.reads: dict[str, set[int]] = {}

    @property
    def mobjects(self) -> list[VGroup]:
        return list(self.views.values())

    # ── state changes ────────────────────────────────────────────────────────
    def transition(self, nxt: dict[str, Any]) -> list[Animation]:
        """Animate from the snapshot on screen to `nxt`."""
        ops = diff(self.vars, nxt, self.bindings)
        self.vars = dict(nxt)
        anims: list[Animation] = []
        for op in ops:
            anims.extend(self._apply(op))
        # Pointers whose array appeared in this transition can only be built now.
        for b in self.bindings:
            if b.view == "pointer" and b.var not in self.views and b.var in nxt:
                anims.extend(self._create(b, nxt[b.var]))
        return anims

    def _apply(self, op: Op) -> list[Animation]:
        b = self.by_var[op.var]
        view = self.views.get(op.var)
        match op:
            case Bind(value=value):
                return self._create(b, value) if view is None else self._replace(b, value)
            case Unbind():
                return self._destroy(op.var)
            case PointerMove(to=to) if isinstance(view, PointerView):
                size = view.array.size if isinstance(view.array, ArrayView) else to
                return [view.point_to(max(-1, min(to, size)))]
            case ScalarSet(value=value) if isinstance(view, ScalarView):
                return [view.set_value(display(value))]
            case CellSet(index=int() as i, value=value) if isinstance(view, ArrayView):
                return [view.set_cell(i, display(value))]
            case CellSet(index=(r, c), value=value) if isinstance(view, GridView):
                return [view.fill(r, c, display(value))]
            case Swap(i=i, j=j) if isinstance(view, ArrayView):
                return [view.swap(i, j)]
            case MapPut(key=key, value=value) if isinstance(view, HashMapView):
                return [view.put(key, display(value))]
            case MapPut(key=key) if isinstance(view, SetView):
                return [view.put(key)]
            case MapDel(key=key) if isinstance(view, (HashMapView, SetView)):
                return [view.delete(key)]
            case Rebind(value=value):
                return self._replace(b, value)
            case _:  # Push/Pop and anything a view can't animate yet: redraw it (M5)
                return self._replace(b, self.vars.get(op.var))

    def _create(self, b: Binding, value: Any) -> list[Animation]:
        if b.view == "pointer":
            array = self.views.get(b.of or "")
            if not isinstance(array, ArrayView):
                return []  # its array isn't on screen yet; transition() retries
            pointer = make_pointer(b, array, value, self.lanes.get(b.var, 0))
            if pointer is None:
                return []
            self.views[b.var] = pointer
            return [FadeIn(pointer, run_time=theme.T_FAST)]
        view = place(make_view(b, value), self.slots[b.var])
        self.views[b.var] = view
        return [FadeIn(view, run_time=theme.T_FAST)]

    def _destroy(self, var: str) -> list[Animation]:
        view = self.views.pop(var, None)
        anims: list[Animation] = [FadeOut(view, run_time=theme.T_FAST)] if view else []
        # Pointers into a destroyed array go with it.
        for b in self.bindings:
            if b.view == "pointer" and b.of == var and b.var in self.views:
                anims.append(FadeOut(self.views.pop(b.var), run_time=theme.T_FAST))
        self.reads.pop(var, None)
        return anims

    def _replace(self, b: Binding, value: Any) -> list[Animation]:
        anims = self._destroy(b.var)
        if value is None and b.view != "scalar":
            return anims
        anims += self._create(b, value)
        for p in self.bindings:  # rebuild pointers into a rebuilt array
            if p.view == "pointer" and p.of == b.var and p.var in self.vars:
                anims += self._create(p, self.vars[p.var])
        return anims

    # ── line effects ─────────────────────────────────────────────────────────
    def line(self, line: int) -> list[Animation]:
        """What the line about to run looks at, evaluated on the snapshot on screen."""
        anims: list[Animation] = []
        reads: dict[str, set[int]] = {}
        for eff in self.effects.get(line, []):
            match eff:
                case Read() if isinstance(self.views.get(eff.array), ArrayView):
                    idx = resolve_read(eff, self.vars)
                    if idx is not None:
                        reads.setdefault(eff.array, set()).add(idx)
                case Lookup() if isinstance(self.views.get(eff.container), (HashMapView, SetView)):
                    resolved = resolve_lookup(eff, self.vars)
                    if resolved is not None:
                        key, hit = resolved
                        view = self.views[eff.container]
                        assert isinstance(view, (HashMapView, SetView))
                        anims.append(view.lookup(key, hit))
                case _:
                    pass
        anims += self._set_reads(reads)
        return anims

    def clear_reads(self) -> list[Animation]:
        return self._set_reads({})

    def _set_reads(self, reads: dict[str, set[int]]) -> list[Animation]:
        anims: list[Animation] = []
        for var in set(self.reads) | set(reads):
            view = self.views.get(var)
            if not isinstance(view, ArrayView):
                continue
            old, new = self.reads.get(var, set()), reads.get(var, set())
            if added := sorted(new - old):
                anims.append(view.highlight(added, theme.ACTIVE))
            if removed := sorted(old - new):
                anims.append(view.unhighlight(removed))
        self.reads = {k: v for k, v in reads.items() if v}
        return anims
