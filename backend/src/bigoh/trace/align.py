"""Resolve a beat's LineHit anchors to trace steps."""

from __future__ import annotations

from bigoh.lesson import Lesson, LineHit, StepSpan
from bigoh.trace.models import Trace, TraceSet


class AlignError(ValueError):
    pass


def raw_index(anchor: LineHit, trace: Trace) -> int:
    positions = [i for i, line in enumerate(trace.raw_lines) if line == anchor.line]
    if not positions:
        raise AlignError(f"line {anchor.line} never runs on the example")
    if anchor.hit == "last":
        return positions[-1]
    if anchor.hit > len(positions):
        raise AlignError(
            f"line {anchor.line} runs {len(positions)} times on the example, not {anchor.hit}"
        )
    return positions[anchor.hit - 1]


def step_index(anchor: LineHit, trace: Trace) -> int:
    """The merged step containing the anchored raw line event."""
    idx = raw_index(anchor, trace)
    for step in trace.steps:
        if step.raw[0] <= idx <= step.raw[1]:
            return step.i
    raise AlignError(f"raw event {idx} is past the end of a truncated trace")


def resolve_span(span: StepSpan, trace: Trace) -> tuple[int, int]:
    start, end = step_index(span.start, trace), step_index(span.end, trace)
    if start > end:
        raise AlignError(f"span ends (step {end}) before it starts (step {start})")
    return start, end


def alignment_problems(lesson: Lesson, traces: TraceSet) -> list[str]:
    """Everything about the lesson's beats that doesn't match the real run, as feedback
    for the planner. Empty means every span resolves and beats run forward."""
    problems: list[str] = []
    for n, (approach, trace) in enumerate(zip(lesson.approaches, traces.traces, strict=True)):
        if trace.error:
            problems.append(f"approach {n} ({approach.name}) crashed on the example: {trace.error}")
            continue
        if trace.truncated:
            problems.append(
                f"approach {n} ({approach.name}) runs too long on the example to animate; "
                "choose a smaller example"
            )
        previous_end = -1
        for b, beat in enumerate(approach.beats):
            if beat.span is None:
                continue
            where = f"approach {n} ({approach.name}) beat {b + 1}"
            try:
                start, end = resolve_span(beat.span, trace)
            except AlignError as e:
                problems.append(f"{where}: {e}")
                continue
            if start < previous_end:
                problems.append(
                    f"{where} starts (step {start}) before the previous beat ends "
                    f"(step {previous_end}); beats must run forward without overlapping"
                )
            previous_end = end
    return problems
