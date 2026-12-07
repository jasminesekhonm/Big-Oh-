"""verify.json: what the verifier found. Failures carry what a code repair needs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_FAILURES_KEPT = 5


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Failure(_Model):
    approach: int
    case: int
    source: Literal["example", "lesson", "generated"]
    kind: Literal["wrong", "disagrees", "invalid", "error", "timeout"]
    args: dict[str, Any]
    expected: Any = None
    """LeetCode's expected output (wrong), or the majority's output (disagrees)."""
    actual: Any = None
    error: str | None = None


class ApproachReport(_Model):
    approach: int
    name: str
    passed: bool
    failure_count: int = 0
    failures: list[Failure] = Field(default_factory=list[Failure])
    """The first MAX_FAILURES_KEPT, examples first."""
    slow_skips: int = 0
    """Generated cases where a non-final approach hit the time limit (expected for brute force)."""


class TimingPoint(_Model):
    n: int
    size: int | None = None  # the generated input's real size (generators may cap n)
    status: str
    seconds: float | None = None


class ComplexityCheck(_Model):
    approach: int
    claimed: str
    expected_slope: float | None
    measured_slope: float | None
    points: list[TimingPoint]
    warning: str | None = None


class VerifyReport(_Model):
    problem_id: int
    passed: bool
    cases: int
    examples_with_expected: int
    approaches: list[ApproachReport]
    warnings: list[str] = Field(default_factory=list[str])
    complexity: ComplexityCheck | None = None
