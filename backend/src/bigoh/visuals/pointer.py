"""PointerView: an arrow and a name at one index of an ArrayView."""

from __future__ import annotations

from typing import Literal, Protocol

import numpy as np
from manim import DOWN, UP, Animation, Arrow, VGroup

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build
from bigoh.visuals.text import mono

ARROW_LENGTH = 0.5
TIER_OFFSET = 0.85
"""How much farther from the array the outer lanes (2, 3) sit: past an inner arrow and label."""
Lane = Literal[0, 1, 2, 3]


class Indexable(Protocol):
    def anchor_below(self, i: int) -> np.ndarray: ...
    def anchor_above(self, i: int) -> np.ndarray: ...


class PointerView(VGroup):
    """An index variable (i, j, lo, hi) pointing into an array or string.

    Lane 0 sits below the array and points up; lane 1 sits above and points
    down; lanes 2 and 3 are outer tiers below and above, past the inner pointer's
    label. Up to four pointers on one array stay readable on any index. Indices just
    outside the array (-1, len) are allowed: loops end there.
    Trace operation PointerMove maps to point_to.
    """

    def __init__(
        self,
        array: Indexable,
        index: int,
        *,
        label: str,
        color: theme.ManimColor = theme.ACTIVE,
        lane: Lane = 0,
    ) -> None:
        super().__init__()
        if lane not in (0, 1, 2, 3):
            raise ValueError("PointerView lanes: 0 below, 1 above, 2 outer below, 3 outer above")
        # Not `self.target`: Mobject.animate overwrites that attribute.
        self.array = array
        self.index = index
        self.lane: Lane = lane
        tip = self._anchor(index)
        away = DOWN if lane % 2 == 0 else UP
        self.arrow = Arrow(
            start=tip + away * ARROW_LENGTH,
            end=tip,
            buff=0,
            color=color,
            stroke_width=theme.STROKE_ACTIVE,
            max_tip_length_to_length_ratio=0.5,
            tip_length=0.16,
        )
        self.label_text = mono(label, size=theme.TEXT_LABEL, color=color).next_to(
            self.arrow, away, buff=0.08
        )
        self.add(self.arrow, self.label_text)

    def point_to(self, index: int, *, color: theme.ManimColor | None = None) -> Animation:
        """PointerMove: slide to another index, optionally recoloring on the way.

        Pass `color` here rather than playing recolor() alongside: two `.animate`
        calls on one mobject in the same play() override each other.
        """
        dx = self._anchor(index)[0] - self._anchor(self.index)[0]
        self.index = index
        builder = animate(self, run_time=theme.T_NORMAL).shift(np.array([dx, 0.0, 0.0]))
        return build(builder.set_color(color) if color is not None else builder)

    def recolor(self, color: theme.ManimColor) -> Animation:
        """E.g. GOOD when the pointer lands on the answer."""
        return build(animate(self).set_color(color))

    def _anchor(self, i: int) -> np.ndarray:
        if self.lane % 2 == 0:
            tip = self.array.anchor_below(i)
            return tip + DOWN * TIER_OFFSET if self.lane == 2 else tip
        tip = self.array.anchor_above(i)
        return tip + UP * TIER_OFFSET if self.lane == 3 else tip
