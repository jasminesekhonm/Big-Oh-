"""CodePanel: syntax-highlighted code with a focus bar synced to the trace's line."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
from manim import LEFT, Animation, Code, Rectangle, Transform, VGroup
from pygments.style import Style
from pygments.token import Comment, Keyword, Name, Number, Operator, String, Token

from bigoh.visuals import theme
from bigoh.visuals.anim import animate, build, together

PAD = 0.22
MARKER_W = 0.06


def _hex(c: theme.ManimColor) -> str:
    return c.to_hex()[:7]


class BigOhCodeStyle(Style):
    background_color = _hex(theme.SURFACE)
    styles = {  # noqa: RUF012 (Pygments reads this class attribute)
        Token: _hex(theme.CODE_TEXT),
        Keyword: _hex(theme.CODE_KEYWORD),
        Name.Function: _hex(theme.CODE_FUNCTION),
        Name.Class: _hex(theme.CODE_FUNCTION),
        Name.Builtin: _hex(theme.CODE_FUNCTION),
        Name.Builtin.Pseudo: _hex(theme.CODE_KEYWORD),
        String: _hex(theme.CODE_STRING),
        Number: _hex(theme.CODE_NUMBER),
        Operator: _hex(theme.CODE_TEXT),
        Operator.Word: _hex(theme.CODE_KEYWORD),
        Comment: f"italic {_hex(theme.CODE_COMMENT)}",
    }


class CodePanel(VGroup):
    """The solution's code. Each trace step's line number drives focus().

    Lines are 1-based, matching LineHit and the tracer. With hidden=True the
    code starts invisible and reveal() shows it in chunks (the final code section).
    """

    def __init__(
        self,
        code: str,
        *,
        max_width: float = 6.4,
        max_height: float = 6.6,
        hidden: bool = False,
    ) -> None:
        super().__init__()
        source = code.rstrip("\n")
        self.n_lines = source.count("\n") + 1
        built = Code(
            code_string=source,
            language="python",
            formatter_style=BigOhCodeStyle,
            add_line_numbers=True,
            background="rectangle",
            background_config={
                "fill_color": theme.SURFACE,
                "fill_opacity": 1,
                "stroke_color": theme.OUTLINE,
                "stroke_width": theme.STROKE,
                "buff": PAD,
                "corner_radius": 0.12,
            },
            paragraph_config={"font": theme.FONT_MONO, "font_size": theme.TEXT_CODE},
        )
        self.background: Rectangle = built.background  # pyright: ignore[reportAttributeAccessIssue]
        self.line_numbers: VGroup = built.line_numbers  # pyright: ignore[reportAttributeAccessIssue]
        self.code_lines: VGroup = built.code_lines  # pyright: ignore[reportAttributeAccessIssue]
        self.line_numbers.set_color(theme.MUTED)

        # Drawn between the background and the text; invisible until focus().
        self.bar = self._bar_at(1).set_opacity(0)
        self.add(self.background, self.bar, self.line_numbers, self.code_lines)

        scale = min(1.0, max_width / self.width, max_height / self.height)
        if scale < 1:
            self.scale(scale)
        if hidden:
            self.code_lines.set_opacity(0)
            self.line_numbers.set_opacity(0)
        self.focused: int | None = None

    def focus(self, line: int) -> Animation:
        """Move the focus bar to a 1-based line."""
        self._check(line)
        target = self._bar_at(line)
        if self.focused is None:
            self.bar.become(target.copy().set_opacity(0))
        self.focused = line
        return Transform(self.bar, target, run_time=theme.T_FAST)

    def unfocus(self) -> Animation:
        self.focused = None
        return build(animate(self.bar).set_opacity(0))

    def reveal(self, lines: Iterable[int]) -> Animation:
        """Show 1-based lines of a hidden panel."""
        anims: list[Animation] = []
        for line in lines:
            self._check(line)
            anims.append(build(animate(self.line_numbers[line - 1]).set_opacity(1)))
            if len(self.code_lines[line - 1]) > 0:  # blank lines have no glyphs
                anims.append(build(animate(self.code_lines[line - 1]).set_opacity(1)))
        return together(self, *anims)

    def line_y(self, line: int) -> float:
        return float(self.line_numbers[line - 1].get_y())

    def _pitch(self) -> float:
        if self.n_lines > 1:
            return float(self.line_numbers[0].get_y() - self.line_numbers[1].get_y())
        return float(self.line_numbers[0].height * 1.6)

    def _bar_at(self, line: int) -> VGroup:
        width = self.background.width - 0.04
        height = self._pitch()
        y = self.line_y(line)
        x = self.background.get_x()
        band = Rectangle(
            width=width, height=height, fill_color=theme.ACTIVE, fill_opacity=0.14, stroke_width=0
        ).move_to(np.array([x, y, 0.0]))
        marker = Rectangle(
            width=MARKER_W, height=height, fill_color=theme.ACTIVE, fill_opacity=1, stroke_width=0
        )
        marker.align_to(band, LEFT).set_y(y)
        return VGroup(band, marker)

    def _check(self, line: int) -> None:
        if not 1 <= line <= self.n_lines:
            raise IndexError(f"line {line} out of range for {self.n_lines} lines of code")
