"""HashMapView and SetView: keyed tables that grow, shrink and get probed."""

from __future__ import annotations

from typing import Any

import numpy as np
from manim import DOWN, LEFT, RIGHT, Animation, Dot, Rectangle, Transform, VGroup, there_and_back
from manim.utils.rate_functions import there_and_back_with_pause

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together
from bigoh.visuals.text import Value, fit, fmt, mono, sans

ROW_H = 0.62
COL_W = 1.15
FADE_SHIFT = 0.25


class _Row(VGroup):
    def __init__(self, key: Value, value: Value | None, columns: int) -> None:
        super().__init__()
        self.key = key
        self.boxes = VGroup(*(_box() for _ in range(columns))).arrange(RIGHT, buff=0)
        self.key_text = _cell_text(fmt(key), self.boxes[0], theme.INK)
        self.add(self.boxes, self.key_text)
        self.value_text: VGroup | None = None
        if columns == 2:
            self.value_text = _cell_text(fmt(value), self.boxes[1], theme.DATA)
            self.add(self.value_text)


class _KeyedTable(VGroup):
    """Rows in insertion order (like a Python dict), drawn top to bottom."""

    columns = 2

    def __init__(self, items: dict[Any, Value] | None = None, *, label: str | None = None) -> None:
        super().__init__()
        self.rows: list[_Row] = []
        # Invisible point that every row slot is measured from, so slots move with the group.
        self.anchor = Dot(radius=0.001).set_opacity(0)
        self.add(self.anchor)
        self.header = VGroup()
        if label:
            self.header.add(
                sans(label, color=theme.MUTED).next_to(
                    self.anchor, direction=np.array([0, 1, 0]), buff=0.15
                )
            )
        self.add(self.header)

        # The empty state; fades out when the first row arrives.
        self.empty = mono("{ }", size=theme.TEXT_LABEL, color=theme.MUTED)
        self.add(self.empty)

        # Shown briefly by lookup() on a miss. Never removed, only made invisible.
        self.probe = _Row(None, None, 1)
        self.probe.set_opacity(0)
        self.add(self.probe)

        for k, v in (items or {}).items():
            row = _Row(k, v, self.columns)
            self.rows.append(row)
            self.add(row)
        self._layout()
        if self.rows:
            self.empty.set_opacity(0)

    # ── geometry ─────────────────────────────────────────────────────────────
    @property
    def keys(self) -> list[Value]:
        return [r.key for r in self.rows]

    def _slot(self, n: int) -> np.ndarray:
        """Center of row slot n (0 = top)."""
        return self.anchor.get_center() + DOWN * ROW_H * self.zoom * (n + 0.5)

    def _probe_slot(self, n: int) -> np.ndarray:
        """The probe is one box wide, so it lines up under the key column."""
        return self._slot(n) + LEFT * COL_W * self.zoom * (self.columns - 1) / 2

    @property
    def zoom(self) -> float:
        """How much the composer has scaled this view (the probe row is never resized)."""
        return self.probe.boxes[0].width / COL_W

    def _layout(self) -> None:
        for n, row in enumerate(self.rows):
            row.move_to(self._slot(n))
        self.empty.move_to(self._probe_slot(0))  # under the miss probe, which covers it
        self.probe.move_to(self._probe_slot(len(self.rows)))

    def _find(self, key: Value) -> int | None:
        for n, row in enumerate(self.rows):
            if row.key == key:
                return n
        return None

    # ── operations ───────────────────────────────────────────────────────────
    def _put(self, key: Value, value: Value | None) -> Animation:
        n = self._find(key)
        if n is not None:  # overwrite an existing key
            row = self.rows[n]
            assert row.value_text is not None
            new = _cell_text(fmt(value), row.boxes[1], theme.DATA, self.zoom)
            return together(
                self,
                Transform(row.value_text, new, run_time=theme.T_NORMAL),
                _pulse(row.boxes[1]),
            )

        row = _Row(key, value, self.columns).scale(self.zoom).move_to(self._slot(len(self.rows)))
        self.rows.append(row)
        # Start invisible and slightly to the right, then slide in.
        row.shift(RIGHT * FADE_SHIFT).set_opacity(0)
        self.add(row)
        anims = [
            build(animate(row, run_time=theme.T_NORMAL).shift(LEFT * FADE_SHIFT).set_opacity(1)),
            build(animate(self.probe).move_to(self._probe_slot(len(self.rows)))),
        ]
        if len(self.rows) == 1:
            anims.append(build(animate(self.empty).set_opacity(0)))
        return together(self, *anims)

    def delete(self, key: Value) -> Animation:
        """MapDel: the row fades out and the rows below move up."""
        n = self._find(key)
        if n is None:
            raise KeyError(key)
        gone = self.rows.pop(n)
        anims = [
            build(animate(gone, run_time=theme.T_NORMAL).shift(LEFT * FADE_SHIFT).set_opacity(0))
        ]
        anims += [
            build(animate(row, run_time=theme.T_NORMAL).move_to(self._slot(m)))
            for m, row in enumerate(self.rows)
            if m >= n
        ]
        anims.append(build(animate(self.probe).move_to(self._probe_slot(len(self.rows)))))
        if not self.rows:
            anims.append(build(animate(self.empty).set_opacity(1)))
        return together(self, *anims)

    def lookup(self, key: Value, hit: bool | None = None) -> Animation:
        """A membership test. A hit flashes the row green; a miss flashes a red
        probe holding the key in the next empty slot. `hit` defaults to whether
        the key is present; pass it to assert what the trace saw."""
        n = self._find(key)
        if hit is None:
            hit = n is not None
        if hit:
            if n is None:
                raise KeyError(f"lookup({key!r}, hit=True) but the key is not in the view")
            return build(
                animate(
                    self.rows[n].boxes,
                    rate_func=there_and_back_with_pause,
                    run_time=theme.T_NORMAL * 1.5,
                )
                .set_fill(theme.GOOD, opacity=theme.HIGHLIGHT_OPACITY)
                .set_stroke(theme.GOOD, width=theme.STROKE_ACTIVE)
            )
        if n is not None:
            raise KeyError(f"lookup({key!r}, hit=False) but the key is in the view")
        probe = _Row(key, None, 1).scale(self.zoom).move_to(self._probe_slot(len(self.rows)))
        probe.boxes.set_stroke(theme.BAD, width=theme.STROKE_ACTIVE)
        probe.key_text.set_color(theme.BAD)
        self.probe.become(probe.copy().set_opacity(0))  # invisible, so no visible jump
        return build(
            animate(
                self.probe, rate_func=there_and_back_with_pause, run_time=theme.T_NORMAL * 1.5
            ).set_opacity(1)
        )

    def highlight(self, key: Value, color: theme.ManimColor = theme.ACTIVE) -> Animation:
        n = self._find(key)
        if n is None:
            raise KeyError(key)
        return build(
            animate(self.rows[n].boxes)
            .set_fill(color, opacity=theme.HIGHLIGHT_OPACITY)
            .set_stroke(color, width=theme.STROKE_ACTIVE)
        )

    def unhighlight(self, key: Value | None = None) -> Animation:
        rows = (
            self.rows if key is None else [self.rows[n] for n in [self._find(key)] if n is not None]
        )
        return together(
            self,
            *(
                build(
                    animate(r.boxes)
                    .set_fill(theme.SURFACE, opacity=1)
                    .set_stroke(theme.OUTLINE, width=theme.STROKE)
                )
                for r in rows
            ),
        )


