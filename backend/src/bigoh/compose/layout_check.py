"""Reject frames whose mobjects leave the safe area or whose text overlaps other text."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from manim import Mobject, Paragraph, Text, VMobject, config
from manim.mobject.text.typst_mobject import Typst

from bigoh.visuals import theme

TOLERANCE = 0.02  # anti-aliasing slack, in Manim units


@dataclass(frozen=True)
class Box:
    left: float
    right: float
    bottom: float
    top: float

    @classmethod
    def of(cls, m: Mobject) -> Box:
        return cls(m.get_left()[0], m.get_right()[0], m.get_bottom()[1], m.get_top()[1])

    def overlaps(self, o: Box) -> bool:
        return (
            self.left < o.right - TOLERANCE
            and o.left < self.right - TOLERANCE
            and self.bottom < o.top - TOLERANCE
            and o.bottom < self.top - TOLERANCE
        )


def _visible(m: Mobject) -> bool:
    if not isinstance(m, VMobject):
        return True
    fills = [
        x.get_fill_opacity() for x in m.family_members_with_points() if isinstance(x, VMobject)
    ]
    strokes = [
        x.get_stroke_opacity() * (x.get_stroke_width() > 0)
        for x in m.family_members_with_points()
        if isinstance(x, VMobject)
    ]
    return bool(max([*fills, *strokes], default=0.0) > 0.01)


def _texts(m: Mobject) -> list[Mobject]:
    """Visible text-like leaves of m (a Text, a Paragraph line, or Typst math)."""
    out: list[Mobject] = []
    for x in m.get_family():
        if isinstance(x, (Text, Typst)) and not isinstance(x, Paragraph) and _visible(x):
            out.append(x)
    return out


def check_frame(mobjects: Sequence[Mobject]) -> list[str]:
    """Violations in a still frame made of these top-level mobjects."""
    problems: list[str] = []
    half_w, half_h = config.frame_width / 2, config.frame_height / 2
    safe = Box(
        -half_w + theme.SAFE_MARGIN,
        half_w - theme.SAFE_MARGIN,
        -half_h + theme.SAFE_MARGIN,
        half_h - theme.SAFE_MARGIN,
    )
    for m in mobjects:
        for x in m.family_members_with_points():
            if not _visible(x):
                continue
            b = Box.of(x)
            if (
                b.left < safe.left - TOLERANCE
                or b.right > safe.right + TOLERANCE
                or b.bottom < safe.bottom - TOLERANCE
                or b.top > safe.top + TOLERANCE
            ):
                problems.append(f"{_name(m)} leaves the safe area ({_fmt(b)})")
                break

    texts = [(m, t) for m in mobjects for t in _texts(m)]
    for i, (ma, ta) in enumerate(texts):
        for mb, tb in texts[i + 1 :]:
            if ma is mb:
                continue  # a primitive lays out its own text
            if Box.of(ta).overlaps(Box.of(tb)):
                problems.append(f"text in {_name(ma)} overlaps text in {_name(mb)}")
    return problems


def _name(m: Mobject) -> str:
    text = getattr(m, "text", None)
    return f"{type(m).__name__}({text!r})" if isinstance(text, str) else type(m).__name__


def _fmt(b: Box) -> str:
    return f"x {b.left:.2f}..{b.right:.2f}, y {b.bottom:.2f}..{b.top:.2f}"
