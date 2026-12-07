"""The verify stage: Lesson (+ Problem) → VerifyReport, by running tests in the sandbox.

Cases: LeetCode's examples (expected outputs read from the statement), the
lesson's own example, and inputs from the lesson's generator. Without an
expected output, approaches are judged against each other: the largest group of
equal outputs is taken as right (ties go to the group with the first approach),
so a lone dissenter is the one sent to repair. A non-final approach that times
out on a large generated input is a slow skip, not a failure: brute force is
allowed to be slow.

The complexity check times the final approach at n = 1e3, 1e4, 1e5 and only
ever warns: timing is noisy.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError

from bigoh.leetcode.models import Problem
from bigoh.lesson import Lesson
from bigoh.lesson.code import entry_method
from bigoh.sandbox import TIMEOUT_TESTS_S, SandboxRunner
from bigoh.verify import harness
from bigoh.verify.compare import equal
from bigoh.verify.expected import expected_outputs
from bigoh.verify.models import (
    MAX_FAILURES_KEPT,
    ApproachReport,
    ComplexityCheck,
    Failure,
    TimingPoint,
    VerifyReport,
)
from bigoh.visuals.growth import growth_of

HARNESS_SOURCE = Path(harness.__file__).read_text(encoding="utf-8")
OUTPUT = "results.json"
SIZES = [1, 2, 3, 4, 5, 6, 7, 8, 8, 8, 8, 8, 16, 16, 32, 32, 64, 64]
SLOW_OK_ABOVE = 8
"""Brute force may time out on generated inputs larger than this."""
CALL_LIMIT_S = 1.0
TIMING_SIZES = [1_000, 10_000, 100_000]
TIMING_TIMEOUT_S = 40.0
TIMING_CALL_LIMIT_S = 8.0
SLOPE_TOLERANCE = 0.5
MIN_TIMING_S = 0.002
MIN_SIZE_SPAN = 10  # fit a slope only over inputs whose sizes span at least 10x


class VerifyError(RuntimeError):
    """The verifier itself could not run (not: a solution failed its tests)."""


def build_job(lesson: Lesson, problem: Problem | None, *, timing: bool = False) -> dict[str, Any]:
    keys = list(lesson.example)
    sig = problem.signature if problem is not None else None
    fixed: list[dict[str, Any]] = []
    if problem is not None:
        fixed += [{"args": ex, "source": "example"} for ex in problem.examples]
    fixed.append({"args": lesson.example, "source": "lesson"})
    return {
        "param_types": {p.name: p.type for p in sig.params} if sig else {k: "" for k in keys},
        "return_type": sig.return_type if sig else "",
        "approaches": [
            {"approach": n, "entry": entry_method(a.code, keys), "code": a.code}
            for n, a in enumerate(lesson.approaches)
        ],
        "fixed": fixed,
        "generator": lesson.tests.generator,
        "checker": lesson.tests.checker,
        "seed": lesson.problem_id,
        "sizes": [] if timing else SIZES,
        "time_limit_s": CALL_LIMIT_S,
        "timing": (
            {
                "approach": len(lesson.approaches) - 1,
                "sizes": TIMING_SIZES,
                "time_limit_s": TIMING_CALL_LIMIT_S,
            }
            if timing
            else None
        ),
    }


def verify_lesson(
    lesson: Lesson,
    problem: Problem | None,
    runner: SandboxRunner,
    image: str,
    *,
    complexity: bool = True,
    timeout_s: float = TIMEOUT_TESTS_S,
) -> VerifyReport:
    if problem is not None and problem.design:
        raise VerifyError("design problems are not supported until M5")
    data = _run(runner, image, build_job(lesson, problem), timeout_s)
    expected = expected_outputs(
        problem.statement if problem else None, len(problem.examples) if problem else 0
    )
    report = judge(lesson, data, expected)
    if complexity and report.passed:
        try:
            timing = _run(runner, image, build_job(lesson, problem, timing=True), TIMING_TIMEOUT_S)
            check = complexity_check(lesson, timing.get("timing") or [])
        except VerifyError as e:
            check = None
            report = report.model_copy(
                update={"warnings": [*report.warnings, f"complexity check skipped: {e}"]}
            )
        if check is not None:
            warnings = [*report.warnings, *([check.warning] if check.warning else [])]
            report = report.model_copy(update={"complexity": check, "warnings": warnings})
    return report


def _run(runner: SandboxRunner, image: str, job: dict[str, Any], timeout: float) -> dict[str, Any]:
    result = runner.run(
        image,
        ["python", "-I", "-B", "harness.py", "job.json", f"out/{OUTPUT}"],
        {"harness.py": HARNESS_SOURCE, "job.json": json.dumps(job)},
        timeout,
    )
    if result.timed_out:
        raise VerifyError(f"tests timed out after {timeout:g}s")
    if result.exit_code != 0:
        raise VerifyError(f"harness exited {result.exit_code}: {result.stderr.strip()[-2000:]}")
    raw = result.out_files.get(OUTPUT)
    if raw is None:
        raise VerifyError("harness wrote no output")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise VerifyError(f"harness output is not JSON: {e}") from e
    if not isinstance(data, dict) or not {"cases", "results"} <= set(cast(dict[str, Any], data)):
        raise VerifyError("harness output is malformed")
    return cast(dict[str, Any], data)


def judge(lesson: Lesson, data: dict[str, Any], expected: list[Any | None]) -> VerifyReport:
    """Turn the harness's raw results into a verdict (pure; the core of the verifier)."""
    cases: list[dict[str, Any]] = data["cases"]
    results: list[list[dict[str, Any]]] = data["results"]
    mode = lesson.tests.compare
    last = len(lesson.approaches) - 1
    if len(results) != len(lesson.approaches) or any(len(r) != len(cases) for r in results):
        raise VerifyError("harness returned the wrong number of results")

    failures: dict[int, list[Failure]] = {k: [] for k in range(len(results))}
    slow: dict[int, int] = dict.fromkeys(range(len(results)), 0)
    warnings: list[str] = []
    if data.get("generator_error"):
        warnings.append(str(data["generator_error"]))
    if data.get("checker_error"):
        warnings.append(str(data["checker_error"]))
    examples = [i for i, c in enumerate(cases) if c["source"] == "example"]
    exp_by_case = {case_i: expected[j] for j, case_i in enumerate(examples) if j < len(expected)}

    for ci, case in enumerate(cases):
        try:
            source = case["source"]
            args = dict(case["args"])
        except (KeyError, TypeError, ValueError) as e:
            raise VerifyError(f"harness returned a malformed case: {e}") from e

        def fail(
            k: int,
            kind: str,
            *,
            ci: int = ci,
            source: str = source,
            args: dict[str, Any] = args,
            **kw: Any,
        ) -> None:
            failures[k].append(
                Failure.model_validate(
                    {"approach": k, "case": ci, "source": source, "kind": kind, "args": args, **kw}
                )
            )

        ok: dict[int, Any] = {}
        for k, row in enumerate(results):
            r = row[ci]
            status = r.get("status")
            if status == "ok":
                ok[k] = r.get("output")
                if mode == "checker" and r.get("valid") is not True:
                    fail(k, "invalid", actual=r.get("output"), error=r.get("checker_error"))
                continue
            slow_ok = k != last and source == "generated" and (case.get("n") or 0) > SLOW_OK_ABOVE
            recursion = "RecursionError" in str(r.get("error", ""))
            if slow_ok and (status in ("timeout", "skipped") or recursion):
                slow[k] += 1
            elif status == "skipped":
                pass  # after this approach's own timeout, which already failed it
            elif status == "timeout":
                fail(k, "timeout", error=f"over {CALL_LIMIT_S:g}s")
            else:
                fail(k, "error", error=str(r.get("error")))

        if mode == "checker" or not ok:
            continue
        want = exp_by_case.get(ci)
        if want is not None:
            for k, out in ok.items():
                if not equal(out, want, mode):
                    fail(k, "wrong", expected=want, actual=out)
            continue
        groups: list[list[int]] = []
        for k in sorted(ok):
            for g in groups:
                if equal(ok[g[0]], ok[k], mode):
                    g.append(k)
                    break
            else:
                groups.append([k])
        truth = max(groups, key=lambda g: (len(g), -g[0]))
        for g in groups:
            if g is not truth:
                for k in g:
                    fail(k, "disagrees", expected=ok[truth[0]], actual=ok[k])

    reports: list[ApproachReport] = []
    for k, a in enumerate(lesson.approaches):
        fs = sorted(failures[k], key=lambda f: (f.source != "example", f.case))
        reports.append(
            ApproachReport(
                approach=k,
                name=a.name,
                passed=not fs,
                failure_count=len(fs),
                failures=fs[:MAX_FAILURES_KEPT],
                slow_skips=slow[k],
            )
        )
    with_expected = sum(1 for v in exp_by_case.values() if v is not None)
    if examples and with_expected == 0 and mode != "checker":
        warnings.append("no expected outputs could be read from the statement")
    try:
        return VerifyReport(
            problem_id=lesson.problem_id,
            passed=all(r.passed for r in reports),
            cases=len(cases),
            examples_with_expected=with_expected,
            approaches=reports,
            warnings=warnings,
        )
    except ValidationError as e:
        raise VerifyError(f"harness output is invalid: {e}") from e


