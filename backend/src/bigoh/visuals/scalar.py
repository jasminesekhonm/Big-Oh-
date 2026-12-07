"""ScalarView: a named single value, like `best = 4`."""

from __future__ import annotations

from manim import LEFT, RIGHT, Animation, Rectangle, Transform, VGroup, there_and_back

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together
from bigoh.visuals.text import Value, fmt, mono, sans

PAD_X = 0.22


class ScalarView(VGroup):
    """A label next to a boxed value. Trace operation ScalarSet maps to set_value."""

    def __init__(self, label: str, value: Value, *, mono_label: bool = False) -> None:
        super().__init__()
        self._value = value
        self.label_text = (
            mono(label, size=theme.TEXT_LABEL) if mono_label else sans(label, color=theme.INK)
        )
        self._label_h = self.label_text.height  # to measure a later scale() by the composer
        self.value_text = self._make_value(value)
        self.box = self._make_box(self.value_text)
        self.box.next_to(self.label_text, RIGHT, buff=0.25)
        self.value_text.move_to(self.box)
        self.add(self.label_text, self.box, self.value_text)

    @property
    def value(self) -> Value:
        return self._value

    def set_value(self, value: Value) -> Animation:
        self._value = value
        new_text = self._make_value(value)
        new_box = self._make_box(new_text).align_to(self.box, LEFT).set_y(self.box.get_y())
        new_text.move_to(new_box)
        return together(
            self,
            Transform(self.box, new_box, run_time=theme.T_NORMAL),
            Transform(self.value_text, new_text, run_time=theme.T_NORMAL),
            # The box is busy transforming, so the attention pulse goes on the label.
            build(
                animate(
                    self.label_text, rate_func=there_and_back, run_time=theme.T_NORMAL
                ).set_color(theme.ACTIVE)
            ),
        )

    def highlight(self, color: theme.ManimColor = theme.ACTIVE) -> Animation:
        return build(
            animate(self.box)
            .set_fill(color, opacity=theme.HIGHLIGHT_OPACITY)
            .set_stroke(color, width=theme.STROKE_ACTIVE)
        )

    def unhighlight(self) -> Animation:
        return build(
            animate(self.box)
            .set_fill(theme.SURFACE, opacity=1)
            .set_stroke(theme.OUTLINE, width=theme.STROKE)
        )

    @property
    def zoom(self) -> float:
        """How much the composer has scaled this view: new parts must match."""
        return self.label_text.height / self._label_h

    def _make_value(self, value: Value) -> VGroup:
        return VGroup(mono(fmt(value), size=theme.TEXT_VALUE, color=theme.DATA).scale(self.zoom))

    def _make_box(self, text: VGroup) -> Rectangle:
        z = self.zoom
        return Rectangle(
            width=max(theme.CELL * z, text.width + 2 * PAD_X * z),
            height=theme.CELL * z,
            fill_color=theme.SURFACE,
            fill_opacity=1,
            stroke_color=theme.OUTLINE,
            stroke_width=theme.STROKE,
        )
