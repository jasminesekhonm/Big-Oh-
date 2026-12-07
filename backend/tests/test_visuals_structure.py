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
from bigoh.visuals.code_panel import CodePanel
from bigoh.visuals.complexity import ApproachComplexity, ComplexityCard
from bigoh.visuals.counter import OpCounter
from bigoh.visuals.grid import GridView
from bigoh.visuals.hashmap import HashMapView, SetView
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


def scenario_hashmap() -> tuple[list[Mobject], list[Step]]:
    m = HashMapView(label="seen")
    return [m], [
        lambda: m.put(3, 0),
        lambda: m.put(8, 1),
        lambda: m.lookup(2),
        lambda: m.lookup(8),
        lambda: m.put(8, 5),
        lambda: m.highlight(3, theme.GOOD),
        lambda: m.unhighlight(),
        lambda: m.delete(3),
        lambda: m.delete(8),
    ]


def scenario_set() -> tuple[list[Mobject], list[Step]]:
    s = SetView(["a"])
    return [s], [lambda: s.put("b"), lambda: s.lookup("z"), lambda: s.delete("a")]


def scenario_grid() -> tuple[list[Mobject], list[Step]]:
    g = GridView([[None, None], [None, None]], row_labels=["0", "1"], col_labels=["0", "1"])
    return [g], [
        lambda: g.fill(0, 0, 1),
        lambda: g.fill(1, 1, 2, from_cells=[(0, 0), (0, 1)]),
        lambda: g.highlight((1, 1), theme.GOOD),
        lambda: g.unhighlight(),
    ]


def scenario_code() -> tuple[list[Mobject], list[Step]]:
    c = CodePanel("class Solution:\n    def f(self):\n\n        return 1\n", hidden=True)
    return [c], [
        lambda: c.reveal([1, 2, 3]),
        lambda: c.focus(2),
        lambda: c.focus(4),
        lambda: c.unfocus(),
    ]


def scenario_complexity() -> tuple[list[Mobject], list[Step]]:
    card = ComplexityCard(
        [ApproachComplexity("a", "O(n^2)", "O(1)"), ApproachComplexity("b", "O(n)", "O(n)")]
    )
    counter = OpCounter("checks")
    return [card, counter], [
        lambda: card.present(0),
        lambda: card.present(1),
        lambda: card.crown(1),
        lambda: counter.tick(1000),
    ]


ALL = [
    scenario_array,
    scenario_pointer,
    scenario_scalar,
    scenario_hashmap,
    scenario_set,
    scenario_grid,
    scenario_code,
    scenario_complexity,
]


@pytest.mark.parametrize("scenario", ALL, ids=lambda f: f.__name__.removeprefix("scenario_"))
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
