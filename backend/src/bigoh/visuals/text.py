"""Text factories, so every string on screen uses the theme's fonts."""

from __future__ import annotations

from manim import LEFT, NORMAL, Mobject, Text

from bigoh.visuals import theme

Value = int | float | str | bool | None


def fmt(value: Value) -> str:
    """How a traced value is written on screen."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, float):
        return f"{value:.3g}"
    return str(value)


def sans(
    s: str,
    *,
    size: float = theme.TEXT_LABEL,
    color: theme.ManimColor = theme.INK,
    bold: bool = False,
) -> Text:
    theme.register_fonts()
    weight = theme.FONT_SANS_BOLD_WEIGHT if bold else NORMAL
    return Text(s, font=theme.FONT_SANS, font_size=size, color=color, weight=weight)


def mono(
    s: str,
    *,
    size: float = theme.TEXT_VALUE,
    color: theme.ManimColor = theme.INK,
) -> Text:
    theme.register_fonts()
    return Text(s, font=theme.FONT_MONO, font_size=size, color=color)


def fit[M: Mobject](mob: M, max_width: float) -> M:
    """Shrink (never grow) a mobject to fit a width."""
    if mob.width > max_width:
        mob.scale_to_fit_width(max_width)
    return mob


def sans_on_line(
    s: str,
    point: object,
    *,
    size: float = theme.TEXT_LABEL,
    color: theme.ManimColor = theme.INK,
) -> Text:
    """A left-aligned sans label at `point`, positioned by baseline.

    Manim's Text has no baseline, so words without tall or deep letters ("space")
    would sit higher than others ("approach"). Every label is laid out with the
    same "Hg" strut, which is then removed; the glyphs keep their positions.
    """
    strut = "Hg"
    text = sans(s + strut, size=size, color=color)
    text.move_to(point, aligned_edge=LEFT)  # pyright: ignore[reportArgumentType]
    text.remove(*text.submobjects[-len(strut) :])
    return text
