"""OpCounter: an operation count that ticks up while a trace fast-forwards."""

from __future__ import annotations

from manim import LEFT, RIGHT, Animation, VGroup, linear

from bigoh.visuals import theme
from bigoh.visuals.text import mono, sans


def _fmt(n: int) -> str:
    return f"{n:,}"


class _CountTo(Animation):
    """Redraws the number whenever its rounded value changes. Deterministic:
    the value depends only on alpha. (Manim's DecimalNumber needs LaTeX.)"""

    def __init__(  # pyright: ignore[reportInconsistentConstructor] (Manim's Animation.__new__)
        self, counter: OpCounter, start: int, end: int, **kwargs: object
    ) -> None:
        self.counter = counter
        self.start_value = start
        self.end_value = end
        self._shown = start
        super().__init__(counter.number, rate_func=linear, **kwargs)  # pyright: ignore[reportArgumentType]

    def interpolate_mobject(self, alpha: float) -> None:
        value = round(self.start_value + (self.end_value - self.start_value) * alpha)
        if value != self._shown:
            self._shown = value
            self.counter.number.become(self.counter.make_number(value))


class OpCounter(VGroup):
    """`comparisons  1,234`. Shown during fast-forward to make the cost tangible."""

    def __init__(self, label: str = "operations", value: int = 0) -> None:
        super().__init__()
        self.value = value
        self.label_text = sans(label, color=theme.MUTED)
        self.number = self.make_number(value)
        self.add(self.label_text, self.number)

    def make_number(self, value: int) -> VGroup:
        text = mono(_fmt(value), size=theme.TEXT_VALUE, color=theme.INK)
        return (
            VGroup(text)
            .next_to(self.label_text, RIGHT, buff=0.3)
            .align_to(self.label_text.get_right() + RIGHT * 0.3, LEFT)
        )

    def tick(self, to: int, *, run_time: float = 1.5) -> Animation:
        """Count from the current value up (or down) to `to`."""
        start, self.value = self.value, to
        return _CountTo(self, start, to, run_time=run_time)
