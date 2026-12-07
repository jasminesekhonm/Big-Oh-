"""The hand-written fixture lessons are valid, correct and have reachable beat anchors.

These tests execute fixture code in-process. That is fine only because fixtures are
hand-written and reviewed; LLM-generated code runs only in the sandbox.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

from bigoh.lesson import Approach, Lesson, LineHit
from bigoh.lesson.code import analyze_solution

FIXTURES = Path(__file__).parent / "fixtures" / "lessons"
EXPECTED: dict[int, Any] = {1: [3, 4], 70: 8, 121: 4}
FILENAME = "<lesson>"


def load(path: Path) -> Lesson:
    return Lesson.model_validate_json(path.read_text())


def fixture_paths() -> list[Path]:
    return sorted(FIXTURES.glob("*.json"))


def run(approach: Approach, example: dict[str, Any]) -> tuple[Any, list[int]]:
    """Run the approach on the example; return its result and the raw line events."""
    namespace: dict[str, Any] = {}
    exec(compile(approach.code, FILENAME, "exec"), namespace)
    solution = namespace["Solution"]()
    entry = next(
        name
        for name, params in analyze_solution(approach.code).methods.items()
        if sorted(params) == sorted(example)
    )
    method = getattr(solution, entry)
    events: list[int] = []

    def tracer(frame: FrameType, event: str, arg: object) -> Any:
        if frame.f_code.co_filename != FILENAME:
            return None
        if event == "line":
            events.append(frame.f_lineno)
        return tracer

    sys.settrace(tracer)
    try:
        result = method(**example)
    finally:
        sys.settrace(None)
    return result, events


def resolve(anchor: LineHit, events: list[int]) -> int:
    """Index into `events` of the anchored execution (a stand-in for the M2 aligner)."""
    positions = [i for i, line in enumerate(events) if line == anchor.line]
    if not positions:
        raise AssertionError(f"line {anchor.line} never runs")
    if anchor.hit == "last":
        return positions[-1]
    if anchor.hit > len(positions):
        raise AssertionError(f"line {anchor.line} runs {len(positions)} times, not {anchor.hit}")
    return positions[anchor.hit - 1]


def test_all_milestone_fixtures_exist() -> None:
    assert {int(p.stem) for p in fixture_paths()} == {1, 70, 121}


@pytest.mark.parametrize("path", fixture_paths(), ids=lambda p: p.stem)
def test_fixture_validates_and_round_trips(path: Path) -> None:
    lesson = load(path)
    assert lesson.problem_id == int(path.stem)
    again = Lesson.model_validate_json(lesson.model_dump_json())
    assert again == lesson


@pytest.mark.parametrize("path", fixture_paths(), ids=lambda p: p.stem)
def test_every_approach_solves_the_example(path: Path) -> None:
    lesson = load(path)
    for approach in lesson.approaches:
        result, _ = run(approach, lesson.example)
        assert result == EXPECTED[lesson.problem_id], approach.name


@pytest.mark.parametrize("path", fixture_paths(), ids=lambda p: p.stem)
def test_beat_spans_resolve_in_order(path: Path) -> None:
    lesson = load(path)
    for approach in lesson.approaches:
        _, events = run(approach, lesson.example)
        line_counts = Counter(events)
        previous_end = -1
        for n, beat in enumerate(approach.beats, 1):
            if beat.span is None:
                continue
            where = f"{approach.name}, beat {n} (line counts {dict(line_counts)})"
            start = resolve(beat.span.start, events)
            end = resolve(beat.span.end, events)
            assert start <= end, f"{where}: span ends before it starts"
            assert start > previous_end, f"{where}: overlaps the previous beat"
            previous_end = end
