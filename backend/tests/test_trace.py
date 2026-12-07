"""Recorder, aligner and diff engine. Recorder tests run tiny hand-written code in-process."""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from bigoh.lesson import Binding, Lesson, LineHit, StepSpan
from bigoh.trace.align import AlignError, resolve_span, step_index
from bigoh.trace.diff import (
    Bind,
    CellSet,
    MapDel,
    MapPut,
    PointerMove,
    Pop,
    Push,
    Rebind,
    ScalarSet,
    Swap,
    Unbind,
    diff,
)
from bigoh.trace.models import Trace, TraceSet
from bigoh.trace.recorder import encode, record

FIXTURES = Path(__file__).parent / "fixtures"

COUNTER = """class Solution:
    def f(self, n):
        total = 0
        for i in range(n):
            total += i
        return total
"""


def trace_of(code: str, entry: str, example: dict[str, Any], names: list[str], **kw: Any) -> Trace:
    return Trace.model_validate(
        {"approach": 0, "entry": entry, **record(code, entry, example, names, **kw)}
    )


def test_encode_is_json_safe_and_deterministic() -> None:
    value = {3: [1, 2], "a": {"x", "b"}, "f": float("inf"), "t": (1, 2)}
    enc = encode(value)
    assert enc == {
        "__map__": [
            [3, [1, 2]],
            ["a", {"__set__": ["b", "x"]}],
            ["f", {"__float__": "inf"}],
            ["t", [1, 2]],
        ]
    }
    assert json.loads(json.dumps(enc)) == enc


def test_record_result_and_steps() -> None:
    t = trace_of(COUNTER, "f", {"n": 3}, ["total", "i"])
    assert t.result == 3 and not t.truncated and t.error is None
    assert t.steps[0].event == "call" and t.steps[-1].event == "return"
    assert t.steps[-1].ret == 3
    # Every step's snapshot differs from the previous line step (that's what merging means).
    lines = [s for s in t.steps if s.event == "line"]
    assert all(a.vars != b.vars for a, b in itertools.pairwise(lines))


def test_merged_step_keeps_the_last_line_and_its_raw_range() -> None:
    t = trace_of(COUNTER, "f", {"n": 2}, ["total"])
    for s in t.steps:
        covered = [ln for ln in t.raw_lines[s.raw[0] : s.raw[1] + 1] if ln]
        if s.event == "line":
            assert covered[-1] == s.line


def test_truncation_and_errors() -> None:
    t = trace_of(COUNTER, "f", {"n": 10_000}, ["total"], max_events=50)
    assert t.truncated and t.result is None and len(t.raw_lines) == 50
    crash = "class Solution:\n    def f(self, n):\n        return 1 // n\n"
    t = trace_of(crash, "f", {"n": 0}, [])
    assert t.error == "ZeroDivisionError: integer division or modulo by zero"


def test_align_counts_raw_line_events() -> None:
    t = trace_of(COUNTER, "f", {"n": 3}, ["total", "i"])
    first = step_index(LineHit(line=5, hit=1), t)
    last = step_index(LineHit(line=5, hit="last"), t)
    assert first < last
    assert resolve_span(StepSpan(start=LineHit(line=4), end=LineHit(line=6)), t)[0] <= last
    with pytest.raises(AlignError, match="runs 3 times"):
        step_index(LineHit(line=5, hit=4), t)
    with pytest.raises(AlignError, match=r"ends .* before it starts"):
        resolve_span(StepSpan(start=LineHit(line=6), end=LineHit(line=3)), t)


B = {
    "a": Binding(var="a", view="array"),
    "p": Binding(var="p", view="pointer", of="a"),
    "s": Binding(var="s", view="scalar"),
    "m": Binding(var="m", view="hashmap"),
    "set": Binding(var="set", view="set"),
    "st": Binding(var="st", view="stack"),
    "q": Binding(var="q", view="queue"),
    "g": Binding(var="g", view="grid"),
}


@pytest.mark.parametrize(
    ("var", "before", "after", "ops"),
    [
        ("a", None, [1], [Bind("a", [1])]),
        ("a", [1], None, [Unbind("a")]),
        ("a", [1, 2, 3], [1, 9, 3], [CellSet("a", 1, 9)]),
        ("a", [1, 2, 3], [3, 2, 1], [Swap("a", 0, 2)]),
        ("a", [1], [1, 2], [Push("a", 2)]),
        ("a", [1, 2], [5], [Rebind("a", [5])]),
        ("p", 0, 2, [PointerMove("p", 0, 2)]),
        ("p", 0, None, [Unbind("p")]),
        ("p", 0, True, [Rebind("p", True)]),
        ("s", 1, 2, [ScalarSet("s", 2)]),
        ("m", {"__map__": [[1, 0]]}, {"__map__": [[1, 0], [2, 1]]}, [MapPut("m", 2, 1)]),
        ("m", {"__map__": [[1, 0]]}, {"__map__": [[1, 5]]}, [MapPut("m", 1, 5)]),
        ("m", {"__map__": [[1, 0], [2, 1]]}, {"__map__": [[2, 1]]}, [MapDel("m", 1)]),
        ("set", {"__set__": ["a"]}, {"__set__": ["a", "b"]}, [MapPut("set", "b", None)]),
        ("st", [1, 2], [1, 2, 3], [Push("st", 3)]),
        ("st", [1, 2, 3], [1], [Pop("st"), Pop("st")]),
        ("q", [1, 2, 3], [2, 3], [Pop("q", front=True)]),
        ("g", [[0, 0], [0, 0]], [[0, 0], [0, 7]], [CellSet("g", (1, 1), 7)]),
    ],
)
def test_diff(var: str, before: Any, after: Any, ops: list[Any]) -> None:
    prev = {} if before is None else {var: before}
    nxt = {} if after is None else {var: after}
    assert diff(prev, nxt, [B[var]]) == ops


@pytest.mark.parametrize(
    "path", sorted((FIXTURES / "lessons").glob("*.json")), ids=lambda p: p.stem
)
def test_fixture_traces_are_fresh(path: Path) -> None:
    """The committed traces match a fresh recording (rerun tests/fixtures/make_traces.py)."""
    from tests.fixtures.make_traces import trace_lesson

    lesson = Lesson.model_validate_json(path.read_text())
    committed = TraceSet.model_validate_json((FIXTURES / "traces" / path.name).read_text())
    assert trace_lesson(lesson) == committed


def test_recorder_and_harness_share_the_leetcode_prelude() -> None:
    from bigoh.trace import recorder
    from bigoh.verify import harness

    assert recorder.PRELUDE == harness.PRELUDE
    code = (
        "class Solution:\n"
        "    def f(self, xs: List[int]) -> int:\n"
        "        c = Counter(xs)\n"
        "        return max(c.values())\n"
    )
    assert record(code, "f", {"xs": [1, 1, 2]}, ["c"])["result"] == 2
