"""`bigoh make`: every stage end to end, with the repair loops and graceful degradation.

Artifacts (job dir .bigoh/NNNN/): problem.json, lesson.json, verify.json,
traces.json, video.mp4, sections/, job.json (stage timings, tokens, cost, notes).

Repair loops, at most MAX_REPAIRS rounds each:
- verify fails → Claude fixes the failing approach's code only; re-verify.
- still failing → drop the failing approaches when at least two verified ones
  remain (the best verified one becomes the last), and mark the lesson degraded.
  Unverified code is never published as optimal.
- a beat anchor that doesn't match the real trace → Claude revises the lesson
  with the exact mismatch (then verify and trace run again).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from bigoh.leetcode import LeetCodeClient, Problem
from bigoh.lesson import LESSON_SCHEMA_VERSION, PIPELINE_VERSION, Lesson
from bigoh.llm.client import LLM, Usage, total_cost
from bigoh.llm.planner import plan_lesson, revise_lesson
from bigoh.llm.repair import RepairError, repair_code
from bigoh.render import Quality, render_lesson
from bigoh.sandbox import SandboxRunner
from bigoh.trace.align import alignment_problems
from bigoh.trace.models import TraceSet
from bigoh.trace.stage import trace_lesson
from bigoh.verify.models import VerifyReport
from bigoh.verify.stage import verify_lesson

MAX_REPAIRS = 3
MAX_BEAT_REVISIONS = 2


class PipelineError(RuntimeError):
    pass


@dataclass
class Models:
    planner: str
    repair: str
    planner_effort: Any = "high"
    repair_effort: Any = "medium"


@dataclass
class JobLog:
    problem_id: int
    pipeline_version: int = PIPELINE_VERSION
    lesson_schema_version: int = LESSON_SCHEMA_VERSION
    stages: dict[str, float] = field(default_factory=dict[str, float])
    usages: list[Usage] = field(default_factory=list[Usage])
    notes: list[str] = field(default_factory=list[str])
    degraded: bool = False
    video: str | None = None
    verify_rounds: list[dict[str, int]] = field(default_factory=list[dict[str, int]])
    """Failure counts by kind for every verify run, in order (for bigoh eval)."""
    verified: bool = False
    """The final lesson passed verification (after any repairs or degradation)."""
    error: str | None = None

    def to_json(self) -> dict[str, Any]:
        data = asdict(self)
        data["tokens"] = {
            "input": sum(u.input_tokens for u in self.usages),
            "output": sum(u.output_tokens for u in self.usages),
            "cache_read": sum(u.cache_read_tokens for u in self.usages),
        }
        data["cost_usd"] = total_cost(self.usages)
        return data


@dataclass
class Pipeline:
    llm: LLM
    runner: SandboxRunner
    image: str
    leetcode: LeetCodeClient
    models: Models
    work_dir: Path
    say: Callable[[str], None] = print
    on_stage: Callable[[str], None] | None = None
    """Called with each stage name (fetch, plan, verify, trace, render) as it starts."""

    def make(
        self, number: int, *, quality: Quality = "low", replan: bool = False, render: bool = True
    ) -> JobLog:
        job = self.work_dir / f"{number:04d}"
        job.mkdir(parents=True, exist_ok=True)
        log = JobLog(problem_id=number)
        try:
            with self._stage(log, "fetch"):
                problem = self.leetcode.fetch(number)
                _write(job / "problem.json", problem.model_dump_json(indent=1))
                if problem.design or problem.signature is None:
                    raise PipelineError(
                        f"#{number} is a class-design problem (like LRU Cache); "
                        "those aren't supported yet"
                    )

            lesson_path = job / "lesson.json"
            with self._stage(log, "plan"):
                lesson = None if replan else _load_lesson(lesson_path)
                if lesson is None:
                    result = plan_lesson(
                        problem, self.llm, self.models.planner, effort=self.models.planner_effort
                    )
                    lesson = result.lesson
                    log.usages += result.usages
                    if result.attempts > 1:
                        log.notes.append("planner output needed one validation retry")
                else:
                    self.say("  reusing lesson.json (pass --replan to call Claude again)")

            traces: TraceSet | None = None
            for revision in range(MAX_BEAT_REVISIONS + 1):
                with self._stage(log, "verify"):
                    lesson, report = self._verify_and_repair(problem, lesson, log)
                    log.verified = report.passed
                    _write(job / "verify.json", report.model_dump_json(indent=1))
                _write(lesson_path, lesson.model_dump_json(indent=2))
                with self._stage(log, "trace"):
                    traces = trace_lesson(lesson, self.runner, self.image)
                    _write(job / "traces.json", traces.model_dump_json())
                problems = alignment_problems(lesson, traces)
                if not problems:
                    break
                if revision == MAX_BEAT_REVISIONS:
                    raise PipelineError(
                        "beats still don't match the trace:\n" + "\n".join(problems)
                    )
                self.say(f"  {len(problems)} beat problem(s); asking Claude to revise")
                with self._stage(log, "plan"):
                    result = revise_lesson(
                        problem, lesson, "\n".join(f"- {p}" for p in problems), self.llm,
                        self.models.planner, effort=self.models.planner_effort,
                    )  # fmt: skip
                    log.usages += result.usages
                    lesson = result.lesson.model_copy(update={"degraded": lesson.degraded})
                    log.notes.append(f"beats revised: {'; '.join(problems)[:300]}")

            log.degraded = lesson.degraded
            assert traces is not None
            if render:
                with self._stage(log, "render"):
                    video = render_lesson(
                        problem_id=number,
                        lesson_json=lesson.model_dump_json(),
                        traces_json=traces.model_dump_json(),
                        problem_json=problem.public().model_dump_json(),
                        out_dir=job,
                        runner=self.runner,
                        image=self.image,
                        quality=quality,
                    )
                    log.video = str(video)
            return log
        except Exception as e:
            log.error = f"{type(e).__name__}: {e}"[:2000]
            raise
        finally:
            _write(job / "job.json", json.dumps(log.to_json(), indent=1))

    # ------------------------------------------------------------------ verify loop

    def _verify_and_repair(
        self, problem: Problem, lesson: Lesson, log: JobLog
    ) -> tuple[Lesson, VerifyReport]:
        report = self._verify(lesson, problem, log)
        for attempt in range(1, MAX_REPAIRS + 1):
            if report.passed:
                break
            for a in report.approaches:
                if a.passed:
                    continue
                self.say(f"  repair {attempt}: {a.name} ({a.failure_count} failing cases)")
                try:
                    fixed = repair_code(
                        problem, lesson, a.approach, a.failures, self.llm,
                        self.models.repair, effort=self.models.repair_effort,
                    )  # fmt: skip
                except RepairError as e:
                    log.notes.append(f"repair of {a.name} rejected: {e}")
                    continue
                log.usages.append(fixed.usage)
                log.notes.append(f"repaired {a.name}: {fixed.notes}")
                lesson = fixed.lesson
            report = self._verify(lesson, problem, log)
        for w in report.warnings:
            self.say(f"  warning: {w}")
        if report.passed:
            return lesson, report
        return self._degrade(problem, lesson, report, log)

    def _degrade(
        self, problem: Problem, lesson: Lesson, report: VerifyReport, log: JobLog
    ) -> tuple[Lesson, VerifyReport]:
        keep = [a.approach for a in report.approaches if a.passed]
        if len(keep) < 2:
            names = ", ".join(a.name for a in report.approaches if not a.passed)
            raise PipelineError(
                f"verification failed after {MAX_REPAIRS} repairs ({names}); fewer than two "
                "verified approaches remain (the code-only fallback video isn't built yet)"
            )
        raw = lesson.model_dump(mode="json")
        approaches = [raw["approaches"][k] for k in keep]
        approaches[-1]["bottleneck"] = None
        raw["approaches"] = approaches
        raw["degraded"] = True
        degraded = Lesson.model_validate(raw)
        dropped = [a.name for a in report.approaches if not a.passed]
        log.notes.append(f"degraded: dropped unverified {', '.join(dropped)}")
        self.say(f"  degraded: dropped {', '.join(dropped)}")
        return degraded, self._verify(degraded, problem, log)

    def _verify(self, lesson: Lesson, problem: Problem, log: JobLog) -> VerifyReport:
        report = verify_lesson(lesson, problem, self.runner, self.image)
        kinds: dict[str, int] = {}
        for a in report.approaches:
            for f in a.failures:
                kinds[f.kind] = kinds.get(f.kind, 0) + 1
        log.verify_rounds.append(kinds)
        return report

    @contextmanager
    def _stage(self, log: JobLog, name: str) -> Generator[None]:
        self.say(f"{name}…")
        if self.on_stage is not None:
            self.on_stage(name)
        start = time.monotonic()
        try:
            yield
        finally:
            log.stages[name] = round(log.stages.get(name, 0.0) + time.monotonic() - start, 2)


def _load_lesson(path: Path) -> Lesson | None:
    if not path.exists():
        return None
    try:
        return Lesson.model_validate_json(path.read_text())
    except ValueError:
        return None  # an old schema version: plan again


def _write(path: Path, text: str) -> None:
    path.write_text(text if text.endswith("\n") else text + "\n")
