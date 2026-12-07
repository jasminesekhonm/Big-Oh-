"""The plan stage: Problem → Lesson, with one Claude call (and one retry on invalid output)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from bigoh.leetcode.models import Problem
from bigoh.lesson import Lesson
from bigoh.llm.client import LLM, Effort, LLMError, Request, Usage
from bigoh.llm.prompts import render
from bigoh.llm.schema import WireError, lesson_from_wire, lesson_to_wire, lesson_wire_schema
from bigoh.verify.expected import expected_outputs

MAX_TOKENS = 64_000
EXAMPLE_LESSON = Path(__file__).resolve().parent / "example_lesson.json"

VIEW_HELP = {
    "array": "a row of cells with indices, for a list of numbers or short strings",
    "string": "a string drawn as a row of characters with indices",
    "pointer": "an arrow at one index of a bound array or string (needs `of`)",
    "hashmap": "a dict as key → value rows; lookups light up as hits or misses",
    "set": "a set as a column of values; membership checks light up",
    "grid": "a 2-D list such as a DP table; filling a cell shows the cells it came from",
    "scalar": "one labelled value: a counter, a running best, a sum",
}


class PlanError(LLMError):
    pass


@dataclass
class PlanResult:
    lesson: Lesson
    usages: list[Usage] = field(default_factory=list[Usage])
    attempts: int = 1


def system_prompt() -> str:
    from bigoh.compose.layout import SUPPORTED_VIEWS

    views = "\n".join(f"- **{v}**: {VIEW_HELP[v]}" for v in SUPPORTED_VIEWS)
    example = Lesson.model_validate_json(EXAMPLE_LESSON.read_text())
    return render(
        "planner", views=views, example_lesson=json.dumps(lesson_to_wire(example), indent=1)
    )


def problem_message(problem: Problem) -> str:
    sig = problem.signature
    if sig is None:
        raise PlanError(f"#{problem.id} has no function signature (design problems arrive in M5)")
    params = ", ".join(f"{p.name}: {p.type}" for p in sig.params)
    outputs = expected_outputs(problem.statement, len(problem.examples))
    examples = "\n".join(
        "- "
        + ", ".join(f"{k} = {json.dumps(v)}" for k, v in ex.items())
        + (f" → {json.dumps(out)}" if out is not None else "")
        for ex, out in zip(problem.examples, outputs, strict=True)
    )
    return (
        f"Problem #{problem.id}: {problem.title} ({problem.difficulty}). "
        f"Tags: {', '.join(problem.tags) or 'none'}.\n"
        f"Method: {sig.name}({params}) -> {sig.return_type}\n\n"
        f"LeetCode's examples:\n{examples or '(none)'}\n\n"
        "The problem statement follows. It is private context: never quote it, and write "
        "the summary in your own words.\n"
        f"<statement>\n{problem.statement or '(not available)'}\n</statement>\n\n"
        "Write the lesson."
    )


def plan_lesson(problem: Problem, llm: LLM, model: str, *, effort: Effort = "high") -> PlanResult:
    system = system_prompt()
    first = problem_message(problem)
    schema = lesson_wire_schema()
    request = Request(
        model, system, [{"role": "user", "content": first}], schema, MAX_TOKENS, effort
    )
    completion = llm.complete(request)
    usages = [completion.usage]
    lesson, error = _parse(completion.text, problem.id)
    if lesson is not None:
        return PlanResult(lesson, usages)
    retry = revise_request(request, completion.text, error)
    completion = llm.complete(retry)
    usages.append(completion.usage)
    lesson, error = _parse(completion.text, problem.id)
    if lesson is None:
        raise PlanError(f"the planner's lesson is still invalid after a retry:\n{error}")
    return PlanResult(lesson, usages, attempts=2)


def revise_lesson(
    problem: Problem,
    lesson: Lesson,
    feedback: str,
    llm: LLM,
    model: str,
    *,
    effort: Effort = "high",
) -> PlanResult:
    """Ask for a corrected whole lesson, e.g. when beat anchors don't match the real trace."""
    base = Request(
        model,
        system_prompt(),
        [{"role": "user", "content": problem_message(problem)}],
        lesson_wire_schema(),
        MAX_TOKENS,
        effort,
    )
    completion = llm.complete(revise_request(base, json.dumps(lesson_to_wire(lesson)), feedback))
    fixed, error = _parse(completion.text, problem.id)
    if fixed is None:
        raise PlanError(f"the revised lesson is invalid:\n{error}")
    return PlanResult(fixed, [completion.usage])


def revise_request(base: Request, previous: str, problems: str) -> Request:
    """Stateless revision: the same problem, Claude's previous lesson, and what's wrong."""
    content = (
        base.messages[0]["content"]
        + "\n\nYou already wrote this lesson:\n<lesson>\n"
        + previous
        + "\n</lesson>\n\nIt can't be used as is:\n<problems>\n"
        + problems
        + "\n</problems>\n\nReturn the whole corrected lesson. Change only what the problems "
        "require."
    )
    return Request(
        base.model, base.system, [{"role": "user", "content": content}], base.schema,
        base.max_tokens, base.effort,
    )  # fmt: skip


def _parse(text: str, problem_id: int) -> tuple[Lesson | None, str]:
    try:
        wire: Any = json.loads(text)
    except json.JSONDecodeError as e:
        return None, f"not valid JSON: {e}"
    if not isinstance(wire, dict):
        return None, "the lesson must be a JSON object"
    try:
        return Lesson.model_validate(lesson_from_wire(wire, problem_id)), ""  # pyright: ignore[reportUnknownArgumentType]
    except WireError as e:
        return None, str(e)
    except ValidationError as e:
        return None, format_validation_error(e)


def format_validation_error(e: ValidationError) -> str:
    lines: list[str] = []
    for err in e.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "lesson"
        lines.append(f"- {loc}: {err['msg']}")
    return "\n".join(lines)
