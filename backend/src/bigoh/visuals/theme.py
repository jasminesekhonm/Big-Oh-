"""Design tokens. The only place in the codebase where a color, font or size is defined.

A color means the same thing in every video:
    BG      background
    INK     text
    DATA    values at rest
    ACTIVE  what the algorithm is looking at now
    GOOD    a match, or the answer
    BAD     rejected values or conflicts
    MUTED   visited, finished, secondary text
    ACCENT  insight callouts
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import manimpango  # pyright: ignore[reportMissingTypeStubs]
from manim import ManimColor, Scene, config

# ── Colors ────────────────────────────────────────────────────────────────────
BG = ManimColor("#0F1117")
INK = ManimColor("#E8E6E3")
DATA = ManimColor("#5AA9F2")
ACTIVE = ManimColor("#F5C542")
GOOD = ManimColor("#4CC38A")
BAD = ManimColor("#F0625A")
MUTED = ManimColor("#6B7280")
ACCENT = ManimColor("#2EC4B6")

SURFACE = ManimColor("#1A1E27")  # fill of cells and panels, one step up from BG
OUTLINE = ManimColor("#3A4150")  # resting stroke of cells and panels

# Syntax colors for CodePanel. Deliberately none of the semantic colors above,
# so code never seems to say "active", "match" or "rejected".
CODE_KEYWORD = ManimColor("#B9A6F2")  # lavender
CODE_FUNCTION = ManimColor("#E59CC4")  # pink: function and class names, builtins
CODE_STRING = ManimColor("#D8C3A5")  # sand
CODE_NUMBER = ManimColor("#E8A87C")  # peach
CODE_COMMENT = MUTED
CODE_TEXT = INK

# ── Fonts ─────────────────────────────────────────────────────────────────────
FONT_SANS = "Inter"
FONT_SANS_BOLD_WEIGHT = "SEMIBOLD"
FONT_MONO = "JetBrains Mono NL"  # NL = no ligatures: Manim needs one glyph per character

# ── Sizes (Manim units; the frame is 14.22 x 8) ──────────────────────────────
SAFE_MARGIN = 0.5
CELL = 0.8  # side of an array cell
STROKE = 2.5
STROKE_ACTIVE = 4.0
HIGHLIGHT_OPACITY = 0.22

TEXT_VALUE = 30  # font_size of values inside cells
TEXT_LABEL = 22  # names and labels next to structures
TEXT_INDEX = 16  # index numbers under cells
TEXT_CAPTION = 30
TEXT_TITLE = 56
TEXT_CODE = 20

# ── Timing (seconds) ─────────────────────────────────────────────────────────
T_FAST = 0.35
T_NORMAL = 0.7

_FONT_DIR = Path(__file__).parent / "fonts"


@cache
def register_fonts() -> None:
    """Register the bundled fonts with Pango so renders look the same on every machine.

    The one file read in visuals/: bundled, versioned font files, so still deterministic.
    """
    for path in sorted(_FONT_DIR.glob("*.ttf")):
        if not manimpango.register_font(str(path)):
            raise RuntimeError(f"could not register font {path}")


class BigOhScene(Scene):
    """Base for every Big Oh! scene: themed background and registered fonts."""

    def setup(self) -> None:
        register_fonts()
        config.background_color = BG
        self.camera.background_color = BG  # pyright: ignore[reportAttributeAccessIssue]