def complexity_check(lesson: Lesson, rows: list[Any]) -> ComplexityCheck:
    k = len(lesson.approaches) - 1
    claimed = lesson.approaches[k].time.big_o
    points = [TimingPoint.model_validate(r) for r in rows if isinstance(r, dict)]
    usable = [
        (p.size or p.n, p.seconds) for p in points if p.status == "ok" and p.seconds is not None
    ]
    sizes = [n for n, _ in usable]
    if sizes and min(sizes) > 0 and max(sizes) / min(sizes) < MIN_SIZE_SPAN:
        usable = []  # the generator caps the size (the problem's limits): nothing to fit
    expected = expected_slope(claimed, min(sizes), max(sizes)) if usable else None
    measured = _fit_slope(usable)
    warning = None
    if any(p.status != "ok" for p in points):
        bad = next(p for p in points if p.status != "ok")
        warning = f"{lesson.approaches[k].name}: {bad.status} at n={bad.n} (claims {claimed})"
    elif measured is None or not usable or max(s for _, s in usable) < MIN_TIMING_S:
        pass  # too fast to measure meaningfully: no claim either way
    elif expected is not None and abs(measured - expected) > SLOPE_TOLERANCE:
        warning = (
            f"{lesson.approaches[k].name}: measured growth ~n^{measured:.2f}, "
            f"but claims {claimed} (~n^{expected:.2f})"
        )
    return ComplexityCheck(
        approach=k,
        claimed=claimed,
        expected_slope=expected,
        measured_slope=measured,
        points=points,
        warning=warning,
    )


def expected_slope(
    big_o: str, n_lo: int = TIMING_SIZES[0], n_hi: int = TIMING_SIZES[-1]
) -> float | None:
    """d log T / d log n between n_lo and n_hi for a Big-O string; None if unknown/explosive."""
    g = growth_of(big_o)
    if g is None or n_hi <= n_lo:
        return None
    try:
        lo, hi = float(g(n_lo)), float(g(n_hi))
        if lo <= 0 or hi <= 0 or math.isinf(hi):
            return None
        return math.log(hi / lo) / math.log(n_hi / n_lo)
    except (OverflowError, ValueError, ZeroDivisionError):
        return None


def _fit_slope(points: list[tuple[int, float]]) -> float | None:
    pts = [(math.log(n), math.log(s)) for n, s in points if s > 0]
    if len(pts) < 2:
        return None
    mx = sum(x for x, _ in pts) / len(pts)
    my = sum(y for _, y in pts) / len(pts)
    var = sum((x - mx) ** 2 for x, _ in pts)
    return sum((x - mx) * (y - my) for x, y in pts) / var if var else None