class HashMapView(_KeyedTable):
    """A dict as a two-column table, key | value. MapPut → put, MapDel → delete."""

    columns = 2

    def put(self, key: Value, value: Value) -> Animation:
        return self._put(key, value)


class SetView(_KeyedTable):
    """A set as a one-column table, in insertion order."""

    columns = 1

    def __init__(self, items: list[Value] | None = None, *, label: str | None = None) -> None:
        super().__init__(dict.fromkeys(items or []), label=label)

    def put(self, key: Value) -> Animation:
        return self._put(key, None)


def _box() -> Rectangle:
    return Rectangle(
        width=COL_W,
        height=ROW_H,
        fill_color=theme.SURFACE,
        fill_opacity=1,
        stroke_color=theme.OUTLINE,
        stroke_width=theme.STROKE,
    )


def _cell_text(s: str, box: Rectangle | Any, color: theme.ManimColor, zoom: float = 1.0) -> VGroup:
    text = fit(mono(s, size=theme.TEXT_VALUE * 0.85, color=color), COL_W * 0.82).scale(zoom)
    return VGroup(text).move_to(box.get_center())


def _pulse(box: Any) -> Animation:
    return build(
        animate(box, rate_func=there_and_back, run_time=theme.T_NORMAL).set_stroke(
            theme.ACTIVE, width=theme.STROKE_ACTIVE
        )
    )
