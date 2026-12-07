"""Playing a primitive's operations must never restructure the scene.

Manim silently pulls children out of their group when an animation's mobject
isn't in the scene (bare AnimationGroup, Swap) or is removed (FadeOut on a
child). The symptom is wrong drawing order, e.g. cells painted over values.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from manim import Animation, Mobject, Scene, tempconfig

from bigoh.visuals import theme
from bigoh.visuals.array import ArrayView
from bigoh.visuals.pointer import PointerView
from bigoh.visuals.scalar import ScalarView

Step = Callable[[], Animation]


def scenario_array() -> tuple[list[Mobject], list[Step]]:
    arr = ArrayView([3, 8, 1, 6, 4], label="nums")
    return [arr], [
        lambda: arr.highlight(1),
        lambda: arr.set_cell(1, 12),
        lambda: arr.highlight([0, 2], theme.BAD),
        lambda: arr.unhighlight(),
        lambda: arr.window(1, 3),
        lambda: arr.window(2, 4),
        lambda: arr.clear_window(),
        lambda: arr.swap(0, 4),
    ]


def scenario_pointer() -> tuple[list[Mobject], list[Step]]:
    arr = ArrayView([1, 2, 3])
    i = PointerView(arr, 0, label="i")
    j = PointerView(arr, 0, label="j", lane=1)
    return [arr, i, j], [
        lambda: i.point_to(2),
        lambda: j.point_to(3),
        lambda: j.recolor(theme.MUTED),
    ]


def scenario_scalar() -> tuple[list[Mobject], list[Step]]:
    s = ScalarView("best", 0)
    return [s], [lambda: s.set_value(4), lambda: s.highlight(theme.GOOD), lambda: s.unhighlight()]


@pytest.mark.parametrize("scenario", [scenario_array, scenario_pointer, scenario_scalar])
def test_operations_keep_scene_structure(
    scenario: Callable[[], tuple[list[Mobject], list[Step]]],
) -> None:
    seen: list[list[Mobject]] = []

    class Probe(Scene):
        def construct(self) -> None:
            mobs, steps = scenario()
            self.add(*mobs)
            seen.append(list(self.mobjects))
            for step in steps:
                self.play(step(), run_time=0.1)
                seen.append(list(self.mobjects))
            assert all(m in self.mobjects for m in mobs)

    with tempconfig({"dry_run": True, "verbosity": "ERROR", "progress_bar": "none"}):
        Probe().render()
    before, *after = seen
    assert all(s == before for s in after), "an operation restructured the scene"
