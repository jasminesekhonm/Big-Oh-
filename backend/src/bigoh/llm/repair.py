"""Code repair: a failing approach's code → corrected code (verify's repair loop)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from bigoh.leetcode.models import Problem
from bigoh.lesson import Lesson
from bigoh.llm.client import LLM, Effort, LLMError, Request, Usage
from bigoh.llm.planner import format_validation_error
from bigoh.llm.prompts import render
from bigoh.verify.models import Failure

MAX_TOKENS = 32_000
REPAIR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "code": {"type": "string", "description": "The corrected code of this approach."},
        "notes": {"type": "string", "description": "One sentence: what was wrong."},
    },
    "required": ["code", "notes"],
    "additionalProperties": False,
}


class RepairError(LLMError):
    pass


@dataclass
class RepairResult:
    lesson: Lesson
    """The whole lesson with only this approach's code replaced (and re-validated)."""
    notes: str
    usage: Usage


def repair_message(
    problem: Problem | None, lesson: Lesson, approach: int, failures: list[Failure]
) -> str:
    a = lesson.approaches[approach]
    cases = "\n".join(
        f"- [{f.kind}] input {json.dumps(f.args)}"
        + (f"; expected {json.dumps(f.expected)}" if f.expected is not None else "")
        + (f"; got {json.dumps(f.actual)}" if f.kind in ("wrong", "disagrees", "invalid") else "")
        + (f"; error: {f.error}" if f.error else "")
        for f in failures
    )
    title = f"#{problem.id} {problem.title}" if problem else f"#{lesson.problem_id}"
    numbered = "\n".join(f"{i:>3}  {line}" for i, line in enumerate(a.code.splitlines(), 1))
    return (
        f"Problem {title}. {lesson.summary}\n\n"
        f"Approach: {a.name}. {a.idea}\n"
        f"Claimed time {a.time.big_o}, space {a.space.big_o}.\n"
        f"Bound variables (keep them): {', '.join(b.var for b in a.bindings)}\n\n"
        f"Code (line numbers for reference only):\n{numbered}\n\n"
        f"Failing cases:\n{cases}"
    )


def repair_code(
    problem: Problem | None,
    lesson: Lesson,
    approach: int,
    failures: list[Failure],
    llm: LLM,
    model: str,
    *,
    effort: Effort = "medium",
) -> RepairResult:
    request = Request(
        model,
        render("repair_code"),
        [{"role": "user", "content": repair_message(problem, lesson, approach, failures)}],
        REPAIR_SCHEMA,
        MAX_TOKENS,
        effort,
    )
    completion = llm.complete(request)
    try:
        data = json.loads(completion.text)
        code, notes = str(data["code"]), str(data["notes"])
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise RepairError(f"the repair is not the expected JSON: {e}") from e
    raw = lesson.model_dump(mode="json")
    raw["approaches"][approach]["code"] = code.rstrip() + "\n"
    try:
        fixed = Lesson.model_validate(raw)
    except ValidationError as e:
        raise RepairError(
            f"the repaired code breaks the lesson:\n{format_validation_error(e)}"
        ) from e
    return RepairResult(fixed, notes, completion.usage)
