"""Every fixture lesson composes end to end with a clean layout: no LLM, no network,
no frames written (dry run), so this stays fast."""

from __future__ import annotations

from pathlib import Path

import pytest
from manim import tempconfig

from bigoh.compose.scene import LessonScene, code_chunks, wrap

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    "path", sorted((FIXTURES / "lessons").glob("*.json")), ids=lambda p: p.stem
)
def test_fixture_composes_with_clean_layout(path: Path) -> None:
    class Scene(LessonScene):
        lesson_path = str(path)
        traces_path = str(FIXTURES / "traces" / path.name)
        problem_path = str(FIXTURES / "problems" / path.name)
        strict_layout = True

    # Manim 0.22's dry run still draws every frame, and tempconfig's default is
    # 1080p60. Layout doesn't depend on resolution or frame rate, so draw tiny.
    fast = {"dry_run": True, "disable_caching": True, "pixel_width": 320, "pixel_height": 180}
    with tempconfig({**fast, "frame_rate": 5, "verbosity": "ERROR", "progress_bar": "none"}):
        scene = Scene()
        scene.render()
    assert scene.layout_problems == []
    assert 60 < scene.time < 300, f"video would be {scene.time:.0f}s"


def test_code_chunks_split_at_blank_lines() -> None:
    assert code_chunks("a\nb\n\nc\nd\ne\nf\n") == [[1, 2, 3], [4, 5, 6], [7]]


def test_wrap() -> None:
    assert wrap("one two three four", width=9) == "one two\nthree\nfour"
