"""`bigoh make` orchestration: repair loop, degradation, beat revision, reuse.

Claude is replaced by scripted completions built from the reviewed fixture lessons,
LeetCode by recorded-shape responses, and the sandbox by LocalProcessRunner, which
is acceptable only because every piece of code here is reviewed fixture code.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from bigoh.jobs.pipeline import JobLog, Models, Pipeline, PipelineError
from bigoh.leetcode import LeetCodeClient
from bigoh.lesson import Lesson
from bigoh.llm.client import Completion, ReplayLLM, Usage
from bigoh.llm.schema import lesson_to_wire
from tests.sandbox_support import LocalProcessRunner
from tests.test_leetcode import FakeLeetCode

FIXTURES = Path(__file__).parent / "fixtures"
GOOD = json.loads((FIXTURES / "lessons" / "0001.json").read_text())
BUG = ("return [seen[need], i]", "return [i, i]")


def lesson(raw: dict[str, Any]) -> Lesson:
    return Lesson.model_validate(raw)


def plan(raw: dict[str, Any]) -> Completion:
    text = json.dumps(lesson_to_wire(lesson(raw)))
    return Completion(
        text, [{"type": "text", "text": text}], "end_turn", Usage("claude-opus-5-5", 10_000, 5_000)
    )


def repair(code: str) -> Completion:
    text = json.dumps({"code": code, "notes": "Fixed the returned indices."})
    return Completion(
        text, [{"type": "text", "text": text}], "end_turn", Usage("claude-sonnet-5-5", 2_000, 500)
    )


def broken(raw: dict[str, Any], approach: int) -> dict[str, Any]:
    out = copy.deepcopy(raw)
    out["approaches"][approach]["code"] = out["approaches"][approach]["code"].replace(*BUG)
    return out


def pipeline(tmp_path: Path, *completions: Completion) -> tuple[Pipeline, ReplayLLM, list[str]]:
    llm = ReplayLLM(list(completions))
    said: list[str] = []
    cache = tmp_path / "cache"
    cache.mkdir(exist_ok=True)
    (cache / "slugs.json").write_text(json.dumps({"1": "two-sum", "146": "lru-cache"}))
    p = Pipeline(
        llm=llm,
        runner=LocalProcessRunner(tmp_path / "sandbox"),
        image="unused",
        leetcode=LeetCodeClient(
            cache,
            http=httpx.Client(transport=httpx.MockTransport(FakeLeetCode())),
            sleep=lambda s: None,
        ),
        models=Models("claude-opus-5-5", "claude-sonnet-5-5"),
        work_dir=tmp_path / "work",
        say=said.append,
    )
    return p, llm, said


def job_json(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "work" / "0001" / "job.json").read_text())


def test_happy_path_writes_every_artifact(tmp_path: Path) -> None:
    p, llm, _ = pipeline(tmp_path, plan(GOOD))
    log = p.make(1, render=False)
    job = tmp_path / "work" / "0001"
    for name in ("problem.json", "lesson.json", "verify.json", "traces.json", "job.json"):
        assert (job / name).exists(), name
    assert Lesson.model_validate_json((job / "lesson.json").read_text()) == lesson(GOOD)
    assert '"statement": "<p>Placeholder' in (job / "problem.json").read_text()
    assert not log.degraded and not llm.completions
    meta = job_json(tmp_path)
    assert meta["cost_usd"] == pytest.approx((10_000 * 4 + 5_000 * 20) / 1e6)  # pyright: ignore[reportUnknownMemberType]
    assert set(meta["stages"]) == {"fetch", "plan", "verify", "trace"}


def test_failing_code_is_repaired(tmp_path: Path) -> None:
    good_code = GOOD["approaches"][1]["code"]
    p, llm, said = pipeline(tmp_path, plan(broken(GOOD, 1)), repair(good_code))
    log = p.make(1, render=False)
    assert not log.degraded and not llm.completions
    assert any("repair 1: One-pass hash map" in s for s in said)
    assert any(n.startswith("repaired One-pass hash map") for n in log.notes)
    saved = Lesson.model_validate_json((tmp_path / "work" / "0001" / "lesson.json").read_text())
    assert saved.approaches[1].code == good_code
    assert llm.requests[1].model == "claude-sonnet-5-5"


def three_approaches() -> dict[str, Any]:
    raw = copy.deepcopy(GOOD)
    middle = copy.deepcopy(raw["approaches"][1])
    middle["name"] = "Hash map, buggy draft"
    middle["code"] = middle["code"].replace(*BUG)
    middle["bottleneck"] = "It still returns the wrong pair of indices."
    raw["approaches"].insert(1, middle)
    return raw


def test_unrepairable_approach_is_dropped_and_lesson_degraded(tmp_path: Path) -> None:
    still_broken = three_approaches()["approaches"][1]["code"]
    p, _, _ = pipeline(tmp_path, plan(three_approaches()), *[repair(still_broken)] * 3)
    log = p.make(1, render=False)
    saved = Lesson.model_validate_json((tmp_path / "work" / "0001" / "lesson.json").read_text())
    assert log.degraded and saved.degraded
    assert [a.name for a in saved.approaches] == ["Brute force", "One-pass hash map"]
    assert saved.approaches[-1].bottleneck is None
    assert "degraded: dropped unverified Hash map, buggy draft" in log.notes


def test_too_few_verified_approaches_fails_clearly(tmp_path: Path) -> None:
    still_broken = broken(GOOD, 1)["approaches"][1]["code"]
    p, _, _ = pipeline(tmp_path, plan(broken(GOOD, 1)), *[repair(still_broken)] * 3)
    with pytest.raises(PipelineError, match="fewer than two verified approaches"):
        p.make(1, render=False)
    assert "verify" in job_json(tmp_path)["stages"]  # job.json is written even on failure


def test_beats_that_miss_the_trace_are_revised(tmp_path: Path) -> None:
    off = copy.deepcopy(GOOD)
    off["approaches"][1]["beats"][0]["span"]["end"]["hit"] = 99
    p, llm, said = pipeline(tmp_path, plan(off), plan(GOOD))
    log = p.make(1, render=False)
    assert any("beat problem" in s for s in said)
    feedback = llm.requests[1].messages[0]["content"]
    assert "approach 1 (One-pass hash map) beat 1: line" in feedback
    assert "times on the example, not 99" in feedback
    assert any(n.startswith("beats revised") for n in log.notes)


def test_existing_lesson_is_reused_without_claude(tmp_path: Path) -> None:
    p, _, _ = pipeline(tmp_path, plan(GOOD))
    p.make(1, render=False)
    again, llm, said = pipeline(tmp_path)
    again.make(1, render=False)
    assert not llm.requests and any("reusing lesson.json" in s for s in said)


def test_design_problems_stop_early(tmp_path: Path) -> None:
    p, llm, _ = pipeline(tmp_path)
    with pytest.raises(PipelineError, match="design problem"):
        p.make(146, render=False)
    assert not llm.requests


def test_job_log_totals() -> None:
    log = JobLog(problem_id=1, usages=[Usage("claude-opus-5-5", 1000, 100, 50)])
    data = log.to_json()
    assert data["tokens"] == {"input": 1000, "output": 100, "cache_read": 50}


def test_eval_rows_and_report(tmp_path: Path) -> None:
    from bigoh.jobs.eval import format_report, read_problem_list, row_from_job, run_eval

    problems = tmp_path / "problems.txt"
    problems.write_text("# comment\n1   # two sum\n\n146\n")
    assert read_problem_list(problems) == [1, 146]
    good_code = GOOD["approaches"][1]["code"]
    p, _, _ = pipeline(tmp_path, plan(broken(GOOD, 1)), repair(good_code))
    rows = run_eval([1, 146], p, render=False)
    one, lru = rows
    assert one.plan_valid and one.verified and one.repairs == 1
    assert one.tests_pass and not one.differential_pass  # no expected outputs: approaches disagreed
    assert one.cost_usd is not None and one.input_tokens == 12_000
    assert not lru.plan_valid and lru.error and "design problem" in lru.error
    report = format_report(rows)
    assert "| 1 | ✓ | ✓ | ✗ | ✓ | 1 |" in report and "verified 1/2" in report
    assert row_from_job(9, tmp_path / "missing.json").error == "no job.json"
