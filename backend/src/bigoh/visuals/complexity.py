"""ComplexityCard: growth curves of every approach on one Axes, plus a time/space table."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Animation,
    Axes,
    Create,
    Line,
    MathTypst,
    VGroup,
    VMobject,
)

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together
from bigoh.visuals.growth import growth_of, to_typst, visible_domain
from bigoh.visuals.text import mono, sans, sans_on_line

X_MAX = 10.0
Y_MAX = 10.0
ROW_GAP = 0.75
COL_GAP = 0.6


@dataclass(frozen=True)
class ApproachComplexity:
    name: str
    time: str  # "O(n^2)"
    space: str


def big_o_mobject(big_o: str, *, size: float = 30, color: theme.ManimColor = theme.INK) -> VMobject:
    """Big-O as Typst math; plain monospace if Typst can't parse what the LLM wrote."""
    try:
        return MathTypst(to_typst(big_o), font_size=size, color=color)
    except Exception:  # Typst compile errors have no stable exception type
        return mono(big_o, size=size * 0.8, color=color)


def approach_colors(n: int) -> list[theme.ManimColor]:
    """Worst approach red, best green, anything between blue."""
    if n == 1:
        return [theme.GOOD]
    return [theme.BAD, *([theme.DATA] * (n - 2)), theme.GOOD]


class ComplexityCard(VGroup):
    """The complexity showdown. present(i) draws approach i's curve and table row."""

    def __init__(self, approaches: Sequence[ApproachComplexity]) -> None:
        super().__init__()
        self.approaches = list(approaches)
        self.colors = approach_colors(len(self.approaches))

        self.axes = Axes(
            x_range=[0, X_MAX, 1],
            y_range=[0, Y_MAX, 1],
            x_length=4.6,
            y_length=3.8,
            tips=False,
            axis_config={
                "color": theme.OUTLINE,
                "stroke_width": theme.STROKE,
                "include_ticks": False,
            },
        )
        x_label = sans("input size n", size=theme.TEXT_INDEX + 2, color=theme.MUTED)
        x_label.next_to(self.axes.x_axis, DOWN, buff=0.15)
        y_label = sans("work", size=theme.TEXT_INDEX + 2, color=theme.MUTED)
        y_label.next_to(self.axes.y_axis, UP, buff=0.12)
        self.add(self.axes, x_label, y_label)

        # Curves are plotted by present(), from wherever the axes are by then, and only
        # join the group at that point so Create can draw them in.
        self.curves: list[VMobject | None] = [None] * len(self.approaches)

        self.table = self._table()
        self.table.next_to(self.axes, RIGHT, buff=0.8).align_to(self.axes, UP)
        self.add(self.table)

    def present(self, i: int) -> Animation:
        """Draw approach i: its curve grows in and its row appears.

        Call right before scene.play: the curve joins the group at this point.
        """
        anims: list[Animation] = [build(animate(self.rows[i]).set_opacity(1))]
        f = growth_of(self.approaches[i].time)
        if f is not None and self.curves[i] is None:
            lo, hi = visible_domain(f, X_MAX, Y_MAX)
            curve = self.axes.plot(f, x_range=[lo, hi, (hi - lo) / 80], color=self.colors[i])
            curve.set_stroke(width=theme.STROKE_ACTIVE)
            self.curves[i] = curve
            self.add(curve)
            anims.append(Create(curve, run_time=theme.T_NORMAL * 1.5))
        return together(self, *anims)

    def crown(self, i: int) -> Animation:
        """Emphasize the winner; mute the rest."""
        anims: list[Animation] = []
        for k, row in enumerate(self.rows):
            if k != i:
                anims.append(build(animate(row).set_opacity(0.45)))
                c = self.curves[k]
                if c is not None and c in self.submobjects:
                    anims.append(build(animate(c).set_stroke(opacity=0.35)))
        winner = self.curves[i]
        if winner is not None and winner in self.submobjects:
            anims.append(build(animate(winner).set_stroke(width=theme.STROKE_ACTIVE * 1.6)))
        return together(self, *anims)

    def _table(self) -> VGroup:
        small = theme.TEXT_INDEX + 2
        names = [sans(a.name, size=theme.TEXT_LABEL, color=theme.INK) for a in self.approaches]
        times = [big_o_mobject(a.time, size=26) for a in self.approaches]
        spaces = [big_o_mobject(a.space, size=26) for a in self.approaches]
        headers = [sans(h, size=small, color=theme.MUTED) for h in ("approach", "time", "space")]

        # Columns as wide as their widest entry, so every row keeps the same text size.
        widths = [
            max(m.width for m in [headers[0], *names]),
            max(m.width for m in [headers[1], *times]),
            max(m.width for m in [headers[2], *spaces]),
        ]
        xs = [0.0, widths[0] + COL_GAP, widths[0] + widths[1] + 2 * COL_GAP]

        headers = [
            sans_on_line(h, np.array([x, 0.0, 0.0]), size=small, color=theme.MUTED)
            for h, x in zip(("approach", "time", "space"), xs, strict=True)
        ]
        self.rows = VGroup()
        for n, color in enumerate(self.colors):
            y = -ROW_GAP * (n + 1)
            swatch = Line(
                LEFT * 0.18, RIGHT * 0.18, color=color, stroke_width=theme.STROKE_ACTIVE * 1.4
            )
            swatch.move_to(np.array([xs[0] - 0.35, y, 0.0]))
            name = sans_on_line(self.approaches[n].name, np.array([xs[0], y, 0.0]))
            time = times[n].move_to(np.array([xs[1], y, 0.0]), aligned_edge=LEFT)
            space = spaces[n].move_to(np.array([xs[2], y, 0.0]), aligned_edge=LEFT)
            cells = [name, time, space]
            self.rows.add(VGroup(swatch, *cells).set_opacity(0))
        return VGroup(VGroup(*headers), self.rows)
