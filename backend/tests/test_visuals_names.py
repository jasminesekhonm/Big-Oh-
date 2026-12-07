"""Primitives must not shadow Manim's own names.

Manim calls Mobject methods like set, move_to, remove and show internally, and
`.animate` / save_state write the attributes target and saved_state. A primitive
that reuses one of those names breaks in ways that only show up at render time.
"""

from __future__ import annotations

from manim import VGroup

from bigoh.visuals.array import ArrayView
from bigoh.visuals.code_panel import CodePanel
from bigoh.visuals.complexity import ApproachComplexity, ComplexityCard
from bigoh.visuals.counter import OpCounter
from bigoh.visuals.grid import GridView
from bigoh.visuals.hashmap import HashMapView, SetView
from bigoh.visuals.pointer import PointerView
from bigoh.visuals.scalar import ScalarView


def manim_names() -> set[str]:
    probe = VGroup()
    probe.generate_target()
    probe.save_state()
    return set(dir(VGroup)) | set(vars(probe))


def samples() -> list[VGroup]:
    arr = ArrayView([1, 2])
    return [
        arr,
        PointerView(arr, 0, label="i"),
        ScalarView("x", 1),
        HashMapView({1: 2}),
        SetView([1]),
        GridView([[1]]),
        CodePanel("class Solution:\n    pass\n"),
        ComplexityCard([ApproachComplexity("a", "O(n)", "O(1)")]),
        OpCounter(),
    ]


def test_no_primitive_shadows_manim_names() -> None:
    reserved = manim_names()
    base_instance = set(vars(VGroup()))

    class Empty(VGroup):
        pass

    injected = set(vars(Empty))  # what Manim's metaclass adds to every subclass
    clashes: list[str] = []
    for mob in samples():
        own_methods = {
            name
            for cls in type(mob).__mro__
            if cls.__module__.startswith("bigoh.")
            for name in vars(cls)
            if not name.startswith("__") and name not in injected
        }
        own_attrs = set(vars(mob)) - base_instance
        for name in sorted((own_methods | own_attrs) & reserved):
            clashes.append(f"{type(mob).__name__}.{name}")
    assert not clashes, f"shadow Manim names: {clashes}"


def test_lesson_scene_does_not_shadow_scene_methods() -> None:
    from manim import Scene

    from bigoh.compose.scene import LessonScene

    allowed = {"construct", "setup"}  # the methods a Scene subclass is meant to override
    own = {n for n in vars(LessonScene) if not n.startswith("_")}
    clashes = sorted((own & set(dir(Scene))) - allowed)
    assert not clashes, f"LessonScene shadows Scene: {clashes}"
