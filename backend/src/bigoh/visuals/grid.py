"""GridView: a 2D table (DP tables, matrices, boards)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
from manim import LEFT, UP, Animation, Arrow, Square, Transform, VGroup, there_and_back
from manim.utils.rate_functions import there_and_back_with_pause

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together
from bigoh.visuals.text import Value, fit, fmt, mono, sans

Cell = tuple[int, int]
GRID_CELL = 0.66


NOT_COMPUTED = "·"  # a None cell; real glyphs (not "") so Transform has a position to start from


class GridView(VGroup):
    """A list of lists drawn as a grid. CellSet on a 2D variable maps to fill."""

    def __init__(
        self,
        rows: Sequence[Sequence[Value]],
        *,
        label: str | None = None,
        row_labels: Sequence[str] | None = None,
        col_labels: Sequence[str] | None = None,
        cell_size: float = GRID_CELL,
    ) -> None:
        super().__init__()
        if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("GridView needs a non-empty rectangular list of lists")
        self.n_rows, self.n_cols = len(rows), len(rows[0])
        self.cell_size = cell_size
        self._data = [list(r) for r in rows]

        self.cells = VGroup(
            *(
                Square(
                    side_length=cell_size,
                    fill_color=theme.SURFACE,
                    fill_opacity=1,
                    stroke_color=theme.OUTLINE,
                    stroke_width=theme.STROKE,
                ).move_to(np.array([c * cell_size, -r * cell_size, 0.0]))
                for r in range(self.n_rows)
                for c in range(self.n_cols)
            )
        )
        self.values = VGroup(
            *(
                self._make_value(self._data[r][c], (r, c))
                for r in range(self.n_rows)
                for c in range(self.n_cols)
            )
        )
        self.add(self.cells, self.values)

        self.row_labels = VGroup()
        if row_labels:
            for r, text in enumerate(row_labels):
                self.row_labels.add(
                    mono(text, size=theme.TEXT_INDEX + 2, color=theme.MUTED).next_to(
                        self.cell(r, 0), LEFT, buff=0.15
                    )
                )
        self.col_labels = VGroup()
        if col_labels:
            for c, text in enumerate(col_labels):
                self.col_labels.add(
                    mono(text, size=theme.TEXT_INDEX + 2, color=theme.MUTED).next_to(
                        self.cell(0, c), UP, buff=0.12
                    )
                )
        self.add(self.row_labels, self.col_labels)
        self.label_text = None
        if label:
            above = self.col_labels if col_labels else self.cells
            self.label_text = sans(label, color=theme.INK).next_to(above, UP, buff=0.25)
            self.add(self.label_text)

        # Dependency arrows: only ever faded in and out, never removed.
        self.arrows = VGroup()
        self.add(self.arrows)

    def cell(self, r: int, c: int) -> Square:
        self._check(r, c)
        return self.cells[r * self.n_cols + c]  # pyright: ignore[reportReturnType]

    def value(self, r: int, c: int) -> Value:
        return self._data[r][c]

    def fill(self, r: int, c: int, value: Value, from_cells: Iterable[Cell] = ()) -> Animation:
        """Write a cell, showing the cells its value was computed from."""
        self._check(r, c)
        self._data[r][c] = value
        idx = r * self.n_cols + c
        anims: list[Animation] = [
            Transform(self.values[idx], self._make_value(value, (r, c)), run_time=theme.T_NORMAL),
            build(
                animate(
                    self.cell(r, c), rate_func=there_and_back, run_time=theme.T_NORMAL
                ).set_stroke(theme.ACTIVE, width=theme.STROKE_ACTIVE)
            ),
        ]
        for sr, sc in from_cells:
            arrow = Arrow(
                self.cell(sr, sc).get_center(),
                self.cell(r, c).get_center(),
                buff=self.pitch * 0.2,
                color=theme.ACCENT,
                stroke_width=theme.STROKE_ACTIVE,
                max_tip_length_to_length_ratio=0.35,
                tip_length=0.14,
            ).set_opacity(0)
            self.arrows.add(arrow)
            anims.append(
                build(
                    animate(
                        self.cell(sr, sc),
                        rate_func=there_and_back_with_pause,
                        run_time=theme.T_NORMAL * 1.6,
                    ).set_fill(theme.ACCENT, opacity=theme.HIGHLIGHT_OPACITY)
                )
            )
            anims.append(
                build(
                    animate(
                        arrow, rate_func=there_and_back_with_pause, run_time=theme.T_NORMAL * 1.6
                    ).set_opacity(1)
                )
            )
        return together(self, *anims)

    def highlight(
        self, cells: Cell | Iterable[Cell], color: theme.ManimColor = theme.ACTIVE
    ) -> Animation:
        return together(
            self,
            *(
                build(
                    animate(self.cell(r, c))
                    .set_fill(color, opacity=theme.HIGHLIGHT_OPACITY)
                    .set_stroke(color, width=theme.STROKE_ACTIVE)
                )
                for r, c in _many(cells)
            ),
        )

    def unhighlight(self, cells: Cell | Iterable[Cell] | None = None) -> Animation:
        targets = (
            [(r, c) for r in range(self.n_rows) for c in range(self.n_cols)]
            if cells is None
            else _many(cells)
        )
        return together(
            self,
            *(
                build(
                    animate(self.cell(r, c))
                    .set_fill(theme.SURFACE, opacity=1)
                    .set_stroke(theme.OUTLINE, width=theme.STROKE)
                )
                for r, c in targets
            ),
        )

    def _make_value(self, value: Value, rc: Cell) -> VGroup:
        text = (
            mono(NOT_COMPUTED, size=theme.TEXT_VALUE * 0.8, color=theme.MUTED)
            if value is None
            else mono(fmt(value), size=theme.TEXT_VALUE * 0.8, color=theme.INK)
        )
        text.scale(self.pitch / self.cell_size)  # match a scaled view's other values
        fit(text, self.pitch * 0.8)
        return VGroup(text).move_to(self.cells[rc[0] * self.n_cols + rc[1]].get_center())

    @property
    def pitch(self) -> float:
        """Cell width as drawn now: the composer may have scaled the whole view."""
        return self.cells[0].width

    def _check(self, r: int, c: int) -> None:
        if not (0 <= r < self.n_rows and 0 <= c < self.n_cols):
            raise IndexError(f"cell ({r}, {c}) out of range for a {self.n_rows}x{self.n_cols} grid")


def _many(cells: Cell | Iterable[Cell]) -> list[Cell]:
    """One (r, c) cell or an iterable of them."""
    if isinstance(cells, tuple) and len(cells) == 2 and isinstance(cells[0], int):
        r, c = cells
        return [(int(r), int(c))]  # pyright: ignore[reportArgumentType]
    return [(int(r), int(c)) for r, c in cells]  # pyright: ignore[reportGeneralTypeIssues, reportUnknownVariableType, reportUnknownArgumentType]
