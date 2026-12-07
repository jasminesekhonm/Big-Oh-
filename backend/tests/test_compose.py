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


def test_each_pointer_on_an_array_gets_its_own_lane() -> None:
    from bigoh.compose.layout import pointer_lanes
    from bigoh.lesson import Binding

    bindings = [
        Binding(var="nums", view="array"),
        Binding(var="i", view="pointer", of="nums"),
        Binding(var="left", view="pointer", of="nums"),
        Binding(var="right", view="pointer", of="nums"),
        Binding(var="k", view="pointer", of="nums"),
    ]
    assert pointer_lanes(bindings) == {"i": 0, "left": 1, "right": 2, "k": 3}


def test_three_pointers_on_one_index_do_not_overlap() -> None:
    """3Sum in the eval: i, left and right met on one index and the labels collided."""
    from bigoh.compose.layout_check import check_frame
    from bigoh.visuals.array import ArrayView
    from bigoh.visuals.pointer import Lane, PointerView

    arr = ArrayView([-4, -1, -1, 0, 1, 2])
    lanes: list[tuple[str, Lane]] = [("i", 0), ("l", 1), ("r", 2), ("k", 3)]
    ptrs = [PointerView(arr, 2, label=name, lane=lane) for name, lane in lanes]
    assert check_frame([arr, *ptrs]) == []
    below = [p.label_text.get_center()[1] for p in ptrs if p.lane % 2 == 0]
    assert below[1] < below[0]  # the outer lane sits farther from the array


def test_long_free_text_is_fitted_to_the_safe_width() -> None:
    from bigoh.compose.scene import SAFE_WIDTH
    from bigoh.visuals import theme
    from bigoh.visuals.text import fit, sans

    long_why = "each of the n starts may scan up to n characters before hitting a repeat"
    text = fit(sans(wrap(long_why, 52), size=theme.TEXT_CAPTION), SAFE_WIDTH)
    assert text.width <= SAFE_WIDTH
