"""ArrayView: a row of cells with values and indices. Also the anchor for PointerView."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    Animation,
    Mobject,
    Rectangle,
    Square,
    Transform,
    VGroup,
    there_and_back,
)

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together
from bigoh.visuals.text import Value, fit, fmt, mono, sans

Point = np.ndarray


class ArrayView(VGroup):
    """A Python list drawn as a row of cells.

    Trace operations map to: CellSet → set_cell, Swap → swap. Highlights and the
    window are driven by the composer from what the beat is about.
    """

    def __init__(
        self,
        values: Sequence[Value],
        *,
        label: str | None = None,
        cell_size: float = theme.CELL,
        show_indices: bool = True,
    ) -> None:
        super().__init__()
        self.cell_size = cell_size
        self._data: list[Value] = list(values)

        self.cells = VGroup(*(self._make_cell() for _ in self._data))
        if self._data:
            self.cells.arrange(RIGHT, buff=0)
        else:  # an empty list still has a visible, empty slot
            self.cells.add(self._make_cell().set_stroke(opacity=0.5))

        self.values = VGroup(
            *(self._make_value(v, self.cells[i]) for i, v in enumerate(self._data))
        )
        self.indices = VGroup(
            *(
                sans(str(i), size=theme.TEXT_INDEX, color=theme.MUTED).next_to(
                    self.cells[i], DOWN, buff=0.12
                )
                for i in range(len(self._data))
            )
        )
        if not show_indices:
            self.indices.set_opacity(0)
        self.add(self.cells, self.values, self.indices)

        self.label_text = None
        if label:
            self.label_text = sans(label, color=theme.INK).next_to(self.cells, LEFT, buff=0.35)
            self.add(self.label_text)

        # Always present so it never has to be added or removed during a scene;
        # invisible until window() is first called.
        self._window = self._window_rect(0, max(len(self._data) - 1, 0)).set_stroke(opacity=0)
        self.add(self._window)

    # ── geometry ─────────────────────────────────────────────────────────────
    @property
    def size(self) -> int:
        return len(self._data)

    @property
    def data(self) -> tuple[Value, ...]:
        return tuple(self._data)

    def cell_center(self, i: int) -> Point:
        """Center of cell i. Indices outside the array extrapolate (e.g. -1 or len)."""
        first = self.cells[0].get_center()
        return first + RIGHT * self.pitch * i

    @property
    def pitch(self) -> float:
        """Cell width as drawn now: the composer may have scaled the whole view."""
        return self.cells[0].width

    def anchor_below(self, i: int) -> Point:
        """Where a pointer under index i should point: just below the index numbers."""
        bottom = self.indices.get_bottom()[1] if self.size else self.cells.get_bottom()[1]
        x = self.cell_center(i)[0]
        return np.array([x, bottom - 0.08, 0.0])

    def anchor_above(self, i: int) -> Point:
        """Where a pointer above index i should point: just above the cells."""
        x = self.cell_center(i)[0]
        return np.array([x, self.cells.get_top()[1] + 0.16, 0.0])

    # ── operations ───────────────────────────────────────────────────────────
    def set_cell(self, i: int, value: Value) -> Animation:
        """CellSet: the value in cell i changes."""
        self._check(i)
        self._data[i] = value
        new = self._make_value(value, self.cells[i])
        return together(
            self,
            Transform(self.values[i], new, run_time=theme.T_NORMAL),
            self._pulse(i),
        )

    def highlight(
        self, i: int | Iterable[int], color: theme.ManimColor = theme.ACTIVE
    ) -> Animation:
        """Tint cells with a theme color (ACTIVE, GOOD, BAD, MUTED, ...)."""
        return together(
            self,
            *(
                build(
                    animate(self.cells[k])
                    .set_fill(color, opacity=theme.HIGHLIGHT_OPACITY)
                    .set_stroke(color, width=theme.STROKE_ACTIVE)
                )
                for k in self._many(i)
            ),
        )

    def unhighlight(self, i: int | Iterable[int] | None = None) -> Animation:
        """Return cells (all of them by default) to their resting look."""
        indices = range(self.size) if i is None else self._many(i)
        return together(
            self,
            *(
                build(
                    animate(self.cells[k])
                    .set_fill(theme.SURFACE, opacity=1)
                    .set_stroke(theme.OUTLINE, width=theme.STROKE)
                )
                for k in indices
            ),
        )

    def window(self, lo: int, hi: int) -> Animation:
        """Frame cells lo..hi inclusive (sliding windows, two-pointer ranges)."""
        self._check(lo)
        self._check(hi)
        target = self._window_rect(lo, hi)
        if self._window.get_stroke_opacity() == 0:
            # First appearance: jump the invisible frame into place, then fade it in.
            self._window.become(target.copy().set_stroke(opacity=0))
        return Transform(self._window, target, run_time=theme.T_NORMAL)

    def clear_window(self) -> Animation:
        return build(animate(self._window).set_stroke(opacity=0))

    def swap(self, i: int, j: int) -> Animation:
        """Swap: the values in cells i and j trade places."""
        self._check(i)
        self._check(j)
        self._data[i], self._data[j] = self._data[j], self._data[i]
        a, b = self.values[i], self.values[j]
        self.values.submobjects[i], self.values.submobjects[j] = b, a
        return together(
            self,
            build(animate(a, path_arc=np.pi / 2, run_time=theme.T_NORMAL).move_to(b.get_center())),
            build(animate(b, path_arc=np.pi / 2, run_time=theme.T_NORMAL).move_to(a.get_center())),
        )

    # ── internals ────────────────────────────────────────────────────────────
    def _make_cell(self) -> Square:
        return Square(
            side_length=self.cell_size,
            fill_color=theme.SURFACE,
            fill_opacity=1,
            stroke_color=theme.OUTLINE,
            stroke_width=theme.STROKE,
        )

    def _make_value(self, value: Value, cell: Mobject) -> VGroup:
        text = mono(fmt(value), size=theme.TEXT_VALUE, color=theme.INK)
        text.scale(self.pitch / self.cell_size)  # match a scaled view's other values
        fit(text, self.pitch * 0.78)
        return VGroup(text).move_to(cell.get_center())

    def _window_rect(self, lo: int, hi: int) -> Rectangle:
        left = self.cell_center(lo)[0] - self.pitch / 2
        right = self.cell_center(hi)[0] + self.pitch / 2
        pad = 0.09 * self.pitch / self.cell_size
        rect = Rectangle(
            width=right - left + 2 * pad,
            height=self.pitch + 2 * pad,
            stroke_color=theme.ACTIVE,
            stroke_width=theme.STROKE_ACTIVE,
            fill_opacity=0,
        )
        return rect.move_to(np.array([(left + right) / 2, self.cells.get_center()[1], 0.0]))

    def _pulse(self, i: int) -> Animation:
        return build(
            animate(self.cells[i], rate_func=there_and_back, run_time=theme.T_NORMAL).set_stroke(
                theme.ACTIVE, width=theme.STROKE_ACTIVE
            )
        )

    def _many(self, i: int | Iterable[int]) -> list[int]:
        indices = [i] if isinstance(i, int) else list(i)
        for k in indices:
            self._check(k)
        return indices

    def _check(self, i: int) -> None:
        if not 0 <= i < self.size:
            raise IndexError(f"index {i} out of range for ArrayView of size {self.size}")
