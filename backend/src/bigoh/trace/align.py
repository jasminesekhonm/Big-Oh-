"""Resolve a beat's LineHit anchors to trace steps."""

from __future__ import annotations

from bigoh.lesson import LineHit, StepSpan
from bigoh.trace.models import Trace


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
