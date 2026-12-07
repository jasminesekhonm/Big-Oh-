"""Lesson validation rejects the mistakes an LLM planner is likely to make."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from bigoh.lesson import LESSON_SCHEMA_VERSION, Lesson

TWO_SUM = Path(__file__).parent / "fixtures" / "lessons" / "0001.json"


@pytest.fixture
def raw() -> dict[str, Any]:
    return Lesson.model_validate_json(TWO_SUM.read_text()).model_dump(mode="json")


def brute(d: dict[str, Any]) -> dict[str, Any]:
    return d["approaches"][0]


def optimal(d: dict[str, Any]) -> dict[str, Any]:
    return d["approaches"][1]


Mutation = Callable[[dict[str, Any]], None]

CASES: dict[str, tuple[Mutation, str]] = {
    "unknown field": (lambda d: d.update(extra=1), "Extra inputs are not permitted"),
    "old schema version": (lambda d: d.update(schema_version=0), "is not the current"),
    "one approach": (lambda d: d["approaches"].pop(), "at least 2"),
    "long summary": (lambda d: d.update(summary="word " * 61), "longer than 60 words"),
    "big example": (lambda d: d["example"].update(nums=list(range(9))), "at most 8"),
    "example params mismatch": (
        lambda d: d["example"].update(k=1),
        "takes exactly the example's parameters",
    ),
    "bad big-o": (lambda d: brute(d)["time"].update(big_o="n^2"), r'must look like "O\(\.\.\.\)"'),
    "missing bottleneck": (lambda d: brute(d).update(bottleneck=None), "needs a bottleneck"),
    "bottleneck on last": (lambda d: optimal(d).update(bottleneck="x"), "bottleneck=None"),
    "pointer without of": (lambda d: brute(d)["bindings"][1].pop("of"), "needs `of`"),
    "of on non-pointer": (
        lambda d: brute(d)["bindings"][0].update(of="nums"),
        "only pointer bindings",
    ),
    "pointer into scalar": (
        lambda d: brute(d)["bindings"][1].update(of="target"),
        "must point into a bound array or string",
    ),
    "unknown view": (lambda d: brute(d)["bindings"][0].update(view="matrix"), "view"),
    "var not in code": (
        lambda d: brute(d)["bindings"].append({"var": "ghost", "view": "scalar"}),
        "is not in code",
    ),
    "duplicate binding": (
        lambda d: brute(d)["bindings"].append({"var": "nums", "view": "array"}),
        "bound more than once",
    ),
    "three sentences": (
        lambda d: brute(d)["beats"][0].update(narration="One. Two. Three."),
        "3 sentences",
    ),
    "long caption": (
        lambda d: brute(d)["beats"][0].update(caption="a b c d e f g h i"),
        "longer than 8 words",
    ),
    "anchor on def line": (
        lambda d: brute(d)["beats"][0]["span"]["start"].update(line=2),
        "does not start a statement",
    ),
    "anchor past the end": (
        lambda d: brute(d)["beats"][0]["span"]["end"].update(line=99),
        "does not start a statement",
    ),
    "hit zero": (lambda d: brute(d)["beats"][0]["span"]["start"].update(hit=0), "counts from 1"),
    "no Solution class": (
        lambda d: brute(d).update(code="def twoSum(nums, target):\n    return []\n"),
        "class Solution",
    ),
    "code does not parse": (
        lambda d: brute(d).update(code="class Solution:\n    def f(self\n"),
        "does not parse",
    ),
}


def test_fixture_is_valid(raw: dict[str, Any]) -> None:
    assert Lesson.model_validate(raw).schema_version == LESSON_SCHEMA_VERSION


@pytest.mark.parametrize("name", CASES)
def test_rejects(raw: dict[str, Any], name: str) -> None:
    mutate, message = CASES[name]
    bad = copy.deepcopy(raw)
    mutate(bad)
    with pytest.raises(ValidationError, match=message):
        Lesson.model_validate(bad)


def test_last_hit_is_allowed(raw: dict[str, Any]) -> None:
    brute(raw)["beats"][0]["span"]["end"]["hit"] = "last"
    Lesson.model_validate(raw)


def test_json_schema_generates() -> None:
    schema = Lesson.model_json_schema()
    assert "StepSpan" in schema["$defs"]
    assert "steps" not in schema["$defs"]["Beat"]["properties"]
