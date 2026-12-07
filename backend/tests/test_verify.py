"""Verifier: expected-output parsing, comparison, judging, and the harness itself.

Harness runs here use LocalProcessRunner on reviewed fixture code only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from bigoh.leetcode import Param, Problem, Signature
from bigoh.lesson import Lesson, TestSpec
from bigoh.sandbox import DockerRunner
from bigoh.verify.compare import equal
from bigoh.verify.expected import expected_outputs
from bigoh.verify.harness import from_list_node, from_tree, input_size, to_list_node, to_tree
from bigoh.verify.stage import complexity_check, expected_slope, judge, verify_lesson
from tests.sandbox_support import IMAGE, LocalProcessRunner, docker

FIXTURES = Path(__file__).parent / "fixtures"


def lesson(pid: str = "0001", **changes: Any) -> Lesson:
    data = json.loads((FIXTURES / "lessons" / f"{pid}.json").read_text())
    data.update(changes)
    return Lesson.model_validate(data)


def two_sum_problem(statement: str | None) -> Problem:
    return Problem(
        id=1,
        slug="two-sum",
        title="Two Sum",
        difficulty="Easy",
        signature=Signature(
            name="twoSum",
            params=[Param(name="nums", type="integer[]"), Param(name="target", type="integer")],
            return_type="integer[]",
        ),
        examples=[{"nums": [2, 7, 11, 15], "target": 9}, {"nums": [3, 2, 4], "target": 6}],
        statement=statement,
    )


OLD_STYLE = """<pre><strong>Input:</strong> nums = [2,7,11,15], target = 9
<strong>Output:</strong> [0,1]
<strong>Explanation:</strong> placeholder</pre>
<pre><strong>Input:</strong> nums = [3,2,4], target = 6
<strong>Output:</strong> [1,2]
</pre>"""

NEW_STYLE = """<div class="example-block"><p><strong>Input:</strong>
<span class="example-io">s = "a&amp;b"</span></p><p><strong>Output:</strong>
<span class="example-io">"a&amp;b"</span></p></div><div class="example-block">
<p><strong>Output:</strong> <span class="example-io">true</span></p></div>"""


# ---------------------------------------------------------------- parsing and comparing


def test_expected_outputs_both_html_styles() -> None:
    assert expected_outputs(OLD_STYLE, 2) == [[0, 1], [1, 2]]
    assert expected_outputs(NEW_STYLE, 2) == ["a&b", True]


def test_expected_outputs_misaligned_or_missing() -> None:
    assert expected_outputs(OLD_STYLE, 3) == [None, None, None]
    assert expected_outputs(None, 2) == [None, None]
    assert expected_outputs("<strong>Output:</strong> see the picture\n", 1) == [None]


@pytest.mark.parametrize(
    ("a", "b", "mode", "same"),
    [
        ([0, 1], [0, 1], "exact", True),
        ([0, 1], [1, 0], "exact", False),
        ([0, 1], [1, 0], "unordered", True),
        ([[1, 2], [0]], [[0], [1, 2]], "unordered", True),
        ([1, 1, 2], [1, 2, 2], "unordered", False),
        (True, 1, "exact", False),
        (2, 2.0, "exact", True),
        (0.3333333, 1 / 3, "float", True),
        (0.3333333, 1 / 3, "exact", False),
        ({"a": [1]}, {"a": [1]}, "exact", True),
        ("1", 1, "exact", False),
    ],
)
def test_equal(a: Any, b: Any, mode: Any, same: bool) -> None:
    assert equal(a, b, mode) is same


def test_list_and_tree_round_trip() -> None:
    assert from_list_node(to_list_node([1, 2, 3])) == [1, 2, 3]
    assert from_list_node(to_list_node([])) == []
    for level in ([1, None, 2, 3], [3, 9, 20, None, None, 15, 7], [], [1]):
        assert from_tree(to_tree(level)) == level


# ---------------------------------------------------------------- test spec


def test_test_spec_static_checks() -> None:
    gen = "def generate(rng, n):\n    return {}\n"
    TestSpec(generator=gen)
    TestSpec(generator=gen, compare="checker", checker="def check(args, output):\n    return 1\n")
    with pytest.raises(ValidationError, match="generate"):
        TestSpec(generator="def gen(rng, n): pass\n")
    with pytest.raises(ValidationError, match=r"must take \('rng', 'n'\)"):
        TestSpec(generator="def generate(n): pass\n")
    with pytest.raises(ValidationError, match="needs a checker"):
        TestSpec(generator=gen, compare="checker")
    with pytest.raises(ValidationError, match="only used with"):
        TestSpec(generator=gen, checker="def check(args, output): pass\n")
    with pytest.raises(ValidationError, match="does not parse"):
        TestSpec(generator="def generate(rng, n:\n")


# ---------------------------------------------------------------- judging (pure)


def ok(output: Any, **kw: Any) -> dict[str, Any]:
    return {"status": "ok", "output": output, "seconds": 0.0, **kw}


def data(cases: list[dict[str, Any]], *rows: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    return {"cases": cases, "results": list(rows), **kw}


EX = {"args": {"nums": [2, 7], "target": 9}, "source": "example", "n": None}
GEN = {"args": {"nums": [1, 2], "target": 3}, "source": "generated", "n": 2}
BIG = {"args": {"nums": [0] * 64, "target": 0}, "source": "generated", "n": 64}


def test_wrong_against_leetcode_expected() -> None:
    r = judge(lesson(), data([EX], [ok([0, 1])], [ok([0, 0])]), [[0, 1]])
    assert r.approaches[0].passed and not r.approaches[1].passed
    f = r.approaches[1].failures[0]
    assert (f.kind, f.expected, f.actual, f.source) == ("wrong", [0, 1], [0, 0], "example")
    assert r.examples_with_expected == 1


def test_without_expected_brute_is_the_tiebreak() -> None:
    r = judge(lesson(), data([GEN], [ok([0, 1])], [ok([1, 1])]), [])
    assert r.approaches[0].passed
    assert r.approaches[1].failures[0].kind == "disagrees"
    assert r.approaches[1].failures[0].expected == [0, 1]


def test_majority_outvotes_a_wrong_brute_force() -> None:
    three = lesson("0001")
    data3 = json.loads((FIXTURES / "lessons" / "0001.json").read_text())
    data3["approaches"].insert(1, {**data3["approaches"][0], "name": "Sorted two pointers"})
    three = Lesson.model_validate(data3)
    r = judge(three, data([GEN], [ok([9, 9])], [ok([0, 1])], [ok([1, 0])]), [])
    assert [a.passed for a in r.approaches] == [False, True, True]  # unordered: [0,1] == [1,0]


def test_slow_brute_force_on_large_inputs_is_skipped() -> None:
    r = judge(
        lesson(),
        data([GEN, BIG], [ok([0, 1]), {"status": "timeout"}], [ok([0, 1]), ok([0, 1])]),
        [],
    )
    assert r.passed and r.approaches[0].slow_skips == 1


def test_final_approach_may_not_time_out_and_errors_always_fail() -> None:
    r = judge(
        lesson(),
        data(
            [GEN, BIG],
            [{"status": "error", "error": "IndexError: x"}, ok([0, 1])],
            [ok([0, 1]), {"status": "timeout"}],
        ),
        [],
    )
    assert [f.kind for f in r.approaches[0].failures] == ["error"]
    assert [f.kind for f in r.approaches[1].failures] == ["timeout"]


def test_checker_mode_uses_valid_flags() -> None:
    spec = {"generator": "def generate(rng, n):\n    return {}\n", "compare": "checker"}
    spec["checker"] = "def check(args, output):\n    return True\n"
    les = lesson(tests=spec)
    r = judge(les, data([EX], [ok([1, 0], valid=True)], [ok([5, 5], valid=False)]), [[0, 1]])
    assert r.approaches[0].passed  # [1,0] isn't LeetCode's [0,1], but the checker accepts it
    assert r.approaches[1].failures[0].kind == "invalid"


def test_generator_error_is_a_warning() -> None:
    r = judge(lesson(), data([EX], [ok([0, 1])], [ok([0, 1])], generator_error="boom"), [[0, 1]])
    assert r.passed and r.warnings == ["boom"]


# ---------------------------------------------------------------- complexity


def test_expected_slope() -> None:
    assert expected_slope("O(n)") == pytest.approx(1.0)  # pyright: ignore[reportUnknownMemberType]
    assert expected_slope("O(n^2)") == pytest.approx(2.0)  # pyright: ignore[reportUnknownMemberType]
    assert expected_slope("O(1)") == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]
    assert expected_slope("O(2^n)") is None
    assert expected_slope("O(wat)") is None


def test_complexity_warns_on_a_wrong_claim_only_when_measurable() -> None:
    les = lesson("0121")
    quad = [{"n": n, "status": "ok", "seconds": (n / 1000) ** 2 * 0.01} for n in (1e3, 1e4, 1e5)]
    check = complexity_check(les, [{**p, "n": int(p["n"])} for p in quad])
    assert check.warning and "~n^2.00" in check.warning
    tiny = [{"n": n, "status": "ok", "seconds": 1e-5} for n in (1000, 10000, 100000)]
    assert complexity_check(les, tiny).warning is None
    slow = [{"n": 1000, "status": "ok", "seconds": 0.1}, {"n": 10000, "status": "timeout"}]
    assert "timeout at n=10000" in (complexity_check(les, slow).warning or "")


def test_complexity_fits_real_input_sizes_not_n() -> None:
    les = lesson("0121")  # claims O(n)
    # The generator capped the input at 1000 (LeetCode's limit): flat times, no claim.
    capped = [{"n": n, "size": 1000, "status": "ok", "seconds": 0.05} for n in (1e3, 1e4, 1e5)]
    check = complexity_check(les, [{**p, "n": int(p["n"])} for p in capped])
    assert check.warning is None and check.measured_slope is None
    # Linear in the real size even though n ran further.
    sized = [(1000, 1000, 0.01), (10000, 10000, 0.1), (100000, 50000, 0.5)]
    rows = [{"n": n, "size": z, "status": "ok", "seconds": t} for n, z, t in sized]
    check = complexity_check(les, rows)
    assert check.warning is None
    assert check.measured_slope == pytest.approx(1.0)  # pyright: ignore[reportUnknownMemberType]


def test_input_size() -> None:
    assert input_size({"nums": [1, 2, 3], "target": 9}) == 3
    assert input_size({"text1": "abcd", "text2": "ab"}) == 4
    assert input_size({"grid": [[1, 2, 3], [4, 5, 6]]}) == 6
    assert input_size({"n": 40}) == 0


# ---------------------------------------------------------------- harness end to end


@pytest.mark.parametrize("pid", ["0001", "0070", "0121"])
def test_fixtures_pass_verification(pid: str, tmp_path: Path) -> None:
    r = verify_lesson(lesson(pid), None, LocalProcessRunner(tmp_path), "unused", complexity=False)
    assert r.passed, r.model_dump()
    assert r.cases > 10


def test_examples_with_expected_outputs_catch_a_bug(tmp_path: Path) -> None:
    data_ = json.loads((FIXTURES / "lessons" / "0001.json").read_text())
    code = data_["approaches"][1]["code"]
    data_["approaches"][1]["code"] = code.replace("return [seen[need], i]", "return [i, i]")
    broken = Lesson.model_validate(data_)
    r = verify_lesson(
        broken, two_sum_problem(OLD_STYLE), LocalProcessRunner(tmp_path), "x", complexity=False
    )
    assert r.approaches[0].passed and not r.approaches[1].passed
    first = r.approaches[1].failures[0]
    assert (first.kind, first.source, first.expected) == ("wrong", "example", [0, 1])
    assert r.approaches[1].failure_count > 2  # generated cases catch it too


def test_crash_and_infinite_loop_are_contained(tmp_path: Path) -> None:
    data_ = json.loads((FIXTURES / "lessons" / "0121.json").read_text())
    code = data_["approaches"][1]["code"]
    data_["approaches"][1]["code"] = code.replace("return best", "while True:\n            pass")
    looping = Lesson.model_validate(data_)
    r = verify_lesson(looping, None, LocalProcessRunner(tmp_path), "x", complexity=False)
    kinds = {f.kind for f in r.approaches[1].failures}
    assert kinds == {"timeout"} and r.approaches[0].passed


@pytest.mark.docker
@docker
def test_verify_in_container_with_complexity() -> None:
    r = verify_lesson(lesson("0121"), None, DockerRunner(), IMAGE)
    assert r.passed and r.complexity is not None
    assert r.complexity.measured_slope is not None


@pytest.mark.docker
@docker
def test_recorded_claude_lesson_verifies_in_container() -> None:
    """Code written by Claude runs only in the sandbox, even when replayed from a recording."""
    from bigoh.llm.client import ReplayLLM
    from bigoh.llm.planner import plan_lesson
    from tests.test_llm import LONGEST_SUBSTRING

    llm = ReplayLLM.from_files(FIXTURES / "llm" / "0003_0.json")
    planned = plan_lesson(LONGEST_SUBSTRING, llm, "claude-opus-5-5").lesson
    r = verify_lesson(planned, LONGEST_SUBSTRING, DockerRunner(), IMAGE, complexity=False)
    assert r.passed, r.model_dump()
